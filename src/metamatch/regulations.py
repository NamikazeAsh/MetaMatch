"""
Pokemon Champions regulations (data/json/champions_regulations.json, kept by hand): which one is live, what it
added, which held items it allows and the closest legal swap for one it doesn't, and how its new Pokemon are doing
on the ranked ladder since it started (the weekly rank history in usage_history.json, within the regulation only).
"""
import json
from datetime import date
from functools import lru_cache

from metamatch import config

PATH = config.JSON_DIR / "champions_regulations.json"
FORMAT_ID = "championsranked"

# Type boosting items Champions has, for swapping a Plate, Gem, Memory, Drive or Incense of the same type
TYPE_BOOSTERS = {"Normal": "Silk Scarf", "Fire": "Charcoal", "Water": "Mystic Water", "Electric": "Magnet",
                 "Grass": "Miracle Seed", "Ice": "Never-Melt Ice", "Fighting": "Black Belt", "Poison": "Poison Barb",
                 "Ground": "Soft Sand", "Flying": "Sharp Beak", "Psychic": "Twisted Spoon", "Bug": "Silver Powder",
                 "Rock": "Hard Stone", "Ghost": "Spell Tag", "Dragon": "Dragon Fang", "Dark": "Black Glasses",
                 "Steel": "Metal Coat", "Fairy": "Fairy Feather"}
PLATES = {"Flame": "Fire", "Splash": "Water", "Zap": "Electric", "Meadow": "Grass", "Icicle": "Ice", "Fist": "Fighting",
          "Toxic": "Poison", "Earth": "Ground", "Sky": "Flying", "Mind": "Psychic", "Insect": "Bug", "Stone": "Rock",
          "Spooky": "Ghost", "Draco": "Dragon", "Dread": "Dark", "Iron": "Steel", "Pixie": "Fairy"}
DRIVES = {"Burn": "Fire", "Douse": "Water", "Shock": "Electric", "Chill": "Ice"}
INCENSES = {"Sea": "Water", "Wave": "Water", "Odd": "Psychic", "Rock": "Rock", "Rose": "Grass"}
# The closest item by what it does, best first; the first one the regulation allows is suggested
SWAPS = {
    "Heavy-Duty Boots": ["Leftovers"], "Black Sludge": ["Leftovers"], "Utility Umbrella": ["Leftovers"],
    "Safety Goggles": ["Leftovers"], "Protective Pads": ["Leftovers"], "Ability Shield": ["Leftovers"],
    "Covert Cloak": ["Lum Berry", "Leftovers"], "Eviolite": ["Leftovers"], "Float Stone": ["Leftovers"],
    "Clear Amulet": ["White Herb"], "Power Herb": ["White Herb"], "Booster Energy": ["Life Orb"],
    "Loaded Dice": ["Life Orb"], "Throat Spray": ["Life Orb"], "Punching Glove": ["Muscle Band"],
    "Blunder Policy": ["Wide Lens"], "Eject Pack": ["Eject Button"], "Room Service": ["Iron Ball"],
    "Lagging Tail": ["Iron Ball"], "Sticky Barb": ["Iron Ball"], "Grip Claw": ["Binding Band"],
    "Custap Berry": ["Quick Claw"], "Jaboca Berry": ["Rocky Helmet"], "Rowap Berry": ["Rocky Helmet"],
    "Absorb Bulb": ["Weakness Policy"], "Cell Battery": ["Weakness Policy"], "Luminous Moss": ["Weakness Policy"],
    "Snowball": ["Weakness Policy"], "Choice Band": ["Life Orb"], "Choice Specs": ["Life Orb"],
    "Assault Vest": ["Leftovers"], "Weakness Policy": ["Life Orb"], "Toxic Orb": ["Leftovers"],
    "Flame Orb": ["Leftovers"], "Mirror Herb": ["White Herb"], "Adrenaline Orb": ["White Herb"],
}
BERRY_FALLBACK = "Sitrus Berry"


@lru_cache(maxsize=1)
def _load(path=PATH):
    try:
        data = json.loads(path.read_text(encoding="utf-8")).get("regulations") or {}
    except (OSError, ValueError):
        return ()
    return tuple(sorted((dict(r, id=k) for k, r in data.items()), key=lambda r: r["start"]))


def all_regulations():
    return list(_load())


def current(today=None):
    """The regulation live on `today` (a date or 'YYYY-MM-DD'; today by default). Past the last end date, the newest
    one, so a late update to the file never blanks the feature. None without the file."""
    regs = _load()
    if not regs:
        return None
    day = str(today or date.today())
    live = [r for r in regs if r["start"] <= day < r["end"]]
    if live:
        return live[-1]
    started = [r for r in regs if r["start"] <= day]
    return started[-1] if started else None


def previous(reg):
    regs = _load()
    ids = [r["id"] for r in regs]
    i = ids.index(reg["id"]) if reg and reg["id"] in ids else -1
    return regs[i - 1] if i > 0 else None


def legal_items(reg=None):
    """The regulation's full held item list as a set, or None when it isn't recorded."""
    reg = reg or current()
    items = (reg or {}).get("legal_items")
    return set(items) if items else None


def closest_item(item, legal):
    """The legal item nearest to `item` in what it does, or None: a type booster for a Plate, Gem, Memory, Drive or
    Incense; a listed swap; another berry for a berry."""
    if not item or not legal:
        return None
    word = item.split(" ")[0]
    kind = item.split(" ")[-1]
    typ = (PLATES.get(word) if kind == "Plate" else DRIVES.get(word) if kind == "Drive"
           else INCENSES.get(word) if kind == "Incense" else word if kind in ("Gem", "Memory") else None)
    candidates = list(SWAPS.get(item, []))
    if typ in TYPE_BOOSTERS:
        candidates.insert(0, TYPE_BOOSTERS[typ])
        if kind == "Gem":
            candidates.insert(0, f"{typ} Gem")
    if kind == "Berry":
        candidates.append(BERRY_FALLBACK)
    return next((c for c in candidates if c in legal and c != item), None)


def item_problems(team, reg=None):
    """[(member, item, suggestion or None)] for every held item the regulation doesn't allow: a Champions team's
    illegal items, or an SV team's items that Champions lacks."""
    reg = reg or current()
    legal = legal_items(reg)
    if not legal:
        return []
    return [(p["Pokemon"], p["Item"], closest_item(p["Item"], legal)) for p in team.values()
            if p.get("Item") and p["Item"] not in legal]


def added(reg):
    """Every name the regulation brought: its new Pokemon and their Megas."""
    if not reg:
        return set()
    return set(reg.get("pokemon_added") or []) | {m["mega"] for m in reg.get("megas_added") or []}


def is_new(name, reg):
    """True for a Pokemon (or a forme of one) the regulation added."""
    if not reg or not name:
        return False
    names = added(reg)
    # A Mega counts with its base (Heatran-Mega with Heatran); Greninja-Bond is new, plain Greninja isn't
    return name in names or name.split("-Mega")[0] in names


def _weeks(format_id, reg):
    """[(date, {name: rank})] of the weekly rank history inside the regulation, oldest first."""
    from metamatch import meta_pulse
    weeks = meta_pulse.load_history().get(format_id, {})
    return [(d, {n: r for n, r in rows}) for d, rows in sorted(weeks.items()) if reg["start"] <= d < reg["end"]]


def ladder_arrivals(format_id=FORMAT_ID, reg=None, n=6):
    """The regulation's new Pokemon highest on the ladder now, best first: [{name, rank, since, change, start}].
    change is places climbed since its first week in the regulation (negative for a drop), None with one week."""
    reg = reg or current()
    if not reg:
        return []
    weeks = _weeks(format_id, reg)
    if not weeks:
        return []
    first_day, first = weeks[0]
    _, now = weeks[-1]
    names = added(reg)
    out = []
    for name, rank in sorted(now.items(), key=lambda kv: kv[1]):
        if name not in names:
            continue
        then = first.get(name)
        out.append({"name": name, "rank": rank, "since": then, "start": first_day,
                    "change": (then - rank) if then and len(weeks) > 1 else None})
    return out[:n]


def short_item(item):
    """How players say a set's item before its name: Choice Specs -> Specs. '' for items not said that way."""
    return {"Choice Specs": "Specs", "Choice Band": "Band", "Choice Scarf": "Scarf", "Assault Vest": "Vest",
            "Life Orb": "Life Orb", "Focus Sash": "Sash"}.get(item or "", "")


def team_note(team, format_id, rows, reg=None):
    """What the live regulation means for a team: the regulation's new Pokemon in the team's Threat Board (the top
    threats) that it answers worst, or None when none of them troubles it (every one has 3 answers or more).
    rows: Threat Board rows as dicts with 'name' and 'answers'."""
    if config.format_game(format_id) != "champions":
        return None
    reg = reg or current()
    if not reg:
        return None
    from metamatch import ingame
    members = {p.get("Pokemon") for p in team.values()} | {p.get("Forme") for p in team.values()}
    new = [r for r in rows or [] if is_new(r["name"], reg) and r["name"] not in members]
    if not new:
        return None
    ranked = sorted(new, key=lambda r: (len(r["answers"]), ingame.rank_of(r["name"], format_id) or 999))
    worst = ranked[0]
    if len(worst["answers"]) > 2:
        return None
    from metamatch.engine.sets import likely_set
    s = likely_set(worst["name"], format_id) or {}
    others = [{"name": r["name"], "rank": ingame.rank_of(r["name"], format_id), "answers": r["answers"]}
              for r in sorted(new, key=lambda r: ingame.rank_of(r["name"], format_id) or 999) if r is not worst]
    return {"reg": reg["name"], "name": worst["name"], "rank": ingame.rank_of(worst["name"], format_id),
            "item": s.get("item"), "answers": list(worst["answers"]), "others": others}
