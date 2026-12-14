"""
Since your last visit: when a new stats edition lands (Smogon formats monthly, Champions Ranked weekly), Home shows one
card per saved team with how it does against the new top 12, next to how it did the time before.

Two prefs (storage.get_pref/set_pref: SQLite on a local copy, the visitor's own browser on a shared deployment, so
never st.cache_data):
  * seen_editions: {format: the newest edition this visitor has marked seen}
  * gauntlet_log: {team id: {edition, answered, total, open, names, prev}}, the team's latest gauntlet summary. prev
    is the summary from an older edition, which is where "down from 11" comes from. The first time a team is run
    there is no prev, and the card just shows where it stands.
The gauntlet is MetaFlash's (meta_trends.team_report on the Threat Board's top 12), so the numbers match its
"Run the gauntlet" cards. Home runs it as a background job (metamatch.jobs) so the page paints first.

Pure logic here; the Home section is tabs/tab_since_visit.py.
"""
import logging

from metamatch import meta_pulse, meta_trends

SEEN_KEY = "seen_editions"
LOG_KEY = "gauntlet_log"
MAX_CARDS = 3
KEEP_LOG = 24          # team summaries kept; the oldest written go first
SUMMARY_KEYS = ("edition", "answered", "total", "open")


def latest_edition(format_id, history=None):
    """The newest edition MetaFlash shows for a format (the same rule as its Live chip): a rank format's latest
    weekly snapshot, else the later of the stats month and the newest month on record. None without history."""
    history = meta_pulse.load_history() if history is None else history
    months = sorted(history.get(format_id, {}), reverse=True)
    if not months:
        return None
    if meta_pulse.rank_only(format_id):
        return months[0]
    return max(m for m in (meta_pulse.current_month(), months[0]) if m)


def is_newer(current, seen):
    """True when `current` is a later edition than `seen` (or nothing was seen yet). Editions are 'YYYY-MM' or a
    rank format's 'YYYY-MM-DD', and one format always uses one shape, so text order is date order."""
    return bool(current) and (not seen or str(current) > str(seen))


def due(teams, seen, editions, limit=MAX_CARDS):
    """The saved teams (newest first, as storage lists them) whose format has an edition newer than the one this
    visitor last marked seen, up to `limit`."""
    seen = seen or {}
    return [t for t in teams if editions.get(t.get("format"))
            and is_newer(editions[t["format"]], seen.get(t["format"]))][:limit]


def first_seen(seen, editions, teams):
    """Formats with nothing seen yet and no saved team, with their current edition: stored quietly, so a team saved
    later today doesn't greet its owner with "new data" they have already seen. A format that already has saved
    teams but no seen edition (saved before this existed) is left out, so its teams get one card."""
    seen = seen or {}
    have = {t.get("format") for t in teams}
    return {f: e for f, e in editions.items() if e and f not in seen and f not in have}


def summary(report, edition):
    """What the log keeps of a team_report."""
    return {"edition": edition, "answered": report["answered"], "total": report["total"],
            "open": list(report.get("open") or []), "names": list(report.get("names") or [])}


def record(log, tid, summ, keep=KEEP_LOG):
    """(log with team `tid`'s summary set to `summ`, whether it changed). A newer edition moves the stored summary
    into prev; the same edition keeps its prev; an older edition than the stored one (a past month) changes nothing."""
    log = dict(log or {})
    old = log.get(tid)
    if old and old.get("edition") == summ["edition"]:
        entry = {**summ, "prev": old.get("prev")}
    elif old and not is_newer(summ["edition"], old.get("edition")):
        return log, False
    else:
        entry = {**summ, "prev": {k: old.get(k) for k in SUMMARY_KEYS} if old else None}
    if entry == old:
        return log, False
    log.pop(tid, None)
    log[tid] = entry   # newest written last, so trimming drops the stalest
    while len(log) > keep:
        log.pop(next(iter(log)))
    return log, True


def change(entry):
    """What moved between a log entry and its prev: {answered, total, was, first, new_threats, handled, open}.
    new_threats: in the top list now with no answer, and not a hole last time. handled: a hole last time that is still
    in the top list and now has an answer (a threat that just left the top list is not counted as handled)."""
    prev = entry.get("prev")
    open_now = list(entry.get("open") or [])
    out = {"answered": entry["answered"], "total": entry["total"], "open": open_now, "edition": entry.get("edition"),
           "was": None, "first": not prev, "new_threats": [], "handled": []}
    if prev:
        before = set(prev.get("open") or [])
        names = set(entry.get("names") or [])
        out["was"] = prev.get("answered")
        out["new_threats"] = [n for n in open_now if n not in before]
        out["handled"] = [n for n in (prev.get("open") or []) if n in names and n not in open_now]
    return out


def headline(c, n=12):
    """The card's main line, in player words."""
    top = f"the top {c['total'] or n}"
    if c["first"] or c["was"] is None:   # no earlier run to compare with: where it stands in the new data
        return f"Beats {c['answered']} of the new top {c['total'] or n}"
    if c["answered"] < c["was"]:
        return f"Beats {c['answered']} of {top}, down from {c['was']}"
    if c["answered"] > c["was"]:
        return f"Beats {c['answered']} of {top}, up from {c['was']}"
    return f"Beats {c['answered']} of {top}, same as last time"


def tone(c):
    """'down', 'up', 'same' or 'new': the card's accent."""
    if c["first"] or c["was"] is None:
        return "new"
    return "down" if c["answered"] < c["was"] else "up" if c["answered"] > c["was"] else "same"


# --- The gauntlet as a background job -------------------------------------------------------------------------------

def job_key(raw_text, format_id, edition):
    """Keyed by the paste, format, edition and the stats files' version, so a data update runs it again."""
    from metamatch import storage
    from metamatch.auditor import data_version
    return ("gauntlet", storage.normalise(raw_text), format_id, edition, data_version(format_id))


def _run(raw_text, format_id, edition):
    from metamatch.engine.calc import CalcUnavailable
    from metamatch.team import readTeam
    try:
        team, _ = readTeam(raw_text, format_id)
        return meta_trends.team_report(team, format_id, edition)
    except CalcUnavailable:
        raise   # the job fails and is tried again shortly, instead of storing an empty answer
    except Exception:   # one card: a failure skips it rather than breaking Home
        logging.exception("Since your last visit: gauntlet failed")
        return None


def start(raw_text, format_id, edition):
    """(key, future) for a team's gauntlet, started unless it already runs or ran."""
    from metamatch import jobs
    key = job_key(raw_text, format_id, edition)
    return key, jobs.submit(key, _run, raw_text, format_id, edition)


def ready(raw_text, format_id, edition):
    """A finished gauntlet's report if this team's job already ran (None otherwise). Never starts one."""
    from metamatch import jobs
    return jobs.result(jobs.get(job_key(raw_text, format_id, edition)))
