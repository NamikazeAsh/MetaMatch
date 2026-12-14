"""
What each spread does: a member's Speed benchmarks, the hits it lives and the knockouts it secures because of its
spread, the investment that does nothing, and a one click respread for a close Threat Board loss. Shown as a section
of the Audit tab, with two lines in each team card's hover.
"""
import dataclasses
import json
from html import escape

import streamlit as st

from metamatch import config
from metamatch.engine import spread_read
from metamatch.engine.calc import CalcUnavailable
from metamatch.sprites import get_sprite
from metamatch.ui import section_header

ICONS = {"speed": "bolt", "survive": "shield", "ko": "swords", "waste": "block"}
KIND_WORD = {"speed": "Speed", "survive": "Bulk", "ko": "Power", "waste": "Wasted"}

STYLE = """<style>
.sp-ic { font-family:'Material Symbols Rounded'; font-weight:normal; font-style:normal; line-height:1; letter-spacing:normal;
  text-transform:none; white-space:nowrap; font-feature-settings:'liga'; -webkit-font-smoothing:antialiased; }
[class*="st-key-sp_card_"] { gap:10px; padding:14px 14px 12px; border-radius:14px; background:rgba(255,255,255,.03);
  border:1px solid rgba(255,255,255,.08); transition:border-color .15s ease, box-shadow .15s ease; }
[class*="st-key-sp_card_"]:hover { border-color:rgba(0,212,255,.3); box-shadow:0 12px 28px rgba(0,0,0,.35); }
.sp-head { display:grid; grid-template-columns:56px 1fr; gap:12px; align-items:center; }
.sp-head img { width:56px; height:56px; object-fit:contain; filter:drop-shadow(0 0 6px rgba(0,212,255,.25)); }
.sp-nm { font-weight:800; font-size:1.02rem; color:#e6edf7; }
.sp-sp { font:500 .76rem 'JetBrains Mono', monospace; color:#8fa1bf; margin-top:2px; overflow-wrap:anywhere; }
.sp-lines { display:grid; gap:6px; margin-top:10px; }
.sp-ln { position:relative; display:grid; grid-template-columns:26px 1fr auto; gap:10px; align-items:center; padding:7px 10px;
  border-radius:10px; background:rgba(255,255,255,.025); border:1px solid rgba(255,255,255,.06); outline:none; cursor:default;
  transition:border-color .12s ease, background .12s ease; }
.sp-ln:hover, .sp-ln:focus { border-color:color-mix(in srgb, var(--k) 45%, transparent); background:color-mix(in srgb, var(--k) 7%, transparent); }
.sp-ln > .sp-ic { width:26px; height:26px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center;
  font-size:16px; color:var(--k); background:color-mix(in srgb, var(--k) 15%, transparent); }
.sp-tx { font-size:.88rem; color:#dbe4f3; line-height:1.35; }
.sp-tg { width:30px; height:30px; object-fit:contain; }
.sp-pop { position:absolute; left:46px; right:8px; top:calc(100% + 6px); z-index:20; padding:9px 12px; border-radius:10px;
  background:#0f1729; border:1px solid color-mix(in srgb, var(--k) 40%, rgba(255,255,255,.12)); box-shadow:0 14px 30px rgba(0,0,0,.5);
  color:#dbe4f3; font-size:.8rem; line-height:1.4; opacity:0; visibility:hidden; transform:translateY(3px);
  transition:opacity .12s, transform .12s, visibility .12s; pointer-events:none; }
.sp-pop b { color:var(--k); font-size:.66rem; font-weight:800; letter-spacing:.1em; text-transform:uppercase; display:block; margin-bottom:2px; }
.sp-ln:hover .sp-pop, .sp-ln:focus .sp-pop { opacity:1; visibility:visible; transform:translateY(0); }
.sp-none { color:#8fa1bf; font-size:.86rem; padding:6px 2px; }
[class*="st-key-sp_fix_"] { gap:8px; padding:12px 12px 10px; border-radius:12px; margin-top:2px;
  background:linear-gradient(135deg, rgba(0,212,255,.09), rgba(0,212,255,.02)); border:1px solid rgba(0,212,255,.3); }
.sp-fk { display:flex; align-items:center; gap:6px; font-size:.66rem; font-weight:800; letter-spacing:.12em; text-transform:uppercase; color:#7fe6ff; }
.sp-fk .sp-ic { font-size:15px; }
.sp-ft { font-size:.92rem; font-weight:700; color:#fff; margin:4px 0 6px; line-height:1.35; }
.sp-chips { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
.sp-chip { display:inline-flex; align-items:center; gap:4px; padding:2px 10px 2px 3px; border-radius:999px; font-size:.78rem;
  background:rgba(52,211,153,.1); border:1px solid rgba(52,211,153,.3); color:#c9f7e3; }
.sp-chip img { width:24px; height:24px; object-fit:contain; }
.sp-chip.safe { padding:3px 10px 3px 7px; background:rgba(255,255,255,.04); border-color:rgba(255,255,255,.1); color:#c6d1e3; }
.sp-chip.safe .sp-ic { font-size:14px; color:#34d399; }
.sp-diff { display:flex; flex-wrap:wrap; gap:4px 8px; align-items:center; margin-top:8px; font:500 .74rem 'JetBrains Mono', monospace; color:#9fb0cc; }
.sp-diff s { color:#6f7d96; } .sp-diff .sp-ic { font-size:14px; color:#7fe6ff; } .sp-diff em { font-style:normal; color:#e6edf7; }
div[class*="st-key-sp_apply_"] button { min-height:30px !important; padding:0 14px 0 10px !important; gap:4px !important; border-radius:999px !important;
  color:#9cf1ff !important; background:rgba(34,211,238,.07) !important; border:1px solid rgba(34,211,238,.32) !important;
  transition:background .15s ease, color .15s ease, box-shadow .15s ease, border-color .15s ease !important; }
div[class*="st-key-sp_apply_"] button p { font-size:.78rem !important; font-weight:700 !important; }
div[class*="st-key-sp_apply_"] button [data-testid="stIconMaterial"] { font-size:1rem !important; }
div[class*="st-key-sp_apply_"] button:hover { background:#22d3ee !important; color:#04141a !important; border-color:#22d3ee !important;
  box-shadow:0 0 16px rgba(34,211,238,.4) !important; }
[class*="st-key-sp_fixrow_"] { gap:8px 12px; flex-wrap:wrap; justify-content:space-between; }
[class*="st-key-sp_fixrow_"] > div:first-child { flex:1 1 220px; min-width:0; }
[class*="st-key-sp_fixrow_"] .sp-diff { margin-top:0; }
div[class*="st-key-sp_apply_"] { flex:0 0 auto; margin-left:auto; }
@media (max-width: 640px) { .sp-pop { left:8px; } .sp-tx { font-size:.84rem; } }
</style>"""
KIND_COLOR = {"speed": "#22d3ee", "survive": "#fbbf24", "ko": "#34d399", "waste": "#f87171"}


def _team_json(team):
    return json.dumps(team, sort_keys=True, default=str)


@st.cache_data(show_spinner=False, max_entries=16)
def reads(team_json, format_id, stats_month):
    """{member: [line dicts]} for the team, cached per team, format and stats month."""
    team = json.loads(team_json)
    return {name: [dataclasses.asdict(l) for l in lines]
            for name, lines in spread_read.read_team(team, format_id).items()}


@st.cache_data(show_spinner=False, max_entries=16)
def fixes(team_json, format_id, stats_month):
    """{member: fix dict} for close Threat Board losses a small respread wins, cached like reads."""
    from metamatch.tabs.tab_threats import _board
    team = json.loads(team_json)
    rows = _board(team_json, format_id, stats_month)
    game = config.format_game(format_id)
    out = {}
    for name, fix in spread_read.find_fixes(team, format_id, rows).items():
        d = dataclasses.asdict(fix)
        d["how"] = spread_read.fix_how(fix, game)
        out[name] = d
    return out


def banner_lines(lines):
    """Two lines for a team card's hover: the strongest benchmark, then what does nothing (or the next benchmark)."""
    keep = [l for l in lines if l["kind"] != "waste"][:1]
    rest = [l for l in lines if l not in keep]
    keep += [l for l in rest if l["kind"] == "waste"][:1] or rest[:1]
    return keep[:2]


def banner_html(lines):
    """The Spread part of a team card's hover (empty when there's nothing to say)."""
    lines = banner_lines(lines or [])
    if not lines:
        return ""
    rows = "".join(f'<div class="bn-sl" style="--k:{KIND_COLOR[l["kind"]]}"><span class="sp-ic">{ICONS[l["kind"]]}</span>'
                   f'{escape(l["text"])}</div>' for l in lines)
    return f'<div class="bn-hk">Spread</div><div class="bn-sls">{rows}</div>'


def _line(l):
    target = get_sprite(l["target"]) if l.get("target") else None
    tg = f'<img class="sp-tg" src="{escape(target)}" alt="">' if target else "<span></span>"
    pop = (f'<div class="sp-pop" role="tooltip"><b>{KIND_WORD[l["kind"]]}</b>{escape(l["detail"])}</div>'
           if l.get("detail") else "")
    return (f'<div class="sp-ln" tabindex="0" style="--k:{KIND_COLOR[l["kind"]]}"><span class="sp-ic">{ICONS[l["kind"]]}</span>'
            f'<span class="sp-tx">{escape(l["text"])}</span>{tg}{pop}</div>')


def _card_html(p, lines, game):
    name = p["Pokemon"]
    spec_evs = spread_read.user_spec(p, game).get("evs") or {}
    spread = spread_read.spread_words(p.get("Nature") or "Serious", spec_evs, game)
    body = "".join(_line(l) for l in lines) or '<div class="sp-none">Nothing in this spread changes a common matchup</div>'
    return (f'<div class="sp-head"><img src="{escape(get_sprite(name) or "")}" alt=""><div>'
            f'<div class="sp-nm">{escape(name)}</div><div class="sp-sp">{escape(spread)}</div></div></div>'
            f'<div class="sp-lines">{body}</div>')


def _fix_html(fix, game):
    beats = [fix["threat"]] + fix["also"]
    chips = "".join(f'<span class="sp-chip"><img src="{escape(get_sprite(n) or "")}" alt="">Beats {escape(n)}</span>'
                    for n in beats)
    chips += '<span class="sp-chip safe"><span class="sp-ic">verified</span>Nothing it beats now loses</span>'
    return (f'<div class="sp-fk"><span class="sp-ic">tune</span>Close call</div><div class="sp-ft">{escape(fix["how"])}</div>'
            f'<div class="sp-chips">{chips}</div>')


def _diff_html(fix, game):
    old = spread_read.spread_words(fix["old_nature"], fix["old_evs"], game)
    new = spread_read.spread_words(fix["nature"], fix["evs"], game)
    return f'<div class="sp-diff"><s>{escape(old)}</s><span class="sp-ic">arrow_forward</span><em>{escape(new)}</em></div>'


def _apply(team, name, nature, evs, format_id):
    """Apply pill callback: open the team with this member's new spread (Back returns to the old one)."""
    from metamatch import team_edit
    paste = team_edit.spread_paste(st.session_state.get("pokemon_data"), team, name, nature, evs)
    if not paste:
        st.session_state[team_edit.TOAST] = f"Couldn't find {name} in the team's text."
        return
    team_edit.request_open(paste, format_id, f"{name} has its new spread. Back returns to the old one.", edit=True)


def render(team):
    """The Audit tab's Spreads section."""
    from metamatch.tabs.tab_threats import _stats_month
    format_id = config.team_format(team)
    game = config.format_game(format_id)
    team_json, month = _team_json(team), _stats_month()
    with st.spinner("Reading each spread..."):
        lines = reads(team_json, format_id, month)
        try:
            found = fixes(team_json, format_id, month)
        except CalcUnavailable:
            raise   # a passing calc outage: fail the whole section so nothing half done is cached
        except Exception as e:   # the fixes are extra: never let them hide the spread reads
            print(f"Spread fixes failed: {e}")
            found = {}
    section_header("Spreads", "What each spread does")
    st.html(STYLE)
    members = list(team.values())
    # A row of two at a time, so phones stack the cards in team order
    for start in range(0, len(members), 2):
        cols = st.columns(2, gap="small")
        for i, p in enumerate(members[start:start + 2], start):
            name = p["Pokemon"]
            with cols[i - start], st.container(key=f"sp_card_{i}"):
                st.html(_card_html(p, lines.get(name, []), game))
                fix = found.get(name)
                if fix:
                    with st.container(key=f"sp_fix_{i}"):
                        st.html(_fix_html(fix, game))
                        with st.container(horizontal=True, vertical_alignment="center", key=f"sp_fixrow_{i}"):
                            st.html(_diff_html(fix, game))
                            st.button("Apply", key=f"sp_apply_{i}", icon=":material/check:", on_click=_apply,
                                      args=(team, name, fix["nature"], fix["evs"], format_id))
