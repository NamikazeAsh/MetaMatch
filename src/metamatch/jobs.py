"""
Slow work that runs in a background thread instead of the page's script run.

Streamlit stops a page's script whenever the user clicks something, so a 15 second computation drawn inline (Your
three, engine/bring.meta_threes) restarts from zero after any click and holds the page up while it runs. A job keeps
going whatever the page does; the page shows a placeholder and draws the result once it's ready. Jobs are shared by
every session in the process and keyed by their inputs, so the same team never computes twice at once.
"""
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

# One worker: the damage calc is a single Node process behind a lock, so more threads wouldn't run any faster
_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="metamatch-job")
# Battle simulations (engine/simulate) run for minutes on their own worker, so they never hold up the calc jobs
_SIM_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="metamatch-sim")
_PROGRESS = {}          # key -> latest progress dict a job reported
_STOPS = {}             # key -> threading.Event a job checks to end early
_LOCK = threading.Lock()
_JOBS = OrderedDict()   # key -> Future, oldest first
KEEP = 48               # finished jobs kept for reuse; the oldest finished ones go first
RETRY_AFTER = 20.0      # a failed job is started again on the next ask after this many seconds
_FAILED_AT = {}         # key -> when its job failed


def submit(key, fn, *args, pool=None):
    """The job for `key`, started with fn(*args) unless it already exists. A failed job (the calc was down, say) is
    kept for RETRY_AFTER seconds, so a page polling it doesn't restart it every second, then started again.
    `pool`: "sim" runs it on the simulation worker."""
    with _LOCK:
        fut = _JOBS.get(key)
        if fut is not None and fut.done() and fut.exception() is not None:
            failed = _FAILED_AT.setdefault(key, time.monotonic())
            if time.monotonic() - failed >= RETRY_AFTER:
                fut = None
        if fut is None:
            _FAILED_AT.pop(key, None)
            fut = _JOBS[key] = (_SIM_POOL if pool == "sim" else _POOL).submit(fn, *args)
        _JOBS.move_to_end(key)
        while len(_JOBS) > KEEP:
            oldest, f = next(iter(_JOBS.items()))
            if not f.done():
                break
            _JOBS.pop(oldest)
            _FAILED_AT.pop(oldest, None)
    return fut


def progress_of(key):
    """The latest progress a job reported with report_progress, or None."""
    return _PROGRESS.get(key)


def report_progress(key, info):
    _PROGRESS[key] = info


def stop_event(key):
    """The event a long job checks to end early; set it to stop the job."""
    with _LOCK:
        return _STOPS.setdefault(key, threading.Event())


def get(key):
    """The job for `key`, or None when it was never started (or has been dropped)."""
    with _LOCK:
        return _JOBS.get(key)


def failed(fut):
    """True when the job finished with an error."""
    return fut is not None and fut.done() and fut.exception() is not None


def result(fut):
    """A finished job's result, or None when it failed."""
    if fut is None or not fut.done():
        return None
    err = fut.exception()
    if err is not None:
        return None
    return fut.result()


def clear():
    """Forgets every finished job (tests, or after a data update)."""
    with _LOCK:
        for k in [k for k, f in _JOBS.items() if f.done()]:
            _JOBS.pop(k)
            _FAILED_AT.pop(k, None)
