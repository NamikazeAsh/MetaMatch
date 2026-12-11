import os
from pathlib import Path

# The repository root, three levels above this file
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Data folders
DATA_DIR = BASE_DIR / "data"
JSON_DIR = DATA_DIR / "json"
# METAMATCH_STATS_DIR pins usage stats to a snapshot (MetaBench answer keys are frozen against one month)
STATS_DIR = Path(os.environ["METAMATCH_STATS_DIR"]) if os.environ.get("METAMATCH_STATS_DIR") else DATA_DIR / "stats"
# METAMATCH_USER_DIR points saved teams, chats and prefs elsewhere (scripts/capture_showcase.py uses a throwaway store)
USER_DIR = Path(os.environ["METAMATCH_USER_DIR"]) if os.environ.get("METAMATCH_USER_DIR") else DATA_DIR / "user"

# Logo and other images
ASSETS_DIR = BASE_DIR / "assets"
IMAGES_DIR = ASSETS_DIR / "images"

# Supported formats. "stats" is the Smogon stats file stem (usage .txt and chaos .json),
# "sets" is the pkmn.github.io sets file stem (None if not published), "game" picks mechanics.
# "megas" and "tera" say which battle gimmick the format allows: National Dex and Champions allow Mega Evolution
# and ban Terastallization (Terastal Clause), SV OU and UU the other way round.
FORMATS = {
    "gen9ou":          {"label": "OU",           "stats": "gen9ou-1825",          "sets": "gen9ou",          "game": "sv", "megas": False, "tera": True},
    "gen9uu":          {"label": "UU",           "stats": "gen9uu-1760",          "sets": "gen9uu",          "game": "sv", "megas": False, "tera": True},
    "gen9natdex":      {"label": "NatDex",       "stats": "gen9nationaldex-1760", "sets": "gen9nationaldex", "game": "sv", "megas": True,  "tera": False},
    "gen9championsou": {"label": "Champions OU", "stats": "gen9championsou-1760", "sets": None,              "game": "champions", "megas": True,  "tera": False},
    # The actual game's ranked singles (Battle Stadium Singles: bring 3 of 6, item clause), from its own Battle Data
    # screens as published by Pokemon Champions Battle Data (ingame.py). The game gives ranks, not usage shares, so
    # the app shows ranks; the shares the maths needs are estimated from rank (ingame.estimate).
    "championsranked": {"label": "Champions Ranked", "stats": "championsranked",   "sets": None,              "game": "champions", "megas": True,  "tera": False,
                        "source": "ingame", "usage": "rank", "item_clause": True, "bring": 3,
                        # Showdown's ladder for the same rules, whose public replays give real teams and brought trios
                        "replays": "gen9championsbssregmd",
                        # The previous regulation's ladder: far more games, many of them high rated, counted at half
                        # weight in brought trios, lead rates and the bring 3 picks (engine/trios, engine/bring)
                        "replays_prev": "gen9championsbssregmc"},
}
DEFAULT_FORMAT = "gen9ou"

# Local single user mode (the default): recent teams, team links, chats and prefs persist in data/user/metamatch.db.
# Set METAMATCH_LOCAL_MODE=0 on a shared deployment so visitors never see each other's teams.
LOCAL_MODE = os.environ.get("METAMATCH_LOCAL_MODE", "1") != "0"
# On a shared deployment each visitor's teams, chats and prefs are kept in their own browser (browser_store.py);
# METAMATCH_BROWSER_SAVE=0 turns that off, so nothing is remembered between visits
BROWSER_SAVE = not LOCAL_MODE and os.environ.get("METAMATCH_BROWSER_SAVE", "1") != "0"
# Coach Chat needs a local Ollama, so a shared deployment turns it off unless METAMATCH_CHAT=1 says otherwise
CHAT_ENABLED = os.environ.get("METAMATCH_CHAT", "1" if LOCAL_MODE else "0") != "0"
# Each team keeps its last this many chat messages (user and coach together), on disk or in the browser
CHAT_KEEP_MESSAGES = 10
# Where share links point (share.py): the live site, so a link made on a local copy still opens for anyone
PUBLIC_URL = os.environ.get("METAMATCH_PUBLIC_URL", "https://metamatch.streamlit.app").rstrip("/")

# Champions replaces EVs with stat points: 66 total, 32 max per stat, level 50, IVs fixed at 31
CHAMPIONS_SP_TOTAL = 66
CHAMPIONS_SP_MAX = 32


def format_info(format_id):
    return FORMATS.get(format_id, FORMATS[DEFAULT_FORMAT])


def format_game(format_id):
    return format_info(format_id)["game"]


def has_megas(format_id):
    return format_info(format_id)["megas"]


def bring_count(format_id):
    """How many of the six a player brings: 3 on the game's ranked ladder (Battle Stadium Singles), else all six.
    Showdown's Champions OU and UU are six against six."""
    return format_info(format_id).get("bring", 6)


def has_tera(format_id):
    return format_info(format_id)["tera"]


def source(format_id):
    """Where a format's numbers come from: "smogon" (Showdown ladder stats) or "ingame" (the game's own Battle Data)."""
    return format_info(format_id).get("source", "smogon")


def smogon_formats():
    """{format id: format} for the formats Smogon's monthly stats cover."""
    return {fid: f for fid, f in FORMATS.items() if f.get("source", "smogon") == "smogon"}


def usage_kind(format_id):
    """"percent" when a format knows each Pokemon's share of teams, "rank" when it only knows the ranking."""
    return format_info(format_id).get("usage", "percent")


def item_clause(format_id):
    """No two Pokemon on a team may hold the same item (the game's own ranked rules)."""
    return bool(format_info(format_id).get("item_clause"))


def format_by_label(label):
    """Maps a UI label like 'Champions OU' back to its format id."""
    return next((fid for fid, f in FORMATS.items() if f["label"] == label), DEFAULT_FORMAT)


def format_from_stats_stem(stem):
    """Maps a stats file stem like 'gen9championsou-1760' to its format id, or None."""
    return next((fid for fid, f in FORMATS.items() if f["stats"] == stem), None)


def moveset_path(format_id):
    """Smogon moveset .txt shares the usage file's name, so it's stored with a .moveset suffix."""
    return STATS_DIR / (format_info(format_id)["stats"] + ".moveset.txt")


# Formats the app no longer offers, and where a team saved in one opens now (Champions UU had about 400 rated
# battles a month, too few for its stats to mean anything)
RETIRED = {"gen9championsuu": "gen9championsou"}


def team_format(team):
    """Format id stored on an analysed team (see team.readTeam). Older saved teams default to OU; a team saved in a
    retired format opens in its replacement."""
    for p in (team or {}).values():
        if isinstance(p, dict):
            fmt = RETIRED.get(p.get("Format"), p.get("Format"))
            if fmt in FORMATS:
                return fmt
    return DEFAULT_FORMAT


# Created on import so every module can write without checking first
JSON_DIR.mkdir(parents=True, exist_ok=True)
STATS_DIR.mkdir(parents=True, exist_ok=True)
USER_DIR.mkdir(parents=True, exist_ok=True)
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
