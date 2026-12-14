"""
The regulation briefing for Pokemon Champions: MetaFlash's "New in Reg MD" section (the regulation's new Pokemon
on the ladder since it started, its new Megas and items, and the balance patch) and the one chip on a team's banner
saying what the regulation means for that team. Data: regulations.py.
"""
from datetime import date
from html import escape

import streamlit as st

from metamatch import config, regulations

CSS = """
<style>
.rg { display:grid; grid-template-columns:minmax(0, 1fr) minmax(0, 1.15fr); gap:14px; }
.rg .mp-panel { overflow:visible; }
.rg-k { font-size:0.66rem; font-weight:800; letter-spacing:1.8px; text-transform:uppercase; color:#8a93a6; margin-bottom:8px;
  display:flex; justify-content:space-between; gap:8px; }
.rg-k b { color:#00d4ff; font-weight:800; }
.rg-group + .rg-group { margin-top:14px; padding-top:12px; border-top:1px solid rgba(255,255,255,0.06); }
.rg-chips { display:flex; flex-wrap:wrap; gap:8px; }
.rg-when { display:inline-flex; padding:4px 11px; border-radius:999px; font-size:0.76rem; font-weight:700; color:#dff9ff;
  background:rgba(0,212,255,0.08); border:1px solid rgba(0,212,255,0.35); white-space:nowrap; }
/* Hover cards: open on hover, keyboard focus or tap */
.rg-hv { position:relative; display:inline-flex; outline:none; cursor:pointer; }
.rg-tip { position:absolute; left:50%; bottom:calc(100% + 9px); z-index:40; width:max-content; max-width:240px;
  padding:9px 11px; border-radius:11px; background:linear-gradient(160deg, #1b2434, #141a26 65%);
  border:1px solid rgba(0,212,255,0.45); box-shadow:0 10px 26px rgba(0,0,0,0.55), 0 0 16px -6px #00d4ff;
  font-size:0.74rem; line-height:1.45; color:#c8d0de; white-space:normal; text-align:left;
  opacity:0; visibility:hidden; transform:translate(-50%, 4px); pointer-events:none;
  transition:opacity .14s ease, transform .14s ease, visibility .14s; }
.rg-tip b { color:#fff; display:block; font-size:0.84rem; margin-bottom:2px; }
.rg-tip::after { content:""; position:absolute; left:50%; top:100%; transform:translateX(-50%); border:6px solid transparent;
  border-top-color:rgba(0,212,255,0.45); }
.rg-hv:hover .rg-tip, .rg-hv:focus .rg-tip, .rg-hv:focus-within .rg-tip { opacity:1; visibility:visible; transform:translate(-50%, 0); }
.rg-chips .rg-hv:first-child .rg-tip { left:0; transform:translate(0, 4px); }
.rg-chips .rg-hv:first-child .rg-tip::after { left:18px; }
.rg-chips .rg-hv:first-child:hover .rg-tip, .rg-chips .rg-hv:first-child:focus .rg-tip { transform:translate(0, 0); }
/* Megas: the Mega's sprite with its stone as a badge */
.rg-mega { position:relative; width:58px; height:58px; border-radius:14px; background:rgba(0,0,0,0.22);
  border:1px solid rgba(255,255,255,0.08); transition:border-color .15s ease, transform .15s ease; }
.rg-mega .sp { position:absolute; inset:3px; background-size:contain, contain; background-repeat:no-repeat; background-position:center; }
.rg-mega img { position:absolute; right:-6px; bottom:-6px; width:26px; height:26px; padding:1px; border-radius:50%;
  background:#141a26; border:1px solid rgba(0,212,255,0.4); image-rendering:pixelated; }
.rg-hv:hover .rg-mega, .rg-hv:focus .rg-mega { border-color:rgba(0,212,255,0.6); transform:translateY(-2px); }
/* Items */
.rg-item { width:40px; height:40px; border-radius:12px; display:inline-flex; align-items:center; justify-content:center;
  background:rgba(0,0,0,0.22); border:1px solid rgba(255,255,255,0.08); transition:border-color .15s ease, transform .15s ease; }
.rg-item img { width:28px; height:28px; image-rendering:pixelated; }
.rg-hv:hover .rg-item, .rg-hv:focus .rg-item { border-color:rgba(0,212,255,0.6); transform:translateY(-2px); }
/* Balance patch */
.rg-patch { display:inline-flex; align-items:center; gap:7px; padding:5px 12px; border-radius:999px; font-size:0.8rem;
  font-weight:700; color:#e6eaf2; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.1);
  transition:border-color .15s ease; white-space:nowrap; }
.rg-patch i { width:7px; height:7px; border-radius:50%; background:var(--kc); box-shadow:0 0 6px var(--kc); }
.rg-hv:hover .rg-patch, .rg-hv:focus .rg-patch { border-color:var(--kc); }
.rg-ladder .mp-row { grid-template-columns:22px 30px minmax(0, 1fr) 30px 40px; }
@media (max-width: 760px) { .rg { grid-template-columns:minmax(0, 1fr); } }
@media (max-width: 480px) { .rg-chips { gap:6px; } .rg-item { width:34px; height:34px; border-radius:10px; }
  .rg-item img { width:26px; height:26px; } .rg-mega { width:54px; height:54px; } }
@media (prefers-reduced-motion: reduce) { .rg-tip, .rg-mega, .rg-item { transition:none; } }
</style>
"""
KIND_COLORS = {"ability": "#b48cff", "move": "#00d4ff", "learnset": "#5fd38d"}


def _day(iso):
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def _hover(face, tip_title, tip_body=""):
    body = f"<span>{tip_body}</span>" if tip_body else ""
    return (f'<span class="rg-hv" tabindex="0">{face}<span class="rg-tip" role="tooltip"><b>{tip_title}</b>{body}'
            f'</span></span>')


@st.cache_data(show_spinner=False)
def _data(format_id, edition):
    """Everything the section shows for one weekly edition (the same for every visitor), or None outside the live
    regulation."""
    from metamatch import ingame, meta_pulse
    reg = regulations.current()
    if not reg or not reg["start"] <= edition < reg["end"]:
        return None
    now = meta_pulse._table(meta_pulse.load_history(), format_id, edition)
    arrivals = []
    for a in regulations.ladder_arrivals(format_id, reg, n=7):
        forme = ingame.display_name(a["name"], format_id)
        arrivals.append(dict(a, forme=forme, info=meta_pulse._partner(forme, format_id, now)))
    megas = [dict(m, rank=ingame.rank_of(m["mega"], format_id)) for m in reg.get("megas_added") or []]
    return {"reg": {k: reg[k] for k in ("id", "name", "start", "end")}, "arrivals": arrivals, "megas": megas,
            "items": list(reg.get("items_added") or []), "patch": list(reg.get("patch") or [])}


def _ladder(d, type_map, label):
    from metamatch.engine.dex import mega_label
    from metamatch.tabs.tab_meta_pulse import _board_value, _color, _partner, _vars
    rows = ""
    for a in d["arrivals"]:
        change = a["change"]
        move = ("" if change is None else f'<span class="mp-up">▲{change}</span>' if change > 0
                else f'<span class="mp-down">▼{-change}</span>' if change < 0 else '<span class="mp-flat">·</span>')
        color = _color(a["info"].get("types"), type_map)
        rows += (f'<div class="mp-row rk" style="{_vars(color)}"><span class="mp-row-rank">{a["rank"]}</span>'
                 f'{_partner(a["info"], type_map, label)}'
                 f'<div style="min-width:0"><div class="mp-row-name">{escape(mega_label(a["forme"]))}</div></div>'
                 f'<span class="mp-row-usage">{_board_value(a, True)}</span><span class="mp-row-move">{move}</span></div>')
    if not rows:
        return ""
    return (f'<div class="mp-panel rg-ladder"><div class="rg-k"><span>New faces on the ladder</span>'
            f'<span>since <b>{escape(_day(d["arrivals"][0]["start"]))}</b></span></div>{rows}</div>')


def _side(d):
    from metamatch.engine.dex import mega_label
    from metamatch.sprites import get_item_icon
    from metamatch.tabs.tab_meta_pulse import _sprite_bg
    groups = ""
    if d["megas"]:
        chips = ""
        for m in d["megas"]:
            icon = get_item_icon(m["stone"])
            img = f'<img src="{escape(icon)}" alt="">' if icon else ""
            face = (f'<span class="rg-mega" role="img" aria-label="{escape(mega_label(m["mega"]))}">'
                    f'<span class="sp" style="{_sprite_bg(m["mega"])}"></span>{img}</span>')
            lines = " · ".join(x for x in (m.get("ability"), m["stone"]) if x)
            rank = f'<br>#{m["rank"]} on the ladder' if m.get("rank") else ""
            chips += _hover(face, escape(mega_label(m["mega"])), escape(lines) + rank)
        groups += (f'<div class="rg-group"><div class="rg-k"><span><b>{len(d["megas"])}</b> new Megas</span></div>'
                   f'<div class="rg-chips">{chips}</div></div>')
    if d["items"]:
        chips = ""
        for item in d["items"]:
            icon = get_item_icon(item)
            face = (f'<span class="rg-item"><img src="{escape(icon)}" alt="{escape(item)}"></span>' if icon
                    else f'<span class="rg-patch">{escape(item)}</span>')
            chips += _hover(face, escape(item))
        groups += (f'<div class="rg-group"><div class="rg-k"><span><b>{len(d["items"])}</b> new items</span></div>'
                   f'<div class="rg-chips">{chips}</div></div>')
    if d["patch"]:
        chips = "".join(_hover(f'<span class="rg-patch" style="--kc:{KIND_COLORS.get(p.get("kind"), "#00d4ff")}">'
                               f'<i></i>{escape(p["label"])}</span>', escape(p["label"]), escape(p["text"]))
                        for p in d["patch"])
        groups += (f'<div class="rg-group"><div class="rg-k"><span>Balance patch</span></div>'
                   f'<div class="rg-chips">{chips}</div></div>')
    return f'<div class="mp-panel">{groups}</div>' if groups else ""


def section(format_id, edition, type_map):
    """MetaFlash's "New in Reg MD" section for a Champions ranked edition inside the live regulation, or ''."""
    if config.format_game(format_id) != "champions" or not edition:
        return ""
    d = _data(format_id, edition)
    if not d:
        return ""
    from metamatch.tabs.tab_meta_pulse import _sec
    label = config.format_info(format_id)["label"]
    body = _ladder(d, type_map, label) + _side(d)
    if not body:
        return ""
    when = f'<span class="rg-when">{escape(_day(d["reg"]["start"]))} to {escape(_day(d["reg"]["end"]))}</span>'
    return CSS + _sec("Regulation", f"New in {d['reg']['name']}", when) + f'<div class="rg">{body}</div>'


BANNER_CSS = """
<style>
.bn-reg { position:relative; display:inline-flex; align-items:center; gap:6px; padding:2px 10px 2px 3px; border-radius:999px;
  font-size:0.74rem; font-weight:700; color:#dff9ff; background:rgba(0,212,255,0.08); border:1px solid rgba(0,212,255,0.35);
  outline:none; cursor:pointer; max-width:100%; }
.bn-reg .rk { padding:1px 7px; border-radius:999px; background:rgba(0,212,255,0.18); color:#00d4ff; font-size:0.68rem;
  letter-spacing:0.6px; white-space:nowrap; }
.bn-reg .sp { width:24px; height:24px; flex-shrink:0; background-size:contain, contain; background-repeat:no-repeat;
  background-position:center; }
.bn-reg .tx { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0; }
.bn-reg .ans { color:#5fd38d; } .bn-reg .bad { color:#ffd866; }
.bn-reg-tip { position:absolute; left:0; top:calc(100% + 8px); z-index:60; width:max-content; max-width:280px;
  padding:10px 12px; border-radius:12px; background:linear-gradient(160deg, #1b2434, #141a26 65%);
  border:1px solid rgba(0,212,255,0.45); box-shadow:0 10px 26px rgba(0,0,0,0.55); font-weight:500; color:#c8d0de;
  font-size:0.76rem; line-height:1.5; opacity:0; visibility:hidden; transform:translateY(-4px); pointer-events:none;
  transition:opacity .14s ease, transform .14s ease, visibility .14s; white-space:normal; }
.bn-reg-tip b { color:#fff; }
.bn-reg-tip .row { display:flex; align-items:center; gap:6px; }
.bn-reg-tip .row .sp { width:22px; height:22px; }
.bn-reg:hover .bn-reg-tip, .bn-reg:focus .bn-reg-tip, .bn-reg:focus-within .bn-reg-tip { opacity:1; visibility:visible; transform:translateY(0); }
@media (max-width: 480px) { .bn-reg { border-radius:14px; padding:3px 10px 3px 3px; } .bn-reg .tx { white-space:normal; line-height:1.35; } }
</style>
"""


def _answers(names):
    if not names:
        return '<span class="bad">no answer on your team</span>'
    return f'<span class="ans">your answer{"s" if len(names) > 1 else ""}: {escape(", ".join(names))}</span>'


def banner_chip(team, format_id, rows):
    """One chip for a Champions team's banner: the live regulation's new Pokemon among its top threats that it
    answers worst, with the rest in a hover card. '' when the regulation changes nothing for this team."""
    note = regulations.team_note(team, format_id, rows)
    if not note:
        return ""
    from metamatch.engine.dex import mega_label
    from metamatch.tabs.tab_meta_pulse import _sprite_bg
    who = " ".join(x for x in (regulations.short_item(note["item"]), mega_label(note["name"])) if x)
    rank = f' is #{note["rank"]}' if note["rank"] else ""
    others = ""
    for o in note["others"]:
        at = f' #{o["rank"]}' if o["rank"] else ""
        others += (f'<div class="row"><span class="sp" style="{_sprite_bg(o["name"])}"></span>'
                   f'<span><b>{escape(mega_label(o["name"]))}</b>{at}, {_answers(o["answers"])}</span></div>')
    now = f', now #{note["rank"]}' if note["rank"] else ""
    tip = (f'<b>{escape(note["reg"])}</b> brought {escape(mega_label(note["name"]))} to the top of the ladder{now}. '
           f'Usual item: {escape(note["item"] or "varies")}.'
           + (f'<div style="margin-top:6px">Also new near the top:</div>{others}' if others else ""))
    return (BANNER_CSS + f'<span class="bn-reg" tabindex="0"><span class="rk">{escape(note["reg"])}</span>'
            f'<span class="sp" style="{_sprite_bg(note["name"])}"></span>'
            f'<span class="tx">{escape(who)}{escape(rank)}, {_answers(note["answers"])}</span>'
            f'<span class="bn-reg-tip" role="tooltip">{tip}</span></span>')
