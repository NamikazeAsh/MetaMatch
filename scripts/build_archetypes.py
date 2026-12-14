"""
Builds data/json/archetypes.json: who plays rain, sun and sand, and which walls stall teams are built from, measured
from Smogon's teammate data, so "how do I play against rain" is answered with the user's own one on ones against the
real rain roster instead of general advice.

Rosters use the 1500 rated chaos file: at 1825 small archetypes come from a handful of players (Pelipper's weighted
sample was 118.6 at 1825 against 27,372 at 1500 in October 2026, and Hippowdon's 1825 partners were one copied team).
Snow, Trick Room, screens and Spikes stacking are left out: their rosters were not stable month to month.

Every format is built from its own 1500 rated file (Champions Ranked from Showdown's ladder for the same rules).

  python scripts/build_archetypes.py                              # downloads each format's 1500 chaos file
  python scripts/build_archetypes.py --file gen9ou <path>         # or reads a local copy for one format
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metamatch import config  # noqa: E402

OUT = config.DATA_DIR / "json" / "archetypes.json"
WEATHER = {"rain": ("drizzle", "Rain"), "sun": ("drought", "Sun"), "sand": ("sandstream", "Sand")}
RECOVERY = {"recover", "roost", "slackoff", "softboiled", "shoreup", "synthesis", "moonlight", "morningsun",
            "strengthsap", "wish", "milkdrink", "rest", "painsplit", "lifedew"}
# Walls that heal without a recovery move (Poison Heal with Protect), added by hand
EXTRA_WALLS = {"gen9ou": ["Gliscor"]}
MIN_SETTER_USAGE, MIN_LIFT, MIN_SHARE, PARTNERS = 0.004, 2.0, 0.08, 6
# Sand partners beyond Excadrill did not hold up across months, so sand needs a stronger link
MIN_LIFT_BY = {"sand": 3.0}


def weight(e):
    return sum(e.get("Abilities", {}).values()) or 1


def share(e, key, option):
    return e.get(key, {}).get(option, 0) / weight(e)


def lift(d, a, b):
    ea, eb = d.get(a), d.get(b)
    if not ea or not eb or not eb.get("usage"):
        return 0.0
    return (ea["Teammates"].get(b, 0) / weight(ea)) / eb["usage"]


def defensive(e):
    """Share of spreads with 100 or fewer EVs in both attacking stats."""
    total = low = 0
    for spread, count in e.get("Spreads", {}).items():
        evs = spread.split(":")[1].split("/")
        total += count
        low += count if int(evs[1]) <= 100 and int(evs[3]) <= 100 else 0
    return low / total if total else 0.0


def roster(d, setters, min_lift=MIN_LIFT, exclude=()):
    """Partners of the setters, usage weighted: (name, share of the setters' teams, lift). `exclude`: other weathers'
    setters, which bring 3 teams pair as a second mode rather than as partners."""
    total = sum(d[s]["usage"] for s in setters) or 1
    agg = {}
    for s in setters:
        w = d[s]["usage"] / total
        for b in d[s]["Teammates"]:
            if b in setters or b in exclude or b not in d:
                continue
            a = agg.setdefault(b, [0.0, 0.0])
            a[0] += w * d[s]["Teammates"][b] / weight(d[s])
            a[1] += w * lift(d, s, b)
    rows = [(b, round(p, 3), round(L, 1)) for b, (p, L) in agg.items() if L >= min_lift and p >= MIN_SHARE]
    return sorted(rows, key=lambda r: -r[1])[:PARTNERS]


def build(d, format_id):
    out = {}
    by_key = {key: sorted((n for n, e in d.items() if e["usage"] >= MIN_SETTER_USAGE and share(e, "Abilities", ability) >= 0.5),
                          key=lambda n: -d[n]["usage"]) for key, (ability, _) in WEATHER.items()}
    for key, (ability, weather) in WEATHER.items():
        setters = by_key[key]
        if setters:
            others = {n for k, v in by_key.items() if k != key for n in v}
            out[key] = {"weather": weather, "setters": [[s, round(d[s]["usage"] * 100, 2)] for s in setters],
                        "partners": roster(d, setters, MIN_LIFT_BY.get(key, MIN_LIFT), others)}
    walls = [n for n, e in d.items() if e["usage"] >= MIN_SETTER_USAGE
             and sum(share(e, "Moves", m) for m in RECOVERY if m in e.get("Moves", {})) >= 0.6 and defensive(e) >= 0.6]
    extra = [w for w in EXTRA_WALLS.get(format_id, []) if w in d and w not in walls]
    walls += extra
    # Walls that share teams with other walls are the stall core; hand added walls are always kept
    together = {w: sum(d[w]["Teammates"].get(o, 0) / weight(d[w]) for o in walls if o != w) for w in walls}
    core = sorted((w for w in walls if w not in extra), key=lambda w: -together[w])[:8] + extra
    out["stall"] = {"walls": [[w, round(d[w]["usage"] * 100, 2), round(together[w], 2)] for w in core]}
    return out


def sources(format_id):
    """Chaos file stems to try, in order, for a format's 1500 rated teammate data. Smogon formats use their own
    ladder; Champions Ranked (the game's own Battle Data, which has no teammates) uses Showdown's ladder for the same
    rules, the current regulation first and the previous one when the month has no file for it yet."""
    fmt = config.FORMATS[format_id]
    if fmt.get("source", "smogon") == "smogon":
        return [fmt["stats"].rsplit("-", 1)[0] + "-1500"]
    return [f"{stem}-1500" for stem in (fmt.get("replays"), fmt.get("replays_prev")) if stem]


def _download(month, stem):
    import requests   # certifi's roots: Python's own store can be out of date for smogon.com
    url = f"https://www.smogon.com/stats/{month}/chaos/{stem}.json"
    print(f"Downloading {url}")
    resp = requests.get(url, timeout=180)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def _previous():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def rebuild(month, raw=None, formats=None):
    """Builds every format's rosters from its 1500 rated chaos file and writes archetypes.json. `raw` maps a format id
    to an already loaded chaos file (skips the download). A format whose file is missing or fails keeps last month's
    entry. scripts/update_meta.py calls this every month, so the Threat Board's playstyles, MetaFlash's weather watch
    and the chat's archetype answers never lag behind the stats. Returns the written data."""
    raw = raw or {}
    data = _previous()
    for fid in formats or config.FORMATS:
        chaos, source = raw.get(fid), fid
        try:
            for stem in ([] if chaos else sources(fid)):
                chaos = _download(month, stem)
                if chaos:
                    source = stem
                    break
        except Exception as e:   # a network failure for one format must not lose the others
            print(f"{fid}: download failed ({e}); keeping last month's rosters")
            continue
        if not chaos:
            print(f"{fid}: no 1500 chaos file for {month}; keeping last month's rosters")
            continue
        data[fid] = {"month": month, "source": source, **build(chaos["data"], fid)}
    OUT.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", nargs=2, action="append", metavar=("FORMAT", "PATH"),
                    help="a local 1500 rated chaos JSON for a format id (repeatable)")
    ap.add_argument("--format", action="append", help="only build these format ids (repeatable)")
    ap.add_argument("--month", help="YYYY-MM to download (defaults to the stats month on disk)")
    args = ap.parse_args()
    month = args.month or json.loads((config.STATS_DIR / "manifest.json").read_text(encoding="utf-8")).get("month")
    raw = {fid: json.loads(Path(path).read_text(encoding="utf-8")) for fid, path in args.file or []}
    data = rebuild(month, raw, args.format or (list(raw) if raw else None))
    for fid in args.format or (list(raw) if raw else config.FORMATS):
        for k, v in data.get(fid, {}).items():
            if isinstance(v, dict):
                names = ([s[0] for s in v.get("setters", [])] + [p[0] for p in v.get("partners", [])]
                         + [w[0] for w in v.get("walls", [])])
                print(f"{fid} {k}: {', '.join(names)}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
