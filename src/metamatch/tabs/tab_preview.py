"""Matchup Preview: your team against one specific opposing team, and which three to bring in Champions."""
import math
from html import escape

import streamlit as st

from metamatch import config
from metamatch.engine import preview as pv
from metamatch.tabs.tab_threats import STYLE, _cards, _grid
from metamatch.team import readTeam
from metamatch.sprites import get_sprite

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
    rows = "".join(
        f'<div class="pv-lk"><div class="pv-lk-k">{"Most likely" if i == 0 else "Or"}</div>'
        f'<div class="pv-trio">{_trio_sprites(trio)}</div><div class="pv-alt">{reason[0].upper() + reason[1:]}.</div></div>'
        for i, (trio, _, reason) in enumerate(likely[:2]))
    return (f'<div class="pv-them"><div class="sub">Their likely three</div>{rows}'
            '<div class="pv-alt">A guess from their six, so check team preview: on past games it names the three they '
            'bring in its top three about a third of the time.</div></div>')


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
    format_id = st.session_state.get("format_id") or config.DEFAULT_FORMAT
    has_team = bool(team)
    if team:
        format_id = config.team_format(team)
    mine_names = [p["Pokemon"] for p in (team or {}).values()]
    top, button = st.columns([4, 1], vertical_alignment="bottom")
    with top:
        st.caption(f"Using your open team ({config.format_info(format_id)['label']}). Paste the team you're facing."
                   if has_team else "Paste both teams, or try it with a sample first.")
    with button:
        st.button("Random matchup", key="pv_sample", width="stretch", icon=":material/casino:",
                  help="Fills both sides with real ladder teams so you can see how it works." if not has_team
                  else "Fills their side with a real ladder team.",
                  on_click=_random_both, args=(format_id, has_team, mine_names))
    left_in, right_in = st.columns(2) if not has_team else (None, st.container())
    if not has_team:
        with left_in:
            head, pick = st.columns([3, 1], vertical_alignment="bottom")
            head.markdown("**Your team**")
            pick.button("Random team", key="pv_rand_mine", icon=":material/casino:", type="tertiary", width="stretch",
                        help="A real ladder team in this format, each member on its usual set",
                        on_click=_random_mine, args=(format_id, _names_in(st.session_state.get(f"pv_theirs_{format_id}"))))
            mine_text = st.text_area("Your team", height=150, key="pv_mine", label_visibility="collapsed",
                                     placeholder="Paste your Showdown export, or open a team first and it's used here.")
        team = readTeam(mine_text, format_id)[0] if mine_text.strip() else None
    with right_in:
        head, pick = st.columns([3, 1], vertical_alignment="bottom")
        head.markdown("**Their team**")
        pick.button("Random team", key="pv_rand_theirs", icon=":material/casino:", type="tertiary", width="stretch",
                    help="A real ladder team in this format, as the six names team preview shows",
                    on_click=_random_theirs, args=(format_id, mine_names or _names_in(st.session_state.get("pv_mine"))))
        theirs = st.text_area("Their team", height=150 if not has_team else 90, key=f"pv_theirs_{format_id}",
                              label_visibility="collapsed",
                              placeholder=f"Paste their Showdown export, or just the six names from team preview, like: {EXAMPLE}")
    if not team or not theirs.strip():
        st.caption("Names alone work: each Pokémon gets its most common ladder set. A full paste is used exactly as written.")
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
        st.info("The damage calculator isn't available. Make sure Node is installed.")
        return
    members = [p["Pokemon"] for p in team.values()]
    stated = {s["name"] for s in sets if s.get("stated")}
    data = _as_rows(rows)
    sub = lambda r: "set from your paste" if r["name"] in stated else "on its most common set"
    st.markdown(BRING_STYLE + _vs_banner(members, [r["name"] for r in data]), unsafe_allow_html=True)

    answered = [r for r in data if r["answers"]]
    wins = {m: sum(1 for r in data if r["cells"].get(m, {}).get("verdict") == "win") for m in members}
    best = max(members, key=lambda m: wins[m])
    worst_row = min(data, key=lambda r: len(r["answers"]))
    c1, c2, c3 = st.columns(3)
    c1.metric("Their Pokémon you can beat", f"{len(answered)} of {len(data)}",
              help="Each has at least one member of your team that wins one on one.")
    c2.metric("Your best answer", best, help=f"Beats {wins[best]} of their {len(data)} one on one.")
    n_ans = len(worst_row["answers"])
    c3.metric("Hardest to handle", worst_row["name"],
              help="Nothing on your team beats it one on one." if not n_ans else f"Only {n_ans} answer{'s' if n_ans != 1 else ''} on your team.")
    st.markdown(STYLE + _grid(data, members, sub=sub), unsafe_allow_html=True)
    st.caption("Hover a cell to see how it plays out.")

    if pv.is_bring_three(format_id):
        from itertools import combinations
        from metamatch.engine import bring
        likely = _likely(format_id, [r["name"] for r in data])
        theirs = [r.name for r in rows]
        engines = bring._engines(team, format_id)
        board = bring.board(team, rows, format_id, engines=engines,
                            field_rows=bring.field_rows_for(team, sets, format_id, engines),
                            base_rows=bring.base_rows_for(team, sets, format_id, engines))
        res = bring.pick(board, theirs, format_id,
                         likely={frozenset(t): w for t, w, _ in likely} if likely else None)
        if res:
            trio = res["trio"]
            worst = min(pv.answered(rows, trio, t) for t in combinations(theirs, 3))
            against = ""
            if likely:
                top = likely[0][0]
                n = pv.answered(rows, trio, top)
                against = (f'<div class="sub">Against their likely three ({escape(", ".join(top))}), '
                           f'{"all 3" if n == 3 else f"{n} of 3"} have an answer here.</div>')
            alts = ", ".join(" / ".join(t) for t in res["alternatives"])
            notes = "".join(f'<span class="pv-warn">{escape(w)}</span>' for w in res["warnings"])
            bring_html = (f'<div class="pv-bring"><div class="sub">Bring these three</div>'
                          f'<div class="pv-trio">{_trio_sprites(trio, lead=res["lead"], mega=res.get("mega"))}</div>'
                          f'<div class="sub">Whatever three they bring, at least {worst} of them have an answer here.</div>'
                          f'{against}' + (f'<div class="pv-warns">{notes}</div>' if notes else "")
                          + (f'<div class="pv-alt">Close alternatives: {escape(alts)}</div>' if alts else "") + "</div>")
            panel = _likely_panel(likely) if likely else ""
            st.markdown(BRING_STYLE + (f'<div class="pv-duo">{panel}{bring_html}</div>' if panel else bring_html),
                        unsafe_allow_html=True)
    else:
        leads = _six_leads(team, data, format_id)
        if leads:
            st.markdown(BRING_STYLE + leads, unsafe_allow_html=True)

    names = [r["name"] for r in data]
    pick = st.pills("Look closer", names, default=names[0], key=f"pv_pick_{format_id}") or names[0]
    r = data[names.index(pick)]
    left, right = st.columns(2)
    with left:
        st.markdown(STYLE + f'<div class="tb-head">Answers to {escape(pick)} ({len(r["answers"])})</div>'
                    + _cards(r["answers"], pick, r, "win"), unsafe_allow_html=True)
    with right:
        st.markdown(STYLE + f'<div class="tb-head">Loses to {escape(pick)} ({len(r["losses"])})</div>'
                    + _cards(r["losses"], pick, r, "lose"), unsafe_allow_html=True)
    st.caption("One on one: switching, hazards, setup and Tera aren't counted. No win chances and no guesses about their picks.")
