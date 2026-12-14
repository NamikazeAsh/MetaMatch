"""Team Completer tab: the next team member chosen by the threats it answers and how well it pairs, not popularity."""
import json
from html import escape

import streamlit as st

from metamatch import config
from metamatch.usage_text import pair_phrase, ranked, share_phrase, usage_label
from metamatch.engine import completer
from metamatch.sprites import get_item_icon, get_sprite
from metamatch.ui import section_header

STYLE = """
<style>
.tc-card { background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.08); border-radius: 12px; padding: 14px; min-height: 220px; }
.tc-card.dim { opacity: .55; }
.tc-head { display: flex; gap: 12px; align-items: center; }
.tc-head img { width: 64px; }
.tc-name { font-weight: 700; font-size: 1.1rem; }
.tc-sub { font-size: .8rem; color: #8fa1bf; }
.tc-chip { display: inline-block; font: 600 .74rem Inter, system-ui, sans-serif; letter-spacing: .1px; padding: 2px 8px; border-radius: 999px; margin: 6px 4px 0 0; }
.tc-chip.pair { background: rgba(52,211,153,.14); color: #34d399; }
.tc-chip.flat { background: rgba(148,163,184,.14); color: #9aa7bf; }
.tc-chip.role { background: rgba(250,204,21,.12); color: #facc15; }
.tc-pop { position: relative; cursor: help; }
.tc-tip { visibility: hidden; opacity: 0; position: absolute; left: 0; bottom: calc(100% + 8px); width: 290px; z-index: 30;
  padding: 12px 14px; border-radius: 12px; background: #0f1729; border: 1px solid rgba(255,255,255,.12);
  box-shadow: 0 14px 30px rgba(0,0,0,.45); color: #dbe4f3; font: 400 .82rem/1.45 system-ui, sans-serif;
  letter-spacing: 0; transition: opacity .12s; pointer-events: none; }
.tc-pop:hover .tc-tip { visibility: visible; opacity: 1; }
.tc-tt { display: block; font-weight: 700; font-size: .88rem; margin-bottom: 8px; color: #e6edf7; }
.tc-trow { display: grid; grid-template-columns: 1fr auto 44px; gap: 10px; align-items: baseline; padding: 3px 0; }
.tc-trow b { font-variant-numeric: tabular-nums; color: #e6edf7; }
.tc-trow em { font-style: normal; font-weight: 700; font-size: .74rem; text-align: right; color: #9aa7bf; }
.tc-trow em.up { color: #34d399; } .tc-trow em.down { color: #f87171; }
.tc-trow.all { border-top: 1px solid rgba(255,255,255,.1); margin-top: 4px; padding-top: 6px; color: #9aa7bf; }
.tc-tfoot { display: block; margin-top: 8px; font-size: .72rem; color: #8fa1bf; }
.tc-wsk { margin-top: 12px; font: 800 .64rem system-ui, sans-serif; letter-spacing: .1em; text-transform: uppercase; color: #8fa1bf; }
.tc-wss { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.tc-ws { display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px 2px 3px; border-radius: 999px; font-size: .76rem;
  font-weight: 600; color: #6f7b91; background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.07); cursor: help; }
.tc-ws img { width: 24px; height: 24px; object-fit: contain; filter: grayscale(1); opacity: .45; }
.tc-ws.on { color: #c9f6ff; background: rgba(34,211,238,.10); border-color: rgba(34,211,238,.38); }
.tc-ws.on img { filter: none; opacity: 1; }
</style>
"""


@st.cache_data(show_spinner=False, max_entries=24)
def _complete(team_json, format_id, stats_month):
    team = json.loads(team_json)
    picks, redundant, board = completer.complete(team, format_id)
    # Weak spots, worst first: no answer before one answer, then by usage (the board is already in usage order)
    holes = sorted(((r.name, len(r.answers)) for r in board if len(r.answers) <= 1), key=lambda h: h[1])
    as_dict = lambda c: {"name": c.name, "usage": c.usage, "gain": c.gain, "covers": c.covers, "lift": c.lift,
                         "best_pair": c.best_pair, "pairs": c.pairs, "roles": c.roles}
    return [as_dict(c) for c in picks], [as_dict(c) for c in redundant], holes


def _stats_month():
    try:
        return json.loads((config.STATS_DIR / "manifest.json").read_text(encoding="utf-8")).get("month", "")
    except (OSError, ValueError):
        return ""


ROLE_WORDS = {"Hazard Setter": "Adds a hazard setter", "Hazard Remover": "Adds hazard removal", "Pivot": "Adds a pivot"}


def _join(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _coverage_count(covers, holes):
    if not holes:
        return ""
    if len(holes) == 1:
        return "Covers your only weak spot" if covers else "Doesn't cover your weak spot"
    return f"Covers {len(covers)} of your {len(holes)} weak spots"


def _pair_tip(c, format_id=None):
    """Hover card with the ladder numbers behind a pairing chip."""
    if ranked(format_id):
        rows = "".join(f'<div class="tc-trow"><span>{escape(pair_phrase(format_id, c["name"], m, share))}</span><b></b><em></em></div>'
                       for m, share, _ in c["pairs"][:3])
        return (f'<span class="tc-tip"><span class="tc-tt">How often {escape(c["name"])} shows up</span>{rows}'
                f'<div class="tc-trow all"><span>On the ladder</span><b>{escape(usage_label(format_id, c["name"], 0))}</b><em></em></div>'
                '<span class="tc-tfoot">From the game&#39;s ranked Battle Data.</span></span>')
    rows = "".join(
        f'<div class="tc-trow"><span>On teams with {escape(m)}</span><b>{share * 100:.1f}%</b>'
        f'<em class="{"up" if lift_ >= 1.15 else "down" if lift_ <= 0.85 else ""}">{lift_:.1f}x</em></div>'
        for m, share, lift_ in c["pairs"][:3])
    return (f'<span class="tc-tip"><span class="tc-tt">How often {escape(c["name"])} shows up</span>{rows}'
            f'<div class="tc-trow all"><span>On all teams</span><b>{c["usage"]:.1f}%</b><em></em></div>'
            '<span class="tc-tfoot">From this month&#39;s ladder teams. 2.0x means twice as often as on an average team.</span></span>')


def _pair_chip(c, format_id=None):
    """How often players put it with your Pokemon, in words; the numbers are in a hover card."""
    if ranked(format_id):
        from metamatch.tabs.tab_quick_match import _ranked_chip
        return _ranked_chip(c["name"], [m for m, _, _ in c.get("pairs") or []], format_id)
    if not c["lift"] or not c["pairs"]:
        return ""
    member, best = c["best_pair"]
    if best >= 1.5:
        cls, text = "pair", f"Players often pair it with {escape(member)}"
    elif best >= 1.15:
        cls, text = "pair", f"Sometimes paired with {escape(member)}"
    elif c["lift"] <= 0.8:
        cls, text = "flat", "Rarely seen on teams like yours"
    else:
        return ""
    return f'<span class="tc-chip {cls} tc-pop">{text}{_pair_tip(c, format_id)}</span>'


def _weak_spots(covers, holes):
    """Each weak spot as a small sprite chip, lit when this pick beats it; the first is the weakest matchup."""
    if not holes:
        return ""
    chips = "".join(
        f'<span class="tc-ws{" on" if n in covers else ""}" title="{escape(n)}: '
        f'{"beaten by this pick" if n in covers else "not beaten by this pick"}'
        f'{", your weakest matchup" if i == 0 else ""}"><img src="{escape(get_sprite(n) or "")}" alt="">{escape(n)}</span>'
        for i, (n, _) in enumerate(holes))
    return (f'<div class="tc-wsk">{escape(_coverage_count(covers, holes))}</div><div class="tc-wss">{chips}</div>')


def _card(c, holes, dim=False, current=None, format_id=None):
    sprite = get_sprite(c["name"]) or ""
    mine = '<span class="tc-chip role">Your current pick</span>' if c["name"] == current else ""
    roles = "".join(f'<span class="tc-chip role">{escape(ROLE_WORDS.get(r, r))}</span>' for r in c["roles"])
    return (f'<div class="tc-card{" dim" if dim else ""}"><div class="tc-head">'
            f'<img src="{escape(sprite)}" alt=""><div><div class="tc-name">{escape(c["name"])}</div>'
            f'<div class="tc-sub">{escape(share_phrase(format_id, c["name"], c["usage"]).capitalize())}</div></div></div>'
            f'<div>{mine}{_pair_chip(c, format_id)}{roles}</div>{_weak_spots(c["covers"], holes)}</div>')


SWAP_STYLE = """<style>
[class*="st-key-tc_cell_"] { gap: 12px; padding: 14px 14px 12px; border-radius: 14px; background: rgba(255,255,255,.03);
  border: 1px solid rgba(255,255,255,.08); transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease; }
[class*="st-key-tc_cell_"]:hover { border-color: rgba(34,211,238,.35); transform: translateY(-2px);
  box-shadow: 0 12px 28px rgba(0,0,0,.4), 0 0 0 1px rgba(34,211,238,.10); }
[class*="st-key-tc_cell_"] { min-height: 274px; }
[class*="st-key-tc_cell_"] .tc-card { background: none; border: none; padding: 0; min-height: 0; }
/* The button sits at the foot of the card, so a row's buttons line up */
[class*="st-key-tc_cell_"] > div:last-child { margin-top: auto !important; }
@media (max-width: 640px) { [class*="st-key-tc_cell_"] { min-height: 0; } }
[class*="st-key-tc_cell_"] > div:last-child { align-self: flex-end; }
div[class*="st-key-tc_swap_"] button, div[class*="st-key-tl_swap_"] button { min-height: 30px !important; padding: 0 12px 0 10px !important; gap: 4px !important; border-radius: 999px !important; color: #9cf1ff !important; background: rgba(34,211,238,.07) !important; border: 1px solid rgba(34,211,238,.32) !important; transition: background .15s ease, color .15s ease, box-shadow .15s ease, border-color .15s ease !important; }
div[class*="st-key-tc_swap_"] button p, div[class*="st-key-tl_swap_"] button p { font-size: .78rem !important; font-weight: 700 !important; letter-spacing: .1px !important; }
div[class*="st-key-tc_swap_"] button [data-testid="stIconMaterial"], div[class*="st-key-tl_swap_"] button [data-testid="stIconMaterial"] { font-size: 1rem !important; }
div[class*="st-key-tc_swap_"] button:hover, div[class*="st-key-tl_swap_"] button:hover { background: #22d3ee !important; color: #04141a !important; border-color: #22d3ee !important; box-shadow: 0 0 16px rgba(34,211,238,.4) !important; }
[class*="st-key-tl_card_"] { gap: 6px; padding: 14px 14px 8px; border-radius: 14px; background: rgba(255,255,255,.03);
  border: 1px solid rgba(255,255,255,.08); }
[class*="st-key-tl_opt_"] { gap: 8px; padding: 4px 0; flex-wrap: nowrap; }
[class*="st-key-tl_opt_"] > div:first-child { flex: 1 1 auto; min-width: 0; }
[class*="st-key-tl_opt_"] + [class*="st-key-tl_opt_"] { border-top: 1px dashed rgba(255,255,255,.06); }
@media (prefers-reduced-motion: reduce) { [class*="st-key-tc_cell_"]:hover { transform: none; } }
</style>"""


def _swap_button(team_data, out_name, in_name, format_id, key):
    """One click from a suggestion to the team with it: swaps the open slot's member (or fills a free slot) and
    opens the new team."""
    from metamatch import team_edit
    if in_name == out_name or in_name in {p["Pokemon"] for p in team_data.values()}:
        return
    label = f"Replace {out_name}" if out_name else "Add to team"
    st.button(label, key=key, icon=":material/swap_horiz:" if out_name else ":material/add:", width="content",
              help=f"Swaps {in_name} in for {out_name} and opens the new team" if out_name else f"Adds {in_name} to your team",
              on_click=team_edit.swap, args=(team_data, out_name, in_name, format_id))


def _focused(picks, format_id):
    """The picks, those that beat the threat the Threat Board sent the player here for first."""
    focus = st.session_state.get("tc_focus")
    if not focus:
        return picks
    first = [c for c in picks if focus in c["covers"]]
    if first:
        st.caption(f"Picks that beat {focus} come first.")
    else:
        st.caption(f"None of these beats {focus} one on one; they're the best fits for the rest of your weak spots.")
    return first + [c for c in picks if c not in first]


def _default_swap(team_data, format_id, members):
    """The member to open with: the Coach Guide's swap when it has one, else the one doing least against the top
    threats (fewest threats only it beats, then fewest wins)."""
    from metamatch.engine.guide import fix_target
    from metamatch.tabs.tab_coach_guide import _guide
    from metamatch.tabs.tab_threats import _board
    team_json, month = json.dumps(team_data, sort_keys=True, default=str), _stats_month()
    rows = _board(team_json, format_id, month)
    target = fix_target(team_data, rows, _guide(team_json, format_id, month)) if rows else None
    if target and target.get("swap") in members:
        return target["swap"]
    only = {m: sum(1 for r in rows if r["answers"] == [m]) for m in members}
    wins = {m: sum(1 for r in rows if m in r["answers"]) for m in members}
    return min(members, key=lambda m: (only[m], wins[m]))


MEGA_STYLE = """<style>
[class*="st-key-ms_hold_"], [class*="st-key-ms_cell_"] { gap: 10px; padding: 14px 14px 12px; border-radius: 14px;
  background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.08);
  transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease; }
[class*="st-key-ms_hold_on_"] { border-color: rgba(34,211,238,.45);
  background: linear-gradient(180deg, rgba(34,211,238,.07), rgba(255,255,255,.02) 70%); }
[class*="st-key-ms_cell_"] { min-height: 286px; }
.ms-k { margin: 14px 2px 2px; font: 800 .66rem system-ui, sans-serif; letter-spacing: .12em; text-transform: uppercase; color: #8fa1bf; }
.ms-k b { color: #9cf1ff; font-weight: 800; }
[class*="st-key-ms_cell_"]:hover, [class*="st-key-ms_cell_"]:focus-within { border-color: rgba(34,211,238,.35);
  transform: translateY(-2px); box-shadow: 0 12px 28px rgba(0,0,0,.4), 0 0 0 1px rgba(34,211,238,.10);
  position: relative; z-index: 6; }
[class*="st-key-ms_cell_"] > div:last-child, [class*="st-key-ms_hold_"] > div:last-child { margin-top: auto !important; }
@media (max-width: 640px) { [class*="st-key-ms_cell_"] { min-height: 0; } }
div[class*="st-key-ms_swap_"] button, div[class*="st-key-ms_pick_"] button { min-height: 30px !important;
  padding: 0 12px 0 10px !important; gap: 4px !important; border-radius: 999px !important; color: #9cf1ff !important;
  background: rgba(34,211,238,.07) !important; border: 1px solid rgba(34,211,238,.32) !important;
  transition: background .15s ease, color .15s ease, box-shadow .15s ease, border-color .15s ease !important; }
div[class*="st-key-ms_swap_"] button p, div[class*="st-key-ms_pick_"] button p { font-size: .78rem !important;
  font-weight: 700 !important; letter-spacing: .1px !important; }
div[class*="st-key-ms_swap_"] button [data-testid="stIconMaterial"], div[class*="st-key-ms_pick_"] button [data-testid="stIconMaterial"] { font-size: 1rem !important; }
div[class*="st-key-ms_swap_"] button:hover, div[class*="st-key-ms_pick_"] button:hover { background: #22d3ee !important;
  color: #04141a !important; border-color: #22d3ee !important; box-shadow: 0 0 16px rgba(34,211,238,.4) !important; }
.ms-head { display: flex; gap: 12px; align-items: center; min-width: 0; }
.ms-mon { position: relative; flex-shrink: 0; width: 54px; height: 54px; display: grid; place-items: center; border-radius: 50%;
  background: radial-gradient(circle, rgba(0,212,255,.16), transparent 70%); }
.ms-mon > img { width: 54px; height: 54px; object-fit: contain; filter: drop-shadow(0 3px 6px rgba(0,0,0,.5)); }
.ms-stone { position: absolute; right: -4px; bottom: -2px; width: 26px; height: 26px; display: grid; place-items: center;
  border-radius: 50%; background: #0f1729; border: 1px solid rgba(34,211,238,.45); }
.ms-stone img { width: 22px; height: 22px; object-fit: contain; image-rendering: pixelated; }
.ms-id { min-width: 0; }
.ms-name { font-weight: 800; font-size: .98rem; line-height: 1.2; color: #fff; overflow-wrap: anywhere; }
.ms-sub { font-size: .76rem; color: #8fa1bf; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ms-plus { margin-left: auto; flex-shrink: 0; font: 800 .74rem Inter, system-ui, sans-serif;
  padding: 2px 8px; border-radius: 999px; color: #34d399; background: rgba(52,211,153,.13); }
.ms-best { margin-left: auto; align-self: flex-start; flex-shrink: 0; font: 700 .7rem Inter, system-ui, sans-serif;
  padding: 2px 8px; border-radius: 999px; color: #facc15; background: rgba(250,204,21,.12); }
.ms-why { font-weight: 600; font-size: .86rem; color: #dbe4f3; margin-top: 12px; line-height: 1.35; }
.ms-meter { display: grid; gap: 4px; margin-top: 8px; font-size: .74rem; color: #8fa1bf; }
.ms-mt { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ms-mb { display: flex; align-items: center; gap: 8px; min-height: 20px; max-width: 300px; }
.ms-mb .ms-bar { max-width: none; }
.ms-meter b { color: #e6edf7; font-variant-numeric: tabular-nums; }
.ms-bar { flex: 1 1 auto; max-width: 120px; height: 4px; border-radius: 999px; background: rgba(255,255,255,.08); overflow: hidden; }
.ms-bar i { display: block; height: 100%; border-radius: 999px; background: #22d3ee; }
.ms-chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 8px; }
.ms-chip { display: inline-flex; align-items: center; gap: 4px; font: 600 .72rem Inter, system-ui, sans-serif;
  padding: 2px 8px; border-radius: 999px; white-space: nowrap; }
.ms-ty { display: inline-grid; place-items: center; width: 16px; height: 16px; border-radius: 50%; cursor: help; }
.ms-ty i { width: 10px; height: 10px; background: center / contain no-repeat; }
.ms-chip.up { color: #34d399; background: rgba(52,211,153,.12); }
.ms-chip.down { color: #fca5a5; background: rgba(248,113,113,.12); }
.ms-mins { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 10px; }
.ms-mins span { width: 30px; height: 30px; display: grid; place-items: center; border-radius: 50%;
  background: rgba(34,211,238,.10); border: 1px solid rgba(34,211,238,.38); }
.ms-mins span.lost { background: rgba(248,113,113,.10); border-color: rgba(248,113,113,.42); }
.ms-mins img { width: 26px; height: 26px; object-fit: contain; }
.ms-pop { position: relative; outline: none; cursor: help; border-radius: 10px; }
.ms-pop:focus-visible { box-shadow: 0 0 0 2px rgba(34,211,238,.5); }
.ms-tip { visibility: hidden; opacity: 0; position: absolute; left: 0; bottom: calc(100% + 8px); width: min(300px, 86vw); z-index: 40;
  padding: 12px 14px; border-radius: 12px; background: #0f1729; border: 1px solid rgba(255,255,255,.12);
  box-shadow: 0 14px 30px rgba(0,0,0,.45); color: #dbe4f3; font: 400 .8rem/1.45 system-ui, sans-serif;
  transition: opacity .12s; pointer-events: none; }
.ms-pop:hover .ms-tip, .ms-pop:focus .ms-tip, .ms-pop:focus-within .ms-tip { visibility: visible; opacity: 1; }
.ms-tt { display: block; font-weight: 700; font-size: .86rem; margin-bottom: 6px; color: #e6edf7; }
.ms-row { display: grid; grid-template-columns: 108px 1fr; gap: 10px; padding: 3px 0; align-items: baseline; }
.ms-row > span:first-child { color: #8fa1bf; font-size: .74rem; }
.ms-row b { color: #e6edf7; font-weight: 600; }
.ms-row .up { color: #34d399; } .ms-row .down { color: #f87171; } .ms-was { white-space: nowrap; }
.ms-bar.evo i { background: linear-gradient(90deg, #a78bfa, #22d3ee); }
@media (prefers-reduced-motion: reduce) { [class*="st-key-ms_cell_"]:hover { transform: none; } }
</style>"""


@st.cache_data(show_spinner=False, max_entries=24)
def _advise(team_json, slot, format_id, stats_month):
    from metamatch.engine import mega_slot
    return mega_slot.advise(json.loads(team_json), slot, format_id)


def _label(name):
    """'Mega Latios', 'Mega Charizard Y', 'Mega Tatsugiri Curly'; other names as they are."""
    from metamatch.engine.dex import mega_label
    return mega_label(name).replace("-", " ") if "-Mega" in (name or "") else name


def _mon(name, stone):
    stone_icon = get_item_icon(stone) if stone else None
    badge = (f'<span class="ms-stone" title="{escape(stone)}"><img src="{escape(stone_icon)}" alt="{escape(stone)}"></span>'
             if stone_icon else "")
    return f'<span class="ms-mon"><img src="{escape(get_sprite(name) or "")}" alt="">{badge}</span>'


def _minis(names, cls=""):
    return "".join(f'<span class="{cls}" title="{escape(_label(n))}{" no longer answered" if cls else " answered"}">'
                   f'<img src="{escape(get_sprite(n) or "")}" alt="{escape(_label(n))}"></span>' for n in names)


def _meter(k, n, badge=""):
    return (f'<div class="ms-meter"><span class="ms-mt"><b>{k} of {n}</b> top threats answered</span>'
            f'<span class="ms-mb"><span class="ms-bar"><i style="width:{k / max(n, 1) * 100:.0f}%"></i></span>{badge}</span></div>')


def _why(o, current):
    """One line in player words: what the swap answers and drops, else what else it changes."""
    names = lambda xs: _join([_label(x) for x in xs] if len(xs) <= 3 else [_label(x) for x in xs[:2]] + [f"{len(xs) - 2} more"])
    if o["gained"] and o["lost"]:
        return f"Answers {names(o['gained'])}, drops {names(o['lost'])}"
    if o["gained"]:
        return f"Answers {names(o['gained'])}"
    if o["lost"]:
        return f"Drops {names(o['lost'])}"
    if not current and o["fills"]:
        return f"Answers {names(o['fills'])}"
    if current:
        return f"Same answers as {_label(current['name'])}"
    return f"Beats {len(o['beats'])} of the top {o['n']} one on one"


def _tip(o, current):
    """Hover card: the numbers behind the line, against the slot's current member."""
    was = lambda k: f' <span class="ms-was {"up" if k[0] > k[1] else "down" if k[0] < k[1] else ""}">(was {k[1]})</span>' if current else ""
    rows = [("Answers", f"<b>{len(o['answered'])} of {o['n']}</b> top threats" + was((len(o["answered"]), o["before"])))]
    if o["gained"]:
        rows.append(("New answers", f'<b class="up">{escape(_join([_label(x) for x in o["gained"]]))}</b>'))
    if o["lost"]:
        rows.append(("No longer", f'<b class="down">{escape(_join([_label(x) for x in o["lost"]]))}</b>'))
    rows.append(("Beats", f"<b>{len(o['beats'])}</b> of them one on one"))
    rows.append(("Outspeeds", f"<b>{o['outspeeds']}</b> of them"
                 + (was((o["outspeeds"], current["outspeeds"])) if current else "")))
    weak = escape(_join(o["weak"])) if o["weak"] else "none"
    was_weak = ""
    if current and set(current["weak"]) != set(o["weak"]):
        cls = "up" if len(o["weak"]) < len(current["weak"]) else "down" if len(o["weak"]) > len(current["weak"]) else ""
        was_weak = f' <span class="ms-was {cls}">(was {escape(_join(current["weak"])) if current["weak"] else "none"})</span>'
    rows.append(("Shared weakness", f"<b>{weak}</b>{was_weak}"))
    if o["moves"]:
        rows.append(("Likely set", f"<b>{escape(o['ability'])}</b><br>{escape(', '.join(o['moves']))}"))
    body = "".join(f'<div class="ms-row"><span>{k}</span><span>{v}</span></div>' for k, v in rows)
    return f'<span class="ms-tip"><span class="ms-tt">With {escape(_label(o["name"]))} in the slot</span>{body}</span>'


def _types(types):
    """Small round type icons, the type's name on hover."""
    from metamatch.engine.team_style import TYPE_COLORS
    from metamatch.sprites import get_type_icon
    out = ""
    for t in types:
        glyph = get_type_icon(t)
        inner = f'<i style="background-image:url({glyph})"></i>' if glyph else ""
        out += f'<span class="ms-ty" title="{escape(t)}" style="background:{TYPE_COLORS.get(t, "#666")}">{inner}</span>'
    return out


def _traits(o, current):
    """Up to two chips for what sets an option apart besides its answers: shared weaknesses (as type icons) and Speed."""
    out = []
    if current:
        new = [t for t in o["weak"] if t not in current["weak"]]
        gone = [t for t in current["weak"] if t not in o["weak"]]
        if new:
            out.append(("down", "New weakness", new))
        elif gone:
            out.append(("up", "Clears weakness", gone))
        if o["outspeeds"] > current["outspeeds"]:
            out.append(("up", f"Outspeeds {o['outspeeds'] - current['outspeeds']} more", []))
    else:
        if not o["weak"]:
            out.append(("up", "No shared weakness", []))
        if o["outspeeds"] * 2 >= o["n"]:
            out.append(("up", f"Outspeeds {o['outspeeds']} of {o['n']}", []))
    return out[:2]


def _option_card(o, current):
    plus = len(o["answered"]) - o["before"] if current else 0
    badge = f'<span class="ms-plus" title="More top threats answered">+{plus}</span>' if plus > 0 else ""
    mins = _minis(o["gained"] or ([] if current else o["fills"])) + _minis(o["lost"], "lost")
    mins = f'<div class="ms-mins">{mins}</div>' if mins else ""
    traits = "".join(f'<span class="ms-chip {cls}">{escape(t)}{_types(types)}</span>' for cls, t, types in _traits(o, current))
    return (f'<div class="ms-pop" tabindex="0"><div class="ms-head">{_mon(o["name"], o["stone"])}<div class="ms-id">'
            f'<div class="ms-name">{escape(_label(o["name"]))}</div><div class="ms-sub">{escape(o["stone"])}</div></div></div>'
            f'<div class="ms-why">{escape(_why(o, current))}</div>{_meter(len(o["answered"]), o["n"], badge)}'
            f'{mins}{f"<div class=ms-chips>{traits}</div>" if traits else ""}{_tip(o, current)}</div>')


def _holder_tile(p, share, best, current=None):
    """One stone holder: its Mega, how often it Mega Evolves in Your three, and its answers when it's the slot."""
    from metamatch.engine.mega_slot import forme
    name = forme(p)
    sub = escape(p.get("Item") or "")
    tag = '<span class="ms-best">Best fit</span>' if best else ""
    evo = ""
    if share is not None:
        evo = (f'<div class="ms-meter"><span class="ms-mt">Mega Evolves against <b>{share * 100:.0f}%</b> of the ladder</span>'
               f'<span class="ms-mb"><span class="ms-bar evo"><i style="width:{share * 100:.0f}%"></i></span></span></div>')
    meter = _meter(len(current["answered"]), current["n"]) if current else ""
    return (f'<div class="ms-head">{_mon(name, p.get("Item"))}<div class="ms-id"><div class="ms-name">{escape(_label(name))}</div>'
            f'<div class="ms-sub">{sub}</div></div>{tag}</div>{meter}{evo}')


def _three_shares(team_data, format_id):
    from metamatch.engine import bring, mega_slot
    from metamatch.tabs.tab_coach_guide import three_result
    if not bring.applies(format_id):
        return None
    return mega_slot.evolve_shares(three_result(json.dumps(team_data, sort_keys=True, default=str), format_id,
                                                _stats_month()), team_data)


def _mega_slot(team_data, format_id, members):
    """Champions: the format's Megas tried in the team's Mega slot with the other five fixed, best first, each with a
    Swap in pill; for teams carrying two or more stones, how often each Mega Evolves in Your three."""
    from metamatch import team_edit
    from metamatch.engine import mega_slot
    from metamatch.engine.calc import CalcUnavailable
    if not mega_slot.applies(format_id):
        return
    by_name = {p["Pokemon"]: p for p in team_data.values()}
    holders = mega_slot.holders(team_data)
    shares = _three_shares(team_data, format_id) if len(holders) >= 2 else None
    if holders:
        if st.session_state.get("ms_slot") not in holders:
            # Open on the stone the team leans on least
            st.session_state["ms_slot"] = min(holders, key=lambda h: shares[h]) if shares else holders[0]
        slot = st.session_state["ms_slot"]
    elif len(members) >= 6:
        if st.session_state.get("tc_replace") not in members:
            st.session_state["tc_replace"] = _default_swap(team_data, format_id, members)
        slot = st.session_state["tc_replace"]
    else:
        slot = None
    try:
        with st.spinner("Trying every Mega in the slot..."):
            r = _advise(json.dumps(team_data, sort_keys=True, default=str), slot, format_id, _stats_month())
    except CalcUnavailable:
        from metamatch.ui import calc_down
        section_header("Your Mega", "Mega slot")
        calc_down("Mega slot")
        return
    if not r or not r["options"]:
        return
    current, opts = r["current"], r["options"][:4]
    # The current Mega is the best fit when no option answers more of the top threats than it does
    best_now = bool(current) and slot in holders and all(len(o["answered"]) <= o["before"] for o in r["options"])
    section_header("Your Mega", "Mega slot")
    st.html(MEGA_STYLE)
    if holders:
        cols = st.columns(max(2, min(len(holders), 3)))
        for i, h in enumerate(holders):
            on = h == slot
            with cols[i % len(cols)], st.container(key=f"ms_hold_{'on_' if on else ''}{i}"):
                st.html(MEGA_STYLE + _holder_tile(by_name[h], shares.get(h) if shares else None, on and best_now,
                                                  current if on else None))
                if len(holders) >= 2 and not on:
                    st.button("Compare Megas", key=f"ms_pick_{i}", icon=":material/compare_arrows:", width="content",
                              help=f"Try the other Megas in place of {_label(mega_slot.forme(by_name[h]))}",
                              on_click=st.session_state.__setitem__, args=("ms_slot", h))
    what = (f"Try instead of <b>{escape(_label(current['name']))}</b>" if current and slot in holders
            else f"Megas to try in place of <b>{escape(slot)}</b>" if slot else "Megas for your open slot")
    st.html(MEGA_STYLE + f'<div class="ms-k">{what}</div>')
    cols = st.columns(len(opts))
    for i, o in enumerate(opts):
        with cols[i], st.container(key=f"ms_cell_{i}"):
            st.html(MEGA_STYLE + _option_card(o, current))
            label = "Swap in" if slot else "Add to team"
            st.button(label, key=f"ms_swap_{i}", icon=":material/swap_horiz:" if slot else ":material/add:", width="content",
                      help=(f"Swap {_label(o['name'])} in for {slot}, holding {o['stone']} on its usual set" if slot
                            else f"Add {_label(o['name'])} holding {o['stone']} on its usual set"),
                      on_click=team_edit.swap, args=(team_data, slot, o["name"], format_id))


def render(team_data: dict, pokemon_names: list):
    format_id = config.team_format(team_data)
    members = [p["Pokemon"] for p in team_data.values()]
    _mega_slot(team_data, format_id, members)
    section_header("Your next teammate", "Team Completer")
    team, weakest = dict(team_data), None
    if len(members) >= 6:
        # Open on the member the Coach Guide would swap, never just the first slot (which may be the only answer to
        # a weak spot); a pick left over from another team is replaced too
        if st.session_state.get("tc_replace") not in members:
            st.session_state["tc_replace"] = _default_swap(team_data, format_id, members)
        weakest = st.selectbox("Your team is full. Which member would you replace?", members, key="tc_replace",
                               help="The suggestions treat this slot as open.")
        team = {k: v for k, v in team_data.items() if v["Pokemon"] != weakest}
    with st.spinner("Scoring candidates against the top threats..."):
        picks, redundant, holes = _complete(json.dumps(team, sort_keys=True, default=str), format_id, _stats_month())
    if holes:
        st.markdown("**Your weak spots:** " + ", ".join(
            f"{escape(n)} ({'nothing on your team beats it' if k == 0 else 'only one answer'})" for n, k in holes))
    else:
        st.markdown("**Your weak spots:** none. Every top threat already has two or more answers, "
                    "so these picks are about how well they fit your team.")
    if not picks:
        st.info("No candidates found. Make sure usage stats are downloaded and Node is installed for the damage calculator.")
        return

    st.html(SWAP_STYLE)
    cols = st.columns(3)
    for i, c in enumerate(_focused(picks, format_id)):
        # The card and its swap button are one box, so the action sits inside the card it acts on
        with cols[i % 3], st.container(key=f"tc_cell_{i}"):
            st.markdown(STYLE + _card(c, holes, current=weakest, format_id=format_id), unsafe_allow_html=True)
            _swap_button(team_data, weakest, c["name"], format_id, f"tc_swap_{i}")
    # A threat the team struggles with is no teammate suggestion, however popular it is
    redundant = [c for c in redundant if c["name"] not in {n for n, _ in holes}]
    if redundant:
        st.markdown("**Popular picks that don't fix anything here**")
        cols = st.columns(3)
        for i, c in enumerate(redundant):
            with cols[i % 3]:
                st.markdown(STYLE + _card(c, holes, dim=True, current=weakest, format_id=format_id), unsafe_allow_html=True)
    _teams_like_yours(members, format_id)


NEAR_STYLE = """
<style>
.tl-row { display:flex; align-items:center; gap:14px; flex-wrap:wrap; padding:10px 14px; margin:8px 0; border-radius:12px;
  background:rgba(255,255,255,.03); border:1px solid rgba(255,255,255,.08); }
.tl-mons { display:flex; gap:2px; }
.tl-mons span { position:relative; display:inline-grid; place-items:center; width:46px; height:46px; border-radius:50%; }
.tl-mons span.shared { background:radial-gradient(circle, rgba(0,212,255,.18), transparent 70%); }
.tl-mons span.extra { background:radial-gradient(circle, rgba(250,204,21,.22), transparent 70%); }
.tl-mons span.extra::after { content:"+"; position:absolute; right:2px; top:0; font-weight:900; font-size:.8rem; color:#facc15; }
.tl-mons img { width:42px; height:42px; object-fit:contain; }
.tl-meta { font-size:.8rem; color:#aab3c5; }
.tl-meta b { color:#fff; }
.tl-meta a { color:#7fe6ff; text-decoration:none; } .tl-meta a:hover { text-decoration:underline; }
.tl-k { margin:18px 0 2px; font:800 .68rem system-ui, sans-serif; letter-spacing:.12em; text-transform:uppercase; color:#8fa1bf; }
.tl-head { display:flex; align-items:center; gap:10px; padding-bottom:10px; border-bottom:1px solid rgba(255,255,255,.07); }
.tl-head img { width:44px; height:44px; object-fit:contain; filter:grayscale(.85); opacity:.55; }
.tl-hn { font-weight:800; color:#fff; font-size:.95rem; }
.tl-hs { font-size:.76rem; color:#8fa1bf; margin-top:1px; }
.tl-opt { display:flex; align-items:center; gap:10px; min-width:0; }
.tl-opt img { width:40px; height:40px; object-fit:contain; flex-shrink:0; filter:drop-shadow(0 2px 4px rgba(0,0,0,.5)); }
.tl-on { display:grid; gap:3px; min-width:0; }
.tl-on b { color:#e6edf7; font-size:.86rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.tl-on small { color:#8fa1bf; font-size:.7rem; }
.tl-bar { display:block; width:90px; height:4px; border-radius:999px; background:rgba(255,255,255,.08); overflow:hidden; }
.tl-bar i { display:block; height:100%; border-radius:999px; background:#22d3ee; }
</style>
"""


def _month(ts):
    import time
    return time.strftime("%b %Y", time.gmtime(ts)) if ts else ""


def _teams_like_yours(members, format_id):
    """The closest real ladder teams (engine/team_neighbors), with what they run where yours differs."""
    from metamatch.engine import team_neighbors
    near = team_neighbors.neighbors(members, format_id, k=20)
    if not near:
        return
    section_header("Real ladder teams", "Teams like yours")
    # Champions Ranked has no replays of its own: its teams come from Showdown's ladder for the same rules
    rows = []
    for r in near[:5]:
        mons = "".join(
            f'<span class="{"shared" if n in r["shared"] else "extra"}" title="{escape(n)}">'
            f'<img src="{escape(get_sprite(n) or "")}" alt="{escape(n)}"></span>' for n in r["team"])
        rating = f"<b>{r['rating']:,}</b> rated · " if r["rating"] else ""
        link = f'<a href="https://replay.pokemonshowdown.com/{escape(r["replays"][0])}" target="_blank" rel="noopener">Watch a game</a>'
        rows.append(f'<div class="tl-row"><div class="tl-mons">{mons}</div><div class="tl-meta">Shares '
                    f'<b>{len(r["shared"])} of {len(members)}</b> · {rating}{_month(r["time"])} · {link}</div></div>')
    subs = team_neighbors.substitutions(members, near)
    st.html(NEAR_STYLE + "".join(rows))
    drops = [(name, s) for name, s in sorted(subs.items(), key=lambda kv: -kv[1]["without"])
             if s["without"] >= 3 and s["instead"]][:3]
    if not drops:
        return
    from metamatch import team_edit
    team_data = st.session_state.get("analysis", {}).get("team") or {}
    known = _listed(format_id)
    st.html(NEAR_STYLE + '<div class="tl-k">What the closest teams run instead</div>')
    cols = st.columns(3)
    for i, (base_name, s) in enumerate(drops):
        # The neighbour search compares base species: swap out the member as the team has it (Charizard-Mega-Y)
        name = next((m for m in members if team_neighbors.base(m) == base_name), base_name)
        # Their names are base species (a preview never shows the Mega): swap in the forme the format lists
        options = [(y, n) for x, n in s["instead"] if (y := known(x))][:3]
        with cols[i], st.container(key=f"tl_card_{i}"):
            st.html(NEAR_STYLE + f'<div class="tl-head"><img src="{escape(get_sprite(name) or "")}" alt="">'
                    f'<div><div class="tl-hn">Instead of {escape(name)}</div><div class="tl-hs">{s["without"]} of the '
                    f'{len(near)} closest teams don&#39;t run it</div></div></div>')
            for j, (x, n) in enumerate(options):
                with st.container(horizontal=True, vertical_alignment="center", key=f"tl_opt_{i}_{j}"):
                    st.html(NEAR_STYLE + f'<div class="tl-opt"><img src="{escape(get_sprite(x) or "")}" alt="">'
                            f'<div class="tl-on"><b>{escape(x)}</b><span class="tl-bar"><i style="width:'
                            f'{n / s["without"] * 100:.0f}%"></i></span><small>on {n} of {s["without"]}</small></div></div>')
                    st.button("Swap", key=f"tl_swap_{i}_{j}", icon=":material/swap_horiz:", width="content",
                              help=f"Swap {name} for {x} and open the new team",
                              on_click=team_edit.swap, args=(team_data, name, x, format_id))


def _listed(format_id):
    from metamatch.engine import team_fill
    known = team_fill._known(format_id)
    return lambda n: team_fill._as_listed(n, format_id, known)
