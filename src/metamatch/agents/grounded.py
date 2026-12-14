"""
Presents an engine Verdict. The engine has already worked out the answer; the persona (Clemont, Brock, Oak) adds an
opener and one why sentence (agents/voice.py), and the exact result goes under it in an "Engine facts" dropdown.
CLAIM_CHECKS here are the clause checks the why sentence must pass: no different speed order, KO result, type matchup,
team group, yes or no, or a member that loses one on one called an answer (agents/claims.py).
"""
import re

from . import claims
from metamatch.engine.names import find_pokemon

# Splits a voiced answer from the engine facts shown in the dropdown under it (the chat tab renders the split)
FACTS_MARK = "\n\n<!--engine-facts-->\n\n"


def _checks_clash(explanation, verdict):
    """A sentence recommending a member that loses to the opponent one on one."""
    for sentence in re.split(r"(?<=[.!?])\s+", explanation):
        loser = claims.recommends_loser(sentence, set(verdict.losers), set(verdict.members))
        if loser:
            return f"a claim that {loser} handles {verdict.other}, but it loses one on one"
    return None


CLAIM_CHECKS = {"type": claims.type_clash, "speed": claims.speed_clash, "ko": claims.ko_clash, "checks": _checks_clash,
                "matchup": _checks_clash,
                "team_type": claims.group_clash, "rules": claims.yes_no_clash}


TYPE_WORD = re.compile(r"\b(?:Normal|Fire|Water|Electric|Grass|Ice|Fighting|Poison|Ground|Flying|Psychic|Bug|Rock|Ghost|"
                       r"Dragon|Dark|Steel|Fairy)\b|\bhalf\b|\bquarter\b|\bdouble\b|\d", re.I)


# Ranking and frequency words: "It's actually the most commonly held item overall" invents a fact with no name in it
RANKING_WORD = re.compile(r"\b(?:most|least|more|less|than|only|overall|common\w*|popular|usual\w*|rare\w*|every|all|"
                          r"always|never|best|worst|better|worse|usage|percent|top|favou?rite|standard|meta)\b", re.I)


def _claims_something(sentence):
    """A sentence naming a Pokemon, type, move, ability, item, weather or number, or ranking anything, states a fact,
    not just a tone."""
    from metamatch.engine import rules
    return bool(TYPE_WORD.search(sentence) or RANKING_WORD.search(sentence) or find_pokemon(sentence)
                or rules.find_named(sentence))


def facts_block(verdict):
    """The exact result as markdown: the statement in bold, then each fact."""
    lines = [f"**{verdict.statement}**"]
    if verdict.facts:
        lines.append("\n".join(f"* {f}" for f in verdict.facts))
    return "\n\n".join(lines)


class GroundedAgent:
    def run(self, query, verdict, team=None, plan=None, state=None, meta=None):
        """Yields the answer as text chunks: an opener, the engine's plain answer sentence and one checked why
        sentence, with the exact engine result in the dropdown after FACTS_MARK."""
        yield self.packet_text(query, verdict, team, plan, state, meta)
        # Honour a requested final answer line from the verdict itself, never from the LLM
        if re.search(r"ANSWER\s*:", query, re.I):
            yield f"\n\nANSWER: {verdict.answer}"

    def packet_text(self, query, verdict, team=None, plan=None, state=None, meta=None):
        from metamatch.engine.compose import packet_for
        from .voice import speak
        packet = packet_for(query, plan, verdict)
        names = [p["Pokemon"] for p in (team or {}).values()]
        opener, why, report = speak(packet, verdict, names, getattr(state, "recent_openers", ()),
                                    getattr(state, "recent_moods", ()))
        if meta is not None:
            meta.update(report, opener=opener)
        # A why the answer already says (word for word) adds nothing
        body = packet.answer + (f" {why}" if why and why.strip().lower() not in packet.answer.lower() else "")
        if packet.link:
            body += f"\n\n_See the {packet.link} tab for the full picture._"
        return f"*{opener}*\n\n{body}" + FACTS_MARK + facts_block(verdict) + cards_block(packet.cards)


def cards_block(cards):
    """Smogon analysis cards for the dropdown: the source as a heading, the text quoted, and any warning."""
    out = ""
    for label, text, note in cards or []:
        out += f"\n\n**{label}**\n\n> {text}" + (f"\n\n_{note}_" if note else "")
    return out

