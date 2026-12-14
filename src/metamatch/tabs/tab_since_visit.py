"""
"Since your last visit" on Home: when new ladder data lands for a format the visitor has saved teams in, one compact
card per saved team (up to 3, newest first) with how it does against the new top 12 and what changed since its last
run. A small pill marks it seen. Logic and prefs are in since_visit.py; the gauntlet runs as a background job, so the
first paint never waits for it.
"""
from html import escape

import streamlit as st

from metamatch import config, meta_pulse, since_visit

COVERED = "_sv_covered"   # team ids the cards are showing this run, so MetaFlash's gauntlet doesn't repeat them
ICONS = {"down": "trending_down", "up": "trending_up"}

CSS = """
<style>
.st-key-sv_wrap { gap:10px !important; margin:6px 0 4px; }
.st-key-sv_head { flex-wrap:nowrap !important; align-items:center !important; gap:10px !important; }
.sv-head { min-width:0; }
.sv-kicker { font-size:0.7rem; font-weight:800; letter-spacing:2.4px; text-transform:uppercase; color:#00d4ff; }
.sv-title { font-weight:800; font-size:1.12rem; color:#fff; margin-top:1px; line-height:1.25; }
div.st-key-sv_dismiss button { border-radius:999px !important; padding:3px 12px 3px 9px !important; min-height:30px !important;
  font-size:0.8rem !important; font-weight:700 !important; color:#bdefff !important; white-space:nowrap;
  background:rgba(0,212,255,0.06) !important; border:1px solid rgba(0,212,255,0.32) !important; box-shadow:none !important; }
div.st-key-sv_dismiss button:hover { background:rgba(0,212,255,0.14) !important; border-color:rgba(0,212,255,0.6) !important;
  color:#fff !important; transform:none !important; }
div.st-key-sv_dismiss button p { font-size:0.8rem !important; font-weight:700 !important; }

[class*="st-key-sv_card_"] { position:relative; gap:10px !important; padding:14px 14px 12px; border-radius:14px; min-width:0;
  background:linear-gradient(160deg, color-mix(in srgb, var(--sv) 11%, transparent), rgba(255,255,255,0.015) 62%);
  border:1px solid color-mix(in srgb, var(--sv) 30%, transparent); box-shadow:0 0 26px -16px var(--sv); overflow:visible; }
[class*="st-key-sv_card_"] { --sv:#00d4ff; height:100%; }
/* Cards in a row share one height, footers on the bottom edge */
.st-key-sv_wrap [data-testid="stColumn"] > [data-testid="stVerticalBlock"] { height:100%; }
.st-key-sv_wrap [data-testid="stLayoutWrapper"]:has(> [class*="st-key-sv_card_"]) { flex:1 1 auto; }
[class*="st-key-sv_card_"] > [data-testid="stLayoutWrapper"]:last-child { margin-top:auto; }
[class*="st-key-sv_card_down"] { --sv:#ff7b7b; } [class*="st-key-sv_card_up"] { --sv:#5fd38d; }
.sv-top { display:flex; align-items:center; gap:12px; min-width:0; }
.sv-ring { --p:0; width:54px; height:54px; border-radius:50%; flex-shrink:0; display:grid; place-items:center;
  background:conic-gradient(#5fd38d calc(var(--p) * 1%), rgba(255,255,255,0.08) 0); }
.sv-ring span { width:43px; height:43px; border-radius:50%; background:#141a26; display:grid; place-items:center;
  font-weight:900; font-size:0.84rem; color:#fff; }
.sv-ring.wait { background:conic-gradient(#00d4ff 0 22%, rgba(255,255,255,0.08) 0); animation:svspin 1.1s linear infinite; }
.sv-ring.wait span { animation:svspin 1.1s linear infinite reverse; }
@keyframes svspin { to { transform:rotate(360deg); } }
.sv-id { min-width:0; flex:1 1 auto; }
.sv-name { display:flex; align-items:center; gap:8px; min-width:0; }
.sv-name b { font-weight:800; color:#fff; font-size:0.98rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0; }
.sv-delta { display:inline-flex; align-items:center; gap:2px; flex-shrink:0; padding:1px 7px 1px 4px; border-radius:999px;
  font-size:0.72rem; font-weight:800; color:var(--sv); background:color-mix(in srgb, var(--sv) 13%, transparent);
  border:1px solid color-mix(in srgb, var(--sv) 40%, transparent); }
.sv-ic { font-family:'Material Symbols Rounded'; font-weight:normal; font-style:normal; font-size:16px; line-height:1;
  letter-spacing:normal; text-transform:none; white-space:nowrap; font-feature-settings:'liga'; -webkit-font-smoothing:antialiased; }
.sv-line { font-size:0.84rem; color:#d6dbe6; margin-top:2px; line-height:1.35; }
.sv-strip { display:flex; gap:1px; margin-top:5px; }
.sv-mon { width:24px; height:24px; flex-shrink:0; background-size:contain, contain; background-repeat:no-repeat; background-position:center; }
.sv-wait-t { color:#8a93a6; }

.sv-rows { display:flex; flex-direction:column; gap:7px; }
.sv-row { display:flex; align-items:center; gap:8px; flex-wrap:wrap; min-width:0; }
.sv-k { font-size:0.64rem; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:#8a93a6; min-width:0; }
.sv-k.bad { color:#ff9b9b; } .sv-k.ok { color:#7fe3a5; }
.sv-calm { font-size:0.8rem; color:#7fe3a5; }
.sv-chips { display:flex; flex-wrap:wrap; gap:6px; }
.sv-chip { position:relative; display:inline-flex; align-items:center; gap:5px; padding:2px 9px 2px 3px; border-radius:999px;
  font-size:0.76rem; font-weight:700; color:#e8ecf3; outline:none; cursor:default;
  background:color-mix(in srgb, var(--cc) 12%, rgba(255,255,255,0.03)); border:1px solid color-mix(in srgb, var(--cc) 40%, transparent); }
.sv-chip:hover, .sv-chip:focus { border-color:var(--cc); box-shadow:0 0 10px -3px var(--cc); }
.sv-chip .sv-mon { width:22px; height:22px; }
.sv-tip { position:absolute; left:-4px; bottom:calc(100% + 9px); z-index:40; width:max-content; max-width:220px;
  padding:9px 11px; border-radius:11px; font-size:0.76rem; font-weight:500; color:#cfd6e4; line-height:1.45;
  background:linear-gradient(160deg, color-mix(in srgb, var(--cc) 16%, #141a26), #141a26 62%);
  border:1px solid color-mix(in srgb, var(--cc) 50%, transparent); box-shadow:0 10px 26px rgba(0,0,0,0.55);
  opacity:0; visibility:hidden; transform:translateY(4px); pointer-events:none; transition:opacity .14s ease, transform .14s ease, visibility .14s; }
.sv-tip b { color:#fff; }
.sv-tip::after { content:""; position:absolute; left:14px; top:100%; border:6px solid transparent;
  border-top-color:color-mix(in srgb, var(--cc) 50%, transparent); }
.sv-chip:hover .sv-tip, .sv-chip:focus .sv-tip { opacity:1; visibility:visible; transform:translateY(0); }
/* Chips after the first open their hover cards leftward, so a card never runs off a phone's edge */
.sv-chips .sv-chip:nth-child(n+2) .sv-tip { left:auto; right:-4px; }
.sv-chips .sv-chip:nth-child(n+2) .sv-tip::after { left:auto; right:14px; }

[class*="st-key-sv_foot_"] { flex-wrap:nowrap !important; align-items:center !important; justify-content:space-between; gap:8px !important; }
[class*="st-key-sv_foot_"] > div:first-child { flex:0 1 auto !important; min-width:0; overflow:hidden; }
[class*="st-key-sv_foot_"] > div:last-child { flex:0 0 auto !important; }
.sv-ed { display:flex; align-items:center; gap:6px; max-width:100%; min-width:0; padding:3px 10px; border-radius:999px;
  font-size:0.72rem; color:#aab3c5; white-space:nowrap; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.1);
  cursor:default; box-sizing:border-box; }
.sv-ed b { color:#e8ecf3; font-weight:700; flex-shrink:0; }
.sv-ed i { font-style:normal; min-width:0; overflow:hidden; text-overflow:ellipsis; }
.sv-live { flex-shrink:0; }
.sv-live { width:6px; height:6px; border-radius:50%; background:#5fd38d; box-shadow:0 0 7px #5fd38d; }
[class*="st-key-sv_foot_"] [data-testid="stPageLink"] a { display:flex; align-items:center; gap:2px; height:30px;
  padding:0 12px 0 10px; border-radius:999px; color:#7fe6ff !important; background:rgba(0,212,255,0.10);
  border:1px solid rgba(0,212,255,0.38); transition:background .15s ease, border-color .15s ease, color .15s ease; }
[class*="st-key-sv_foot_"] [data-testid="stPageLink"] a:hover { color:#fff !important; background:rgba(0,212,255,0.2);
  border-color:rgba(0,212,255,0.7); }
[class*="st-key-sv_foot_"] [data-testid="stPageLink"] a p, [class*="st-key-sv_foot_"] [data-testid="stPageLink"] a span {
  color:inherit !important; font-weight:700 !important; font-size:0.8rem !important; }
@media (prefers-reduced-motion: reduce) { .sv-ring.wait, .sv-ring.wait span { animation:none; } .sv-tip { transition:none; } }
</style>
"""


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return None


@st.cache_data(show_spinner=False, max_entries=4)
def _editions(stamp):
    """Each format's newest edition. Ladder data only (the same for every visitor), keyed by the data files' times."""
    history = meta_pulse.load_history()
    return {f: since_visit.latest_edition(f, history) for f in config.FORMATS}


def editions():
    return _editions(tuple(_mtime(p) for p in (meta_pulse.HISTORY_PATH, meta_pulse.MANIFEST_PATH)))


def covers(team_ids):
    """True when every one of these teams has a card up there this run (MetaFlash's gauntlet then stays quiet)."""
    ids = set(team_ids)
    return bool(ids) and ids <= (st.session_state.get(COVERED) or set())


def remember(teams, reports, editions_by_team):
    """Stores each team's gauntlet summary for its edition (the baseline the next edition is compared with). Writes
    only when something changed."""
    from metamatch import storage
    if not storage.enabled():
        return {}
    log = storage.get_pref(since_visit.LOG_KEY) or {}
    changed = False
    for t, r, e in zip(teams, reports, editions_by_team):
        if r and t.get("id") and e:
            log, c = since_visit.record(log, t["id"], since_visit.summary(r, e))
            changed = changed or c
    if changed:
        storage.set_pref(since_visit.LOG_KEY, log)
    return log


def _dismiss(marks):
    from metamatch import storage
    if storage.enabled():
        seen = dict(storage.get_pref(since_visit.SEEN_KEY) or {})
        seen.update(marks)
        storage.set_pref(since_visit.SEEN_KEY, seen)


def _bg(name):
    forme, base = meta_pulse.sprite_urls(name)
    return f"background-image:url({forme}), url({base});"


def _fmt_label(format_id):
    return config.format_info(format_id)["label"]


def _chip(name, color, tip):
    n = escape(name)
    return (f'<span class="sv-chip" tabindex="0" style="--cc:{color}"><span class="sv-mon" style="{_bg(name)}"></span>{n}'
            f'<span class="sv-tip" role="tooltip">{tip}</span></span>')


def _rank_text(info, label):
    if not info or not info.get("rank"):
        return ""
    move = (f", up from #{info['prev_rank']}" if info.get("prev_rank") and info["prev_rank"] > info["rank"]
            else f", down from #{info['prev_rank']}" if info.get("prev_rank") and info["prev_rank"] < info["rank"]
            else ", new this time" if not info.get("prev_rank") else "")
    return f'<b>#{info["rank"]}</b> in {escape(label)}{move}<br>'


def _row(kind, cls, names, color, report, label, how, limit=3):
    info = (report or {}).get("info") or {}
    chips = []
    for n in names[:limit]:
        i = info.get(n) or {}
        chips.append(_chip(n, color, _rank_text(i, label) + how(i)))
    more = f'<span class="sv-k">+{len(names) - limit}</span>' if len(names) > limit else ""
    return f'<div class="sv-row"><span class="sv-k {cls}">{kind}</span><span class="sv-chips">{"".join(chips)}{more}</span></div>'


def _no_answer(_):
    return "Nobody on your team beats it"


def _beaten(i):
    ans = i.get("answers") or []
    return f"Your {escape(ans[0])} beats it now" if ans else "You have an answer now"


def _top(team, ring, delta, line):
    names = team.get("pokemon_names") or []
    strip = "".join(f'<span class="sv-mon" style="{_bg(n)}" role="img" aria-label="{escape(n)}" title="{escape(n)}"></span>'
                    for n in names[:6])
    title = escape(team.get("name") or ", ".join(names[:3]))
    return (f'<div class="sv-top">{ring}<div class="sv-id"><div class="sv-name"><b title="{title}">{title}</b>{delta}</div>'
            f'<div class="sv-line">{line}</div><div class="sv-strip">{strip}</div></div></div>')


def _card_body(team, report, c):
    """The card's HTML above its footer: ring, name, headline and what changed."""
    t = since_visit.tone(c)
    pct = round(100 * c["answered"] / c["total"]) if c["total"] else 0
    ring = f'<div class="sv-ring" style="--p:{pct}"><span>{c["answered"]}/{c["total"]}</span></div>'
    delta = ""
    if t in ("down", "up"):
        delta = f'<span class="sv-delta"><span class="sv-ic">{ICONS[t]}</span>{abs(c["answered"] - c["was"])}</span>'
    label = _fmt_label(team["format"])
    rows = []
    if c["new_threats"]:
        rows.append(_row("New threat" if len(c["new_threats"]) == 1 else "New threats", "bad", c["new_threats"],
                         "#ff7b7b", report, label, _no_answer))
    if c["handled"]:
        rows.append(_row("Now beats", "ok", c["handled"], "#5fd38d", report, label, _beaten))
    if not rows:
        if c["open"]:
            rows.append(_row("No answer yet" if c["first"] else "Still no answer", "bad", c["open"], "#ffb36b",
                             report, label, _no_answer))
        else:
            rows.append('<div class="sv-calm">Every top threat has an answer</div>')
    return _top(team, ring, delta, escape(since_visit.headline(c)) + ".") + f'<div class="sv-rows">{"".join(rows)}</div>'


def _edition_chip(format_id, edition):
    return (f'<span class="sv-ed" title="New ladder data for {escape(_fmt_label(format_id))}"><span class="sv-live"></span>'
            f'<b>{escape(meta_pulse.edition_label(format_id, edition))}</b><i>{escape(_fmt_label(format_id))}</i></span>')


def _header(due, eds, marks):
    fmts = list(dict.fromkeys(t["format"] for t in due))
    if len(fmts) == 1:
        f = fmts[0]
        title = f"{meta_pulse.edition_label(f, eds[f])} {_fmt_label(f)} data is in"
    else:
        title = "New ladder data for your teams"
    with st.container(horizontal=True, key="sv_head"):
        st.html(CSS + f'<div class="sv-head"><div class="sv-kicker">Since your last visit</div>'
                f'<div class="sv-title">{escape(title)}</div></div>')
        st.space("stretch")
        st.button("Got it", icon=":material/done:", key="sv_dismiss", on_click=_dismiss, args=(marks,))


@st.fragment(run_every=1.0)
def _wait(keys):
    """Checks the gauntlet jobs every second and redraws Home once they're all done."""
    from metamatch import jobs
    if all((jobs.get(k) is None) or jobs.get(k).done() for k in keys):
        st.rerun()


def _wait_card(team, i):
    ring = '<div class="sv-ring wait"><span></span></div>'
    with st.container(key=f"sv_card_wait_{i}"):
        st.html(_top(team, ring, "", '<span class="sv-wait-t">Checking it against the new top 12</span>'))


def render(team_page):
    """The section, or nothing when no saved team has new data since the visitor last marked it seen."""
    from metamatch import jobs, storage
    st.session_state[COVERED] = set()
    if not storage.enabled():
        return
    teams = storage.list_teams_detailed()   # this visitor's own teams: never through st.cache_data
    eds = editions()
    seen = storage.get_pref(since_visit.SEEN_KEY) or {}
    quiet = since_visit.first_seen(seen, eds, teams)
    if quiet:
        seen = {**seen, **quiet}
        storage.set_pref(since_visit.SEEN_KEY, seen)
    due = since_visit.due(teams, seen, eds)
    if not due:
        return
    st.session_state[COVERED] = {t["id"] for t in due}
    # Dismissing marks every format with new data seen, not just the ones that got a card
    marks = {t["format"]: eds[t["format"]] for t in since_visit.due(teams, seen, eds, limit=None)}
    runs = [(t, *since_visit.start(t["raw_text"], t["format"], eds[t["format"]])) for t in due]
    with st.container(key="sv_wrap"):
        _header(due, eds, marks)
        cols = st.columns(3, gap="small")
        if any(not fut.done() for _, _, fut in runs):
            for i, (col, (t, _, _)) in enumerate(zip(cols, runs)):
                with col:
                    _wait_card(t, i)
            _wait([k for _, k, _ in runs])
            return
        if any(jobs.failed(fut) for _, _, fut in runs):
            from metamatch.ui import calc_down
            calc_down("Your teams' update")
            return
        reports = [jobs.result(fut) for _, _, fut in runs]
        log = remember(due, reports, [eds[t["format"]] for t in due])
        for i, (col, t, r) in enumerate(zip(cols, due, reports)):
            entry = log.get(t["id"])
            if not r or not entry:
                continue
            c = since_visit.change(entry)
            with col, st.container(key=f"sv_card_{since_visit.tone(c)}_{i}"):
                st.html(_card_body(t, r, c))
                with st.container(horizontal=True, key=f"sv_foot_{i}"):
                    st.html(_edition_chip(t["format"], entry["edition"]), width="content")
                    if team_page is not None:
                        st.page_link(team_page, label="Open", icon=":material/arrow_forward:", query_params={"t": t["id"]})
