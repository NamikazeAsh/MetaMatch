"""
Champions Ranked: the actual game's ranked singles numbers, from its own Battle Data screens as published daily by
Pokemon Champions Battle Data (https://championsbattledata.com, repo Gheist23/pokemonbattledata).

The source gives, for each Pokemon on the ladder, its rank and the top ten moves, items, abilities, natures and stat
point spreads with their shares, its ten most common teammates in order, and a canonical set. It gives no usage share
(the game only ranks) and no teammate shares. This module turns it into the Smogon "chaos" shape the engine already
reads (data/stats/championsranked.json), with:
  * Mega Evolution split out the way Smogon files it: a Pokemon's Mega stone share becomes its own entry
    ("Garchomp-Mega-Z" holding Garchompite Z), so threats, sprites and the one Mega rule work unchanged
  * spreads as "Nature:hp/atk/def/spa/spd/spe" stat points, each paired with the nature that suits it
  * usage and teammate shares estimated from rank (estimate), for the maths only: the app shows the rank

Terms: free to use with credit (ATTRIBUTION); cache, don't archive, so only this week's and last week's snapshots
are kept. The project is unofficial and so is this app.
"""
import json
import math

from metamatch import config

SOURCE_URL = "https://raw.githubusercontent.com/Gheist23/pokemonbattledata/main/data/builder/meta-singles.json"
SITE_URL = "https://championsbattledata.com/"
# The source's daily snapshots, for the weekly rank history: index.json lists seasons and dates
HISTORY_BASE = "https://raw.githubusercontent.com/Gheist23/pokemonbattledata/main/data/meta/"
HISTORY_INDEX_URL = HISTORY_BASE + "index.json"


def history_url(season, day):
    """One day's full ranked singles snapshot ("M9", "09_12_2026")."""
    return f"{HISTORY_BASE}{season}/{day}/Singles.json"
ATTRIBUTION = "Battle data provided by Pokémon Champions Battle Data"
FORMAT_ID = "championsranked"
CURVES_PATH = config.JSON_DIR / "ingame_curves.json"
# Smogon's Showdown stats for the same official ruleset (Battle Stadium Singles), the closest real shape for how usage
# falls off with rank and how often a Pokemon's n-th teammate joins it
CURVE_STATS = "gen9championsbssregmc-1760"
STATS = ("hp", "atk", "def", "spa", "spd", "spe")
# Natures by the stat they raise and the one they lower
NATURES = {
    "Lonely": ("atk", "def"), "Brave": ("atk", "spe"), "Adamant": ("atk", "spa"), "Naughty": ("atk", "spd"),
    "Bold": ("def", "atk"), "Relaxed": ("def", "spe"), "Impish": ("def", "spa"), "Lax": ("def", "spd"),
    "Timid": ("spe", "atk"), "Hasty": ("spe", "def"), "Jolly": ("spe", "spa"), "Naive": ("spe", "spd"),
    "Modest": ("spa", "atk"), "Mild": ("spa", "def"), "Quiet": ("spa", "spe"), "Rash": ("spa", "spd"),
    "Calm": ("spd", "atk"), "Gentle": ("spd", "def"), "Sassy": ("spd", "spe"), "Careful": ("spd", "spa"),
}
FALLBACK_CURVES = {
    # Fitted from gen9championsbssregmc-1760, November 2026 (fit_curves); used until ingame_curves.json exists
    "usage_by_rank": [0.327, 0.303, 0.286, 0.268, 0.219, 0.2, 0.19, 0.174, 0.172, 0.163, 0.145, 0.14],
    "tail_ratio": 0.965,
    "teammate_share": [0.527, 0.396, 0.346, 0.304, 0.281, 0.216, 0.178, 0.167, 0.151, 0.134],
}


def to_id(text):
    return "".join(c for c in (text or "").lower() if c.isalnum())


# --- Estimates from rank -------------------------------------------------------------------------------------------

def fit_curves(chaos):
    """{usage_by_rank, tail_ratio, teammate_share} from a Smogon chaos file of the same ruleset: usage at each rank,
    the per rank decay past its end, and the median share of teams a Pokemon's n-th most common teammate is on."""
    data = chaos.get("data", chaos)
    usage = sorted((e.get("usage", 0) for e in data.values()), reverse=True)
    usage = [u for u in usage if u > 0]
    tail = usage[-40:]
    ratio = (tail[-1] / tail[0]) ** (1 / max(1, len(tail) - 1)) if len(tail) > 1 and tail[0] else 0.95
    by_position = [[] for _ in range(10)]
    for _, e in sorted(data.items(), key=lambda kv: -kv[1].get("usage", 0))[:60]:
        weight = sum((e.get("Abilities") or {}).values()) or 1
        mates = sorted((e.get("Teammates") or {}).values(), reverse=True)[:10]
        for j, count in enumerate(mates):
            by_position[j].append(count / weight)
    median = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0.0
    return {"usage_by_rank": [round(u, 5) for u in usage], "tail_ratio": round(ratio, 4),
            "teammate_share": [round(median(xs), 4) for xs in by_position], "source": CURVE_STATS}


def load_curves():
    try:
        return json.loads(CURVES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return FALLBACK_CURVES


def usage_for_rank(rank, curves=None):
    """Estimated share of teams for the Pokemon at `rank` (1 is the most used)."""
    curves = curves or load_curves()
    known = curves["usage_by_rank"]
    if rank <= len(known):
        return known[rank - 1]
    return known[-1] * curves["tail_ratio"] ** (rank - len(known))


def teammate_share(position, curves=None):
    """Estimated share of a Pokemon's teams that run its `position`-th most common teammate (1 is the most common)."""
    shares = (curves or load_curves())["teammate_share"]
    return shares[min(position, len(shares)) - 1]


# --- Names ----------------------------------------------------------------------------------------------------------

def showdown_name(name, dex):
    """The name the dex and calc know: the source already uses Showdown spellings ("Tatsugiri-Droopy"); Pokemon
    the dex files under a forme keep their plain name ("Aegislash"), as Smogon's stats use it. None when nothing matches."""
    species = dex.species(name)
    if species and "-" not in name and "-" in species["name"]:
        return name  # filed under a forme, but stats and team preview use the plain name, and the dex knows it
    for candidate in (name, f"{name}-Shield", name.replace(" ", "-")):
        species = dex.species(candidate)
        if species:
            return species["name"]
    return None


# --- Conversion -----------------------------------------------------------------------------------------------------

def _fits(nature, spread):
    """A nature suits a stat point spread when it raises a stat the spread invests in (or Speed on an uninvested
    spread), or is neutral, and never lowers one it invests in."""
    invested = {s for s, v in zip(STATS, spread) if v >= 8}
    up, down = NATURES.get(nature, (None, None))
    return up is None or (down not in invested and (up in invested or up == "spe" and not invested))


def nature_for(spread, natures, preferred=None):
    """The most common of the Pokemon's natures that suits a stat point spread. `preferred` wins when it fits."""
    if preferred and _fits(preferred, spread):
        return preferred
    for n, _ in natures:
        if _fits(n, spread):
            return n
    return natures[0][0] if natures else "Serious"


def pair_natures(spreads, natures, rounds=50):
    """{(nature, spread tuple): share}: the source lists spreads and natures apart, so each spread's share goes to
    the natures that suit it, fitted so both lists' shares hold as closely as they can (iterative proportional
    fitting). Jolly and Timid both suit a max Speed spread, and each keeps its own share instead of the commoner
    one taking every spread it fits."""
    spreads = [(tuple(sp), float(pct)) for pct, sp in spreads or []]
    natures = [(n, float(pct)) for n, pct in natures or []]
    if not spreads:
        return {}
    if not natures:
        return {("Serious", sp): pct for sp, pct in spreads}
    row_total = sum(p for _, p in spreads)
    col_scale = row_total / (sum(p for _, p in natures) or 1)
    cells = {}
    for sp, sp_pct in spreads:
        fit = [(n, n_pct) for n, n_pct in natures if _fits(n, sp)] or [natures[0]]
        for n, n_pct in fit:
            cells[(n, sp)] = sp_pct * n_pct
    target_row = {}
    for sp, pct in spreads:
        target_row[sp] = target_row.get(sp, 0) + pct
    target_col = {n: pct * col_scale for n, pct in natures}
    for _ in range(rounds):
        cols = {}
        for (n, sp), v in cells.items():
            cols[n] = cols.get(n, 0) + v
        cells = {(n, sp): v * min(4.0, target_col.get(n, cols[n]) / cols[n]) if cols[n] else v
                 for (n, sp), v in cells.items()}
        rows = {}
        for (n, sp), v in cells.items():
            rows[sp] = rows.get(sp, 0) + v
        cells = {(n, sp): v * target_row[sp] / rows[sp] if rows[sp] else v for (n, sp), v in cells.items()}
    return {k: v for k, v in cells.items() if v >= 0.05}


def _weights(pairs):
    """[[name, pct]] as {id: pct}."""
    out = {}
    for name, pct in pairs or []:
        key = to_id(name)
        out[key] = out.get(key, 0) + float(pct)
    return out


def convert(meta, dex, curves=None):
    """(chaos dict {"info", "data"}, unresolved names) from the source's meta-singles.json."""
    curves = curves or load_curves()
    data, unresolved = {}, []
    names = {}
    for p in meta.get("pokemon", []):
        resolved = showdown_name(p["name"], dex)
        if not resolved:
            unresolved.append(p["name"])
        else:
            names[p["name"]] = resolved
    for p in sorted(meta.get("pokemon", []), key=lambda x: x["position"]):
        name = names.get(p["name"])
        if not name:
            continue
        rank = p["position"]
        usage = usage_for_rank(rank, curves)
        canon = p.get("set") or {}
        spreads = {}
        for (nature, sp), pct in pair_natures(p.get("spreads"), p.get("natures")).items():
            key = f"{nature}:{'/'.join(str(v) for v in sp)}"
            spreads[key] = spreads.get(key, 0) + pct
        mates = {}
        for j, mate in enumerate(p.get("teammates") or [], 1):
            mate = names.get(mate) or showdown_name(mate, dex) or mate
            mates[mate] = teammate_share(j, curves) * 100
        entry = {
            "rank": rank, "usage": usage, "usage_estimated": True,
            "Abilities": _weights(p.get("abilities")), "Items": _weights(p.get("items")),
            "Moves": _weights(p.get("moves")), "Spreads": spreads, "Teammates": mates,
            "Tera Types": {"nothing": 100.0}, "Canonical Set": canon,
        }
        _split_megas(name, entry, dex, data)
    # The source names teammates by species: each points at the forme most of that species' sets use, so
    # Salamence (nearly always Mega) is Salamence-Mega and a 5% base Salamence entry gets none of its links
    formes = {}
    for key, e in data.items():
        formes.setdefault(e.get("mega_of") or key, []).append((e["usage"], key))
    for e in data.values():
        mates = {}
        for m, v in e["Teammates"].items():
            m = max(formes[m])[1] if m in formes else m
            mates[m] = max(mates.get(m, 0), v)
        e["Teammates"] = mates
    info = {"metagame": FORMAT_ID, "source": SITE_URL, "attribution": ATTRIBUTION, "format": meta.get("format"),
            "generatedAt": meta.get("generatedAt"), "pokemon": len(data), "curves": curves.get("source", "fallback")}
    return {"info": info, "data": data}, unresolved


def _split_megas(name, entry, dex, data):
    """Files the entry, and one entry per Mega stone it holds: the stone's share of the base's sets becomes the Mega's
    usage, holding that stone, with the Mega forme's ability. The base keeps its other items."""
    total = sum(entry["Abilities"].values()) or 100.0
    stones = {i: pct for i, pct in entry["Items"].items() if dex.mega_forme(name, i)}
    for stone, pct in stones.items():
        forme = dex.mega_forme(name, stone)
        species = dex.species(forme) or {}
        share = pct / total
        mega = dict(entry, usage=entry["usage"] * share, Items={stone: total},
                    Abilities={to_id((species.get("abilities") or [""])[0]): total} if species.get("abilities") else entry["Abilities"],
                    mega_of=name)
        data[forme] = mega
    if stones:
        rest = {i: pct for i, pct in entry["Items"].items() if i not in stones}
        left = 1 - sum(stones.values()) / total
        if left < 0.02 or not rest:
            return
        # The source's shares are of every set; the base keeps the sets without a stone
        entry = dict(entry, usage=entry["usage"] * left, Items={i: pct / left for i, pct in rest.items()})
    data[name] = entry


def display_name(name, format_id=FORMAT_ID):
    """The forme a species shows as now: history stores species names ("Latias"), this week's data may file most of
    its sets under the Mega. A name with no current entry comes back as is."""
    from metamatch.auditor import load_chaos_data
    data = load_chaos_data(format_id) or {}
    species = (data.get(name) or {}).get("mega_of") or name
    formes = [(e.get("usage", 0), k) for k, e in data.items() if k == species or e.get("mega_of") == species]
    return max(formes)[1] if formes else name


def rank_of(name, format_id=FORMAT_ID):
    """The game's own rank for a Pokemon (a Mega shares its base's), or None."""
    from metamatch.auditor import load_chaos_data
    entry = (load_chaos_data(format_id) or {}).get(name)
    return entry.get("rank") if entry else None


def snapshot_info(format_id=FORMAT_ID):
    """The converted file's info block (source, date, attribution), or {}."""
    path = config.STATS_DIR / (config.format_info(format_id)["stats"] + ".json")
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("info", {})
    except (OSError, ValueError):
        return {}


def snapshot_date(format_id=FORMAT_ID):
    """'Dec 9' for the snapshot the format answers from, or ''."""
    from datetime import datetime
    stamp = snapshot_info(format_id).get("generatedAt") or ""
    try:
        d = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return f"{d.strftime('%b')} {d.day}"

