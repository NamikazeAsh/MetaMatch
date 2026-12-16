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


MIN_NODE = (22, 18)   # the pinned Showdown commit's engines field
RUNTIME = SIM_DIR / ".runtime"   # a portable Node, when the system's is too old
# Where the `node` npm package leaves its binary: bin/node.exe on Windows, bin/node (the binary itself) elsewhere
PORTABLE = [RUNTIME / "node_modules" / "node" / "bin" / "node.exe", RUNTIME / "node_modules" / "node" / "bin" / "node",
            RUNTIME / "node_modules" / ".bin" / "node"]


def _version(node):
    """(major, minor) of a Node binary, or None."""
    try:
        out = subprocess.run([str(node), "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
        major, minor = out.lstrip("v").split(".")[:2]
        return int(major), int(minor)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def node_path():
    """The Node that runs the simulator: the system's when it's new enough (Showdown needs 22.18), else the portable
    one setup put in engine/sim/.runtime (Streamlit Cloud's Debian Node is older), else None."""
    system = None if os.environ.get("SIM_IGNORE_SYSTEM_NODE") else shutil.which("node")   # the switch rehearses the cloud
    if system and (_version(system) or (0, 0)) >= MIN_NODE:
        return system
    for path in PORTABLE:
        if path.exists() and (_version(path) or (0, 0)) >= MIN_NODE:
            return str(path)
    return None


def status():
    """'ready', 'installing', 'not_installed' (Node is here, the simulator isn't) or 'no_node'."""
    if not shutil.which("node") or not CALC_PACKAGE.exists():
        return "no_node"
    if _INSTALLING.is_set():
        return "installing"
    return "ready" if PACKAGE.exists() and node_path() else "not_installed"


_INSTALLING = threading.Event()
_install_error = []


def install():
    """Starts setup on its own thread (a minute or two) and returns at once: a portable Node 22 first when the
    system's is older, then `npm install` in engine/sim, whose postinstall builds Showdown with that Node."""
    if status() != "not_installed":
        return
    npm = shutil.which("npm")
    if not npm:
        return
    _INSTALLING.set()
    _install_error.clear()

    def run(cmd, cwd, env):
        done = subprocess.run(cmd, cwd=cwd, env=env, timeout=900, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              text=True, check=False)
        return done.returncode, (done.stderr or "")[-1500:]

    def work():
        try:
            env = dict(os.environ)
            if not node_path():
                log.warning("Battle simulator: system Node %s can't run it (needs %d.%d), installing a portable Node 22",
                            _version(shutil.which("node")), *MIN_NODE)
                RUNTIME.mkdir(exist_ok=True)
                code, err = run([npm, "install", "--prefix", str(RUNTIME), "node@22", "--no-audit", "--no-fund"],
                                RUNTIME, env)
                if code != 0 or not node_path():
                    raise RuntimeError(f"portable Node install failed: {err}")
            node = node_path()
            if not node:
                raise RuntimeError(f"no Node {MIN_NODE[0]}.{MIN_NODE[1]} or newer after setup")
            # Showdown's postinstall build runs `node`: put the right one first on PATH
            env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH", "")
            log.warning("Installing the battle simulator (npm install in engine/sim, Node %s)...", _version(node))
            code, err = run([npm, "install", "--omit=optional", "--no-audit", "--no-fund"], SIM_DIR, env)
            if code != 0 or not PACKAGE.exists():
                raise RuntimeError(f"npm install failed ({code}): {err}")
            log.warning("Battle simulator ready")
        except (OSError, subprocess.SubprocessError, RuntimeError) as e:
            log.error("Battle simulator setup failed: %s", e)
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
            [node_path(), str(SERVER)], cwd=SIM_DIR, text=True, encoding="utf-8", env=env,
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
