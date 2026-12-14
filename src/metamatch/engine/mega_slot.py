"""
Mega slot advisor (Champions): only one Pokemon Mega Evolves a battle, so the Mega slot is a team's biggest single
choice. With the other five fixed, every Mega the ladder runs is tried in the slot on its likely ranked set, holding
its stone, and scored against the format's top threats the way the Team Completer scores a teammate
(engine/completer.py):

* Coverage gain: the usage weighted share of the five's holes it beats one on one (no answer counts fully, a single
  answer half).
* Pairing lift with the five, from the month's teammate data.
* Shared weaknesses it adds (engine/briefing.team_weaknesses) and how many of the threats it outspeeds.

Each option is also compared with the slot's current member: the threats the team answers with it that it doesn't
with the current member, and the other way round.
"""
import math
from dataclasses import dataclass, field

from metamatch import config
from metamatch.auditor import load_chaos_data
from metamatch.engine.briefing import _verdict, exchange, team_weaknesses
from metamatch.engine.completer import PAIRING_WEIGHT, SINGLE_ANSWER_WEIGHT, lift
from metamatch.engine.dex import dex_for_format, to_id
from metamatch.engine.sets import likely_set
from metamatch.engine.threat_board import top_threats
from metamatch.recommender import base_species, holds_mega_stone, is_mega

N_THREATS = 12
MIN_USAGE = 0.004     # Megas on fewer of the format's teams than this aren't offered
WEAK_WEIGHT = 0.08    # per shared weakness of the six
SPEED_WEIGHT = 0.1    # times the share of the threats it outspeeds
BEATS_WEIGHT = 0.15   # times the share of the threats it beats, so depth counts when the five have no holes


@dataclass
class MegaOption:
    name: str                                       # the Mega forme: 'Latios-Mega'
    stone: str                                      # 'Latiosite'
    usage: float                                    # share of teams, 0 to 100
    beats: list = field(default_factory=list)       # threats it beats one on one
    answered: list = field(default_factory=list)    # threats the six answer with it in the slot
    gained: list = field(default_factory=list)      # answered with it, not with the slot's current member
    lost: list = field(default_factory=list)        # answered with the current member, not with it
    before: int = 0                                 # threats the six answer with the current member, on its threats
    fills: list = field(default_factory=list)       # threats the five don't answer that it beats
    n: int = 0                                      # threats it was scored against
    gain: float = 0.0                               # share of the five's hole weight it fills, 0..1
    lift: float | None = None
    weak: list = field(default_factory=list)        # attack types the six share a weakness to
    outspeeds: int = 0                              # threats it outspeeds
    moves: list = field(default_factory=list)
    ability: str = ""
    current: bool = False                           # the slot's own member

    @property
    def score(self):
        pairing = math.log2(self.lift) if self.lift else 0.0
        n = self.n or 1
        return (self.gain + PAIRING_WEIGHT * max(-1.0, min(1.0, pairing)) - WEAK_WEIGHT * len(self.weak)
                + SPEED_WEIGHT * self.outspeeds / n + BEATS_WEIGHT * len(self.beats) / n)

    def as_dict(self):
        return {k: getattr(self, k) for k in self.__dataclass_fields__} | {"score": self.score}


def applies(format_id):
    """Champions formats whose ladder runs Megas."""
    return config.format_game(format_id) == "champions" and bool(options(format_id))


def forme(p):
    """A member's battle name: its Mega forme when it holds a stone ('Garchomp-Mega-Z'), else its name."""
    return p.get("Forme") or p.get("Pokemon")


def holders(team):
    """Members holding a Mega Stone (or named as a Mega forme), by their team names, in team order."""
    return [p["Pokemon"] for p in team.values()
            if is_mega(p.get("Pokemon") or "") or is_mega(p.get("Forme") or "") or holds_mega_stone(p.get("Item") or "")]


def options(format_id, min_usage=MIN_USAGE):
    """The format's Megas with ladder usage, most used first."""
    data = load_chaos_data(format_id) or {}
    megas = [(n, e.get("usage", 0)) for n, e in data.items() if is_mega(n) and e.get("usage", 0) >= min_usage]
    return [n for n, _ in sorted(megas, key=lambda x: -x[1])]


def candidate_member(name, format_id):
    """The Mega on its likely set holding its stone, parsed the way the team is, so it is the member a swap gives."""
    from metamatch.engine import builder
    from metamatch.team import readTeam
    s = builder.member_set(name, format_id)
    if not s:
        return None
    team, _ = readTeam(builder.team_paste([s], format_id), format_id)
    p = next(iter(team.values()), None)
    # A stone the dex can't turn into this forme would score the base species: leave it out instead
    return p if p and is_mega(p.get("Forme") or "") and to_id(p["Forme"]) == to_id(name) else None


def _species(name):
    """The species a name belongs to for the species clause: Garchomp-Mega-Z and Garchomp are one, so are
    Tatsugiri-Curly-Mega and Tatsugiri-Droopy."""
    from metamatch.engine.dex import get_dex
    dex = get_dex("champions") or get_dex("sv")
    s = (dex.species(name) if dex else None) or {}
    return to_id(s.get("baseSpecies") or s.get("name") or base_species(name))


def _cells(member, sets, game, dex):
    """{threat: (verdict, outspeeds)} for one member against each threat set."""
    out = {}
    for t, s in sets.items():
        x = exchange(member, s, game, dex)
        if x is not None:
            out[t] = (_verdict(x), x.get("outspeeds", 0.0))
    return out


def advise(team, slot, format_id=None, n_threats=N_THREATS, top_n=5):
    """{slot, current, options, threats} for the Mega slot. `slot` is the member whose place the Megas are tried in
    (None fills a free slot). current: the slot member scored the same way, or None; options: MegaOption dicts, best
    first, without the current forme or species the other five already run. Raises CalcUnavailable."""
    format_id = format_id or config.team_format(team)
    dex = dex_for_format(format_id)
    game = config.format_game(format_id)
    data = load_chaos_data(format_id) or {}
    rest = {k: p for k, p in team.items() if p.get("Pokemon") != slot}
    slot_member = next((p for p in team.values() if p.get("Pokemon") == slot), None)
    if not dex or not data:
        return None
    rest_species = {_species(forme(p)) for p in rest.values()} | {_species(p.get("Pokemon") or "") for p in rest.values()}
    exclude = [p.get("Pokemon") for p in team.values()] + [p.get("Forme") for p in team.values()]
    # A few spare threats, so each option still meets n_threats when one of them is its own species
    pool = top_threats(format_id, exclude=exclude, n=n_threats + 3)
    sets = {n: s for n, _ in pool if (s := likely_set(n, format_id))}
    usage = {n: u for n, u in pool if n in sets}
    rest_cells = {p["Pokemon"]: _cells(p, sets, game, dex) for p in rest.values()}
    rest_answers = {t: sum(1 for c in rest_cells.values() if c.get(t, ("",))[0] == "win") for t in sets}
    current_cells = _cells(slot_member, sets, game, dex) if slot_member else {}
    rest_names = [forme(p) for p in rest.values()]

    def score(name, member, cells, stone, current=False):
        own = _species(name)
        threats = [t for t in sets if _species(t) != own][:n_threats]
        opt = MegaOption(name, stone, round(data.get(name, {}).get("usage", 0) * 100, 1), n=len(threats),
                         current=current, ability=member.get("Mega Ability") or member.get("Ability") or "",
                         moves=[m["name"] for m in member.get("Moves", [])])
        opt.beats = [t for t in threats if cells.get(t, ("",))[0] == "win"]
        opt.answered = [t for t in threats if rest_answers[t] or t in opt.beats]
        mine = [t for t in threats if rest_answers[t] or current_cells.get(t, ("",))[0] == "win"]
        opt.before = len(mine)
        if slot_member and not current:
            opt.gained = [t for t in opt.answered if t not in mine]
            opt.lost = [t for t in mine if t not in opt.answered]
        holes = {t: usage[t] * (1.0 if not rest_answers[t] else SINGLE_ANSWER_WEIGHT if rest_answers[t] == 1 else 0.0)
                 for t in threats}
        total = sum(holes.values())
        opt.fills = [t for t in opt.beats if holes[t] > 0]
        opt.gain = sum(holes[t] for t in opt.fills) / total if total else 0.0
        lifts = [v for m in rest_names if (v := lift(data, m, name))]
        opt.lift = sum(lifts) / len(lifts) if lifts else None
        opt.weak = [line.split(":")[0] for line in team_weaknesses({**rest, "_slot": member})]
        opt.outspeeds = sum(1 for t in threats if cells.get(t, ("", 0))[1] >= 0.5)
        return opt

    current = None
    if slot_member:
        current = score(forme(slot_member), slot_member, current_cells, slot_member.get("Item") or "", current=True)
    ranked = []
    for name in options(format_id):
        if _species(name) in rest_species or (slot_member and to_id(name) == to_id(forme(slot_member))):
            continue
        member = candidate_member(name, format_id)
        if member is None:
            continue
        ranked.append(score(name, member, _cells(member, sets, game, dex), member.get("Item") or ""))
    ranked.sort(key=lambda o: (o.score, o.usage), reverse=True)
    return {"slot": slot, "current": current.as_dict() if current else None,
            "options": [o.as_dict() for o in ranked[:top_n]], "threats": list(sets)[:n_threats]}


def evolve_shares(result, team):
    """{holder: share of the ladder's teams it Mega Evolves against} from a Your three result (engine/bring.meta_threes),
    for every stone holder on the team; None without a result. Results from before the per Mega tally fall back to the
    picks the result lists (main and modes), which leaves out the rarest threes."""
    if not result:
        return None
    names = holders(team)
    if "megas" in result:
        shares = result["megas"]
    else:
        shares = {}
        for e in [result.get("main")] + list(result.get("modes") or []):
            if e and e.get("mega"):
                shares[e["mega"]] = shares.get(e["mega"], 0.0) + e.get("share", 0.0)
    return {n: shares.get(n, 0.0) for n in names}
