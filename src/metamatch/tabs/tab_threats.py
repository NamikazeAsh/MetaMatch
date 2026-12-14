"""Threat Board tab: the format's most used Pokemon against each team member, one on one, from the damage calc."""
import hashlib
import json
from html import escape

import streamlit as st

from metamatch import config
from metamatch.auditor import load_chaos_data
from metamatch.usage_text import ranked, share_phrase
from metamatch.engine import archetypes
from metamatch.engine import threat_board as tb
from metamatch.sprites import get_sprite
from metamatch.ui import section_header

N_THREATS = 12
MAX_PINS = 4   # each pin is one more row of calcs
VERDICT_WORD = {"win": "beats", "lose": "loses to", "even": "trades evenly with"}
STYLE = """
<style>
.tb { border-collapse: separate !important; border-spacing: 5px; width: 100%; border: none !important; }
.tb th, .tb td { border: none !important; }
.tb th { font-size: .78rem; font-weight: 600; color: #9fb0cc; text-align: center; padding: 2px 4px; }
.tb td.name { font-weight: 600; white-space: nowrap; padding-right: 10px; }
.tb td.name small { display: block; font-weight: 400; color: #8fa1bf; font-size: .74rem; }
.tb .nm-in { display: flex; align-items: center; gap: 8px; min-width: 0; }
.tb .nm-in img { width: 34px; height: 34px; object-fit: contain; flex-shrink: 0; }
.tb .nm-in > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.tb th .mb { display: inline-flex; flex-direction: column; align-items: center; gap: 2px; }
.tb th .mb img { width: 40px; height: 40px; object-fit: contain; }
.tb th .mb em { font-style: normal; white-space: nowrap; }
.tb td.c:focus { outline: none; box-shadow: 0 0 0 1px currentColor; z-index: 5; }
.tb td.c:focus .tip { visibility: visible; opacity: 1; }
.tb .vs { display: none; }
.tb tr.hole td.name { color: #f87171; }
.tb td.c { position: relative; text-align: center; border-radius: 8px; font: 700 .7rem system-ui, sans-serif; letter-spacing: .08em;
  padding: 11px 4px; transition: transform .12s, box-shadow .12s; }
.tb td.win { background: rgba(52,211,153,.15); color: #34d399; }
.tb td.lose { background: rgba(248,113,113,.15); color: #f87171; }
.tb td.even { background: rgba(148,163,184,.15); color: #a3b1c9; }
.tb td.c:hover { transform: scale(1.06); box-shadow: 0 0 0 1px currentColor; z-index: 5; }
.tb .tip { visibility: hidden; opacity: 0; position: absolute; left: 50%; transform: translateX(-50%); top: calc(100% + 8px);
  width: 270px; z-index: 20; text-align: left; letter-spacing: 0; text-transform: none; padding: 12px 14px; border-radius: 12px;
  background: #0f1729; border: 1px solid rgba(255,255,255,.12); box-shadow: 0 14px 30px rgba(0,0,0,.45); color: #dbe4f3;
  font: 400 .82rem/1.45 system-ui, sans-serif; transition: opacity .12s; pointer-events: none; }
.tb tr.up .tip { top: auto; bottom: calc(100% + 8px); }
.tb td.c:hover .tip { visibility: visible; opacity: 1; }
.tip .tt { font-weight: 700; font-size: .88rem; margin-bottom: 8px; }
.tip .tt.win { color: #34d399; } .tip .tt.lose { color: #f87171; } .tip .tt.even { color: #a3b1c9; }
.tip .row { display: grid; grid-template-columns: 72px 1fr; gap: 8px; padding: 3px 0; }
.tip .k { color: #8fa1bf; font-size: .74rem; text-transform: uppercase; letter-spacing: .06em; padding-top: 1px; }
.tip .ko { display: inline-block; margin-left: 6px; font-size: .7rem; font-weight: 700; padding: 0 6px; border-radius: 999px;
  background: rgba(34,211,238,.14); color: #22d3ee; }
.tb-cards { display: grid; gap: 10px; }
.tb-card { display: grid; grid-template-columns: 48px 1fr; gap: 12px; align-items: center; padding: 10px 12px; border-radius: 12px;
  background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.07); }
.tb-card.win { border-left: 3px solid #34d399; } .tb-card.lose { border-left: 3px solid #f87171; }
.tb-card img { width: 48px; height: 48px; object-fit: contain; }
.tb-card .nm { font-weight: 700; }
.tb-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
.tb-chip { font-size: .74rem; padding: 2px 9px; border-radius: 999px; background: rgba(148,163,184,.14); color: #c6d1e3; }
.tb-chip.good { background: rgba(52,211,153,.14); color: #34d399; }
.tb-chip.bad { background: rgba(248,113,113,.14); color: #f87171; }
.tb-head { font-weight: 700; margin: 4px 0 8px; }
.tb-empty { color: #8fa1bf; font-size: .9rem; padding: 10px 0; }
.tb-note { font-size: .78rem; color: #8fa1bf; margin-top: 8px; }
@media (max-width: 1100px) { .tb th .mb em { display: none; } }
/* Phones: sprites for headers, short verdicts, and tap a cell for the details */
@media (max-width: 640px) {
  .tb { table-layout: fixed; border-spacing: 3px; }
  .tb col.nmc { width: 34%; }
  .tb th .mb img { width: 30px; height: 30px; }
  .tb td.name { padding-right: 2px; font-size: .74rem; }
  .tb td.name small { display: none; }
  .tb .nm-in { gap: 4px; } .tb .nm-in img { width: 26px; height: 26px; }
  .tb td.c { padding: 10px 0; font-size: .62rem; letter-spacing: 0; }
  .tb td.c .vw { display: none; } .tb td.c .vs { display: inline; }
  .tb td.c:hover { transform: none; }
  .tb .tip { width: 220px; }
  .tb td.c.l .tip { left: 0; transform: none; } .tb td.c.r .tip { left: auto; right: 0; transform: none; }
}
</style>
"""


def _row_dict(r, note=None):
    return {"name": r.name, "usage": r.usage, "answers": r.answers, "losses": r.losses, "cc": r.checks_data,
            "note": note, "cells": {m: {"verdict": c.verdict, "parts": c.parts, "n": tb.cell_numbers(c.exchange)}
                                    for m, c in r.cells.items()}}


@st.cache_data(show_spinner=False, max_entries=64)
def _board(team_json, format_id, stats_month, against="top", what_ifs=()):
    """Board rows as plain dicts (cached per team, format, stats month, playstyle and what ifs). `against` is "top"
    for the format's most used Pokemon or a playstyle key (archetypes.STYLES) for its roster with its weather up."""
    team = json.loads(team_json)
    if against == "top":
        rows, notes = tb.threat_board(team, n=N_THREATS, format_id=format_id, what_ifs=what_ifs), {}
    else:
        rows, notes = archetypes.style_rows(team, against, format_id, what_ifs)
    return [_row_dict(r, notes.get(r.name)) for r in rows]


@st.cache_data(show_spinner=False, max_entries=64)
def _pin_row(team_json, format_id, stats_month, name, what_ifs=()):
    """One pinned threat's row against the team, or None without data."""
    r = tb.threat_row(json.loads(team_json), name, format_id, what_ifs=what_ifs)
    return _row_dict(r) if r else None


@st.cache_data(show_spinner=False, max_entries=16)
def _flips(team_json, format_id, stats_month):
    """Cells of the default board whose verdict flips against each top threat's second most common item."""
    base = {r["name"]: {m: c["verdict"] for m, c in r["cells"].items()} for r in _board(team_json, format_id, stats_month)}
    return tb.item_flips(json.loads(team_json), format_id, base, n=N_THREATS)


@st.cache_data(show_spinner=False, max_entries=32)
def _own_weather(team_json, format_id, stats_month, against, what_ifs=()):
    """Losses under a playstyle's weather that the team's own weather setter turns into wins."""
    rows = _board(team_json, format_id, stats_month, against, what_ifs)
    base = {r["name"]: {m: c["verdict"] for m, c in r["cells"].items()} for r in rows}
    return archetypes.own_weather_wins(json.loads(team_json), against, format_id, base, what_ifs)


def _stats_month():
    try:
        return json.loads((config.STATS_DIR / "manifest.json").read_text(encoding="utf-8")).get("month", "")
    except (OSError, ValueError):
        return ""


ALT_WORD = {"win": "Beats", "lose": "Loses to", "even": "Trades evenly with"}


def _tip(member, threat, cell, alt=None):
    """A cell's hover card. `alt` = (verdict, item, share) when the verdict flips against the threat's second most
    common item."""
    p = cell["parts"]
    if not p:
        return ""
    ko = lambda k: f'<span class="ko">{escape(k)}</span>' if k else ""
    rows = [("Speed", escape(p["speed"]) + (f"<br>{escape(p['priority'])}" if p["priority"] else "")),
            ("Hits with", escape(p["dealt"]) + ko(p["dealt_ko"])),
            ("Takes", escape(p["taken"]) + ko(p["taken_ko"]))]
    body = "".join(f'<div class="row"><span class="k">{k}</span><span>{v}</span></div>' for k, v in rows)
    title = f"{escape(member)} {VERDICT_WORD[cell['verdict']]} {escape(threat)}"
    if alt:
        verdict, item, share = alt
        body += (f'<div class="alt {verdict}"><i></i>{ALT_WORD[verdict]} its {escape(item)} set '
                 f'({share * 100:.0f}% of sets)</div>')
    return f'<div class="tip"><div class="tt {cell["verdict"]}">{title}</div>{body}</div>'


def _grid(rows, members, sub=None, format_id=None, flips=None):
    """The win or lose grid. sub(row) gives the line under each threat's name (its usage by default); `flips` marks
    the cells whose verdict changes against a threat's second most common item (threat_board.item_flips)."""
    sub = sub or (lambda r: r.get("note") or share_phrase(format_id, r["name"], r["usage"]))
    flips = flips or {}
    short = {"win": "W", "lose": "L", "even": "="}
    head = ("<colgroup><col class=\"nmc\">" + "<col>" * len(members) + "</colgroup><tr><th></th>"
            + "".join(f'<th title="{escape(m)}"><span class="mb"><img src="{escape(get_sprite(m) or "")}" alt="">'
                      f'<em>{escape(m)}</em></span></th>' for m in members) + "</tr>")
    body = []
    for i, r in enumerate(rows):
        cells = []
        for j, m in enumerate(members):
            c = r["cells"].get(m)
            if not c:
                cells.append('<td class="c even">?</td>')
                continue
            edge = " l" if j < 2 else " r" if j >= len(members) - 2 else ""
            f = flips.get(r["name"])
            alt = (f["cells"][m], f["item"], f["share"]) if f and m in f["cells"] else None
            # tabindex lets a tap open the cell's details on a phone
            cells.append(f'<td class="c {c["verdict"]}{edge}" tabindex="0">{"<i class=mk></i>" if alt else ""}'
                         f'<span class="vw">{c["verdict"].upper()}</span>'
                         f'<span class="vs">{short[c["verdict"]]}</span>{_tip(m, r["name"], c, alt)}</td>')
        cls = " ".join(x for x in ("hole" if not r["answers"] else "", "up" if i >= len(rows) / 2 else "",
                                   "pin" if r.get("pinned") else "") if x)
        sprite = escape(get_sprite(r["name"]) or "")
        body.append(f'<tr class="{cls}"><td class="name"><div class="nm-in"><img src="{sprite}" alt=""><span>'
                    f'{escape(r["name"])}<small>{escape(sub(r))}</small></span></div></td>' + "".join(cells) + "</tr>")
    return f'<table class="tb">{head}{"".join(body)}</table>'


def _cards(names, threat, row, kind):
    if not names:
        return ('<div class="tb-empty">Nobody on your team beats it one on one.</div>' if kind == "win"
                else '<div class="tb-empty">Nobody on your team loses to it one on one.</div>')
    out = []
    for m in names:
        p = row["cells"][m]["parts"]
        speed_good = p["speed"].startswith("Faster")
        chips = [f'<span class="tb-chip {"good" if speed_good else ""}">{escape(p["speed"])}</span>']
        if p["priority"]:
            chips.append(f'<span class="tb-chip {"good" if p["priority"].startswith("Finishes") else "bad"}">{escape(p["priority"])}</span>')
        chips.append(f'<span class="tb-chip good">Hits: {escape(p["dealt"])}{" · " + p["dealt_ko"] if p["dealt_ko"] else ""}</span>')
        chips.append(f'<span class="tb-chip bad">Takes: {escape(p["taken"])}{" · " + p["taken_ko"] if p["taken_ko"] else ""}</span>')
        sprite = escape(get_sprite(m) or "")
        out.append(f'<div class="tb-card {kind}"><img src="{sprite}" alt=""><div><div class="nm">{escape(m)}</div>'
                   f'<div class="tb-chips">{"".join(chips)}</div></div></div>')
    return '<div class="tb-cards">' + "".join(out) + "</div>"


def _precedent(members, threat, format_id, answers=()):
    """A public ladder replay where a team sharing several of your members knocked this threat out."""
    try:
        from metamatch.engine import precedents
        p = precedents.precedent(members, threat, format_id, prefer=answers)
    except Exception:   # no corpus for this format: nothing to show
        return ""
    if not p:
        return ""
    url = f"https://replay.pokemonshowdown.com/{escape(p['id'])}"
    return (f'<div class="tb-note">{escape(precedents.line(p))} '
            f'<a href="{url}" target="_blank" rel="noopener" style="color:#7fe6ff">See it in a real game</a></div>')


def _find_answer(threat):
    """Opens Recommendations with the picks that beat `threat` first."""
    st.session_state["tc_focus"] = threat
    st.session_state["dashboard_tab"] = "Recommendations"


CONTROL_STYLE = """
<style>
.st-key-tb_ctrl { gap: 6px !important; margin: 2px 0 6px; }
[class*="st-key-tb_row_"] { gap: 8px !important; flex-wrap: wrap !important; }
[class*="st-key-tb_against_"], [class*="st-key-tb_whatif_"] { min-width: 0 !important; max-width: 100%; }
[class*="st-key-tb_against_"] [aria-orientation], [class*="st-key-tb_whatif_"] [aria-orientation] { flex-wrap: wrap !important; }
.tb-q { position: relative; display: inline-flex; align-items: center; justify-content: center; width: 15px; height: 15px;
  margin-left: 6px; border-radius: 50%; border: 1px solid #5d6a82; color: #8f9bb3; font-size: .62rem; letter-spacing: 0;
  cursor: help; outline: none; vertical-align: middle; }
.tb-q:hover, .tb-q:focus { color: #7fe6ff; border-color: #7fe6ff; }
.tb-qt { visibility: hidden; opacity: 0; position: absolute; left: -8px; top: calc(100% + 8px); width: 260px; z-index: 30;
  padding: 10px 12px; border-radius: 12px; background: #0f1729; border: 1px solid rgba(255,255,255,.12);
  box-shadow: 0 14px 30px rgba(0,0,0,.45); color: #dbe4f3; font: 400 .8rem/1.45 Inter, system-ui, sans-serif;
  text-transform: none; letter-spacing: 0; transition: opacity .12s; pointer-events: none; }
.tb-qt b { display: block; color: #7fe6ff; font-weight: 700; margin-top: 6px; } .tb-qt b:first-child { margin-top: 0; }
.tb-q:hover .tb-qt, .tb-q:focus .tb-qt { visibility: visible; opacity: 1; }
[class*="st-key-tb_row_"] > div:first-child { width: 84px !important; flex: 0 0 84px !important; }
.tb-lbl { display: inline-block; font-size: .7rem; font-weight: 700; letter-spacing: .12em;
  text-transform: uppercase; color: #7f8aa0; }
[class*="st-key-tb_against_"] button, [class*="st-key-tb_whatif_"] button { min-height: 30px !important; height: 30px;
  padding: 0 12px !important; border-radius: 999px !important; font-size: .8rem !important; }
[class*="st-key-tb_whatif_"] button { padding: 0 10px !important; font-size: .76rem !important; }
[class*="st-key-tb_against_"] button p, [class*="st-key-tb_whatif_"] button p { font-size: inherit !important; }
div.st-key-tb_add button { min-height: 30px !important; height: 30px; padding: 0 12px 0 9px !important; border-radius: 999px !important;
  font-size: .76rem !important; color: #7fe6ff !important; background: rgba(0,212,255,.08) !important;
  border: 1px solid rgba(0,212,255,.32) !important; box-shadow: none !important; }
div.st-key-tb_add button:hover, div.st-key-tb_add button[aria-expanded="true"] { background: rgba(0,212,255,.16) !important;
  border-color: rgba(0,212,255,.6) !important; color: #e6fbff !important; transform: none !important; }
div.st-key-tb_add button p { font-size: inherit !important; }
div.st-key-tb_add button div[aria-hidden="true"] { display: none; }
[data-testid="stPopoverBody"]:has(.tb-add-ask) { width: 300px !important; min-width: 0 !important; }
.tb-add-ask { font-weight: 700; font-size: .9rem; color: #eef3fb; margin-bottom: 2px; }
.tb tr.pin td.name small { color: #7fe6ff; }
.tb tr.pin td.name { box-shadow: inset 2px 0 0 #00d4ff; padding-left: 6px; border-radius: 2px; }
.tb td.c .mk { position: absolute; top: 5px; right: 5px; width: 7px; height: 7px; border-radius: 50%; background: #00d4ff;
  box-shadow: 0 0 0 2px rgba(0,212,255,.22); }
.tip .alt { display: flex; align-items: center; gap: 7px; margin-top: 8px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,.08);
  font-weight: 600; }
.tip .alt i { width: 7px; height: 7px; border-radius: 50%; background: #00d4ff; flex-shrink: 0; }
.tip .alt.win { color: #34d399; } .tip .alt.lose { color: #f87171; } .tip .alt.even { color: #a3b1c9; }
.tb-own { display: grid; grid-template-columns: 44px 1fr; gap: 12px; align-items: center; padding: 10px 14px; margin: 4px 0 10px;
  border-radius: 12px; background: linear-gradient(180deg, rgba(0,212,255,.07), rgba(0,212,255,.015)); border: 1px solid rgba(0,212,255,.22); }
.tb-own > img { width: 44px; height: 44px; object-fit: contain; }
.tb-own .h { font-weight: 700; color: #eef3fb; font-size: .9rem; }
.tb-own .tb-chip img { width: 20px; height: 20px; object-fit: contain; vertical-align: middle; margin: -4px 2px -4px 0; }
@media (max-width: 640px) {
  .tb td.c .mk { top: 3px; right: 3px; width: 6px; height: 6px; }
  [class*="st-key-tb_row_"] { gap: 6px !important; }
  [class*="st-key-tb_row_"] > div:first-child { flex: 1 0 100% !important; width: 100% !important; }
  [class*="st-key-tb_against_"] button, [class*="st-key-tb_whatif_"] button, div.st-key-tb_add button { font-size: .74rem !important; padding: 0 9px !important; }
}
</style>
"""
AGAINST_LABEL = {"top": ":material/bolt: Top threats", "rain": ":material/rainy: Rain", "sun": ":material/sunny: Sun",
                 "sand": ":material/tornado: Sand", "stall": ":material/shield: Stall"}
WHAT_IF_LABEL = {"boost": ":material/keyboard_double_arrow_up: Threats at +1",
                 "rocks": ":material/landslide: After Stealth Rock", "tera": ":material/diamond: Threats Tera'd"}
WHAT_IF_TITLE = {"boost": "Threats at +1", "rocks": "After Stealth Rock", "tera": "Threats Tera'd"}
WHAT_IF_HELP = {"boost": "Each threat has one boost in the stat it attacks with.",
                "rocks": "Each of your Pokémon comes in having taken its Stealth Rock damage.",
                "tera": "Each threat is in its most common Tera type."}


def _team_key(team_json):
    return hashlib.md5(team_json.encode("utf-8")).hexdigest()[:12]


def _save_pins(team_key, widget_key):
    """Pins live in session state per team, outside the widget, so they survive views where the picker is hidden."""
    st.session_state.setdefault("tb_pins", {})[team_key] = list(st.session_state.get(widget_key) or [])


def _pin_options(format_id, exclude):
    """Every Pokemon of the format with usage data, most used first, minus the team and the rows already shown."""
    data = load_chaos_data(format_id) or {}
    skip = set(exclude)
    return [n for n, _ in sorted(data.items(), key=lambda kv: -kv[1].get("usage", 0)) if n not in skip]


def _controls(format_id, team_key, shown):
    """The Against row (Top threats or a playstyle) and the What if row (toggles and Add a threat).
    Returns (against, what_ifs, pins)."""
    styles = archetypes.styles(format_id)
    whatifs = [k for k in tb.WHAT_IFS if k != "tera" or tb.tera_allowed(format_id)]
    pins = list(st.session_state.get("tb_pins", {}).get(team_key, []))
    st.html(CONTROL_STYLE)
    with st.container(key="tb_ctrl"):
        against = "top"
        if styles:
            with st.container(horizontal=True, vertical_alignment="center", key="tb_row_against"):
                st.html('<span class="tb-lbl">Against</span>', width="content")
                against = st.pills("Against", ["top"] + styles, default="top", format_func=AGAINST_LABEL.get,
                                   key=f"tb_against_{format_id}", label_visibility="collapsed") or "top"
        with st.container(horizontal=True, vertical_alignment="center", key="tb_row_whatif"):
            st.html('<span class="tb-lbl">What if<span class="tb-q" tabindex="0">?<span class="tb-qt">'
                    + "".join(f"<b>{escape(WHAT_IF_TITLE[k])}</b>{escape(WHAT_IF_HELP[k])}" for k in whatifs)
                    + "</span></span></span>", width="content")
            picked = st.pills("What if", whatifs, selection_mode="multi", format_func=WHAT_IF_LABEL.get,
                              key=f"tb_whatif_{len(whatifs)}", label_visibility="collapsed")
            if against == "top":
                widget = f"tb_pinpick_{team_key}"
                if widget not in st.session_state:
                    st.session_state[widget] = pins
                with st.popover("Add a threat", icon=":material/add:", key="tb_add"):
                    st.html('<div class="tb-add-ask">Pin a Pokémon as an extra row</div>')
                    st.multiselect("Pinned", _pin_options(format_id, set(shown) - set(pins)), key=widget,
                                   on_change=_save_pins, args=(team_key, widget), label_visibility="collapsed",
                                   placeholder="Search the format", max_selections=MAX_PINS)
    return against, tuple(k for k in tb.WHAT_IFS if k in (picked or [])), pins


def _own_card(own):
    """Losses your own weather turns into wins, once your setter brings it back."""
    if not own:
        return ""
    setter, word, wins = own["setter"], own["weather"], own["wins"]
    img = lambda n: f'<img src="{escape(get_sprite(n) or "")}" alt="">'
    if not wins:
        head = f"Your {escape(setter)}'s {escape(word)} turns none of these losses into wins"
        chips = ""
    else:
        head = f"Once your {escape(setter)} brings {escape(word)} back, these losses turn into wins"
        chips = '<div class="tb-chips">' + "".join(
            f'<span class="tb-chip good">{img(m)}{escape(m)} beats {img(t)}{escape(t)}</span>' for m, t in wins[:6]) + "</div>"
    return f'<div class="tb-own">{img(setter)}<div><div class="h">{head}</div>{chips}</div></div>'


def render(team_data):
    # A focus the player asked for last time is spent once they come back here
    st.session_state.pop("tc_focus", None)
    format_id = config.team_format(team_data)
    section_header("Your matchups", "Threat Board")
    team_json = json.dumps(team_data, sort_keys=True, default=str)
    month, key = _stats_month(), _team_key(team_json)
    members = [p["Pokemon"] for p in team_data.values()]
    top = [n for n, _ in tb.top_threats(format_id, exclude=members + [p.get("Forme") for p in team_data.values()],
                                         n=N_THREATS)]
    against, what_ifs, pins = _controls(format_id, key, top + members)
    with st.spinner("Running the matchups..."):
        rows = _board(team_json, format_id, month, against, what_ifs)
        flips = _flips(team_json, format_id, month) if against == "top" and not what_ifs else {}
        own = _own_weather(team_json, format_id, month, against, what_ifs) if against not in ("top", "stall") else None
        if against == "top":
            shown = {r["name"] for r in rows}
            for name in pins:
                r = _pin_row(team_json, format_id, month, name, what_ifs) if name not in shown else None
                if r:
                    rows = rows + [dict(r, pinned=True, note="Pinned")]
    if not rows:
        if against == "top":
            st.info("No threat data for this format yet. Run `python scripts/update_meta.py` to download usage stats, "
                    "and make sure Node is installed for the damage calculator.")
        else:
            st.info("No matchups for this playstyle yet.")
        return

    answered = [r for r in rows if r["answers"]]
    total = sum(r["usage"] for r in rows) or 1
    holes = sorted(rows, key=lambda r: (len(r["answers"]), -r["usage"]))
    thin = [r for r in rows if len(r["answers"]) <= 1]
    weakest = holes[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Threats you answer", f"{len(answered)} of {len(rows)}",
              help=("Each has at least one member of your team that beats it one on one, ordered by the game's ranked data."
                    if ranked(format_id) else
                    f"{sum(r['usage'] for r in answered) / total * 100:.0f}% of these threats' usage has at least one answer."))
    c2.metric("Thin spots", str(len(thin)), help="Threats with one answer or none: lose that Pokémon and nothing else beats it.")
    n = len(weakest["answers"])
    c3.metric("Weakest matchup", weakest["name"], help=f"{n} answer{'s' if n != 1 else ''} on your team.")

    st.markdown(STYLE + CONTROL_STYLE + _own_card(own) + _grid(rows, members, format_id=format_id, flips=flips),
                unsafe_allow_html=True)
    st.caption("Hover or tap a cell to see how it plays out. Red names have no answer on your team.")

    names = [r["name"] for r in rows]
    pick = st.pills("Look closer at a threat", names, default=weakest["name"],
                    key=f"threat_pick_{hashlib.md5('|'.join(names + [weakest['name']]).encode()).hexdigest()[:8]}") or weakest["name"]
    r = rows[names.index(pick)]
    left, right = st.columns(2)
    with left:
        st.markdown(STYLE + f'<div class="tb-head">Answers to {escape(pick)} ({len(r["answers"])})</div>'
                    + _cards(r["answers"], pick, r, "win")
                    + (f'<div class="tb-note">Smogon\'s checks data agrees on {escape(", ".join(r["cc"]))}.</div>' if r["cc"] else "")
                    + _precedent(members, pick, format_id, r["answers"]),
                    unsafe_allow_html=True)
        if len(r["answers"]) <= 1:
            st.button(f"Find a teammate that beats {pick}", key="tb_find", icon=":material/person_search:",
                      on_click=_find_answer, args=(pick,))
    with right:
        st.markdown(STYLE + f'<div class="tb-head">Loses to {escape(pick)} ({len(r["losses"])})</div>'
                    + _cards(r["losses"], pick, r, "lose"), unsafe_allow_html=True)
