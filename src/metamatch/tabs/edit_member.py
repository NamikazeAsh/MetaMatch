"""
The team card editor: a dialog that changes one member's set (species, item, ability, Tera, nature, spread,
moves), adds a member to a team with a free slot, or removes one. Options follow the format: Champions shows only
its own Pokémon, items and movepools, stat points instead of EVs, and no Tera.

Saving queues the new paste with team_edit.request_open, so it opens as its own team link (Back returns to the
team before) and, for a saved team, moves the saved name to the edited version.
"""
from html import escape

import streamlit as st

from metamatch import config, team_edit
from metamatch.engine.dex import BATTLE_ONLY, dex_for_format
from metamatch.engine.spread_lab import LABELS, NATURES, STATS, _budget
from metamatch.sprites import get_sprite

K = "ed_"   # keys of the editor's buttons and containers
OPENS = "ed_opens"   # how many times the editor has opened this session


def V():
    """Key prefix of the open editor's fields. Each open gets fresh keys, so nothing a previous editor left in the
    browser can leak into the next one."""
    return f"edv{st.session_state.get(OPENS, 0)}_"
TYPES = ["Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground", "Flying", "Psychic",
         "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel", "Fairy", "Stellar"]
NEUTRAL = ["Hardy", "Docile", "Serious", "Bashful", "Quirky"]
SHOWDOWN_EV_TOTAL = 510
CAP = 252   # the most one stat takes (Champions' own cap of 32 is set on the inputs)

CSS = """
<style>
.ed-head { display:flex; align-items:center; gap:14px; margin:-4px 0 4px; }
.ed-ped { width:64px; height:64px; border-radius:50%; flex-shrink:0; display:grid; place-items:center;
  background:radial-gradient(circle at 50% 60%, rgba(0,212,255,0.18), rgba(0,0,0,0.25) 70%);
  box-shadow:inset 0 -6px 12px rgba(0,0,0,0.35), 0 0 0 1px rgba(255,255,255,0.06); }
.ed-ped img { width:58px; height:58px; object-fit:contain; filter:drop-shadow(0 4px 6px rgba(0,0,0,0.5)); }
.ed-k { font-size:0.66rem; font-weight:800; letter-spacing:0.12em; text-transform:uppercase; color:#8a93a6; }
.ed-sh { display:flex; align-items:center; gap:10px; margin-top:4px; }
.ed-used { font-size:0.72rem; font-weight:800; padding:2px 10px; border-radius:999px; color:#7fe6ff;
  background:rgba(0,212,255,0.10); border:1px solid rgba(0,212,255,0.28); font-variant-numeric:tabular-nums; }
.ed-used.over { color:#ffb0b0; background:rgba(255,123,123,0.10); border-color:rgba(255,123,123,0.35); }
.ed-mega { display:inline-flex; align-items:center; gap:8px; font-size:0.78rem; font-weight:700; color:#e9ddff; padding:4px 12px 4px 6px;
  border-radius:999px; background:linear-gradient(90deg, rgba(154,140,255,0.20), rgba(154,140,255,0.06));
  border:1px solid rgba(154,140,255,0.35); }
.ed-mega img { width:24px; height:24px; object-fit:contain; }
.ed-mega b { color:#fff; }
.ed-warn { font-size:0.8rem; color:#ffd866; padding:6px 10px; border-radius:10px; background:rgba(255,216,102,0.08);
  border:1px solid rgba(255,216,102,0.22); }
/* Text buttons: Spread Lab and Remove */
div.st-key-ed_lab button, div.st-key-ed_remove button { border:none !important; background:transparent !important;
  box-shadow:none !important; padding:0 4px !important; min-height:0 !important; color:#7fe6ff !important; }
div.st-key-ed_lab button p { font-size:0.8rem !important; font-weight:700 !important; }
div.st-key-ed_remove button { color:#ff9b9b !important; }
div.st-key-ed_lab button:hover, div.st-key-ed_remove button:hover { color:#fff !important; }
div.st-key-ed_remove_yes button { border-color:rgba(255,123,123,0.5) !important; color:#ffb0b0 !important;
  background:rgba(255,123,123,0.10) !important; }
div.st-key-ed_save button { background:linear-gradient(135deg, #00d4ff, #00b3e6) !important; color:#07131c !important;
  border:none !important; font-weight:800 !important; box-shadow:0 6px 18px -6px rgba(0,212,255,0.7) !important; }
div.st-key-ed_save button p { color:#07131c !important; font-weight:800 !important; }
div.st-key-ed_save button:disabled { background:rgba(255,255,255,0.08) !important; color:#6b7385 !important; box-shadow:none !important; }
div.st-key-ed_save button:disabled p { color:#6b7385 !important; }
@media (max-width: 640px) { .st-key-ed_top [data-testid="stColumn"]:first-child { display:none; } }
</style>
"""


# --- Options for the format ---------------------------------------------------------------------------------------

def _usage(name, format_id):
    from metamatch.engine.sets import chaos_entry
    _, entry = chaos_entry(name, format_id)
    return entry or {}


def _base_name(name, dex):
    """A Mega or battle only forme's base species (teams list the base holding its stone)."""
    if name in BATTLE_ONLY:
        return BATTLE_ONLY[name]
    s = dex.species(name) if dex else None
    if s and "-Mega" in s["name"] and s.get("baseSpecies"):
        return s["baseSpecies"]
    return name


@st.cache_data(show_spinner=False, max_entries=8)
def species_options(format_id):
    """Every Pokémon the format allows, most used first: the format's roster (any Pokémon its ladder has used),
    and in Champions every Pokémon in its dex too. Megas fold into their base species."""
    from metamatch.auditor import format_roster
    dex = dex_for_format(format_id)
    names = [_base_name(n, dex) for n in format_roster(format_id)]
    if config.format_game(format_id) == "champions" and dex:
        names += sorted(n for n, d in dex.species_data.items()
                        if "-Mega" not in n and n not in BATTLE_ONLY and not d.get("battleOnly"))
    return list(dict.fromkeys(n for n in names if dex is None or dex.species(n)))


def _mega_ok(format_id):
    return config.format_game(format_id) == "champions" or "natdex" in format_id


def item_options(species, format_id):
    """Items, the ones this Pokémon's ladder sets hold most first. Mega Stones only for their own species, and
    only where Megas are allowed."""
    dex = dex_for_format(format_id)
    if not dex:
        return [""]
    sp = (dex.species(species) or {}).get("name", species)

    def fits(name):
        stones = dex.item_data[name].get("megaStone")
        return not stones or (_mega_ok(format_id) and sp in stones)
    used = [dex.item_name(i) for i, _ in sorted(_usage(species, format_id).get("Items", {}).items(), key=lambda kv: -kv[1])]
    used = [i for i in used if i and fits(i)]
    rest = sorted(n for n in dex.item_data if fits(n) and n not in used)
    return [""] + list(dict.fromkeys(used + rest))


def ability_options(species, format_id):
    dex = dex_for_format(format_id)
    s = dex.species(species) if dex else None
    abilities = (s or {}).get("abilities") or []
    return list(abilities.values()) if isinstance(abilities, dict) else list(abilities)


def move_options(species, format_id):
    """Moves it can learn in the format, its most used first, then A to Z."""
    from metamatch.engine.learnsets import learns
    dex = dex_for_format(format_id)
    if not dex:
        return []
    legal = {dex.move_name(m) for m in learns(species, format_id)} - {None}
    if not legal:
        legal = set(dex.move_data)
    used = [dex.move_name(m) for m, _ in sorted(_usage(species, format_id).get("Moves", {}).items(), key=lambda kv: -kv[1])]
    used = [m for m in used if m in legal]
    return list(dict.fromkeys(used + sorted(legal)))


def _mega_label(forme):
    """Raichu-Mega-Y -> Mega Raichu Y."""
    base, _, rest = forme.partition("-Mega")
    return " ".join(["Mega", base] + [x for x in rest.split("-") if x])


def nature_label(n):
    up_down = next(((u, d) for (u, d), name in NATURES.items() if name == n), None)
    return f"{n}  ↑{LABELS[up_down[0]]} ↓{LABELS[up_down[1]]}" if up_down else f"{n}  neutral"


NATURE_LIST = sorted(set(NATURES.values()) | set(NEUTRAL))


# --- State -------------------------------------------------------------------------------------------------------

def _fields_of(p, format_id):
    """The editor's fields from a parsed team member."""
    game = config.format_game(format_id)
    by_label = {v: k for k, v in LABELS.items()}
    spread = (p.get("SP") if game == "champions" else p.get("EVs")) or {}
    evs = {k: 0 for k in STATS}
    for label, v in spread.items():
        if label in by_label:
            evs[by_label[label]] = int(v)
    return {"species": p["Pokemon"], "item": p.get("Item") or "", "ability": p.get("Ability") or "",
            "tera": p.get("Tera Type") or "", "nature": p.get("Nature") or "Serious", "evs": evs,
            "moves": [m["name"] for m in p.get("Moves", [])][:4]}


def _usual_fields(species, format_id, taken_items):
    from metamatch.engine import builder
    s = builder.member_set(species, format_id, taken_items=taken_items)
    abilities = ability_options(species, format_id)
    if not s:
        return {"species": species, "item": "", "ability": abilities[0] if abilities else "", "tera": "",
                "nature": "Serious", "evs": {k: 0 for k in STATS}, "moves": []}
    ability = s.get("ability") if s.get("ability") in abilities else (abilities[0] if abilities else "")
    return {"species": species, "item": s.get("item") or "", "ability": ability, "tera": s.get("tera") or "",
            "nature": s.get("nature") or "Serious", "evs": {k: int(s["evs"].get(k, 0)) for k in STATS},
            "moves": list(s.get("moves") or [])[:4]}


def _seed(fields):
    st.session_state[V() + "species"] = fields["species"]
    st.session_state[V() + "item"] = fields["item"]
    st.session_state[V() + "ability"] = fields["ability"]
    st.session_state[V() + "tera"] = fields["tera"]
    st.session_state[V() + "nature"] = fields["nature"]
    for k in STATS:
        st.session_state[V() + "ev_" + k] = max(0, min(int(fields["evs"].get(k, 0)), CAP))
    moves = list(fields["moves"]) + [None] * 4
    for i in range(4):
        st.session_state[V() + f"move_{i}"] = moves[i]
    st.session_state[V() + "confirm"] = False


def _species_changed(format_id, taken_items):
    species = st.session_state.get(V() + "species")
    if species:
        _seed(_usual_fields(species, format_id, taken_items))


def _fields():
    return {"species": st.session_state.get(V() + "species"), "item": st.session_state.get(V() + "item") or "",
            "ability": st.session_state.get(V() + "ability") or "", "tera": st.session_state.get(V() + "tera") or "",
            "nature": st.session_state.get(V() + "nature") or "", "evs": {k: int(st.session_state.get(V() + "ev_" + k) or 0) for k in STATS},
            "moves": [st.session_state.get(V() + f"move_{i}") for i in range(4)]}


def _select(label, options, key, **kw):
    """A selectbox whose seeded value is always one of its options. Its value lives in Session State (seeded when
    the editor opens), so no default index is passed."""
    value = st.session_state.get(key)
    if value is not None and value not in options:
        options = [value] + list(options)
    return st.selectbox(label, options, key=key, **kw)


# --- The dialog ----------------------------------------------------------------------------------------------------

def open_editor(team, name, format_id, saved_name=None):
    """Opens the editor on `name` (None adds a new member). Call on the run a card's button was clicked."""
    for key in [k for k in st.session_state if str(k).startswith("edv")]:
        del st.session_state[key]
    st.session_state[OPENS] = st.session_state.get(OPENS, 0) + 1
    if name:
        p = next(p for p in team.values() if p["Pokemon"] == name)
        _seed(_fields_of(p, format_id))
        title = f"Edit {name}"
    else:
        _seed({"species": None, "item": "", "ability": "", "tera": "", "nature": "Serious",
               "evs": {k: 0 for k in STATS}, "moves": []})
        title = "Add a Pokémon"
    st.dialog(title, width="medium", icon=":material/edit:" if name else ":material/add:")(_body)(team, name, format_id, saved_name)


def _body(team, name, format_id, saved_name):
    game = config.format_game(format_id)
    champions = game == "champions"
    others = [p for p in team.values() if p["Pokemon"] != name]
    taken = {p.get("Item"): p["Pokemon"] for p in others if p.get("Item")}
    other_names = {p["Pokemon"] for p in others}
    st.html(CSS)

    species = st.session_state.get(V() + "species")
    sprite = escape(get_sprite(species) or "") if species else ""
    top = st.container(key=K + "top")
    c0, c1, c2 = top.columns([0.6, 2, 2], vertical_alignment="bottom")
    img = f'<img src="{sprite}" alt="">' if sprite else ""
    c0.html(f'<div class="ed-head"><div class="ed-ped">{img}</div></div>')
    with c1:
        options = [n for n in species_options(format_id) if n not in other_names]
        _select("Pokémon", options, V() + "species", placeholder="Pick a Pokémon",
                on_change=_species_changed, args=(format_id, list(taken)))
    species = st.session_state.get(V() + "species")
    if not species:
        st.write("")
        if st.button("Cancel", key=K + "cancel0"):
            st.rerun()
        return
    with c2:
        _select("Item", item_options(species, format_id), V() + "item",
                format_func=lambda i: "No item" if not i else (f"{i}  · held by {taken[i]}" if i in taken else i))

    dex = dex_for_format(format_id)
    cols = st.columns(2 if champions else 3)
    with cols[0]:
        _select("Ability", ability_options(species, format_id), V() + "ability")
    mega = dex.mega_forme(species, st.session_state.get(V() + "item")) if dex else None
    if not champions:
        with cols[1]:
            _select("Tera Type", [""] + TYPES, V() + "tera", format_func=lambda t: t or "None")
    with cols[-1]:
        _select("Nature", NATURE_LIST, V() + "nature", format_func=nature_label)
    if mega:
        mega_ability = (dex.species(mega) or {}).get("abilities") or []
        mega_ability = mega_ability[0] if isinstance(mega_ability, list) and mega_ability else ""
        st.html(f'<span class="ed-mega"><img src="{escape(get_sprite(mega) or "")}" alt=""><span>Mega Evolves into '
                f'<b>{escape(_mega_label(mega))}</b>' + (f" · {escape(mega_ability)}" if mega_ability else "") + "</span></span>")

    budget, cap = _budget(game)
    total_cap = budget if champions else SHOWDOWN_EV_TOTAL
    used = sum(int(st.session_state.get(V() + "ev_" + k) or 0) for k in STATS)
    unit = "stat points" if champions else "EVs"
    with st.container(horizontal=True, vertical_alignment="center", key=K + "spread_head"):
        st.html(f'<div class="ed-sh"><span class="ed-k">Spread</span>'
                f'<span class="ed-used{" over" if used > total_cap else ""}">{used} / {total_cap} {unit}</span></div>', width="content")
        st.space("stretch")
        if st.button("Tune in Spread Lab", icon=":material/tune:", type="tertiary", key=K + "lab"):
            st.session_state["lab_open"] = "spread-lab"
            st.session_state[f"sl_mon_{format_id}"] = name or species
            team_edit.request_page("oaks-lab")
            st.rerun()
    with st.container(horizontal=True, key=K + "spread", gap="small"):
        for k in STATS:
            st.session_state[V() + "ev_" + k] = min(int(st.session_state.get(V() + "ev_" + k) or 0), cap)
            st.number_input(LABELS[k], 0, cap, step=1 if champions else 4, key=V() + "ev_" + k, width=104)

    st.html('<div class="ed-sh"><span class="ed-k">Moves</span></div>')
    moves = move_options(species, format_id)
    m = st.columns(2)
    for i in range(4):
        with m[i % 2]:
            _select(f"Move {i + 1}", moves, V() + f"move_{i}", placeholder="Pick a move",
                    label_visibility="collapsed")

    fields = _fields()
    picked = [x for x in fields["moves"] if x]
    problems = []
    if used > total_cap:
        problems.append(f"The spread uses {used} {unit}; the most is {total_cap}.")
    if len(set(picked)) < len(picked):
        problems.append("The same move is picked twice.")
    if not picked:
        problems.append("Pick at least one move.")
    if config.item_clause(format_id) and fields["item"] in taken:
        problems.append(f"{taken[fields['item']]} already holds {fields['item']}, and each item can be held once.")
    if problems:
        st.html(f'<div class="ed-warn">{escape(" ".join(problems))}</div>')

    paste = st.session_state.get("pokemon_data")
    with st.container(horizontal=True, key=K + "actions"):
        if name and len(team) > 1:
            if st.session_state.get(V() + "confirm"):
                if st.button(f"Yes, remove {name}", icon=":material/delete:", key=K + "remove_yes"):
                    new = team_edit.remove_paste(paste, team, name)
                    team_edit.request_open(new, format_id, f"Removed {name}. Back returns to the team before.", saved_name,
                                           edit=True)
                    st.rerun()
            elif st.button("Remove", icon=":material/delete:", type="tertiary", key=K + "remove"):
                st.session_state[V() + "confirm"] = True
                st.rerun(scope="fragment")
        st.space("stretch")
        if st.button("Cancel", key=K + "cancel"):
            st.rerun()
        if st.button("Save", type="primary", icon=":material/check:", key=K + "save", disabled=bool(problems)):
            new = team_edit.member_paste(paste, team, name, fields, format_id)
            if not new:
                st.session_state[team_edit.TOAST] = "Couldn't apply that edit."
                st.rerun()
            what = f"{species} updated" if name == species else (f"Swapped {name} for {species}" if name else f"Added {species}")
            team_edit.request_open(new, format_id, f"{what}. Back returns to the team before.", saved_name, edit=True)
            st.rerun()
