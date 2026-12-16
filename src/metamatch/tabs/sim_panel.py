"""Matchup Preview, Champions Ranked: the Simulate battles panel (engine/simulate) under the bring three card."""
import json
from html import escape

import numpy as np
import streamlit as st

from metamatch import config, jobs
from metamatch.sprites import get_sprite

BUDGET_S = 120.0
# Run sizes: (time budget in seconds, most battles). On this computer one full run; on the shared cloud box (a couple of
# cores) a Quick run by default and an optional Full run of the same 12,000 or so battles, which takes a few minutes
MODES_LOCAL = {"full": (BUDGET_S, 20000)}
MODES_CLOUD = {"quick": (60.0, 3500), "full": (600.0, 12000)}


def _modes():
    return MODES_LOCAL if config.LOCAL_MODE else MODES_CLOUD
HEAT_ROWS = 6
HEAT_COLS = 6

STYLE = """
<style>
.st-key-sim_card { flex-direction: row; align-items: center; gap: 16px; padding: 16px 20px; border-radius: 18px;
  background: #1a2030; border: 1px solid #2a3142; box-shadow: 0 10px 30px rgba(0,0,0,.25), inset 0 1px 0 rgba(255,255,255,.04);
  margin: 14px 0 6px; }
.sim-ic { width: 46px; height: 46px; flex-shrink: 0; border-radius: 14px; background: rgba(34,211,238,.1);
  border: 1px solid rgba(34,211,238,.35); display: flex; align-items: center; justify-content: center; }
.sim-t { font-size: 1.2rem; font-weight: 800; color: #f3f6fb; }
.sim-chip { display: inline-flex; align-items: center; gap: 6px; font-size: .74rem; font-weight: 600; padding: 3px 10px;
  border-radius: 999px; color: #c9d4e6; background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.1); white-space: nowrap; }
.sim-chip.cy { color: #a5f3fc; background: rgba(34,211,238,.08); border-color: rgba(34,211,238,.3); }
.sim-chip.rd { color: #fecaca; background: rgba(248,113,113,.08); border-color: rgba(248,113,113,.3); }
.sim-chip img { width: 22px; height: 22px; object-fit: contain; margin-right: -6px; }
.sim-chip .tx { padding-left: 6px; }
div[class*="st-key-sim_go"] button, div[class*="st-key-sim_again"] button, div[class*="st-key-sim_stop"] button,
div[class*="st-key-sim_setup"] button { min-height: 34px !important; padding: 0 16px !important; border-radius: 999px !important; }
div[class*="st-key-sim_go"] button, div[class*="st-key-sim_setup"] button { background: #22d3ee !important; border: none !important;
  box-shadow: 0 0 18px rgba(34,211,238,.3); }
div[class*="st-key-sim_go"] button p, div[class*="st-key-sim_setup"] button p { color: #04141a !important; font-weight: 800 !important; }
div[class*="st-key-sim_go"] button [data-testid="stIconMaterial"], div[class*="st-key-sim_setup"] button [data-testid="stIconMaterial"] { color: #04141a !important; }
div[class*="st-key-sim_again"] button, div[class*="st-key-sim_full"] button { background: rgba(34,211,238,.08) !important; border: 1px solid rgba(34,211,238,.5) !important;
  min-height: 34px !important; padding: 0 16px !important; border-radius: 999px !important; }
div[class*="st-key-sim_full"] button p { color: #e6fbff !important; font-weight: 700 !important; }
div[class*="st-key-sim_full"] button [data-testid="stIconMaterial"] { color: #22d3ee !important; }
div[class*="st-key-sim_again"] button p { color: #e6fbff !important; font-weight: 700 !important; font-size: .82rem !important; }
div[class*="st-key-sim_stop"] button { background: transparent !important; border: 1px solid #2a3142 !important; }
div[class*="st-key-sim_stop"] button p { color: #c9d4e6 !important; font-size: .82rem !important; }
.sim-run { display: flex; flex-direction: column; gap: 12px; width: 100%; }
.sim-run-top { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.sim-spin { width: 32px; height: 32px; flex-shrink: 0; border-radius: 50%; border: 4px solid rgba(34,211,238,.18);
  border-top-color: #22d3ee; animation: simspin 1s linear infinite; }
@keyframes simspin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .sim-spin { animation: none; } }
.sim-count { flex: 1; font-size: 1.1rem; font-weight: 800; color: #f3f6fb; min-width: 180px; }
.sim-count span { color: #94a3b8; font-weight: 700; }
.sim-lead { display: inline-flex; align-items: center; gap: 2px; padding: 2px 10px 2px 6px; border-radius: 999px;
  background: rgba(34,211,238,.08); border: 1px solid rgba(34,211,238,.3); }
.sim-lead b { font-size: .66rem; letter-spacing: .08em; text-transform: uppercase; color: #a5f3fc; padding: 0 6px 0 4px; }
.sim-lead img { width: 28px; height: 28px; object-fit: contain; }
.sim-left { font-size: 1rem; font-weight: 800; color: #f3f6fb; min-width: 48px; text-align: right; }
.sim-bar { position: relative; height: 8px; border-radius: 999px; background: rgba(255,255,255,.06); overflow: hidden; }
.sim-bar i { position: absolute; top: 0; bottom: 0; left: 0; border-radius: 999px; background: #22d3ee; transition: width .6s; }

.st-key-sim_wrap { gap: 0; padding: 18px 20px 16px; border-radius: 22px; margin: 6px 0 16px;
  background: linear-gradient(180deg, rgba(34,211,238,.06), rgba(34,211,238,0) 140px), #131826;
  border: 1px solid rgba(34,211,238,.28); box-shadow: 0 14px 40px rgba(0,0,0,.3); }
.st-key-sim_wrap .sim-c, .st-key-sim_wrap .sim-hm { background: #1a2030; }
.st-key-sim_wrap [data-testid="stExpander"] details { border: 1px solid #2a3142; border-radius: 14px; background: #161c2a; }
.st-key-sim_wrap [data-testid="stExpander"] summary p { font-weight: 700; color: #c9d4e6; }
.sim-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.sim-h { margin: 0; font-size: 1.45rem; font-weight: 800; color: #f3f6fb; }
.sim-info { position: relative; display: inline-flex; width: 26px; height: 26px; border-radius: 50%; border: 1px solid #2a3142;
  align-items: center; justify-content: center; cursor: help; }
.sim-tip { display: none; position: absolute; z-index: 20; top: 32px; left: -10px; width: 230px; padding: 10px 12px;
  border-radius: 12px; background: #0b0e15; border: 1px solid #2a3142; box-shadow: 0 12px 30px rgba(0,0,0,.5);
  font-size: .76rem; font-weight: 500; color: #d3dbe8; line-height: 1.5; text-align: left; white-space: normal; }
.sim-info:hover .sim-tip, .sim-info:focus .sim-tip, .sim-hov:hover .sim-tip, .sim-hov:focus .sim-tip { display: block; }
.sim-cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 12px 0 14px; }
.sim-c { background: #1a2030; border-radius: 18px; padding: 16px 18px; display: flex; flex-direction: column; gap: 12px;
  box-shadow: 0 10px 30px rgba(0,0,0,.25), inset 0 1px 0 rgba(255,255,255,.04); border: 1px solid #2a3142; }
.sim-k { font-size: .74rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
.sim-trio { display: flex; justify-content: space-between; align-items: flex-end; height: 112px; }
.sim-m { position: relative; display: flex; flex-direction: column; align-items: center; gap: 3px; width: 33%; outline: none; }
.sim-m .pd { width: 84px; height: 84px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  background: radial-gradient(circle at 50% 72%, rgba(34,211,238,.16), rgba(34,211,238,0) 70%); }
.sim-m img { width: 80px; height: 80px; object-fit: contain; filter: drop-shadow(0 4px 6px rgba(0,0,0,.5)); }
.sim-m .nm { font-size: .8rem; font-weight: 700; color: #e6edf7; text-align: center; }
.sim-m .tip-s { display: none; position: absolute; z-index: 20; top: 100px; padding: 6px 10px; border-radius: 10px; background: #0b0e15;
  border: 1px solid #2a3142; font-size: .74rem; color: #d3dbe8; white-space: nowrap; }
.sim-m:hover .tip-s, .sim-m:focus .tip-s { display: block; }
.sim-badge-l { position: absolute; top: -6px; font-size: .6rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase;
  padding: 2px 8px; border-radius: 999px; color: #04141a; background: #22d3ee; }
.sim-badge-m { position: absolute; top: 62px; right: 6px; font-size: .58rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase;
  padding: 1px 7px; border-radius: 999px; color: #fff; background: #9d4edd; }
.sim-mix { display: flex; flex-direction: column; justify-content: center; gap: 6px; min-height: 112px; }
.sim-mixr { display: flex; align-items: center; gap: 10px; }
.sim-mixr .sw { width: 10px; height: 10px; border-radius: 3px; flex-shrink: 0; }
.sim-mixr .ms { display: flex; flex: 1; }
.sim-mixr .ms img { width: 44px; height: 44px; object-fit: contain; margin-right: -4px; }
.sim-mix.three .sim-mixr .ms img { width: 36px; height: 36px; }
.sim-mixr .sh { font-size: 1.15rem; font-weight: 800; }
.sim-win { display: flex; align-items: baseline; gap: 8px; }
.sim-win b { font-size: 2.7rem; font-weight: 900; color: #f3f6fb; letter-spacing: -.02em; line-height: 1; }
.sim-win span { font-size: .8rem; font-weight: 600; color: #a9b6cc; }
.sim-rng { position: relative; height: 8px; border-radius: 999px; background: rgba(255,255,255,.06); }
.sim-rng i { position: absolute; top: 0; bottom: 0; border-radius: 999px; }
.sim-rng u { position: absolute; top: -3px; width: 3px; height: 14px; border-radius: 2px; background: #f3f6fb; }
.sim-rt { font-size: .7rem; color: #94a3b8; margin-top: -6px; }
.sim-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: auto; }

.sim-hm { background: #1a2030; border: 1px solid #2a3142; border-radius: 18px; padding: 16px 18px 14px; }
.sim-hm-top { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }
.sim-hm-t { font-size: 1.1rem; font-weight: 800; color: #f3f6fb; }
.sim-leg { display: flex; align-items: center; gap: 8px; font-size: .74rem; font-weight: 600; color: #a9b6cc; }
.sim-leg i { width: 100px; height: 8px; border-radius: 999px;
  background: linear-gradient(90deg, rgba(248,113,113,.75), rgba(255,255,255,.08), rgba(34,211,238,.8)); }
.sim-scroll { overflow: visible; }
.sim-grid { display: grid; grid-template-columns: 150px repeat(var(--n), minmax(84px, 1fr)) 76px; gap: 6px; min-width: 760px; }
.sim-gk { display: flex; align-items: flex-end; padding: 0 0 8px 6px; font-size: .66rem; font-weight: 700; letter-spacing: .1em;
  text-transform: uppercase; color: #a9b6cc; }
.sim-gk.you { color: #22d3ee; }
.sim-gk.ov { justify-content: center; padding-left: 0; }
.sim-col, .sim-row, .sim-cell { position: relative; outline: none; }
.sim-col { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 2px; border-radius: 12px;
  background: rgba(248,113,113,.05); border: 1px solid rgba(248,113,113,.18); }
.sim-col .ms { display: flex; } .sim-col img { width: 34px; height: 34px; object-fit: contain; margin: 0 -4px; }
.sim-col span { font-size: .68rem; font-weight: 700; color: #fca5a5; }
.sim-row { position: sticky; left: 0; z-index: 2; display: flex; align-items: center; justify-content: center; border-radius: 12px;
  background: #1f2638; border: 1px solid #2a3142; }
.sim-row.top { border-color: rgba(34,211,238,.4); background: #1c2a3a; }
.sim-row img { width: 42px; height: 42px; object-fit: contain; margin: 0 -4px; }
.sim-cell { height: 52px; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: .95rem;
  font-weight: 800; color: #f3f6fb; cursor: default; }
.sim-ov { display: flex; align-items: center; justify-content: center; border-radius: 10px; font-size: 1rem; font-weight: 900;
  background: rgba(255,255,255,.03); border: 1px solid #2a3142; color: #e6edf7; }
.sim-ov.hi { color: #67e8f9; }
.sim-col .sim-tip, .sim-cell .sim-tip, .sim-row .sim-tip { top: calc(100% + 4px); left: 50%; transform: translateX(-50%); width: 170px; }
.sim-row .sim-tip { left: 0; transform: none; }
.sim-col:hover .sim-tip, .sim-col:focus .sim-tip, .sim-cell:hover .sim-tip, .sim-cell:focus .sim-tip,
.sim-row:hover .sim-tip, .sim-row:focus .sim-tip { display: block; }
@media (max-width: 760px) {
  .sim-scroll { overflow-x: auto; }
  .sim-cards { grid-template-columns: minmax(0, 1fr); }
  .sim-grid { grid-template-columns: 96px repeat(var(--n), 62px) 60px; min-width: 0; width: max-content; }
  .sim-row img { width: 30px; height: 30px; }
  .sim-col img { width: 24px; height: 24px; margin: 0 -3px; }
  .sim-cell { height: 42px; font-size: .82rem; }
  .st-key-sim_card { flex-wrap: wrap; }
  .sim-leg i { width: 48px; }
  .sim-hm { padding: 14px 12px 12px; }
}
</style>
"""

def _svg_url(svg):
    """An inline SVG as a CSS url(): st.html strips <svg> elements, so icons go in as backgrounds."""
    from urllib.parse import quote
    return "url(\"data:image/svg+xml," + quote(svg) + "\")"


SWORDS = _svg_url('<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#22d3ee" '
                  'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.5 17.5 3 6V3h3l11.5 11.5"/>'
                  '<path d="M13 19l6-6"/><path d="M16 16l4 4"/><path d="M19 21l2-2"/><path d="M9.5 6.5 21 18v3h-3L6.5 9.5"/>'
                  '<path d="M11 5 5 11"/><path d="M8 8 4 4"/><path d="M5 3 3 5"/></svg>')
INFO = _svg_url('<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#a9b6cc" '
                'stroke-width="2.4" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5v.5"/></svg>')
STYLE = STYLE.replace("</style>", f""".sim-ic {{ background: rgba(34,211,238,.1) {SWORDS} center / 22px no-repeat; }}
.sim-info {{ background: {INFO} center / 13px no-repeat; }}
</style>""")


def _img(name, cls=""):
    return f'<img src="{escape(get_sprite(name) or "")}" alt="{escape(name)}" title="{escape(name)}"{cls}>'


def _pct(v):
    return f"{round(v * 100)}%"


def _job_key(key):
    return ("sim", key)


def _run(key, mode, team_json, sets_json, format_id):
    from metamatch.engine import simulate
    team, sets = json.loads(team_json), json.loads(sets_json)
    stop = jobs.stop_event(_job_key(key))
    budget, most = _modes()[mode]
    res = simulate.simulate(team, sets, format_id, budget_s=budget, max_games=most,
                            progress=lambda info: jobs.report_progress(_job_key(key), info), stop=stop.is_set)
    if res:
        simulate.store(key, res)
    return res


def render(team, sets, format_id):
    """The panel: Simulate (or Quick and Full on the shared cloud box), progress while it runs, and the answers once
    it's done (cached per team, opponent and run size). True when results are shown (they replace the instant bring
    pick, so the page never gives two answers)."""
    from metamatch.engine import sim, simulate
    status = sim.status()
    if status == "no_node":
        return False
    if status == "not_installed" and not config.LOCAL_MODE and not sim.install_error():
        sim.install()   # the cloud box forgets installed packages when it sleeps: set up without asking
        status = sim.status()
    team_json = json.dumps(team, sort_keys=True, default=str)
    sets_json = json.dumps(sets, sort_keys=True, default=str)
    keys = {m: simulate.cache_key(team, sets, format_id, m if not config.LOCAL_MODE else BUDGET_S) for m in _modes()}
    st.html(STYLE)
    for mode, key in keys.items():
        fut = jobs.get(_job_key(key))
        if fut is not None and not fut.done():
            _progress(key)
            return False
    # The fullest finished run wins: Full over Quick
    failed = False
    for mode in sorted(keys, key=lambda m: -_modes()[m][1]):
        key = keys[mode]
        fut = jobs.get(_job_key(key))
        res = simulate.cached(key) or (jobs.result(fut) if fut is not None and fut.done() else None)
        failed = failed or jobs.failed(fut)
        if res:
            _results(res, key, mode, team_json, sets_json, format_id, keys)
            return True
    _start_card(keys, team_json, sets_json, format_id, status, failed=failed)
    return False


def _start(key, mode, team_json, sets_json, format_id):
    jobs.stop_event(_job_key(key)).clear()
    jobs.report_progress(_job_key(key), None)
    jobs.submit(_job_key(key), _run, key, mode, team_json, sets_json, format_id, pool="sim")


def _rerun(key, mode, team_json, sets_json, format_id):
    from metamatch.engine import simulate
    try:
        (simulate._cache_dir() / f"{key}.json").unlink()
    except OSError:
        pass
    with jobs._LOCK:
        jobs._JOBS.pop(_job_key(key), None)
    _start(key, mode, team_json, sets_json, format_id)


def _start_card(keys, team_json, sets_json, format_id, status, failed=False):
    from metamatch.engine import sim
    with st.container(key="sim_card", horizontal=True, vertical_alignment="center"):
        st.html('<div style="display:flex;align-items:center;gap:14px"><div class="sim-ic"></div>'
                '<div class="sim-t">Simulated battles</div></div>', width="stretch")
        if status == "installing":
            st.html('<span class="sim-chip">Setting up, about a minute</span>', width="content")
            st.button("Simulate", key="sim_go_wait", disabled=True, icon=":material/play_arrow:")
            _poll_install()
        elif status == "not_installed":
            err = sim.install_error()
            if err:
                st.html('<span class="sim-chip rd">Setup failed</span>', width="content")
            # The reason sits on the button's hover, so a failed setup can be read without the server logs
            st.button("Set up", key="sim_setup", icon=":material/download:", on_click=sim.install,
                      help=("Last attempt: " + err[-300:]) if err else None)
        else:
            if failed:
                st.html('<span class="sim-chip rd">Last run stopped early</span>', width="content")
            if "quick" in keys:
                st.button("Quick", key="sim_go", icon=":material/play_arrow:", help="About 3,500 battles, under a minute",
                          on_click=_start, args=(keys["quick"], "quick", team_json, sets_json, format_id))
                st.button("Full", key="sim_full", icon=":material/fast_forward:", help="About 12,000 battles, a few minutes",
                          on_click=_start, args=(keys["full"], "full", team_json, sets_json, format_id))
            else:
                st.button("Simulate", key="sim_go", icon=":material/play_arrow:",
                          on_click=_start, args=(keys["full"], "full", team_json, sets_json, format_id))


@st.fragment(run_every=2)
def _poll_install():
    from metamatch.engine import sim
    if sim.status() != "installing":
        st.rerun()


@st.fragment(run_every=1)
def _progress_body(key):
    fut = jobs.get(_job_key(key))
    if fut is None or fut.done():
        st.rerun()
        return
    info = jobs.progress_of(_job_key(key)) or {}
    done, planned = info.get("done", 0), max(1, info.get("planned", 1))
    lead = info.get("leading")
    lead_html = (f'<span class="sim-lead"><b>Leading</b>{"".join(_img(n) for n in lead)}</span>' if lead else "")
    st.html(f'<div class="sim-run"><div class="sim-run-top"><div class="sim-spin"></div>'
            f'<div class="sim-count">{done:,} <span>/ {planned:,} battles</span></div>{lead_html}</div>'
            f'<div class="sim-bar"><i style="width:{min(100, done / planned * 100):.1f}%"></i></div></div>')


def _progress(key):
    with st.container(key="sim_card", horizontal=True, vertical_alignment="center"):
        with st.container():
            _progress_body(key)
        st.button("Stop", key="sim_stop", on_click=lambda: jobs.stop_event(_job_key(key)).set())


def _trio_html(trio, lead, mega, leads=None):
    tips = {x["lead"]: x["win"] for x in (leads or [])}
    out = ""
    for m in trio:
        tip = f'Lead: {_pct(tips[m])}' if m in tips else escape(m)
        out += (f'<div class="sim-m" tabindex="0"><div class="pd">{_img(m)}</div>'
                + ('<span class="sim-badge-l">Lead</span>' if m == lead else "")
                + ('<span class="sim-badge-m">Mega</span>' if m == mega else "")
                + f'<div class="nm">{escape(m)}</div><span class="tip-s">{tip}</span></div>')
    return f'<div class="sim-trio">{out}</div>'


def _range(lo, hi, win, color):
    return (f'<div class="sim-rng"><i style="left:{lo * 100:.0f}%;width:{max(1, (hi - lo) * 100):.0f}%;background:{color}"></i>'
            f'<u style="left:calc({win * 100:.0f}% - 1px)"></u></div><div class="sim-rt">{_pct(lo)} to {_pct(hi)}</div>')


def _chip(text, cls="", names=()):
    imgs = "".join(_img(n) for n in names)
    return f'<span class="sim-chip {cls}">{imgs}<span class="tx">{escape(text)}</span></span>'


def _card(label, accent, border, body, win, win_label, rng, chips):
    lo, hi = rng if rng else (win, win)
    return (f'<div class="sim-c" style="border-color:{border}"><div class="sim-k" style="color:{accent}">{label}</div>{body}'
            f'<div class="sim-win"><b>{_pct(win)}</b><span>{win_label}</span></div>'
            f'{_range(lo, hi, win, border)}<div class="sim-chips">{chips}</div></div>')


def _tint(v):
    d = max(-1.0, min(1.0, (v - 0.5) / 0.3))
    if d >= 0:
        return f"background:rgba(34,211,238,{0.06 + 0.5 * d:.2f});border:1px solid rgba(34,211,238,{0.12 + 0.4 * d:.2f})"
    return f"background:rgba(248,113,113,{0.06 - 0.5 * d:.2f});border:1px solid rgba(248,113,113,{0.12 - 0.4 * d:.2f})"


def _heatmap(res, rows, cols, title):
    A = np.array(res["matrix"])
    q = np.array(res["likely"])
    lo, hi = np.array(res.get("cell_lo") or res["matrix"]), np.array(res.get("cell_hi") or res["matrix"])
    games = np.array(res["games_in"])
    head = '<div class="sim-gk you">You</div>'
    for c in cols:
        names = res["cols"][c]
        head += (f'<div class="sim-col" tabindex="0"><div class="ms">{"".join(_img(n) for n in names)}</div>'
                 f'<span>{_pct(q[c])}</span><span class="sim-tip">{escape(", ".join(names))}. Brought {_pct(q[c])} '
                 'of the time.</span></div>')
    head += '<div class="sim-gk ov">Overall</div>'
    body = ""
    for i, r in enumerate(rows):
        row = res["rows"][r]
        body += f'<div class="sim-row{" top" if i == 0 else ""}">{"".join(_img(n) for n in row["trio"])}</div>'
        for c in cols:
            v = A[r, c]
            n = games[r, c]
            body += (f'<div class="sim-cell" tabindex="0" style="{_tint(v)}">{_pct(v)}<span class="sim-tip">'
                     f'{_pct(lo[r, c])} to {_pct(hi[r, c])} · {n} game{"s" if n != 1 else ""}</span></div>')
        ov = float(A[r] @ q)
        body += f'<div class="sim-ov{" hi" if ov >= 0.6 else ""}">{_pct(ov)}</div>'
    return (f'<div class="sim-hm"><div class="sim-hm-top"><div class="sim-hm-t">{title}</div>'
            '<div class="sim-leg">Lose<i></i>Win</div></div>'
            f'<div class="sim-scroll"><div class="sim-grid" style="--n:{len(cols)}">{head}{body}</div></div></div>')


def _results(res, key, mode, team_json, sets_json, format_id, keys):
    with st.container(key="sim_wrap"):
        _results_body(res, key, mode, team_json, sets_json, format_id, keys)


def _results_body(res, key, mode, team_json, sets_json, format_id, keys):
    best, safe, mix = res["best"], res["safest"], res["mix"]
    with st.container(horizontal=True, vertical_alignment="center", key="sim_head"):
        st.html(f'<div class="sim-head"><h3 class="sim-h">Simulated battles</h3>'
                f'<span class="sim-chip cy">{res["games"]:,} battles</span>'
                f'<span class="sim-info" tabindex="0" aria-label="About these battles"><span class="sim-tip">Bots play both sides, with their sets '
                'drawn from ladder usage. Bot results, not a forecast of ladder games.</span></span></div>', width="stretch")
        if mode == "quick":
            st.button("Full run", key="sim_again", icon=":material/fast_forward:", help="About 12,000 battles, a few minutes",
                      on_click=_start, args=(keys["full"], "full", team_json, sets_json, format_id))
        else:
            st.button("Run again", key="sim_again", icon=":material/refresh:",
                      on_click=_rerun, args=(key, mode, team_json, sets_json, format_id))
    stable = lambda x: [_chip(f'Top pick in {_pct(x["stable"])} of reruns')] if x.get("stable") is not None else []
    c1 = _card("Best pick", "#22d3ee", "rgba(34,211,238,.45)", _trio_html(best["trio"], best["lead"], best["mega"], best.get("leads")),
               best["win"], "vs their usual threes", best.get("range"), "".join(stable(best)))
    c2 = _card("Safest", "#facc15", "rgba(250,204,21,.4)", _trio_html(safe["trio"], safe["lead"], safe["mega"], safe.get("leads")),
               safe["win"], "vs their best answer", safe.get("range"),
               _chip("Their answer", "rd", safe.get("worst") or ()) + "".join(stable(safe)))
    total = sum(m["share"] for m in mix["rows"]) or 1
    colors = ["#22d3ee", "#a78bfa", "#f59e0b"]
    mix_rows = "".join(f'<div class="sim-mixr"><span class="sw" style="background:{colors[i % 3]}"></span>'
                       f'<div class="ms">{"".join(_img(n) for n in m["trio"])}</div>'
                       f'<span class="sh" style="color:{colors[i % 3]}">{_pct(m["share"] / total)}</span></div>'
                       for i, m in enumerate(mix["rows"][:3]))
    if len(mix["rows"]) == 1:
        mix_chips = _chip("One three is enough", "cy")
    else:
        mix_chips = _chip("Can't be read", "cy")
    c3 = _card("Mix", "#a78bfa", "rgba(167,139,250,.45)", f'<div class="sim-mix{" three" if len(mix["rows"]) > 2 else ""}">{mix_rows}</div>', mix["value"],
               "whatever they bring", mix.get("range"), mix_chips)
    rows = res["trio_rows"][:HEAT_ROWS]
    q = np.array(res["likely"])
    cols = [int(c) for c in np.argsort(-q)[:HEAT_COLS]]
    st.html(f'<div class="sim-cards">{c1}{c2}{c3}</div>' + _heatmap(res, rows, cols, "Matchups"))
    with st.expander("All matchups"):
        all_cols = [int(c) for c in np.argsort(-q)]
        st.html(STYLE + _heatmap(res, res["trio_rows"], all_cols, "All matchups"))
