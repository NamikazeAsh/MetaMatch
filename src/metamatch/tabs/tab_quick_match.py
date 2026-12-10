"""Quick Match: partners for a core of up to 6 Pokemon from how often players really pair them in this format, and a
builder that fills in each member's set and sends the team to the analysis or to Showdown as a paste."""
from html import escape

import streamlit as st

from metamatch import config
from metamatch.engine.preview import is_bring_three as preview_brings_three
from metamatch.usage_text import rank_phrase, ranked, teammate_chip
from metamatch.engine import builder
from metamatch.engine.completer import core_partners
from metamatch.tabs.tab_recommender import STYLE as CARD_STYLE
from metamatch.sprites import get_sprite

QM_STYLE = """
<style>
.qm-card { background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.08); border-radius: 12px; padding: 12px;
  text-align: center; margin-bottom: 6px; position: relative; }
.qm-card:hover { z-index: 60; }
.qm-card img.sprite { width: 72px; height: 72px; object-fit: contain; }
.qm-card .tc-tip { text-align: left; }
.qm-trio-sprites { display: flex; justify-content: center; }
.qm-trio-sprites img.sprite { width: 60px; height: 60px; margin: 0 -7px; }
.qm-trio .qm-name { font-size: .9rem; line-height: 1.35; }
.qm-name { font-weight: 700; margin-top: 4px; }
.qm-share { font-size: .82rem; color: #c6d1e3; margin-top: 4px; }
/* The sets float over the page below the card on hover, so nothing around it moves */
.qm-sets { position: absolute; left: 10px; right: 10px; top: calc(100% - 10px); z-index: 60; text-align: left;
  background: #151a24; border: 1px solid rgba(0,212,255,.35); border-radius: 10px; padding: 4px 8px 8px;
  box-shadow: 0 12px 28px rgba(0,0,0,.55); opacity: 0; visibility: hidden; transform: translateY(-4px);
  transition: opacity .18s ease, transform .18s ease, visibility .18s; pointer-events: none; }
.qm-card:hover .qm-sets { opacity: 1; visibility: visible; transform: translateY(0); }
/* Streamlit's wrappers clip overflow and stack later rows on top; let the hovered card's box show over them */
div[data-testid="stElementContainer"]:has(.qm-card), div[data-testid="stMarkdown"]:has(.qm-card),
div[data-testid="stMarkdownContainer"]:has(.qm-card) { overflow: visible !important; }
div[data-testid="stHorizontalBlock"]:has(.qm-card:hover), div[data-testid="stColumn"]:has(.qm-card:hover),
div[data-testid="stElementContainer"]:has(.qm-card:hover) { position: relative; z-index: 60; }
.qm-set { background: rgba(255,255,255,.03); border-radius: 6px; padding: 6px 10px; margin-top: 6px; border-left: 3px solid #22d3ee; }
.qm-set b { display: block; font-size: .8rem; }
.qm-set span { font-size: .72rem; color: #aab4c6; }
</style>
"""


def _options(format_id):
    """The format's Pokemon, most used first, rarely used picks included (auditor.format_roster)."""
    from metamatch.auditor import format_roster
    return format_roster(format_id)


def _chip(r, format_id=None):
    if ranked(format_id):
        return _ranked_chip(r["name"], [m for m, _, _ in r["pairs"]], format_id)
    member, share, lift = r["pairs"][0]
    if lift >= 1.5:
        cls, text = "pair", f"Players often pair it with {escape(member)}"
    elif lift >= 1.15:
        cls, text = "pair", f"Sometimes paired with {escape(member)}"
    elif r["lift"] <= 0.8:
        cls, text = "flat", "Popular, but not with this core"
    else:
        cls, text = "flat", "Popular on every kind of team"
    rows = "".join(
        f'<div class="tc-trow"><span>On teams with {escape(m)}</span><b>{s * 100:.1f}%</b>'
        f'<em class="{"up" if l_ >= 1.15 else "down" if l_ <= 0.85 else ""}">{l_:.1f}x</em></div>' for m, s, l_ in r["pairs"][:3])
    tip = (f'<span class="tc-tip"><span class="tc-tt">How often {escape(r["name"])} shows up</span>{rows}'
           f'<div class="tc-trow all"><span>On all teams</span><b>{r["usage"]:.1f}%</b><em></em></div>'
           '<span class="tc-tfoot">From this month&#39;s ladder teams. 2.0x means twice as often as on an average team.</span></span>')
    return f'<span class="tc-chip {cls} tc-pop">{text}{tip}</span>'


def _ranked_chip(name, members, format_id):
    """A rank format's pairing chip: where it sits on the core's teammate lists in the game's data, with each
    member's position in the hover card; nothing when no member lists it."""
    chip = teammate_chip(format_id, name, members)
    if not chip:
        return ""
    cls, text, spots = chip
    rows = "".join(f'<div class="tc-trow"><span>On {escape(m)}&#39;s list</span><b>#{pos}</b><em></em></div>'
                   for m, pos in spots[:3])
    tip = (f'<span class="tc-tip"><span class="tc-tt">{escape(name)} as a teammate</span>{rows}'
           '<span class="tc-tfoot">Each Pokémon&#39;s ten most common teammates, in order, from the game&#39;s ranked '
           'Battle Data.</span></span>')
    return f'<span class="tc-chip {cls} tc-pop">{escape(text)}{tip}</span>'


def _sets_html(name, strat_data, label):
    sets = [(s, info) for s, info in (strat_data.get(name, {}).get("sets", {}) or {}).items() if f"({label})" in s][:3]
    if not sets:
        return ""
    out = []
    for set_name, info in sets:
        item = info.get("item", "")
        item = item[0] if isinstance(item, list) and item else item
        ability = info.get("ability", "")
        ability = ability[0] if isinstance(ability, list) and ability else ability
        detail = " · ".join(x for x in (item, ability) if x and x != "None")
        out.append(f'<div class="qm-set"><b>{escape(set_name.rsplit(" (", 1)[0])}</b><span>{escape(detail)}</span></div>')
    return '<div class="qm-sets">' + "".join(out) + "</div>"


PASTE_STYLE = """<style>
.qm-pp { margin: 0; }
.qm-pp button { width: 100%; height: 40px; border-radius: 8px; border: 1px solid #00d4ff; background: rgba(0,212,255,.1);
  color: #00d4ff; font-family: Inter, "Source Sans", sans-serif; font-size: 14px; font-weight: 400; cursor: pointer;
  transition: all .2s ease; }
.qm-pp button:hover { background: rgba(0,212,255,.2); box-shadow: 0 0 20px rgba(0,212,255,.4); }
</style>"""


def _remove(key, name):
    """The minus on a member's card: drops it from the picker before it redraws."""
    st.session_state[key] = [n for n in (st.session_state.get(key) or []) if n != name]


def _add(key, name):
    """'Add to team': runs before the core picker redraws, so it can change the picker's value."""
    picked = list(st.session_state.get(key) or [])
    if name not in picked and len(picked) < TEAM_SIZE:
        st.session_state[key] = picked + [name]


TEAM_SIZE = 6


def _species(name, format_id):
    """The species a Pokemon counts as under Species Clause: Sceptile-Mega and Rotom-Heat count as Sceptile and Rotom."""
    from metamatch.engine.team_fill import species
    return species(name, format_id)


def _fill_rest(key, format_id, style=None):
    """'Fill the rest': the open slots filled with what real ladder teams around the team run, each on a set.
    With a style, its missing pieces come first (the setter, then what it powers up)."""
    from metamatch.engine import team_fill
    core = list(st.session_state.get(key) or [])
    team, filled = team_fill.fill(core, format_id, style=style,
                                  has_set=lambda n: bool((builder.member_set(n, format_id) or {}).get("moves")))
    st.session_state[key] = team
    st.session_state[f"qm_filled_{format_id}"] = [*st.session_state.get(f"qm_filled_{format_id}", []), *filled]


# Style pills (engine/team_style.STYLES), drawn like Home's format picker; the picked one lights up in its own colour
STYLE_ROW_CSS = """<style>
.st-key-qm_style_row { gap: 14px; margin: 2px 0 6px; }
.st-key-qm_style_row [role="radiogroup"] { gap: 3px; padding: 4px; border-radius: 999px; flex-wrap: wrap;
  border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.03); }
.st-key-qm_style_row [role="radiogroup"] button { min-height: 36px; padding: 4px 13px; border: none !important;
  border-radius: 999px !important; background: transparent; box-shadow: none; transition: background .15s, box-shadow .15s; }
.st-key-qm_style_row [role="radiogroup"] button p { font-size: .9rem; font-weight: 600; color: #aab3c5; }
.st-key-qm_style_row [role="radiogroup"] button [data-testid="stIconMaterial"] { color: var(--pc, #7f8aa0); }
.st-key-qm_style_row [role="radiogroup"] button:hover { background: rgba(255,255,255,0.05); }
.st-key-qm_style_row [role="radiogroup"] button[aria-checked="true"] {
  background: color-mix(in srgb, var(--pc, #00d4ff) 20%, transparent);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--pc, #00d4ff) 70%, transparent),
              0 0 14px color-mix(in srgb, var(--pc, #00d4ff) 28%, transparent); }
.st-key-qm_style_row [role="radiogroup"] button[aria-checked="true"] p { color: #fff; }
@media (max-width: 640px) { .st-key-qm_style_row { flex-direction: column; align-items: stretch; }
  .st-key-qm_style_row [role="radiogroup"] { flex-wrap: nowrap; overflow-x: auto; border-radius: 14px; scrollbar-width: none; }
  .st-key-qm_style_row [role="radiogroup"] button { flex: none; } }
/* Building a style is the main action on its start screen: solid, like Analyze */
[class*="st-key-qm_build_style_"] button { background: #00d4ff !important; color: #04141a !important; border-color: #00d4ff !important; }
[class*="st-key-qm_build_style_"] button p { font-weight: 700; }
[class*="st-key-qm_build_style_"] button:hover { box-shadow: 0 0 20px rgba(0,212,255,.45) !important; }
/* Style cards end level, so their Add buttons line up */
.qm-card.qm-sc { min-height: 196px; }
/* Why a pick suits the style, the style's checklist, and its starter cards */
.qm-why { display: inline-flex; align-items: center; gap: 5px; margin-top: 6px; padding: 3px 9px; border-radius: 999px;
  font-size: .76rem; font-weight: 600; line-height: 1.3; text-align: left;
  color: color-mix(in srgb, var(--sc) 40%, #fff); background: color-mix(in srgb, var(--sc) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--sc) 45%, transparent); }
.qm-strip { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; padding: 11px 14px; border-radius: 14px;
  margin: 4px 0 12px; background: linear-gradient(90deg, color-mix(in srgb, var(--sc) 18%, transparent), rgba(255,255,255,.02));
  border: 1px solid color-mix(in srgb, var(--sc) 35%, transparent); }
.qm-strip .st-name { font-weight: 900; font-size: 1.15rem; letter-spacing: -.3px; color: color-mix(in srgb, var(--sc) 35%, #fff); }
.qm-ck { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; font-size: .8rem;
  font-weight: 600; white-space: nowrap; }
.qm-ck.ok { color: #8ff0b4; background: rgba(46,204,113,.1); border: 1px solid rgba(46,204,113,.4); }
.qm-ck.no { color: #ffd27a; background: rgba(255,193,7,.08); border: 1px solid rgba(255,193,7,.4); }
.qm-ck.opt { color: #aab3c5; background: rgba(255,255,255,.03); border: 1px dashed rgba(255,255,255,.18); }
.qm-start { padding: 16px 18px 6px; border-radius: 18px; margin: 4px 0 10px;
  background: radial-gradient(circle at 0 0, color-mix(in srgb, var(--sc) 16%, transparent), transparent 42%), rgba(255,255,255,.015);
  border: 1px solid rgba(255,255,255,.08); }
.qm-start h3 { margin: 0; font-size: 1.3rem; font-weight: 800; letter-spacing: -.2px; }
.qm-start p { margin: 4px 0 0; color: #c9d1de; font-size: .95rem; max-width: 92ch; }
.qm-start p.qm-how { color: #8b95a8; font-size: .86rem; }
.qm-badge { position: absolute; top: 10px; left: 10px; font-size: .62rem; font-weight: 800; letter-spacing: .5px;
  text-transform: uppercase; padding: 2px 8px; border-radius: 999px; color: #fff;
  background: color-mix(in srgb, var(--sc) 45%, #0e1117); border: 1px solid color-mix(in srgb, var(--sc) 80%, transparent); }
</style>"""


def _style_key(format_id):
    return f"qm_style_{format_id}"


def _style(format_id):
    """The style picked in the pills, or None for Any."""
    from metamatch.engine import team_style
    value = st.session_state.get(_style_key(format_id))
    return value if value in team_style.STYLES else None


def _style_pills(format_id):
    from metamatch.engine import team_style as ts
    options = ["any", *ts.STYLES]
    lit = "".join(f'.st-key-qm_style_row [role="radiogroup"] button:nth-child({i + 1}) {{ --pc: {ts.color(k)}; }}'
                  for i, k in enumerate(options) if k != "any")
    st.html(STYLE_ROW_CSS + f"<style>{lit}</style>")
    st.session_state.setdefault(_style_key(format_id), "any")
    with st.container(horizontal=True, vertical_alignment="center", key="qm_style_row"):
        st.markdown("**Style**", width="content")
        st.segmented_control(
            "Style", options, key=_style_key(format_id), label_visibility="collapsed", width="content",
            format_func=lambda k: ":material/apps: Any" if k == "any" else f":material/{ts.STYLES[k].icon}: {ts.STYLES[k].label}")


def _style_reason(name, format_id, style):
    """The why chip for a team member under the picked style ('Swift Swim doubles its Speed in rain'), or ''."""
    if not style:
        return ""
    from metamatch.engine import team_style as ts
    text = ts.reason(name, style, format_id)
    return f'<div style="--sc:{ts.color(style)}">{_why(text)}</div>' if text else ""


def _pair_line(r, core_word, format_id):
    """How often teams with the core run a partner: a share on Smogon's ladder, where it sits among the core
    member's teammates in the game's ranked data."""
    if ranked(format_id):
        # The game's ladder ranks without shares: the partner's own rank, and its chip says how it pairs
        return escape(rank_phrase(format_id, r["name"]).capitalize())
    return f'On {r["share"] * 100:.0f}% of teams with {core_word}'


def _why(text):
    return f'<span class="qm-why">{escape(text)}</span>' if text else ""


def _checklist(core, format_id, style):
    """The style's requirements as chips: green when met, amber when a required piece is missing, dashed when optional."""
    from metamatch.engine import team_style as ts
    chips = []
    for c in ts.checklist(core, style, format_id):
        r = c["req"]
        cls = "ok" if c["met"] else "no" if r.required else "opt"
        icon = "✓" if c["met"] else "!" if r.required else "○"
        if c["met"]:
            text = f"{r.label}: {c['have'][0]}" if r.count == 1 else f"{r.label} ({len(c['have'])})"
        else:
            text = f"{r.label} {len(c['have'])} of {r.count}"
        chips.append(f'<span class="qm-ck {cls}" title="{escape(", ".join(c["have"]))}">{icon} {escape(text)}</span>')
    # Members that work against the style: a rival weather setter, a fast Pokemon on Trick Room
    label = ts.STYLES[style].avoid[0].label if ts.STYLES[style].avoid else ""
    for name, why in ts.clashes(core, style, format_id):
        chips.append(f'<span class="qm-ck no" title="{escape(why)}">! {escape(label)}: {escape(name)}</span>')
    st.html(STYLE_ROW_CSS + f'<div class="qm-strip" style="--sc:{ts.color(style)}">'
            f'<span class="st-name">{escape(ts.STYLES[style].label)}</span>{"".join(chips)}</div>')


def _card(name, format_id, key, body, badge="", styled=False):
    sprite = escape(get_sprite(name) or "")
    st.markdown(CARD_STYLE + QM_STYLE + f'<div class="qm-card{" qm-sc" if styled else ""}">{badge}<img class="sprite" src="{sprite}" alt="">'
                f'<div class="qm-name">{escape(name)}</div>{body}</div>', unsafe_allow_html=True)
    st.button("Add to team", key=f"qm_add_{format_id}_{name}", icon=":material/add:", width="stretch",
              on_click=_add, args=(key, name))


def _starters(format_id, key, style):
    """An empty team with a style picked: what its real teams start from (the setter first), and one click to
    build all six."""
    from metamatch.engine import team_style as ts
    word = ts.word(style)
    cards = ts.starters(style, format_id)
    if not cards:
        st.caption(f"No {ts.STYLES[style].label} teams on record in this format yet.")
        return
    # What the style is, then how to start one
    how = ("Start from a setter below, then Fill the rest builds around it." if any(c["setter"] for c in cards) else
           f"Start from one of the Pokémon real {word} teams run most, then Fill the rest builds around it.")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.html(STYLE_ROW_CSS + f'<div class="qm-start" style="--sc:{ts.color(style)}"><h3>Start a {escape(word)} team</h3>'
                f'<p>{escape(ts.STYLES[style].blurb)}</p><p class="qm-how">{escape(how)}</p></div>')
        st.button(f"Build a {word} team", type="primary", icon=":material/auto_awesome:", key=f"qm_build_style_{format_id}",
                  on_click=_fill_rest, args=(key, format_id, style))
    st.html(f'<style>.qm-card {{ --sc: {ts.color(style)}; }}</style>')
    for i in range(0, len(cards), 4):
        cols = st.columns(4)
        for col, c in zip(cols, cards[i:i + 4]):
            with col:
                badge = '<span class="qm-badge">Setter</span>' if c["setter"] else ""
                share = f'<div class="qm-share">On {c["share"] * 100:.0f}% of real {escape(word)} teams</div>' if c["share"] else ""
                _card(c["name"], format_id, key, f'<div>{_why(c["reason"])}</div>{share}', badge, styled=True)


def _add_trio(key, trio):
    """'Add trio': the three join the team (Species Clause and the six cap kept), before the picker redraws."""
    picked = list(st.session_state.get(key) or [])
    for name in trio:
        if name not in picked and len(picked) < TEAM_SIZE:
            picked.append(name)
    st.session_state[key] = picked


def _trio_starters(format_id, key):
    """An empty team on a bring 3 format with trio data: its popular trios to start from, one click each."""
    from metamatch.engine import trios
    picks = trios.popular_trios(format_id, n=4)
    if not picks:
        return False
    st.html(STYLE_ROW_CSS + '<div class="qm-start" style="--sc:#00d4ff"><h3>Start from a popular trio</h3>'
            '<p>You bring 3 of your 6. These three show up together most in the game&#39;s ranked teammate data'
            + (" and on Showdown&#39;s ladder for the same rules" if any(t["games"] for t in picks) else "")
            + '.</p><p class="qm-how">Add one, then Fill the rest builds the other three around it.</p></div>')
    cols = st.columns(4)
    for col, t in zip(cols, picks):
        with col:
            sprites = "".join(f'<img class="sprite" src="{escape(get_sprite(n) or "")}" alt="">' for n in t["trio"])
            chip = ('<span class="tc-chip pair">Core in the game&#39;s data</span>' if t["core_rank"] else "")
            games = (f'<div class="qm-share">Together in {t["games"]} Showdown games</div>' if t["games"] else "")
            st.markdown(CARD_STYLE + QM_STYLE +
                        f'<div class="qm-card qm-sc qm-trio"><div class="qm-trio-sprites">{sprites}</div>'
                        f'<div class="qm-name">{escape(" · ".join(t["trio"]))}</div>{games}<div>{chip}</div></div>',
                        unsafe_allow_html=True)
            st.button("Add trio", key=f"qm_trio_{format_id}_{'_'.join(t['trio'])}", icon=":material/group_add:",
                      width="stretch", on_click=_add_trio, args=(key, t["trio"]))
    return True


def _partners(core, format_id, key, strat_data, label, style=None):
    # The pairing ranking, reordered by what the closest real ladder teams run (engine/team_neighbors.reorder). With a
    # style, what supplies its missing pieces leads, and the order follows that style's real teams (team_fill.style_partners)
    from metamatch.engine import team_neighbors
    taken = {_species(n, format_id) for n in core}
    pairing = {p["name"]: p for p in core_partners(core, format_id, n=60)}
    if style:
        from metamatch.engine import team_fill, team_style as ts
        names = team_fill.style_partners(core, format_id, style, n=16)
        shares = dict(ts.roster(style, format_id))
        word = ts.word(style)
        st.html(f'<style>.qm-card {{ --sc: {ts.color(style)}; }}</style>')
    else:
        names = [p["name"] for p in team_neighbors.reorder(core, format_id, list(pairing.values())[:30])]
    names = [n for n in names if _species(n, format_id) not in taken][:16]
    if not names:
        st.caption("No ladder data pairs with this core yet.")
        return
    st.markdown(f"**Best partners for a {word} team**" if style else "**Best partners for your core**")
    core_word = "your core" if len(core) > 1 else escape(core[0])
    for i in range(0, len(names), 4):
        cols = st.columns(4)
        for col, name in zip(cols, names[i:i + 4]):
            with col:
                r = pairing.get(name)
                if style:
                    from metamatch.engine import team_style as ts
                    why = _why(ts.reason(name, style, format_id))
                    share = (f'On {shares[name] * 100:.0f}% of real {escape(word)} teams' if shares.get(name)
                             else _pair_line(r, core_word, format_id) if r else "")
                    body = f'<div class="qm-share">{share}</div><div>{why}</div>'
                else:
                    body = (f'<div class="qm-share">{_pair_line(r, core_word, format_id)}</div>'
                            f'<div>{_chip(r, format_id)}</div>')
                _card(name, format_id, key, body + _sets_html(name, strat_data, label), styled=bool(style))


@st.dialog("Export for Showdown", width="medium")
def _export(paste):
    """The team as Showdown text, with the copy button in the corner of the box."""
    st.caption("Copy it, then in Showdown's teambuilder pick New team and Import from text. Spreads and moves are the "
               "most common on this month's ladder, so tweak them there.")
    st.code(paste, language=None)


SLOT_STYLE = """<style>
/* Each team member is a card like the team banner's, with its set dropdown inside */
[class*="st-key-qm_slot_"] { border-radius: 18px; padding: 14px 14px 12px; min-height: 252px; gap: 10px;
  background: radial-gradient(circle at 12% 22%, var(--tc33, rgba(0,212,255,.15)), transparent 46%),
              linear-gradient(145deg, #1c2232, #141924);
  border: 1px solid rgba(255,255,255,0.06);
  box-shadow: 10px 10px 24px rgba(0,0,0,0.45), -6px -6px 16px rgba(255,255,255,0.025), inset 1px 1px 0 rgba(255,255,255,0.05); }
.qm-tile { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 12px; }
.qm-tile .bn-ped { width: 76px; height: 76px; }
.qm-tile .bn-ped > img { width: 68px; height: 68px; }
.qm-tile .bn-item { width: 30px; height: 30px; } .qm-tile .bn-item img { width: 22px; height: 22px; }
.qm-tile .bn-moves { grid-column: 1 / -1; padding-top: 2px; }
/* Open slots up to six */
.qm-empty { min-height: 252px; border-radius: 18px; border: 1.5px dashed rgba(0,212,255,.25); display: grid; place-items: center;
  text-align: center; color: #7f8aa0; font-size: .85rem; background: rgba(0,212,255,.02); }
.qm-empty-slim { min-height: 96px; }
.qm-empty b { display: block; font-size: 1.6rem; color: rgba(0,212,255,.55); font-weight: 400; line-height: 1; margin-bottom: 6px; }
/* The minus in a member card's corner removes it */
[class*="st-key-qm_slot_"] { position: relative; }
[class*="st-key-qm_rm_"] { position: absolute; top: 10px; right: 10px; width: auto !important; z-index: 5; }
[class*="st-key-qm_rm_"] button { width: 26px !important; height: 26px !important; min-width: 0 !important; min-height: 0 !important;
  padding: 0 !important; border-radius: 50% !important; display: grid !important; place-items: center;
  background: rgba(255,255,255,.05) !important; border: 1px solid rgba(255,255,255,.16) !important; color: #aab4c6 !important; }
[class*="st-key-qm_rm_"] button p { font-size: 18px !important; line-height: 1 !important; margin: 0 0 2px !important; font-weight: 600; }
[class*="st-key-qm_rm_"] button:hover { background: rgba(255,107,107,.15) !important; border-color: rgba(255,107,107,.6) !important;
  color: #ff8a8a !important; box-shadow: none !important; }
/* Members MetaMatch filled in */
.qm-sugg { display: inline-block; vertical-align: middle; margin-left: 8px; padding: 1px 8px; border-radius: 999px;
  font-size: .66rem; font-weight: 700; letter-spacing: .4px; text-transform: uppercase; color: #9cf1ff;
  background: rgba(0,212,255,.1); border: 1px solid rgba(0,212,255,.35); }
.st-key-qm_head { align-items: center; }
.st-key-qm_fill button { border-color: rgba(0,212,255,.6) !important; background: rgba(0,212,255,.08) !important;
  color: #bdefff !important; }
.st-key-qm_fill button:hover { background: rgba(0,212,255,.16) !important; box-shadow: 0 0 16px rgba(0,212,255,.3) !important; }
/* Analyze is the main action: solid, like Home's */
[class*="st-key-qm_analyze_"] button { background: #00d4ff !important; color: #04141a !important; border-color: #00d4ff !important; }
[class*="st-key-qm_analyze_"] button p { font-weight: 700; }
[class*="st-key-qm_analyze_"] button:hover { box-shadow: 0 0 20px rgba(0,212,255,.45) !important; }
</style>"""


def _types(name, dex):
    return ((dex.species(name) if dex else None) or {}).get("types") or ["Normal"]


def _tile(s, name, dex, type_map, suggested=False, why=""):
    """A member's card: sprite with its item, types and Tera, ability, and the four moves tinted by type. Members
    MetaMatch filled in carry a Suggested tag."""
    from metamatch.sprites import get_item_icon, get_tera_icon
    from metamatch.tabs.tab_banner import _ability_pill, _type_icon
    item_icon = get_item_icon(s.get("item"))
    item = (f'<span class="bn-ico bn-item" tabindex="0"><img src="{escape(item_icon)}" alt="">'
            f'<span class="bn-tip">{escape(s["item"])}</span></span>') if item_icon else ""
    tera_icon = get_tera_icon(s.get("tera")) if s.get("tera") else None
    tera = (f'<span class="bn-sep"></span><span class="bn-ico bn-tera" tabindex="0" '
            f'style="--c:{type_map.get(s["tera"], {}).get("color", "#777")}"><img src="{escape(tera_icon)}" alt="">'
            f'<span class="bn-tip">Tera {escape(s["tera"])}</span></span>') if tera_icon else ""
    moves = ""
    for m in s["moves"]:
        mtype = ((dex.move(m) if dex else None) or {}).get("type")
        moves += f'<span class="bn-mv" style="--mc:{type_map.get(mtype, {}).get("color", "#5a6375")}">{escape(m)}</span>'
    tag = ('<span class="qm-sugg" title="Filled in from real ladder teams with your picks">Suggested</span>'
           if suggested else "")
    return (f'<div class="qm-tile"><div class="bn-ped"><img src="{escape(get_sprite(name) or "")}" alt="">{item}</div>'
            f'<div class="bn-body"><div class="bn-nm">{escape(name)}{tag}</div>'
            f'<div class="bn-icons">{"".join(_type_icon(t, type_map) for t in _types(name, dex))}{tera}</div>'
            f'{_ability_pill(s.get("ability"))}{why}</div><div class="bn-moves">{moves}</div></div>')


def _fill_caption(core, filled, format_id, style):
    """What Fill the rest did, in a line: around the player's picks, or from nothing; with a style, whether it got
    every piece the style needs."""
    from metamatch.engine import team_style as ts
    picked = [n for n in core if n not in filled]
    swap = "Swap any of them out with the minus."
    word = ts.word(style) if style else None
    if not picked:
        start = (f"Built from scratch: what a {word} team needs first, then what real {word} teams run with it."
                 if style else "Built from scratch: the format's most used Pokémon, then what real teams run with it.")
        swap = "Swap any member out with the minus."
    else:
        who = " and ".join(", ".join(picked).rsplit(", ", 1))
        rest = f"The other {len(filled)} are" if len(filled) > 1 else "The last one is"
        them = "it" if len(picked) == 1 else "them"
        if style:
            start = f"You picked {who}. {rest} what a {word} team needs, then what real {word} teams run with {them}."
        else:
            start = f"You picked {who}. {rest} what real ladder teams with {them} run."
    if style and not ts.complete(core, style, format_id):
        start += f" Nothing left in this format completes the {word} pieces marked amber."
    return f"{start} {swap}"


def _team(core, format_id, strat_data, label, open_team_fn, type_map, key, style=None):
    """Each member's card with its set (the ladder's most common, or a Smogon set), open slots up to six, and where
    to take the team."""
    from metamatch.engine.dex import dex_for_format
    from metamatch.tabs.tab_banner import STYLE as BANNER_STYLE
    dex = dex_for_format(format_id)
    tints = "".join(f'.st-key-qm_slot_{i} {{ --tc33: {type_map.get(_types(n, dex)[0], {}).get("color", "#00d4ff")}40; }}'
                    for i, n in enumerate(core))
    st.html(BANNER_STYLE + SLOT_STYLE + f"<style>{tints}</style>")
    # A member removed and added back by hand is the player's pick, not a suggestion
    filled = [n for n in st.session_state.get(f"qm_filled_{format_id}", []) if n in core]
    st.session_state[f"qm_filled_{format_id}"] = filled
    with st.container(horizontal=True, key="qm_head"):
        st.markdown("**Your team**")
        if len(core) < TEAM_SIZE:
            st.space("stretch")
            st.button("Fill the rest", key="qm_fill", icon=":material/auto_awesome:",
                      help="Fills the open slots with what real ladder teams with your picks run"
                      + (", starting with what the style still needs" if style else ""),
                      on_click=_fill_rest, args=(key, format_id, style))
    if style:
        _checklist(core, format_id, style)
    if filled:
        st.caption(":material/auto_awesome: " + _fill_caption(core, filled, format_id, style))
    sets, missing = [], []
    # One open slot, not every empty one: five empty cards pushed the partner suggestions off the screen
    cells = min(TEAM_SIZE, len(core) + 1)
    left = TEAM_SIZE - len(core)
    for row in range(0, cells, 3):
        cols = st.columns(3)
        for i in range(row, row + 3):
            if i >= cells:
                continue
            with cols[i - row]:
                if i >= len(core):
                    # Slim when it starts a row on its own, card sized beside the members
                    slim = " qm-empty-slim" if i % 3 == 0 else ""
                    st.html(f'<div class="qm-empty{slim}"><div><b>+</b>{left} more to go<br>'
                            'Add one above, or pick from the partners below</div></div>')
                    continue
                name = core[i]
                options = [builder.LADDER] + builder.smogon_options(name, strat_data, label)
                with st.container(key=f"qm_slot_{i}"):
                    st.button("−", key=f"qm_rm_{format_id}_{name}", type="tertiary", on_click=_remove, args=(key, name))
                    tile = st.empty()
                    pick = builder.LADDER
                    if len(options) > 1:
                        pick = st.selectbox("Set", options, key=f"qm_set_{format_id}_{name}", label_visibility="collapsed",
                                            format_func=lambda o: o.rsplit(" (", 1)[0])
                    info = None if pick == builder.LADDER else strat_data[builder.paste_species(name)]["sets"][pick]
                    # Item clause (the game's own ranked rules): a later member whose usual item is taken holds its next one
                    s = builder.member_set(name, format_id, info, taken_items=[x.get("item") for x in sets])
                    if s:
                        sets.append(s)
                        if s.get("item_swapped_from"):
                            st.caption(f":material/swap_horiz: Holds {s['item']}: {s['item_swapped_from']} is taken, and "
                                       "ranked allows one of each item.")
                        tile.html(_tile(s, name, dex, type_map, suggested=name in filled,
                                        why=_style_reason(name, format_id, style)))
                        if s.get("all_ratings"):
                            # Rare at the top of the ladder: its usual set comes from players at every rating
                            st.caption(":material/explore: Rare pick: its set comes from players at all ratings.")
                    else:
                        missing.append(name)
                        tile.html(f'<div class="bn-nm">{escape(name)}</div>')
    if missing:
        st.caption(f"No set on record for {', '.join(missing)} this month, so it's left out of the paste. Add it in "
                   "Showdown and pick its moves there.")
    paste = builder.team_paste(sets, format_id)
    if not paste:
        return
    b1, b2, b3 = st.columns([2, 1, 1])
    analyze = b1.button("Analyze team", type="primary", icon=":material/insights:", width="stretch",
                        key=f"qm_analyze_{format_id}")
    if b2.button("Export for Showdown", icon=":material/content_copy:", width="stretch", key=f"qm_export_{format_id}"):
        _export(paste)
    # The browser posts the team to PokéPaste itself (as Showdown's own upload does) and opens the new link in a tab
    b3.html(PASTE_STYLE + '<form class="qm-pp" action="https://pokepast.es/create" method="post" target="_blank">'
            f'<input type="hidden" name="paste" value="{escape(paste)}">'
            # No title field: st.html's sanitizer strips name="title" (it clobbers a DOM property)
            '<input type="hidden" name="author" value="">'
            f'<input type="hidden" name="notes" value="{escape(label)} team built with MetaMatch: '
            'https://metamatch.streamlit.app">'
            '<button type="submit">Get a PokéPaste link</button></form>')
    if analyze:
        open_team_fn(paste, format_id)


def _one_per_species(key, format_id):
    """Keeps the first of each species when one pick adds several ("select all matches" on Sceptile adds its Mega)."""
    seen, kept = set(), []
    for name in st.session_state.get(key) or []:
        species = _species(name, format_id)
        if species not in seen:
            seen.add(species)
            kept.append(name)
    if len(kept) < len(st.session_state.get(key) or []):
        st.session_state[key] = kept
        st.toast("Species Clause: one of each Pokémon per team.", icon=":material/info:")


def take_pending(format_id, key):
    """Pokemon added from Move Search (tab_move_search._add) join the team before the picker draws, with the
    Smogon set they were found on picked. A team built from names on Home (qm_build_) replaces the team instead."""
    build = st.session_state.pop(f"qm_build_{format_id}", None)
    if build:
        st.session_state[key] = build["team"]
        st.session_state[f"qm_filled_{format_id}"] = build["filled"]
        st.session_state[f"qm_unknown_{format_id}"] = build["unknown"]
        # The style the team was built toward, or Any for a names only build, so the pills match the team
        st.session_state[_style_key(format_id)] = build.get("style") or "any"
    pending = st.session_state.pop(f"qm_pending_{format_id}", None)
    if not pending:
        return
    team = list(st.session_state.get(key) or [])
    for name, set_name in pending:
        if (name not in team and len(team) < TEAM_SIZE
                and _species(name, format_id) not in {_species(t, format_id) for t in team}):
            team.append(name)
            if set_name:
                st.session_state[f"qm_set_{format_id}_{name}"] = set_name
    st.session_state[key] = team


def render(get_strat_data_fn, open_team_fn, type_map):
    format_id = st.session_state.get("format_id") or config.DEFAULT_FORMAT
    label = config.format_info(format_id)["label"]
    key = f"quick_match_select_{format_id}"
    take_pending(format_id, key)
    _style_pills(format_id)
    style = _style(format_id)
    # Species Clause: once a Pokemon is on the team, its other formes and its Mega leave the list
    chosen = st.session_state.get(key) or []
    taken = {_species(n, format_id) for n in chosen}
    options = [n for n in _options(format_id) if n in chosen or _species(n, format_id) not in taken]
    from metamatch.engine.names import picker_label
    core = st.multiselect("Your team (up to 6)", options=options, max_selections=TEAM_SIZE,
                          placeholder="Search for a Pokémon...", key=key, on_change=_one_per_species,
                          args=(key, format_id), format_func=picker_label)
    unknown = st.session_state.pop(f"qm_unknown_{format_id}", None)
    if unknown:
        one = len(unknown) == 1
        st.caption(f":material/info: {', '.join(unknown)} {'has' if one else 'have'} no {label} record this month, "
                   f"so {'it is' if one else 'they are'} left out. Check the format picker on Home.")
    if not core:
        if style:
            _starters(format_id, key, style)
        elif preview_brings_three(format_id):
            _trio_starters(format_id, key)
        return
    strat_data = get_strat_data_fn()
    _team(core, format_id, strat_data, label, open_team_fn, type_map, key, style)
    st.markdown("---")
    if len(core) < TEAM_SIZE:
        _partners(core, format_id, key, strat_data, label, style)
    else:
        st.caption("Your team is full. Remove a member above to see partners again.")
