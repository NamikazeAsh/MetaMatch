"""
Builds data/json/team_score_ladder.json: the team score (engine/team_score.py) of real ladder teams, per format, so a
user's score can be placed as a percentile ("better covered than 58% of 147 ladder teams").

Teams come from the real ladder teams in data/json/ladder_teams.json (team previews of public replays, the same
corpus as Teams like yours), deduplicated, newest first, with every member on its most common set. Sets are
inferred, so the table describes ladder team building, not exact teams.
Run: python scripts/build_team_score_table.py [--formats gen9ou ...] [--teams 200]   (needs the calc sidecar)
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metamatch import config  # noqa: E402
from metamatch.auditor import load_chaos_data  # noqa: E402
from metamatch.engine.completer import member_from_set  # noqa: E402
from metamatch.engine.sets import likely_set  # noqa: E402
from metamatch.engine.team_score import TABLE, score_team  # noqa: E402

def corpus_teams(format_id, cap):
    """The newest `cap` distinct six Pokemon teams of the format's ladder corpus, as the format's stats list them."""
    from metamatch.engine import team_fill, team_neighbors as tn
    known = team_fill._known(format_id)
    teams = sorted(tn.corpus(format_id).values(), key=lambda t: -t["time"])
    out = []
    for t in teams:
        names = [team_fill._as_listed(n, format_id, known) for n in t["records"][0]["team"]]
        if len(names) == 6 and all(names):
            out.append(names)
        if len(out) >= cap:
            break
    return out


def previews(format_id):
    """Distinct six Pokemon team previews from the saved replays of one format."""
    data = load_chaos_data(format_id) or {}
    seen, teams = set(), []
    for path in sorted(glob.glob(str(ROOT / "data" / "replays" / "pool" / f"{format_id}-*.json"))):
        log = json.load(open(path, encoding="utf-8")).get("log", "")
        for side in ("p1", "p2"):
            names = [re.split(r",", line.split("|")[3])[0].strip() for line in log.split("\n")
                     if line.startswith(f"|poke|{side}|")]
            key = tuple(sorted(names))
            if len(names) == 6 and key not in seen and all(n in data for n in names):
                seen.add(key)
                teams.append(names)
    return teams


def ladder_team(names, format_id):
    team = {}
    for i, name in enumerate(names):
        s = likely_set(name, format_id)
        if not s:
            return None
        team[f"p{i}"] = member_from_set(s, format_id)
    return team


def main():
    import argparse
    from metamatch.engine import team_neighbors as tn
    ap = argparse.ArgumentParser()
    ap.add_argument("--formats", nargs="*", default=[f for f in config.FORMATS if tn.corpus(f)])
    ap.add_argument("--teams", type=int, default=200)
    args = ap.parse_args()
    try:
        out = json.loads(TABLE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        out = {}
    for format_id in args.formats:
        totals = []
        for names in corpus_teams(format_id, args.teams):
            team = ladder_team(names, format_id)
            if team:
                totals.append(score_team(team, format_id).total)
        if totals:
            out[format_id] = sorted(totals)
        print(f"{format_id}: {len(totals)} teams, median {sorted(totals)[len(totals) // 2] if totals else None}", flush=True)
        TABLE.write_text(json.dumps(out), encoding="utf-8")
    print(f"wrote {TABLE}")


if __name__ == "__main__":
    main()
