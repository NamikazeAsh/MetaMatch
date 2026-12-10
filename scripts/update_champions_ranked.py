"""
Weekly Champions Ranked update: the actual game's ranked singles Battle Data, as published by Pokemon Champions
Battle Data (see src/metamatch/ingame.py), turned into data/stats/championsranked.json.

  python scripts/update_champions_ranked.py               # fetch the latest snapshot, skip if unchanged
  python scripts/update_champions_ranked.py --file <path> # convert a local copy of meta-singles.json
  python scripts/update_champions_ranked.py --refit       # also refit the rank curves from Smogon's BSS stats
  python scripts/update_champions_ranked.py --history     # only rebuild the weekly rank history

Steps: fetch the snapshot; list what the newest regulation added that the calc's Champions data lacks
(engine/champions_additions.js) and re-export the dex; convert; keep this week's and last week's files
(championsranked.json, championsranked-prev.json) and an 8 week rank history for MetaFlash, rebuilt from the
source's daily snapshots (ranks only). Needs Node for the calc steps. Exits with an error, writing nothing, if the
source changed shape or many names can't be matched to the dex; a few new names are left out with a warning.
"""
import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metamatch import config, ingame  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
ENGINE = ROOT / "src" / "metamatch" / "engine"
CURRENT = config.STATS_DIR / "championsranked.json"
PREVIOUS = config.STATS_DIR / "championsranked-prev.json"
HISTORY = config.JSON_DIR / "usage_history.json"
HISTORY_WEEKS = 8


HEADERS = {"User-Agent": "MetaMatch weekly update"}
# More unmatched names than this means the source or the dex broke, not that the regulation added a few Pokemon
MAX_UNRESOLVED = 0.05


def fetch():
    r = requests.get(ingame.SOURCE_URL, timeout=60, headers=HEADERS)
    r.raise_for_status()
    return r.json()


def refit(month):
    """Rank curves from Smogon's Battle Stadium Singles stats for `month` (the file isn't kept)."""
    url = f"https://www.smogon.com/stats/{month}/chaos/{ingame.CURVE_STATS}.json"
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    curves = ingame.fit_curves(r.json())
    curves["month"] = month
    ingame.CURVES_PATH.write_text(json.dumps(curves), encoding="utf-8")
    logging.info(f"Refit the rank curves from {url}")


def update_calc_data(meta_path):
    """What the regulation added that the calc lacks for Champions, then a fresh dex export with it."""
    subprocess.run(["node", str(ENGINE / "champions_additions.js"), "build", str(meta_path)], check=True)
    subprocess.run(["node", str(ENGINE / "export_dex.js")], check=True)


def record_history(chaos):
    """This snapshot's ranks in usage_history.json, keyed by date, keeping the last HISTORY_WEEKS snapshots. Names
    are the source's species names ("Golisopod", not whichever forme leads this week), so a Pokemon near half Mega
    keeps one name from week to week; MetaFlash shows each as its current forme."""
    history = _load_history()
    date = (chaos["info"].get("generatedAt") or "")[:10]
    best = {}
    for n, e in chaos["data"].items():
        best.setdefault(e["rank"], e.get("mega_of") or n)
    weeks = history.setdefault(ingame.FORMAT_ID, {})
    weeks[date] = [[n, r] for r, n in sorted(best.items())]
    _save_history(history)


def _load_history():
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_history(history):
    weeks = history.get(ingame.FORMAT_ID, {})
    for old in sorted(weeks)[:-HISTORY_WEEKS]:
        del weeks[old]
    from metamatch.meta_pulse import save_history
    save_history(history, HISTORY)


def weekly_dates(index, weeks=HISTORY_WEEKS):
    """[(season, "DD_MM_YYYY")] one snapshot a week back from the newest, from the source's history index: the
    snapshot taken 7, 14, ... days earlier, or the closest one up to 3 days before it."""
    from datetime import datetime, timedelta
    days = {}
    for season in index.get("seasons", []):
        if "Singles" not in season.get("formats", ["Singles"]):
            continue
        for d in season.get("dates", []):
            days[datetime.strptime(d, "%d_%m_%Y").date()] = (season["season"], d)
    if not days:
        return []
    newest, out = max(days), []
    for k in range(weeks):
        target = newest - timedelta(days=7 * k)
        near = [d for d in days if target - timedelta(days=3) <= d <= target]
        if near:
            out.append(days[max(near)])
    return out


def build_history(dex):
    """The last HISTORY_WEEKS weekly editions rebuilt from the source's daily snapshots: only each Pokemon's rank
    is kept (the source's terms rule out mirroring its data). False when the index can't be read."""
    from datetime import datetime
    try:
        r = requests.get(ingame.HISTORY_INDEX_URL, timeout=60, headers=HEADERS)
        r.raise_for_status()
        dates = weekly_dates(r.json())
    except (requests.RequestException, ValueError) as e:
        logging.warning(f"History index unavailable ({e}); keeping this week's snapshot only.")
        return False
    history = _load_history()
    weeks = {}
    for season, day in dates:
        try:
            r = requests.get(ingame.history_url(season, day), timeout=60, headers=HEADERS)
            r.raise_for_status()
            mons = r.json().get("pokemon") or {}
        except (requests.RequestException, ValueError) as e:
            logging.warning(f"Skipping the {day} snapshot ({e}).")
            continue
        ranks = sorted(((ingame.showdown_name(n, dex) or n, e["position"]) for n, e in mons.items()
                        if isinstance(e, dict) and e.get("position")), key=lambda x: x[1])
        if ranks:
            weeks[datetime.strptime(day, "%d_%m_%Y").date().isoformat()] = [[n, p] for n, p in ranks]
    if not weeks:
        return False
    history[ingame.FORMAT_ID] = weeks
    _save_history(history)
    logging.info(f"Rank history: {len(weeks)} weekly editions, {min(weeks)} to {max(weeks)}")
    return True


def check_schema(meta):
    """Problems that mean the source changed shape and converting would write nonsense, or []."""
    problems = []
    pokemon = meta.get("pokemon")
    if not isinstance(pokemon, list) or len(pokemon) < 50:
        return [f"expected a list of Pokemon, got {type(pokemon).__name__} of {len(pokemon or [])}"]
    if not meta.get("generatedAt"):
        problems.append("no generatedAt")
    for p in pokemon[:20]:
        if not p.get("name") or not isinstance(p.get("position"), int):
            problems.append(f"entry without name or position: {str(p)[:80]}")
            break
        for key in ("moves", "items", "abilities", "natures"):
            pcts = [row[1] for row in p.get(key) or []]
            if pcts and not all(isinstance(v, (int, float)) and 0 <= v <= 100 for v in pcts):
                problems.append(f"{p['name']} {key} percentages outside 0 to 100")
            if key == "moves" and pcts and max(pcts) <= 1:
                problems.append(f"{p['name']} move shares look like fractions, not percentages")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="a local meta-singles.json instead of fetching")
    ap.add_argument("--refit", action="store_true", help="refit the rank curves from Smogon's BSS stats")
    ap.add_argument("--force", action="store_true", help="convert even if the snapshot hasn't changed")
    ap.add_argument("--history", action="store_true", help="only rebuild the weekly rank history")
    args = ap.parse_args()
    if args.history:
        from metamatch.engine.dex import dex_for_format
        sys.exit(0 if build_history(dex_for_format(ingame.FORMAT_ID)) else 1)

    meta = json.loads(Path(args.file).read_text(encoding="utf-8")) if args.file else fetch()
    problems = check_schema(meta)
    if problems:
        logging.error("The source's data changed shape, so nothing was written: " + "; ".join(problems))
        sys.exit(1)
    old = ingame.snapshot_info()
    if not args.force and old.get("generatedAt") == meta.get("generatedAt"):
        logging.info(f"Snapshot {meta.get('generatedAt')} is already on disk.")
        return
    if args.refit:
        month = json.loads((config.STATS_DIR / "manifest.json").read_text(encoding="utf-8")).get("month")
        refit(month)

    raw = config.DATA_DIR / "cache" / "meta-singles.json"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps(meta), encoding="utf-8")
    update_calc_data(raw)

    # Import after the export so the fresh dex is the one loaded
    from metamatch.engine.dex import dex_for_format
    chaos, unresolved = ingame.convert(meta, dex_for_format(ingame.FORMAT_ID))
    if len(unresolved) > MAX_UNRESOLVED * len(meta["pokemon"]):
        logging.error(f"Could not match {len(unresolved)} names to the dex: {', '.join(unresolved)}")
        sys.exit(1)
    if unresolved:
        # A Pokemon the calc doesn't know yet is left out for the week rather than holding everything back
        logging.warning(f"Left out {len(unresolved)} Pokemon the dex doesn't know yet: {', '.join(unresolved)}")

    if CURRENT.exists() and old.get("generatedAt") != meta.get("generatedAt"):
        CURRENT.replace(PREVIOUS)
    CURRENT.write_text(json.dumps(chaos), encoding="utf-8")
    if args.file or not build_history(dex_for_format(ingame.FORMAT_ID)):
        record_history(chaos)
    raw.unlink(missing_ok=True)

    data = chaos["data"]
    logging.info(f"Champions Ranked {chaos['info']['generatedAt']}: {len(meta['pokemon'])} Pokemon, "
                 f"{len(data)} entries with Megas split out")
    for name, e in sorted(data.items(), key=lambda kv: (kv[1]["rank"], -kv[1]["usage"]))[:12]:
        c = e["Canonical Set"]
        logging.info(f"  #{e['rank']:>3} {name:<22} {c.get('item', '')} / {c.get('ability', '')} / {c.get('nature', '')} "
                     f"{c.get('bonuses')} / {', '.join(c.get('moves', []))}")


if __name__ == "__main__":
    main()
