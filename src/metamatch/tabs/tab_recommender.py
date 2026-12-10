"""Team Completer tab: the next team member chosen by the threats it answers and how well it pairs, not popularity."""
import json
from html import escape

import streamlit as st

from metamatch import config
from metamatch.usage_text import pair_phrase, ranked, share_phrase, usage_label
from metamatch.engine import completer
from metamatch.sprites import get_sprite
from metamatch.ui import section_header

STYLE = """
<style>
.tc-card { background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.08); border-radius: 12px; padding: 14px; min-height: 220px; }
.tc-card.dim { opacity: .55; }
.tc-head { display: flex; gap: 12px; align-items: center; }
.tc-head img { width: 64px; }
.tc-name { font-weight: 700; font-size: 1.1rem; }
.tc-sub { font-size: .8rem; color: #8fa1bf; }
.tc-line { font-size: .88rem; margin-top: 8px; }
.tc-chip { display: inline-block; font: 600 .74rem Inter, system-ui, sans-serif; letter-spacing: .1px; padding: 2px 8px; border-radius: 999px; margin: 6px 4px 0 0; }
.tc-chip.pair { background: rgba(52,211,153,.14); color: #34d399; }
.tc-chip.flat { background: rgba(148,163,184,.14); color: #9aa7bf; }
.tc-chip.role { background: rgba(250,204,21,.12); color: #facc15; }
.tc-bar { height: 7px; border-radius: 4px; background: rgba(255,255,255,.08); margin-top: 10px; overflow: hidden; }
.tc-bar i { display: block; height: 100%; background: #22d3ee; border-radius: 4px; }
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


def _coverage_line(covers, holes):
    """Why this pick, in one plain sentence about the team's weak spots."""
    if not holes:
        return ""
    if not covers:
        return "Doesn't beat any of your weak spots"
    worst = holes[0][0]
    if worst in covers:
        rest = [t for t in covers if t != worst]
        return f"Beats {worst}, your weakest matchup" + (f", and {_join(rest)}" if rest else "")
    return f"Beats {_join(covers)}, {'one' if len(covers) == 1 else len(covers)} of your weak spots"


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


def _card(c, holes, dim=False, current=None, format_id=None):
    sprite = get_sprite(c["name"]) or ""
    mine = '<span class="tc-chip role">Your current pick</span>' if c["name"] == current else ""
    line = _coverage_line(c["covers"], holes)
    count = _coverage_count(c["covers"], holes)
    share = (len(c["covers"]) / len(holes) * 100) if holes else 0
    roles = "".join(f'<span class="tc-chip role">{escape(ROLE_WORDS.get(r, r))}</span>' for r in c["roles"])
    bar = (f'<div class="tc-bar"><i style="width:{share:.0f}%"></i></div><div class="tc-sub">{escape(count)}</div>'
           if holes else "")
    return (f'<div class="tc-card{" dim" if dim else ""}"><div class="tc-head">'
            f'<img src="{escape(sprite)}" alt=""><div><div class="tc-name">{escape(c["name"])}</div>'
            f'<div class="tc-sub">{escape(share_phrase(format_id, c["name"], c["usage"]).capitalize())}</div></div></div>'
            + (f'<div class="tc-line">{escape(line)}</div>' if line else "")
            + f'<div>{mine}{_pair_chip(c, format_id)}{roles}</div>{bar}</div>')


def render(team_data: dict, pokemon_names: list):
    section_header("Your next teammate", "Team Completer")
    format_id = config.team_format(team_data)
    st.caption("Picks for your next teammate: Pokémon that beat the top threats your team struggles with, "
               "and that players actually pair with your team, not just the most popular ones.")

    members = [p["Pokemon"] for p in team_data.values()]
    team, weakest = dict(team_data), None
    if len(members) >= 6:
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

    cols = st.columns(3)
    for i, c in enumerate(picks):
        with cols[i % 3]:
            st.markdown(STYLE + _card(c, holes, current=weakest, format_id=format_id), unsafe_allow_html=True)
    if redundant:
        st.markdown("**Popular picks that don't fix anything here**")
        cols = st.columns(3)
        for i, c in enumerate(redundant):
            with cols[i % 3]:
                st.markdown(STYLE + _card(c, holes, dim=True, current=weakest, format_id=format_id), unsafe_allow_html=True)
    st.caption("\"Beats\" means it wins one on one on both Pokémon's most common sets, worked out by the damage calculator. "
               "Pairing comes from this month's ladder teams; hover a chip for the numbers.")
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
.tl-sub { font-size:.84rem; color:#d6dbe6; margin:6px 0; }
.tl-sub b { color:#fff; }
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
    where = ("public Showdown replays of Battle Stadium Singles, played under the game's ranked rules"
             if config.source(format_id) == "ingame" else "public Showdown replays")
    st.caption(f"The {len(near)} real ladder teams closest to yours, from {where}. Members you share "
               "are lit up, theirs you don't run are marked +. Each links to a game it played.")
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
    lines = []
    for name, s in sorted(subs.items(), key=lambda kv: -kv[1]["without"]):
        if s["without"] < 3 or not s["instead"]:
            continue
        runs = ", ".join(f"{escape(x)} ({n})" for x, n in s["instead"])
        lines.append(f'<div class="tl-sub"><b>{s["without"]} of {len(near)}</b> don&#39;t run {escape(name)}. '
                     f'Those teams run {runs}.</div>')
    st.html(NEAR_STYLE + "".join(rows) + "".join(lines[:3]))
