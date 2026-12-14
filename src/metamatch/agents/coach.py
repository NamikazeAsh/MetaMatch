"""
Professor Oak, the strategy agent, for open questions no engine function answers: he says so, offers close questions
the engine does answer (chips), and frames the best matching Smogon passage or concept note in his own voice, quoting
it with its source (agents/retell.py).
"""
import re

from metamatch import config
from metamatch.engine.names import find_pokemon
from metamatch.rag import store
from metamatch.rag.chunking import body

# Chunks are 300 to 900 characters plus a header line; the cap guards against odd long ones
RAG_CHARS = 1000


def _trim(text, limit=RAG_CHARS):
    """Cuts text to `limit` characters at the last sentence end."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > limit // 2 else cut + "..."


def _species_key(name):
    """'Absol-Mega' and 'Absol' share a key, so a guide on the Mega counts for a team running Absol."""
    return re.sub(r"[^a-z0-9]", "", (name or "").split("-Mega")[0].lower())


def _relevant(hit, focus_names):
    """Concept chunks always count; Pokemon chunks only when that Pokemon is on the team or named.
    focus_names: canonical names (planner resolver), so 'Mega Absol' matches a chunk about 'Absol-Mega'."""
    subject = hit["metadata"].get("pokemon") or ""
    if hit["metadata"].get("type") in ("concept", "guide") or subject in ("", "Concept", "General", "Guide"):
        return True
    return _species_key(subject) in {_species_key(n) for n in focus_names}


def _source_label(meta):
    """'Kingambit, Set Swords Dance (smogon analysis)' for the sources line under an answer."""
    kind = {"smogon_analysis": "Smogon analysis", "smogon_stats": "ladder stats", "pokechamp": "community guide",
            "concepts": "concept note"}.get(meta.get("source"), "reference")
    if meta.get("source") == "smogon_guide":
        from metamatch.rag.guides import label
        return label(meta)
    subject = meta.get("pokemon")
    where = meta.get("section") or meta.get("title") or ""
    return f"{subject}, {where} ({kind})" if subject and subject != "Concept" else f"{where} ({kind})"


# Small talk and questions the engine answers better than any passage: retrieval would only add noise here
NO_RETRIEVAL = re.compile(r"^\s*(?:thanks?|thank you|thx|ty|ok(?:ay)?|cool|nice|great|got it|hi|hello|hey)\b|"
                          r"\b(?:weak(?:ness|nesses)? to|threats?|rate my team)\b|\bis my team good\W*$", re.I)


def references(query, team, plan=None, format_id=None):
    """The (at most two) retrieved passages Oak is given: ranked only among chunks about concepts, the team or a named
    Pokemon (filtering first, not after, measured +4 points of oak@2 on the 2026 11 14 held
    out set). The second slot is only for a concept note or a Pokemon the question names, so it never fills with a
    marginal chunk about some team member."""
    if NO_RETRIEVAL.search(query):
        return []
    asked = find_pokemon(query)
    focus = set(asked)
    for p in (team or {}).values():
        focus |= {p.get("Pokemon"), p.get("Forme")} - {None}
    try:
        hits = store.query_strategies(query, n_results=4, format_id=format_id or config.team_format(team), names=asked,
                                      keep=lambda m: _relevant({"metadata": m}, focus))
    except Exception as e:  # the index is optional: without it Oak offers questions instead
        print(f"Retrieval failed: {e}")
        return []
    asked_keys = {_species_key(n) for n in asked}
    kept = hits[:1]
    for h in hits[1:]:
        m = h["metadata"]
        if m.get("type") == "concept" or _species_key(m.get("pokemon")) in asked_keys:
            kept.append(h)
            break
    return kept


CANT_LINES = ("That one goes beyond what I can work out exactly, I'm afraid.",
              "Hmm, my research can't settle that one exactly.",
              "Now that's a question I can't answer with certainty.")
# A retrieved card is only shown when it is this close to the question (cosine distance, bge small). On 16 open
# questions (2026 11 15) the on topic passages scored 0.20 to 0.34 and "what's the meaning of life" 0.535
CARD_MAX_DISTANCE = 0.34


def _cant_line(recent=()):
    return next((l for l in CANT_LINES if l not in (recent or ())), CANT_LINES[0])


def _card_worthy(hit):
    """Concept notes and Smogon guides, close enough to the question to be worth reading."""
    m = hit["metadata"]
    close = hit.get("distance") is not None and hit["distance"] <= CARD_MAX_DISTANCE
    return m.get("type") in ("concept", "guide") and close


# A Pokemon's own analysis answers "how do I use, play or build around X" and "what's X's role", not a matchup
# ("what can I do vs Iron Valiant"), a decision in a game ("pult locked into draco, now what") or a mechanic
# ("does infiltrator matter on dragapult"): the 2026 11 26 coverage audit found 22 such questions quoted an unrelated
# set or teammate passage about a Pokemon they merely named
USE_RE = re.compile(r"\bhow (?:do|to|should|can|would|does) (?:i |you |we |one )?(?:use|play|run|build|pilot)\b|"
                    r"\b(?:role|job|purpose|playstyle)\b|\bwhat(?:'s| is| does)\b[^?.!]{0,30}\b(?:do|doing|for)\b|"
                    r"\bbuild(?:ing)? (?:a team )?around\b|\b(?:viable|worth using|good on|fit\w* on)\b", re.I)
NOT_USE_RE = re.compile(r"\b(?:vs\.?|versus|against|now|this turn|turn \d+|locked|click|sack|switch(?:es)? (?:to|into)|"
                        r"send (?:in|out)|goes in|matter|work|works|happens?|immune|resist\w*|weak\w*)\b", re.I)


def _named_analysis(hit, asked, query="", how_to_use=False):
    """A Smogon analysis chunk about a Pokemon the question names, when the question asks how to use that Pokemon
    (by the patterns, or `how_to_use` when the classifier read it that way)."""
    m = hit["metadata"]
    if not how_to_use and not (USE_RE.search(query) and not NOT_USE_RE.search(query)):
        return False
    return m.get("source") == "smogon_analysis" and (_species_key(m.get("pokemon")) in asked
                                                       or _species_key(m.get("species")) in asked)


def _overview(name, team):
    """The opening chunk of `name`'s Smogon overview, as a one hit list (empty without one). "How do I play X" wants
    the analysis's summary: matching words picked set details instead (the 2026 11 27 sealed set, 6 of 6 fallbacks)."""
    from metamatch.rag.cards import card
    format_id = config.team_format(team)
    # The index keeps set chunks only; the analysis files hold the overview (rag/cards.py, current game first, then
    # an older game's labelled as such). A Mega's analysis sits under its base species
    found = card(name, format_id) or card(name.split("-Mega")[0], format_id)
    if not found:
        return []
    label, text, note = found
    label = label.removeprefix("From the ")
    section = "Set " + label.split(", ")[1][:-4] if label.endswith(" set") and ", " in label else "Overview"
    return [{"text": text, "overview": True, "label": label + (f". {note}" if note else ""),
             "metadata": {"source": "smogon_analysis", "pokemon": name, "species": name, "section": section,
                          "format": format_id}}]


def _voiced(query, hits, asked, state=None, meta=None, format_id=None):
    """Oak's framing line, then the passage's own sentences that answer the question, quoted, with the source
    (agents/retell.py). None when nothing retrieved is worth reading."""
    # The chat routed here because a passage names the question's Pokemon (manager._passage): any analysis chunk about
    # it may be quoted, not only for "how do I use" questions
    how_to_use = (meta or {}).get("kind") == "how_to_use" or bool((meta or {}).get("quote"))
    hit = next((h for h in hits if _card_worthy(h) or _named_analysis(h, asked, query, how_to_use)), None)
    if not hit:
        return None
    from metamatch.rag.cards import analysis_url
    from .retell import frame, quoted
    m = hit["metadata"]
    line, by = frame(query, m, getattr(state, "recent_openers", ()))
    url = m.get("url") or (analysis_url(m.get("pokemon"), m.get("format")) if m.get("source") == "smogon_analysis" else None)
    old = m.get("old_mechanics") or ""
    # Champions has Mega Evolution, so an older analysis mentioning Megas isn't out of date there
    if old and config.format_game(format_id) == "champions" and "mega" in old.lower():
        old = ""
    note = f" Written for Gen {m['gen']}: it mentions {old}, which the current games don't have." if old else ""
    source = f"_From the {hit.get('label') or _source_label(m)}.{note}_" + (f" [Read the rest]({url})" if url else "")
    if meta is not None:
        meta.update({"retell": by})
    # An overview's opening sentences are its summary: quote those, not the ones that share words with the question
    return f"{line}\n\n> {quoted('' if hit.get('overview') else query, hit)}\n\n{source}"


def _card(hit):
    """A retrieved passage shown verbatim with where it comes from, and a note when it predates current mechanics."""
    m = hit["metadata"]
    note = (f"\n\n_Written for Gen {m['gen']}: it mentions {m['old_mechanics']}, which the current games don't have._"
            if m.get("old_mechanics") else "")
    link = f" ([source]({m['url']}))" if m.get("url") else ""
    return f"\n\n**{_source_label(m)}**{link}\n\n> {_trim(body(hit['text']))}{note}"


class CoachAgent:
    def run(self, query: str, team_context: dict, plan=None, state=None, meta=None):
        """Yields the answer for an open strategy question (packet_text)."""
        yield self.packet_text(query, team_context, plan, state, meta)

    def packet_text(self, query, team_context, plan=None, state=None, meta=None):
        """A question no engine function answers: Oak says so, offers close questions the engine does answer (chips),
        and shows the best matching concept note or Smogon guide passage as a cited card. No model picks facts here:
        in the 2026 11 15 chats that picking put unrelated threat matchups under weakness and weather questions."""
        from .suggest import marker, suggestions
        line = _cant_line(getattr(state, "recent_openers", ()))
        if meta is not None:
            meta.update({"opener": "stock", "facts": "fallback"}, opener=line)
        chips = suggestions(query, plan, team_context)
        found = references(query, team_context, plan)
        names = find_pokemon(query)
        asked = {_species_key(n) for n in names}
        if (meta or {}).get("kind") == "how_to_use" and len(set(names)) == 1:
            found = _overview(names[0], team_context) + found
        # Oak frames the closest passage in his own voice and quotes the sentences that answer the question
        # (agents/retell.py); with nothing worth reading, he says so and offers questions he can answer
        voiced = _voiced(query, found, asked, state, meta, config.team_format(team_context))
        if voiced:
            text = voiced
        else:
            # The concept note first: it is written for the current games; a guide adds depth from earlier ones
            hits = sorted((h for h in found if _card_worthy(h) or _named_analysis(h, asked, query)),
                          key=lambda h: h["metadata"].get("type") != "concept")
            text = f"*{line}*"
            if hits:
                text += "\n\nHere's how it has been explained before:" + "".join(_card(h) for h in hits[:2])
        # The chips render right under this line
        text += "\n\n" + ("These I can answer exactly for your team:" if chips else
                          "Try asking about a matchup, a member or your game plan.")
        return text + marker(chips)
