"""Matchup Preview: your team against one specific opposing team, and which three to bring in Champions."""
import re
from html import escape

import streamlit as st

from metamatch import config
from metamatch.engine import preview as pv
from metamatch.tabs.tab_threats import STYLE, _grid
from metamatch.team import readTeam
from metamatch.sprites import get_sprite
from metamatch.engine.calc import CalcUnavailable

EXAMPLE = "Samurott-Hisui, Slowking-Galar, Dragapult, Golisopod-Mega, Aegislash, Rillaboom"
BRING_STYLE = """
<style>
.pv-vs { display: grid; grid-template-columns: 1fr auto 1fr; gap: 18px; align-items: center; padding: 16px 20px; margin: 6px 0 14px;
  border-radius: 16px; background: linear-gradient(90deg, rgba(34,211,238,.10), rgba(255,255,255,.02) 45%, rgba(255,255,255,.02) 55%, rgba(248,113,113,.10));
  border: 1px solid rgba(255,255,255,.08); }
.pv-side .lbl { font: 700 .72rem system-ui, sans-serif; letter-spacing: .14em; text-transform: uppercase; color: #22d3ee; margin-bottom: 6px; }
.pv-side.them .lbl { color: #f87171; text-align: right; }
.pv-mons { display: flex; flex-wrap: wrap; gap: 4px; }
.pv-side.them .pv-mons { justify-content: flex-end; }
.pv-mons img { width: 58px; height: 58px; object-fit: contain; filter: drop-shadow(0 2px 4px rgba(0,0,0,.5)); }
.pv-vsword { font: 900 1.6rem system-ui, sans-serif; letter-spacing: .06em; color: #e6edf7; opacity: .85; }
.pv-trio { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 10px; }
.pv-trio div { display: flex; flex-direction: column; align-items: center; gap: 2px; font-weight: 700; font-size: .9rem; }
.pv-trio img { width: 72px; height: 72px; object-fit: contain; }
.pv-bring { background: rgba(34,211,238,.06); border: 1px solid rgba(34,211,238,.35); border-radius: 14px; padding: 16px 18px; }
.pv-bring .big { font-weight: 800; font-size: 1.3rem; color: #e6edf7; }
.pv-bring .sub { color: #9fb0cc; margin-top: 4px; }
.pv-alt { color: #9fb0cc; font-size: .88rem; margin-top: 8px; }
.pv-leads { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 10px; }
.pv-lead { display: flex; gap: 12px; align-items: center; padding: 10px 12px; border-radius: 12px; background: rgba(255,255,255,.03);
  border: 1px solid rgba(255,255,255,.07); }
.pv-lead img { width: 64px; height: 64px; object-fit: contain; flex-shrink: 0; }
.pv-lead b { display: block; color: #fff; font-size: 1rem; margin-bottom: 3px; }
.pv-lead span { display: block; color: #c8d1e0; font-size: .84rem; line-height: 1.45; }
@media (max-width: 700px) { .pv-leads { grid-template-columns: minmax(0, 1fr); } }
.pv-trio div { position: relative; }
.pv-lead-b { position: absolute; top: -4px; left: 50%; transform: translateX(-50%); font: 800 .58rem system-ui, sans-serif;
  letter-spacing: .1em; text-transform: uppercase; padding: 2px 7px; border-radius: 999px; color: #04141a; background: #22d3ee;
  box-shadow: 0 0 10px rgba(34,211,238,.5); }
.pv-mega-b { position: absolute; bottom: 18px; right: -4px; font: 800 .56rem system-ui, sans-serif; letter-spacing: .08em;
  text-transform: uppercase; padding: 1px 6px; border-radius: 999px; color: #fff;
  background: linear-gradient(90deg, #a855f7, #ec4899); box-shadow: 0 0 10px rgba(236,72,153,.45); }
.pv-warns { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.pv-warn { font-size: .76rem; font-weight: 600; padding: 3px 10px; border-radius: 999px; color: #ffd27a;
  background: rgba(255,193,7,.08); border: 1px solid rgba(255,193,7,.35); }
.pv-duo { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr); gap: 14px; align-items: stretch; }
.pv-them { background: rgba(248,113,113,.06); border: 1px solid rgba(248,113,113,.32); border-radius: 14px; padding: 16px 18px; }
.pv-them .sub { color: #fca5a5; }
.pv-lk + .pv-lk { margin-top: 12px; padding-top: 10px; border-top: 1px dashed rgba(248,113,113,.22); }
.pv-lk-k { font: 800 .66rem system-ui, sans-serif; letter-spacing: .12em; text-transform: uppercase; color: #f87171; margin-top: 6px; }
.pv-them .pv-trio img { width: 60px; height: 60px; }
.pv-them .pv-trio { flex-wrap: nowrap; gap: 10px; }
.pv-them .pv-trio div { min-width: 0; font-size: .82rem; text-align: center; }
@media (max-width: 760px) { .pv-leads { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 10px; }
.pv-lead { display: flex; gap: 12px; align-items: center; padding: 10px 12px; border-radius: 12px; background: rgba(255,255,255,.03);
  border: 1px solid rgba(255,255,255,.07); }
.pv-lead img { width: 64px; height: 64px; object-fit: contain; flex-shrink: 0; }
.pv-lead b { display: block; color: #fff; font-size: 1rem; margin-bottom: 3px; }
.pv-lead span { display: block; color: #c8d1e0; font-size: .84rem; line-height: 1.45; }
@media (max-width: 700px) { .pv-leads { grid-template-columns: minmax(0, 1fr); } }
.pv-duo { grid-template-columns: minmax(0, 1fr); }
  .pv-them .pv-trio img { width: 50px; height: 50px; } .pv-them .pv-trio div { font-size: .74rem; } }
</style>
"""


def _as_rows(rows):
    return [{"name": r.name, "usage": r.usage, "answers": r.answers, "losses": r.losses, "cc": [],
             "cells": {m: {"verdict": c.verdict, "parts": c.parts} for m, c in r.cells.items()}} for r in rows]


CHAMPIONS_SAMPLE = """Garchomp @ Garchompite Z
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Earthquake
- Dragon Claw
- Stone Edge
- Swords Dance

Kingambit @ Black Glasses
Ability: Supreme Overlord
EVs: 32 HP / 32 Atk / 2 Def
Adamant Nature
- Sucker Punch
- Kowtow Cleave
- Iron Head
- Swords Dance

Corviknight @ Leftovers
Ability: Pressure
EVs: 32 HP / 32 Def / 2 SpD
Impish Nature
- Brave Bird
- Body Press
- Roost
- U-turn

Hatterene @ Life Orb
Ability: Magic Bounce
EVs: 32 HP / 32 SpA / 2 SpD
Modest Nature
- Dazzling Gleam
- Psychic
- Mystical Fire
- Trick Room

Rotom-Wash @ Sitrus Berry
Ability: Levitate
EVs: 32 HP / 32 Def / 2 SpA
Bold Nature
- Hydro Pump
- Volt Switch
- Will-O-Wisp
- Pain Split

Glimmora @ Focus Sash
Ability: Toxic Debris
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Power Gem
- Sludge Wave
- Stealth Rock
- Earth Power"""


def _sample_opponents(format_id, exclude):
    """The format's six most used Pokemon not on your team, as a team preview line."""
    from metamatch.engine.threat_board import top_threats
    return ", ".join(name for name, _ in top_threats(format_id, exclude=exclude, n=6))


def _load_sample(format_id, sample_team, has_team, mine_names):
    """Fills both boxes (or just theirs when a team is already open). Runs as a button callback, before the widgets."""
    champions = config.format_game(format_id) == "champions"
    if not has_team:
        mine = CHAMPIONS_SAMPLE if champions else (sample_team or "")
        st.session_state["pv_mine"] = mine
        mine_names = [block.split("@")[0].strip() for block in mine.split("\n\n") if block.strip()]
    st.session_state[f"pv_theirs_{format_id}"] = _sample_opponents(format_id, mine_names)


def _random_team(format_id, avoid=()):
    """Six names from a real ladder team in this format (data/json/ladder_teams.json, from public replays), or []."""
    import random
    from metamatch.engine import team_neighbors
    rows = (team_neighbors._corpus_file().get("formats") or {}).get(format_id) or []
    avoid = set(avoid)
    full = [r["team"] for r in rows if len(r.get("team") or []) == 6]
    pool = [t for t in full if not avoid & set(t)] or full
    return list(random.choice(pool)) if pool else []


def _random_mine(format_id, theirs=()):
    """'Random team' on your side: a real ladder team, each member on its usual set, as a Showdown paste."""
    from metamatch.engine import builder
    names = _random_team(format_id, theirs)
    paste = builder.team_paste(builder.team_sets([(n, None) for n in names], format_id), format_id)
    if paste:
        st.session_state["pv_mine"] = paste


def _random_theirs(format_id, mine=()):
    """'Random team' on their side: a real ladder team's six names, the way team preview shows them."""
    names = _random_team(format_id, mine) or [n.strip() for n in _sample_opponents(format_id, mine).split(",")]
    st.session_state[f"pv_theirs_{format_id}"] = ", ".join(names)


def _names_in(text):
    """The species names in a Showdown paste, one per block."""
    return [block.split("@")[0].split("(")[0].strip() for block in (text or "").split("\n\n") if block.strip()]


def _random_both(format_id, has_team, mine_names):
    """'Random matchup': both sides from real ladder teams (only theirs when a team is already open)."""
    if not has_team:
        _random_mine(format_id)
        mine_names = _names_in(st.session_state.get("pv_mine"))
    _random_theirs(format_id, mine_names)


def _trio_sprites(trio, lead=None, mega=None):
    """The three as sprites with names; the lead first, with a Lead badge, and a Mega badge on the one to evolve."""
    order = ([lead] if lead in trio else []) + [m for m in trio if m != lead]
    return "".join(f'<div class="{"lead" if m == lead else ""}"><img src="{escape(get_sprite(m) or "")}" alt="">'
                   + ('<span class="pv-lead-b">Lead</span>' if m == lead else "")
                   + ('<span class="pv-mega-b">Mega</span>' if m == mega else "") + f'{escape(m)}</div>' for m in order)


def _likely(format_id, names):
    """[(trio, weight, reason)] for the opponent's most likely three, when the format has trio data (Champions
    Ranked: cores from the game's teammate lists, and Showdown games under the same rules)."""
    from metamatch.engine import trios
    if not trios.ingame_cores(format_id, n=1):
        return []
    counts = trios.replay_games(format_id)
    _, lists = trios._lists(format_id)
    ranks = trios._ranks(format_id)
    out = []
    for trio, w in trios.likely_brought(names, format_id, n=20):
        key = frozenset(trios._species(x, format_id) for x in trio)
        core, _ = trios.core_strength(tuple(key), lists, ranks)
        games = counts.get(key, 0)
        bits = (["a core in the game&#39;s teammate data"] if core else []) + (
            [f"brought together in {games} Showdown game{'s' if games != 1 else ''} under the same rules"] if games else [])
        out.append((trio, w, ", ".join(bits) or "their most used three"))
    return out


def _likely_panel(likely):
    """Their two most likely trios, from team preview."""
    def chips(reason):
        out = []
        if "core" in reason:
            out.append('<span class="pv-chip">Common core</span>')
        m = re.search(r"in (\d+) Showdown game", reason)
        if m:
            out.append(f'<span class="pv-chip">Seen in {m.group(1)} game{"s" if m.group(1) != "1" else ""}</span>')
        return f'<div class="pv-chips">{"".join(out)}</div>' if out else ""
    rows = "".join(
        f'<div class="pv-lk"><div class="pv-lk-k">{"Most likely" if i == 0 else "Or"}</div>'
        f'<div class="pv-trio">{_trio_sprites(trio)}</div>{chips(reason)}</div>'
        for i, (trio, _, reason) in enumerate(likely[:2]))
    return f'<div class="pv-them"><div class="sub">Their likely three</div>{rows}</div>'


def _six_leads(team, data, format_id):
    """Six on six: the two members to lead with against this team (the Coach Guide's lead rules, counted against
    their six), and the lead their Pokemon open with most on the ladder."""
    from metamatch import meta_trends
    from metamatch.engine import guide
    try:
        members = guide.member_facts(team, format_id, data)
        mine = [m.name for m in members]
        rates = meta_trends.lead_rates(format_id, mine)
        leads = guide._leads(members, len(data), None, None, rates, against=f"their {len(data)}")
        theirs = meta_trends.lead_rates(format_id, [r["name"] for r in data])
    except CalcUnavailable:
        raise   # a passing calc outage: fail the whole section so nothing half done is cached
    except Exception as e:   # a bonus panel: never let it break the page
        print(f"Preview leads failed: {e}")
        return ""
    if not leads:
        return ""
    cards = "".join(f'<div class="pv-lead"><img src="{escape(get_sprite(x["name"]) or "")}" alt=""><div><b>{escape(x["name"])}</b>'
                    + "".join(f"<span>{escape(p)}</span>" for p in x["points"]) + "</div></div>" for x in leads)
    listed = [(n, r) for n, (r, ok) in theirs.items() if ok and r]
    usual = max(listed, key=lambda nr: nr[1], default=None)
    them = (f'<div class="pv-alt">On the ladder, {escape(usual[0])} leads {usual[1] * 100:.0f}% of the games it&#39;s in, '
            f'the most of their six.</div>' if usual else "")
    return f'<div class="pv-bring"><div class="sub">Lead with</div><div class="pv-leads">{cards}</div>{them}</div>'


def _vs_banner(mine, theirs):
    img = lambda names: "".join(f'<img src="{escape(get_sprite(n) or "")}" alt="{escape(n)}" title="{escape(n)}">' for n in names)
    return (f'<div class="pv-vs"><div class="pv-side"><div class="lbl">Your team</div><div class="pv-mons">{img(mine)}</div></div>'
            f'<div class="pv-vsword">VS</div>'
            f'<div class="pv-side them"><div class="lbl">Their team</div><div class="pv-mons">{img(theirs)}</div></div></div>')


def render(team=None, sample_team=None):
    st.html(BUTTON_STYLE)
    format_id = st.session_state.get("format_id") or config.DEFAULT_FORMAT
    has_team = bool(team)
    if team:
        format_id = config.team_format(team)
    mine_names = [p["Pokemon"] for p in (team or {}).values()]
    top, button = st.columns([4, 1], vertical_alignment="bottom")
    with top:
        if has_team:
            st.caption(f"Using your open team ({config.format_info(format_id)['label']})")
    with button:
        st.button("Random matchup", key="pv_sample", width="stretch", icon=":material/casino:",
                  help="Fills both sides with real ladder teams so you can see how it works." if not has_team
                  else "Fills their side with a real ladder team.",
                  on_click=_random_both, args=(format_id, has_team, mine_names))
    left_in, right_in = st.columns(2) if not has_team else (None, st.container())
    if not has_team:
        with left_in:
            with st.container(horizontal=True, vertical_alignment="center", gap="small", key="pv_head_mine"):
                st.html('<div class="pv-lbl">Your team</div>', width="content")
                st.button("Random team", key="pv_rand_mine", icon=":material/casino:", type="tertiary", width="content",
                          help="A random ladder team",
                          on_click=_random_mine, args=(format_id, _names_in(st.session_state.get(f"pv_theirs_{format_id}"))))
            mine_text = st.text_area("Your team", height=150, key="pv_mine", label_visibility="collapsed",
                                     placeholder="Paste your Showdown export, or open a team first and it's used here.")
        team = readTeam(mine_text, format_id)[0] if mine_text.strip() else None
    with right_in:
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="pv_head_theirs"):
            st.html('<div class="pv-lbl">Their team</div>', width="content")
            st.button("Random team", key="pv_rand_theirs", icon=":material/casino:", type="tertiary", width="content",
                      help="A random ladder team",
                      on_click=_random_theirs, args=(format_id, mine_names or _names_in(st.session_state.get("pv_mine"))))
        theirs = st.text_area("Their team", height=150 if not has_team else 90, key=f"pv_theirs_{format_id}",
                              label_visibility="collapsed",
                              placeholder=f"Paste their Showdown export, or just the six names from team preview, like: {EXAMPLE}")
    if not team or not theirs.strip():
        return

    sets, unknown = pv.opponent_sets(theirs, format_id)
    if unknown:
        st.warning("No usage data for " + ", ".join(unknown) + " in this format, so they're left out.")
    if not sets:
        st.info("Couldn't find any Pokémon in that paste.")
        return
    with st.spinner("Running every matchup..."):
        rows = pv.preview(team, sets, format_id)
    if not rows:
        from metamatch.engine import calc
        st.info("The damage calculator isn't available: " + (calc.why_unavailable() or "it returned no results") + ".")
        return
    members = [p["Pokemon"] for p in team.values()]
    stated = {s["name"] for s in sets if s.get("stated")}
    data = _as_rows(rows)
    sub = lambda r: "set from your paste" if r["name"] in stated else "on its most common set"
    st.markdown(BRING_STYLE + _vs_banner(members, [r["name"] for r in data]), unsafe_allow_html=True)

    # Champions Ranked: which three to bring comes first, the matchup details after
    if pv.is_bring_three(format_id):
        from itertools import combinations
        from metamatch.engine import bring
        from metamatch.tabs import sim_panel
        simulated = sim_panel.render(team, sets, format_id)
        likely = _likely(format_id, [r["name"] for r in data])
        theirs = [r.name for r in rows]
        engines = bring._engines(team, format_id)
        board = bring.board(team, rows, format_id, engines=engines,
                            field_rows=bring.field_rows_for(team, sets, format_id, engines),
                            base_rows=bring.base_rows_for(team, sets, format_id, engines))
        res = bring.pick(board, theirs, format_id,
                         likely={frozenset(t): w for t, w, _ in likely} if likely else None)
        if res and not simulated:
            trio = res["trio"]
            worst = min(pv.answered(rows, trio, t) for t in combinations(theirs, 3))
            chips = [f'<span class="pv-chip good">Answers {worst} of any three</span>']
            if likely:
                n = pv.answered(rows, trio, likely[0][0])
                chips.append(f'<span class="pv-chip{" good" if n == 3 else ""}">{n} of 3 vs their likely three</span>')
            notes = "".join(f'<span class="pv-warn">{escape(w)}</span>' for w in res["warnings"])
            alts = "".join(f'<span class="pv-alt-t" title="{escape(" / ".join(t))}">'
                           + "".join(f'<img src="{escape(get_sprite(m) or "")}" alt="{escape(m)}">' for m in t) + "</span>"
                           for t in res["alternatives"])
            bring_html = (f'<div class="pv-bring"><div class="sub">Bring these three</div>'
                          f'<div class="pv-trio">{_trio_sprites(trio, lead=res["lead"], mega=res.get("mega"))}</div>'
                          f'<div class="pv-chips">{"".join(chips)}</div>' + (f'<div class="pv-warns">{notes}</div>' if notes else "")
                          + (f'<div class="pv-alts"><span class="pv-lk-k">Also good</span>{alts}</div>' if alts else "") + "</div>")
            panel = _likely_panel(likely) if likely else ""
            st.markdown(BRING_STYLE + (f'<div class="pv-duo">{panel}{bring_html}</div>' if panel else bring_html),
                        unsafe_allow_html=True)

    st.html(BRING_STYLE + LOOK_STYLE + _stat_cards(data, members))
    st.markdown(STYLE + _grid(data, members, sub=sub), unsafe_allow_html=True)

    if not pv.is_bring_three(format_id):
        leads = _six_leads(team, data, format_id)
        if leads:
            st.markdown(BRING_STYLE + leads, unsafe_allow_html=True)

    names = [r["name"] for r in data]
    st.html(LOOK_STYLE + '<div class="lc-h">Look closer</div>')
    pick_key = f"pv_look_{format_id}"
    pick = st.session_state.get(pick_key)
    if pick not in names:
        pick = names[0]
    # Sprites as the picker: one button each, its sprite as the background, the picked one ringed
    css = "".join(f'.st-key-lc_p_{i} button {{ background-image: url("{escape(get_sprite(n) or "")}") !important; }}'
                  for i, n in enumerate(names))
    i_pick = names.index(pick)
    css += (f'.st-key-lc_p_{i_pick} button {{ border: 2px solid #22d3ee !important; background-color: rgba(34,211,238,.12) !important;'
            ' box-shadow: 0 0 16px rgba(34,211,238,.35); }')
    st.html(f"<style>{css}</style>")
    with st.container(horizontal=True, key="lc_pick"):
        for i, n in enumerate(names):
            st.button(n, key=f"lc_p_{i}", help=n, on_click=st.session_state.__setitem__, args=(pick_key, n))
    r = data[names.index(pick)]
    st.html(LOOK_STYLE + _look_closer(r, members, sub(r)))


def _stat_cards(data, members):
    """Three cards over the grid: how many of their six you answer, your best answer, their hardest Pokemon."""
    answered = [r for r in data if r["answers"]]
    wins = {m: sum(1 for r in data if r["cells"].get(m, {}).get("verdict") == "win") for m in members}
    best = max(members, key=lambda m: wins[m])
    worst = min(data, key=lambda r: len(r["answers"]))
    n = len(worst["answers"])
    img = lambda name, cls="": f'<img class="{cls}" src="{escape(get_sprite(name) or "")}" alt="{escape(name)}" title="{escape(name)}">'
    six = "".join(img(r["name"], "" if r["answers"] else "off") for r in data)
    return ('<div class="pv-stats">'
            f'<div class="pv-stat"><div class="k">You can beat</div><div class="v">{len(answered)}<span> of {len(data)}</span></div>'
            f'<div class="six">{six}</div></div>'
            f'<div class="pv-stat row">{img(best, "big")}<div><div class="k">Best answer</div><div class="nm">{escape(best)}</div>'
            f'<span class="pv-chip good">Beats {wins[best]} of {len(data)}</span></div></div>'
            f'<div class="pv-stat row bad">{img(worst["name"], "big")}<div><div class="k">Hardest to handle</div>'
            f'<div class="nm">{escape(worst["name"])}</div>'
            f'<span class="pv-chip bad">{"No answer" if not n else f"{n} answer" + ("s" if n != 1 else "")}</span></div></div>'
            '</div>')


HIT_RE = re.compile(r"^(.*?)\s+([\d.]+) to ([\d.]+)%$")


def _hit(text, ko):
    """'Magma Storm 174.5 to 207.7%' -> move name, rounded range, KO tag."""
    m = HIT_RE.match(text or "")
    move, rng = (m.group(1), f"{float(m.group(2)):.0f} to {float(m.group(3)):.0f}%") if m else (text or "", "")
    tag = f'<b>{escape(ko)}</b>' if ko else ""
    return f'<span class="v"><span class="mv">{escape(move)}</span>{tag}</span><span class="pc">{escape(rng)}</span>'


def _look_closer(r, members, note):
    """One of their Pokemon against each of your six: who beats it first, then even, then who loses, as tiles."""
    order = {"win": 0, "even": 1, "lose": 2}
    mine = sorted((m for m in members if r["cells"].get(m)), key=lambda m: order.get(r["cells"][m]["verdict"], 1))
    label = {"win": "Wins", "even": "Even", "lose": "Loses"}
    tiles = []
    for m in mine:
        c = r["cells"][m]
        p = c["parts"]
        fast = p["speed"].startswith("Faster")
        prio = (f'<div class="lc-s"><span class="k">First</span><span class="v wide">{escape(p["priority"])}</span></div>'
                if p.get("priority") else "")
        tiles.append(
            f'<div class="lc-t {c["verdict"]}"><div class="lc-top"><img src="{escape(get_sprite(m) or "")}" alt="">'
            f'<div class="nm">{escape(m)}</div><span class="lc-v">{label.get(c["verdict"], "")}</span></div>'
            f'<div class="lc-s"><span class="k">Speed</span><span class="v wide{" good" if fast else ""}">{escape(p["speed"])}</span></div>'
            f'{prio}<div class="lc-s"><span class="k">Hits</span>{_hit(p["dealt"], p.get("dealt_ko"))}</div>'
            f'<div class="lc-s"><span class="k">Takes</span>{_hit(p["taken"], p.get("taken_ko"))}</div></div>')
    wins = sum(1 for m in mine if r["cells"][m]["verdict"] == "win")
    loses = sum(1 for m in mine if r["cells"][m]["verdict"] == "lose")
    head = (f'<div class="lc-focus"><img src="{escape(get_sprite(r["name"]) or "")}" alt=""><div><div class="nm">{escape(r["name"])}</div>'
            f'<div class="note">{escape(note)}</div></div><div class="lc-sum"><span class="pv-chip good">{wins} beat it</span>'
            f'<span class="pv-chip bad">{loses} lose</span></div></div>')
    return head + f'<div class="lc-grid">{"".join(tiles)}</div>'


BUTTON_STYLE = """<style>
.st-key-pv_sample button, [class*="st-key-pv_rand_"] button { min-height: 36px !important; height: 36px; padding: 0 18px !important;
  border-radius: 999px !important; border: none !important;
  background: linear-gradient(120deg, #22d3ee 0%, #6366f1 60%, #a855f7 100%) !important;
  box-shadow: 0 4px 18px rgba(99,102,241,.35), 0 0 0 1px rgba(255,255,255,.08) inset; transition: transform .15s, box-shadow .15s, filter .15s; }
.st-key-pv_sample button p, [class*="st-key-pv_rand_"] button p { color: #fff !important; font-weight: 800 !important; font-size: .86rem !important;
  text-shadow: 0 1px 2px rgba(0,0,0,.25); }
.st-key-pv_sample button [data-testid="stIconMaterial"], [class*="st-key-pv_rand_"] button [data-testid="stIconMaterial"] { color: #fff !important; }
.st-key-pv_sample button:hover, [class*="st-key-pv_rand_"] button:hover { transform: translateY(-1px); filter: brightness(1.1);
  box-shadow: 0 6px 24px rgba(168,85,247,.45), 0 0 0 1px rgba(255,255,255,.14) inset; }
[class*="st-key-pv_rand_"] button { width: 30px !important; min-width: 30px; height: 30px; min-height: 30px !important; padding: 0 !important;
  border-radius: 50% !important; justify-content: center; }
[class*="st-key-pv_rand_"] button { position: relative; }
[class*="st-key-pv_rand_"] button [data-testid="stMarkdownContainer"] { display: none !important; }
[class*="st-key-pv_rand_"] button [data-testid="stIconMaterial"] { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
  margin: 0 !important; font-size: 1.05rem !important; line-height: 1; }
[class*="st-key-pv_head_"] { align-items: center !important; }
.pv-lbl { font-size: 1rem; font-weight: 700; color: #e6edf7; line-height: 30px; height: 30px; }
.st-key-lc_pick { gap: 8px !important; flex-wrap: wrap; margin: 2px 0 4px; }
[class*="st-key-lc_p_"] button { width: 62px !important; height: 62px; min-height: 62px !important; padding: 0 !important; border-radius: 16px !important;
  background-color: #1a2030 !important; border: 1px solid #2a3142 !important; background-repeat: no-repeat !important;
  background-position: center !important; background-size: 50px !important; transition: transform .15s, border-color .15s, box-shadow .15s; }
[class*="st-key-lc_p_"] button p { font-size: 0 !important; }
[class*="st-key-lc_p_"] button:hover { transform: translateY(-2px); border-color: rgba(34,211,238,.5) !important; }
@media (max-width: 640px) {
  .st-key-lc_pick { gap: 6px !important; }
  [class*="st-key-lc_p_"] button { width: 52px !important; height: 52px; min-height: 52px !important; background-size: 42px !important; }
}
</style>"""


LOOK_STYLE = """
<style>
.pv-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.pv-chip { display: inline-flex; align-items: center; font-size: .74rem; font-weight: 600; padding: 3px 10px; border-radius: 999px;
  color: #c9d4e6; background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.1); white-space: nowrap; }
.pv-chip.good { color: #a7f3d0; background: rgba(52,211,153,.08); border-color: rgba(52,211,153,.32); }
.pv-chip.bad { color: #fecaca; background: rgba(248,113,113,.08); border-color: rgba(248,113,113,.32); }
.pv-alts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 12px; }
.pv-alts .pv-lk-k { margin: 0 4px 0 0; color: #9fb0cc; }
.pv-alt-t { display: inline-flex; padding: 2px 8px; border-radius: 999px; background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.08); }
.pv-alt-t img { width: 30px; height: 30px; object-fit: contain; margin: 0 -2px; }
.pv-duo { margin-bottom: 18px; }

.pv-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 18px 0 14px; }
.pv-stat { background: #1a2030; border: 1px solid #2a3142; border-radius: 16px; padding: 14px 16px;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.04); }
.pv-stat.row { display: flex; align-items: center; gap: 14px; }
.pv-stat .k { font-size: .7rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; color: #94a3b8; }
.pv-stat .v { font-size: 2rem; font-weight: 900; color: #f3f6fb; line-height: 1.15; }
.pv-stat .v span { font-size: 1rem; font-weight: 700; color: #94a3b8; }
.pv-stat .nm { font-size: 1.2rem; font-weight: 800; color: #f3f6fb; margin: 2px 0 6px; }
.pv-stat img.big { width: 68px; height: 68px; object-fit: contain; flex-shrink: 0; filter: drop-shadow(0 3px 5px rgba(0,0,0,.5)); }
.pv-stat .six { display: flex; gap: 2px; margin-top: 4px; }
.pv-stat .six img { width: 34px; height: 34px; object-fit: contain; }
.pv-stat .six img.off { opacity: .35; filter: grayscale(1); }
.lc-h { font-size: 1.1rem; font-weight: 800; color: #f3f6fb; margin: 18px 0 2px; }
.lc-focus { display: flex; align-items: center; gap: 14px; padding: 12px 16px; margin: 4px 0 12px; border-radius: 16px;
  background: rgba(248,113,113,.05); border: 1px solid rgba(248,113,113,.22); }
.lc-focus img { width: 60px; height: 60px; object-fit: contain; }
.lc-focus .nm { font-size: 1.15rem; font-weight: 800; color: #f3f6fb; }
.lc-focus .note { font-size: .78rem; color: #94a3b8; }
.lc-sum { display: flex; gap: 6px; margin-left: auto; }
.lc-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
.lc-t { background: #1a2030; border: 1px solid #2a3142; border-radius: 16px; padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; }
.lc-t.win { border-color: rgba(52,211,153,.35); } .lc-t.lose { border-color: rgba(248,113,113,.35); }
.lc-top { display: flex; align-items: center; gap: 10px; margin-bottom: 2px; }
.lc-top img { width: 46px; height: 46px; object-fit: contain; }
.lc-top .nm { flex: 1; min-width: 0; font-weight: 800; color: #f3f6fb; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lc-v { white-space: nowrap; flex-shrink: 0; font-size: .64rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; padding: 2px 8px; border-radius: 999px;
  color: #c9d4e6; background: rgba(255,255,255,.06); }
.lc-t.win .lc-v { color: #04140d; background: #34d399; } .lc-t.lose .lc-v { color: #1a0505; background: #f87171; }
.lc-s { display: grid; grid-template-columns: 46px minmax(0, 1fr) auto; align-items: baseline; gap: 8px; font-size: .8rem; }
.lc-s .v.wide { grid-column: 2 / 4; }
.lc-s .pc { color: #94a3b8; font-size: .72rem; white-space: nowrap; text-align: right; }
.lc-s .k { font-size: .62rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; color: #7f8aa0; }
.lc-s .v { color: #d3dbe8; display: flex; align-items: baseline; gap: 6px; min-width: 0; }
.lc-s .v .mv { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lc-s .v.wide { white-space: normal; }
.lc-s .v.good { color: #6ee7b7; }
.lc-s .v b { font-size: .68rem; font-weight: 800; padding: 1px 6px; border-radius: 6px; color: #f3f6fb; background: rgba(255,255,255,.08); }
@media (max-width: 760px) {
  .pv-stats { grid-template-columns: minmax(0, 1fr); }
  .lc-focus { flex-wrap: wrap; } .lc-sum { margin-left: 0; }
}
</style>
"""
