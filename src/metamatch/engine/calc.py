"""
Python client for the @smogon/calc sidecar (calc_server.js).

One Node process is started lazily and kept alive; requests are JSON lines.
If Node or the npm package is missing for good, every call returns None, so callers can
fall back to type only facts instead of crashing. A passing problem (the package still
installing, the process crashing mid batch, a burst of crashes) raises CalcUnavailable
instead: a half answered batch must never be cached as the right answer.
"""
import atexit
import itertools
import json
import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

ENGINE_DIR = Path(__file__).resolve().parent
SERVER = ENGINE_DIR / "calc_server.js"
CHUNK = 32  # requests in flight per round trip
# A batch normally answers in about 10 ms. If Node stops answering, this watchdog kills it so the read returns: the
# batch comes back empty and the next call starts a fresh process, instead of every session waiting forever behind
# the lock
READ_TIMEOUT = 20.0
# Crash backoff: after CRASH_LIMIT crashes inside CRASH_WINDOW seconds, wait COOLDOWN seconds before starting Node
# again, so a sidecar that dies on start isn't respawned hundreds of times by one long job
CRASH_LIMIT, CRASH_WINDOW, COOLDOWN = 3, 60.0, 15.0
PACKAGE = ENGINE_DIR / "node_modules" / "@smogon" / "calc"


class CalcUnavailable(RuntimeError):
    """The calc can't answer right now but should soon. Raised rather than returning None, so st.cache_data and
    the job queue never store an answer computed without it."""


class CalcClient:
    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._broken = False
        self._crashes = []   # times of recent crashes, for the backoff

    def available(self):
        """True when the calc can answer, False when it never will on this machine (no Node). Raises
        CalcUnavailable while it is installing or cooling down after crashes."""
        with self._lock:
            return self._ensure() is not None

    def _ensure(self):
        """The live process (caller holds the lock), None when the calc is missing for good."""
        if self._proc and self._proc.poll() is None:
            return self._proc
        if self._broken:
            return None
        if _INSTALLING.is_set():
            raise CalcUnavailable("the damage calc is still installing")
        now = time.monotonic()
        self._crashes = [t for t in self._crashes if now - t < CRASH_WINDOW]
        if len(self._crashes) >= CRASH_LIMIT and now - self._crashes[-1] < COOLDOWN:
            raise CalcUnavailable("the damage calc crashed several times; waiting before restarting it")
        node = shutil.which("node")
        if not node:
            log.warning("Damage calc unavailable: Node isn't installed")
            self._broken = True
            return None
        if not PACKAGE.exists():
            if not shutil.which("npm"):
                log.warning("Damage calc unavailable: the calc package isn't installed and there's no npm to install it")
                self._broken = True
                return None
            # The package install failed (a network blip on a fresh cloud box, say): try again after a pause rather
            # than staying down until the next restart
            if time.monotonic() - _LAST_INSTALL[0] > INSTALL_RETRY:
                _start_install()
                raise CalcUnavailable("the damage calc is still installing")
            log.warning("Damage calc unavailable: the calc package isn't installed (%s)", install_error())
            raise CalcUnavailable("the damage calc package didn't install")
        self._proc = subprocess.Popen(
            [node, str(SERVER)], cwd=ENGINE_DIR, text=True, encoding="utf-8",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=1,
        )
        threading.Thread(target=_drain, args=(self._proc,), daemon=True, name="calc-stderr").start()
        return self._proc

    def _crashed(self, why):
        """Records a crash, stops the process and raises CalcUnavailable (caller holds the lock)."""
        log.warning("Damage calc stopped answering (%s); restarting it on the next call", why)
        self._crashes.append(time.monotonic())
        self.close()
        raise CalcUnavailable(f"the damage calc stopped answering ({why})")

    def calculate_many(self, requests):
        """Runs a batch of calc requests. Returns one result dict (or None when the calc rejects that request) per
        request; raises CalcUnavailable when the process fails mid batch.
        Requests are written on a separate thread while this one reads the answers: writing a whole batch before
        reading deadlocks once Node's answers fill its stdout pipe (answers with long descriptions did it at 32)."""
        if not requests:
            return []
        if len(requests) > CHUNK:
            out = []
            for start in range(0, len(requests), CHUNK):
                out.extend(self.calculate_many(requests[start:start + CHUNK]))
            return out
        with self._lock:
            proc = self._ensure()
            if proc is None:
                return [None] * len(requests)
            ids = [next(self._ids) for _ in requests]
            lines = "".join(json.dumps({**req, "id": rid}) + "\n" for req, rid in zip(requests, ids))
            failed = []

            def write():
                try:
                    proc.stdin.write(lines)
                    proc.stdin.flush()
                except OSError as e:
                    failed.append(e)

            writer = threading.Thread(target=write, daemon=True)
            writer.start()
            watchdog = threading.Timer(READ_TIMEOUT, _kill, args=(proc,))
            watchdog.daemon = True
            watchdog.start()
            by_id = {}
            try:
                for _ in ids:
                    line = proc.stdout.readline()
                    if not line:
                        raise OSError("calc sidecar closed its output")
                    resp = json.loads(line)
                    by_id[resp.get("id")] = resp
            except (OSError, ValueError) as e:
                watchdog.cancel()
                self._crashed(str(e) or type(e).__name__)
            watchdog.cancel()
            writer.join()
            if failed:
                self._crashed(f"write failed: {failed[0]}")
        return [by_id.get(rid) if by_id.get(rid, {}).get("ok") else None for rid in ids]

    def calculate(self, request):
        return self.calculate_many([request])[0]

    def close(self):
        if self._proc and self._proc.poll() is None:
            self._proc.kill()
        self._proc = None


def _kill(proc):
    """The watchdog: a calc process that hasn't answered in READ_TIMEOUT seconds is stopped."""
    if proc.poll() is None:
        proc.kill()


def _drain(proc):
    """Logs what the calc process writes to stderr, so the reason for a crash isn't lost."""
    try:
        for line in proc.stderr:
            if line.strip():
                log.warning("calc: %s", line.rstrip())
    except (OSError, ValueError):
        pass


INSTALL_RETRY = 60.0     # seconds between package install attempts when one failed
_LAST_INSTALL = [0.0]    # when the last attempt started
_INSTALL_ERROR = []      # the last failed attempt's output, for the logs and the page


def install_error():
    return _INSTALL_ERROR[-1] if _INSTALL_ERROR else None


def why_unavailable():
    """One line on why the calc can't answer, for the page: no Node, or the package install's error."""
    if not shutil.which("node"):
        return "Node isn't installed on this server"
    if not PACKAGE.exists():
        if _INSTALLING.is_set():
            return "the damage calc is still installing, try again in a minute"
        return "the damage calc package didn't install" + (f": {install_error()[-200:]}" if install_error() else "")
    return None


def _install_package():
    """Installs the pinned calc package when Node is present but node_modules isn't, as on a fresh cloud deploy
    (Streamlit Community Cloud installs Node from packages.txt but never runs npm). Runs on its own thread, so no
    session's lock waits on npm; calls made meanwhile raise CalcUnavailable. A failure is logged with npm's output and
    tried again after INSTALL_RETRY seconds."""
    npm = shutil.which("npm")
    try:
        if npm and not PACKAGE.exists():
            log.warning("Installing the damage calc package (npm ci)...")
            done = subprocess.run([npm, "ci", "--omit=dev", "--no-audit", "--no-fund"], cwd=ENGINE_DIR, timeout=300,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, check=False)
            if done.returncode != 0 or not PACKAGE.exists():
                _INSTALL_ERROR.append((done.stderr or f"exit {done.returncode}")[-600:])
                log.error("npm ci for the damage calc failed: %s", _INSTALL_ERROR[-1])
    except (OSError, subprocess.SubprocessError) as e:
        _INSTALL_ERROR.append(str(e))
        log.error("npm ci for the damage calc failed: %s", e)
    finally:
        _INSTALLING.clear()


def _start_install():
    if _INSTALLING.is_set():
        return
    _INSTALLING.set()
    _LAST_INSTALL[0] = time.monotonic()
    threading.Thread(target=_install_package, daemon=True, name="calc-install").start()


_INSTALLING = threading.Event()
if shutil.which("node") and not PACKAGE.exists():
    _start_install()


_client = CalcClient()
atexit.register(_client.close)


def calculate(request):
    return _client.calculate(request)


def calculate_many(requests):
    return _client.calculate_many(requests)


def available():
    return _client.available()
