"""
Python client for the battle simulator sidecar (sim/server.js, Pokemon Showdown's simulator with the Champions mod).

Like the calc client (engine/calc.py): one Node process, started on first use and kept alive, JSON lines both ways.
Unlike the calc, the simulator package is big (about 180 MB) and only the Matchup Preview's simulator uses it, so it
is never installed at import: install() runs `npm install` in engine/sim on its own thread when asked.
"""
import atexit
import itertools
import json
import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path

log = logging.getLogger(__name__)

ENGINE_DIR = Path(__file__).resolve().parent
SIM_DIR = ENGINE_DIR / "sim"
SERVER = SIM_DIR / "server.js"
PACKAGE = SIM_DIR / "node_modules" / "pokemon-showdown" / "dist" / "sim" / "index.js"
CALC_PACKAGE = ENGINE_DIR / "node_modules" / "@smogon" / "calc"   # the bot scores moves with the damage calc
CHUNK = 240           # games per request, so progress comes back steadily
GAME_SECONDS = 2.0    # watchdog allowance per game in a request, on top of BASE_TIMEOUT
BASE_TIMEOUT = 30.0
VERSION = "sim-2"     # bump when the bot or the sidecar changes results, so cached runs aren't reused


class SimUnavailable(RuntimeError):
    """The simulator can't run right now (installing, or it stopped answering)."""


def status():
    """'ready', 'installing', 'not_installed' (Node is here, the package isn't) or 'no_node'."""
    if not shutil.which("node") or not CALC_PACKAGE.exists():
        return "no_node"
    if _INSTALLING.is_set():
        return "installing"
    return "ready" if PACKAGE.exists() else "not_installed"


_INSTALLING = threading.Event()
_install_error = []


def install():
    """Starts `npm install` for the simulator on its own thread (about a minute). Returns at once."""
    if status() != "not_installed":
        return
    npm = shutil.which("npm")
    if not npm:
        return
    _INSTALLING.set()
    _install_error.clear()

    def work():
        try:
            log.warning("Installing the battle simulator (npm install in engine/sim)...")
            done = subprocess.run([npm, "install", "--omit=optional", "--no-audit", "--no-fund"], cwd=SIM_DIR,
                                  timeout=900, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                  check=False)
            if done.returncode != 0 or not PACKAGE.exists():
                _install_error.append((done.stderr or "")[-400:])
        except (OSError, subprocess.SubprocessError) as e:
            _install_error.append(str(e))
        finally:
            _INSTALLING.clear()

    threading.Thread(target=work, daemon=True, name="sim-install").start()


def install_error():
    return _install_error[0] if _install_error else None


class SimClient:
    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._ids = itertools.count(1)

    def _ensure(self):
        if self._proc and self._proc.poll() is None:
            return self._proc
        if status() != "ready":
            raise SimUnavailable(f"the battle simulator isn't ready ({status()})")
        # 6 workers on a laptop; 2 on the shared cloud box, whose few cores and memory a bigger pool would overrun
        from metamatch import config
        env = dict(os.environ, SIM_WORKERS=os.environ.get("SIM_WORKERS") or ("6" if config.LOCAL_MODE else "2"))
        self._proc = subprocess.Popen(
            [shutil.which("node"), str(SERVER)], cwd=SIM_DIR, text=True, encoding="utf-8", env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=1,
        )
        threading.Thread(target=_drain, args=(self._proc,), daemon=True, name="sim-stderr").start()
        return self._proc

    def play(self, teams, jobs, bot=None):
        """Plays `jobs` (see sim/server.js) and returns one {"winner", "turns", "error"?} per job, in order."""
        if not jobs:
            return []
        with self._lock:
            proc = self._ensure()
            rid = next(self._ids)
            line = json.dumps({"id": rid, "teams": teams, "jobs": jobs, "bot": bot or {}}) + "\n"
            watchdog = threading.Timer(BASE_TIMEOUT + GAME_SECONDS * len(jobs), _kill, args=(proc,))
            watchdog.daemon = True
            watchdog.start()
            try:
                proc.stdin.write(line)
                proc.stdin.flush()
                out = proc.stdout.readline()
                if not out:
                    raise OSError("simulator closed its output")
                resp = json.loads(out)
            except (OSError, ValueError) as e:
                self.close()
                raise SimUnavailable(f"the battle simulator stopped answering ({e})") from e
            finally:
                watchdog.cancel()
        if not resp.get("ok") or resp.get("id") != rid:
            raise SimUnavailable(resp.get("error") or "the battle simulator answered out of turn")
        return resp["results"]

    def close(self):
        if self._proc and self._proc.poll() is None:
            self._proc.kill()
        self._proc = None


def _kill(proc):
    if proc.poll() is None:
        proc.kill()


def _drain(proc):
    try:
        for line in proc.stderr:
            if line.strip():
                log.warning("sim: %s", line.rstrip())
    except (OSError, ValueError):
        pass


_client = SimClient()
atexit.register(_client.close)


def play(teams, jobs, bot=None):
    """Plays the games, CHUNK per request; returns their results in order."""
    out = []
    for start in range(0, len(jobs), CHUNK):
        out.extend(_client.play(teams, jobs[start:start + CHUNK], bot))
    return out
