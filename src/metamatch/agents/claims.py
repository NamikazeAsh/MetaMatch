"""
Clause level claim extraction for the grounded answer verifiers.

Each explanation is split into clauses; inside a clause the speed, KO or type claim is pulled out together with
who it is about and whether it is negated, then compared with the engine's verdict. Plain keyword lists can't do
this: "Dragapult can't outspeed Tusk" agrees with a "yes, Tusk is faster" verdict.
"""
import re

# Negation cues; "n't" covers can't/won't/doesn't/isn't, "cannot" is its own token
NEG = re.compile(r"\b(?:not|never|no longer|cannot|unable to|unlikely to|prevents?(?: it)? from|keeps?(?: it)? from|fails? to|failing to|isn't|aren't|wasn't|can't|won't|"
                 r"doesn't|don't|didn't|wouldn't|couldn't|shouldn't|nor|neither|no|non|insufficient|short of)\b|n't\b|\bnon-", re.I)
# "not only X but", "not just": not a negation of the predicate
NOT_NEG = re.compile(r"\bnot (?:only|just|merely)\b|\bno doubt\b|\bnever (?:fail|miss)s?\b", re.I)
CLAUSE_SPLIT = re.compile(r"\.(?!\d)|[;!?:\n]+|,\s*(?=(?:but|while|whereas|although|though|so|and|since|because|which|meaning|however|yet)\b)|"
                          r"\b(?:but|whereas|although|though|because|since|however|which means|meaning|while|yet)\b", re.I)
WINDOW = 4  # tokens between the negation cue and the predicate
# "To determine if X OHKOs Y", "If Dragapult is Scarfed, it moves first": not an assertion
QUESTION = re.compile(r"\b(?:if|whether|unless)\b", re.I)


def asserted(clause, start):
    return not QUESTION.search(clause[:start])


def clauses(text):
    return [c.strip() for c in CLAUSE_SPLIT.split(text or "") if c and c.strip()]


def negated(clause, start):
    """A negation cue ends within WINDOW tokens before position `start`."""
    before = clause[:start]
    before = NOT_NEG.sub(" ", before)
    last = None
    for m in NEG.finditer(before):
        last = m
    if not last:
        return False
    gap = before[last.end():].split()
    # "no"/"non" only negate the word right after them ("no knockout"), not "No Guard, it is immune"
    tight = last.group(0).lower().rstrip("-") in ("no", "non")
    return len(gap) <= (0 if tight else WINDOW)


# ---------------------------------------------------------------- speed
SPEED_PREDICATES = [
    # (regex, direction for subject: +1 faster, -1 slower, 0 tie, transitive)
    (r"outsped by|outpaced by|out-sped by", -1, True),
    (r"\b(?:is|are|be|being|been|gets?|got|getting) (?:\w+ )?(?:outsped|outpaced|out-sped)\b", -1, False),
    (r"\bunder-?speeds?\b|\bslower than\b|\b(?:lower|less) speed than\b|\bbehind\b(?= \w+ in speed)", -1, True),
    (r"\b(?:moves?|moving|goes|go|going|attacks?|strikes?|acts?|hits?) (?:second|last|after)\b", -1, False),
    (r"\bis slower\b|\bare slower\b|\bslower\b", -1, False),
    (r"\bout-?speed(?:s|ing)?\b|\bout-?pac(?:e|es|ing)\b|\boutruns?\b", +1, True),
    (r"\b(?:faster|quicker|speedier) than\b|\b(?:higher|more) speed than\b|\b(?:gets?|has|have) the jump on\b|"
     r"\b(?:speed )?(?:advantage|edge) over\b|\b(?:moves?|goes|go|attacks?|strikes?|acts?) before\b", +1, True),
    (r"\b(?:moves?|moving|goes|go|going|attacks?|strikes?|acts?|hits?|gets? to move) first\b|\bis faster\b|\bfaster\b", +1, False),
    (r"\bspeed[\s-]ties?\b|\bties? with\b|\btied\b|\bsame speed\b|\bequal speed\b|\bequally fast\b", 0, False),
]
SPEED_SKIP = re.compile(r"%|\bscarf\b|\btailwind\b|\btrick room\b|\bboost|\+\d|\bpriority\b|\bdragon dance\b|\bparaly", re.I)


def _aliases(name):
    name = name.strip()
    out = {name}
    base = re.sub(r"^Mega ", "", name)
    out.add(base)
    out.add(base.split("-")[0])
    if "-Mega" in name or name.startswith("Mega "):
        out.add("Mega " + base.split("-")[0])
    words = base.split("-")[0].split()
    if len(words) > 1:
        out.add(words[-1])
    return {a.lower() for a in out if len(a) > 2}


def _entity_regex(user, other, player="user"):
    """Mentions of the verdict's subject ("user" role) and other side. `player` is the role of the player's own
    Pokemon, which "you" refers to: the subject normally, the other side when the question's subject is the opponent."""
    ua, oa = _aliases(user) if user else set(), _aliases(other) if other else set()
    shared = ua & oa
    ua, oa = ua - shared, oa - shared
    foe = "other" if player == "user" else "user"
    ents = [(a, "user") for a in ua] + [(a, "other") for a in oa]
    ents += [(w, player) for w in ("you", "your", "you're")] + [(w, foe) for w in ("the opponent", "the foe", "opposing")]
    ents += [("it", "it")]
    ents.sort(key=lambda e: -len(e[0]))
    pat = re.compile("|".join(rf"\b{re.escape(a)}\b" for a, _ in ents), re.I)
    role = {a: r for a, r in ents}
    return pat, role


def speed_claims(text, verdict):
    """Yields (clause, answers the clause allows) for each speed claim about the verdict's pair."""
    player = "user" if getattr(verdict, "subject_is_player", True) else "other"
    pat, role = _entity_regex(verdict.subject, verdict.other, player)
    last = "user"
    for clause in clauses(text):
        mentions = [(m.start(), m.end(), role[m.group(0).lower()]) for m in pat.finditer(clause)]
        skip = SPEED_SKIP.search(clause)
        taken = []
        for rx, direction, transitive in SPEED_PREDICATES:
            for m in re.finditer(rx, clause, re.I):
                if any(m.start() < e and s < m.end() for s, e in taken):
                    continue
                taken.append((m.start(), m.end()))
                if skip or not asserted(clause, m.start()):
                    continue
                subj = [r for s, e, r in mentions if e <= m.start()]
                obj = [r for s, e, r in mentions if s >= m.end()]
                subject = (last if subj[-1] == "it" else subj[-1]) if subj else None
                if obj and obj[0] == "it":  # "you don't outspeed it": it is the other side
                    obj[0] = {"user": "other", "other": "user"}.get(subject, last)
                if transitive and obj:
                    subject = "other" if obj[0] == "user" else "user" if obj[0] == "other" else subject
                if subject is None or (direction != 0 and transitive and not obj and not subj):
                    continue
                if direction == 0:
                    allows = {"yes", "no"} if negated(clause, m.start()) else {"tie"}
                else:
                    d = direction if subject == "user" else -direction
                    claim = "yes" if d > 0 else "no"
                    allows = ({"yes", "no", "tie"} - {claim}) if negated(clause, m.start()) else {claim}
                yield clause, allows
        named = [r for s, e, r in mentions if r != "it"]
        if named:  # "it" in the next clause means this clause's subject
            last = named[0]


def speed_clash(text, verdict):
    if not verdict.other:
        return None
    # Claims are read as "the subject is faster"; an "is X slower?" verdict answers the inverse
    faster = {"yes": "no", "no": "yes"}.get(verdict.answer, verdict.answer) if getattr(verdict, "ask_slower", False) \
        else verdict.answer
    for clause, allows in speed_claims(text, verdict):
        if faster not in allows:
            return f"a speed claim that contradicts the result: \"{clause}\""
    return None


# ---------------------------------------------------------------- KO
WORDNUM = {"one": 1, "o": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5}
KO_PRED = re.compile(
    r"\b(?P<n>o|\d|one|two|three|four)[\s-]?hko(?:s|es|ed|ing|'s)?\b"
    r"|\b(?P<n2>one|two|three|four|\d)[\s-]?hit[\s-]?(?:ko|knock ?out)s?\b"
    r"|\bone[\s-]?shot(?:s|ting)?\b"
    r"|\b(?:ko(?:s|es|ed|'s)?|knocks? (?:\w+ ){0,3}?out|knock(?:ed|ing)? out|knockout|kills?|takes? (?:\w+ )?(?:out|down)|"
    r"finish(?:es)? (?:\w+ )?off|faints?|fainting)\b", re.I)
SURVIVE_PRED = re.compile(r"\b(?:survives?|surviving|lives?|living|tanks?|withstands?|endures?|stays? (?:alive|standing))\b", re.I)
HITS_MOD = re.compile(r"\bin (?:one|a single|1|just one|a) (?:hit|shot|attack|blow)\b|\bin (?P<n>two|three|four|\d) (?:hits|shots|attacks)\b", re.I)
HEDGE = re.compile(r"%|\bchance\b|\brolls?\b|\bcan\b|\bcould\b|\bmay\b|\bmight\b|\bpossibl|\blikely\b|\bsometimes\b|"
                   r"\bunless\b|\bif\b|\bonly\b|\bpotential|\boccasional|\bhigh roll|\bnot (?:always|guaranteed)|\breliably\b|"
                   r"\bconsistently\b|\balways\b|\bguarantee", re.I)
STRONG = re.compile(r"\bguarantee[sd]?\b|\bguaranteeing\b|\balways\b|\bsurely\b|\bcomfortably\b|\bcleanly\b|\beasily\b|\bevery roll\b", re.I)


def ko_truth(verdict):
    """A function n -> 'yes'/'no'/'sometimes'/None for 'the attack KOs in n hits'."""
    asked = getattr(verdict, "hits", None) or _asked_hits(verdict.statement)
    ko_answer = {"yes": "no", "no": "yes", "sometimes": "sometimes"}[verdict.answer] if verdict.survive else verdict.answer
    calc = None
    for f in verdict.facts:
        m = re.search(r"(guaranteed|chance to) (O|\d+)HKO", f)
        if m:
            calc = (1 if m.group(2) == "O" else int(m.group(2)), m.group(1) == "guaranteed")
    pct = re.search(r"does ([\d.]+)-([\d.]+)%", verdict.statement)

    def truth(n):
        if n == asked:
            return ko_answer
        if calc:
            h, sure = calc
            return "yes" if h < n or (h == n and sure) else "sometimes" if h == n else "no"
        if n == 1 and pct:
            lo, hi = float(pct.group(1)), float(pct.group(2))
            return "yes" if lo >= 100 else "no" if hi < 100 else "sometimes"
        if ko_answer == "yes" and n > asked:
            return "yes"
        if ko_answer == "no" and n < asked:
            return "no"
        return None
    return truth, asked


def _asked_hits(statement):
    m = re.search(r"\b(O|\d)HKO", statement)
    return 1 if not m or m.group(1) == "O" else int(m.group(1))


def ko_claims(text, verdict):
    truth, asked = ko_truth(verdict)
    for clause, sentence in ((c, s) for s in re.split(r"(?<=[.!?])\s+", text or "") for c in clauses(s)):
        mod = HITS_MOD.search(clause)
        for m in list(KO_PRED.finditer(clause)) + list(SURVIVE_PRED.finditer(clause)):
            word = m.group(0).lower()
            n = m.groupdict().get("n") or m.groupdict().get("n2")
            if n:
                n = WORDNUM.get(n.lower()) or int(n)
            elif "shot" in word:
                n = 1
            elif mod:
                n = WORDNUM.get((mod.group("n") or "one").lower(), None) or int(mod.group("n"))
            else:
                n = asked
            survive = bool(SURVIVE_PRED.fullmatch(m.group(0)))
            neg = negated(clause, m.start())
            ko = (not neg) if not survive else neg
            # "not enough to OHKO" / "fails to OHKO"
            t = truth(n)
            # postposed negation: "the OHKO is not possible"
            if re.match(r"[^,]{0,12}?\b(?:is|are|was)(?: not|n't) (?:possible|happening|likely|on the table)", clause[m.end():], re.I):
                ko = not ko
            if not asserted(clause, m.start()) or re.search(r"\bwhen\b", clause[:m.start()], re.I):
                continue
            if t is None:
                continue
            hedged = bool(HEDGE.search(sentence))  # "would OHKO ..., an 87.5% chance to OHKO" is hedged
            strong = bool(STRONG.search(clause)) and not re.search(r"\bnot (?:a )?guarantee|\bno guarantee", clause, re.I)
            if ko:
                allows = {"yes"} if strong else {"yes", "sometimes"} if hedged else {"yes"}
            else:
                allows = {"no", "sometimes"} if hedged else {"no"}
            yield clause, n, allows, t


def ko_clash(text, verdict):
    for clause, n, allows, t in ko_claims(text, verdict):
        if t not in allows:
            return f"a KO claim that contradicts the result: \"{clause}\""
    return None


# ---------------------------------------------------------------- type
TYPE_WORDS = {
    "immune": re.compile(r"\bimmun\w*|\b(?:takes|deals?|does) no damage\b|\bno effect\b|\bunaffected\b", re.I),
    "resists": re.compile(r"\bresist\w*|\bnot very effective\b|\bresisted\b", re.I),
    "weak": re.compile(r"\bweak(?:ness|nesses)?\b|\bsuper[\s-]effective\b", re.I),
    "neutral": re.compile(r"\bneutral\w*\b", re.I),
}
TYPES = "normal fire water electric grass ice fighting poison ground flying psychic bug rock ghost dragon dark steel fairy".split()


def type_clash(text, verdict):
    t = re.search(r"(?:to|from) (\w+) attacks", verdict.statement)
    t = t.group(1).lower() if t else None
    # Ability names like Weak Armor must not read as matchup words
    ability = re.search(r"\([^,()]+, ([^()]+)\)", verdict.statement)
    if ability:
        text = re.sub(re.escape(ability.group(1)), "the ability", text, flags=re.I)
    for clause in clauses(text):
        named = {w for w in TYPES if re.search(rf"\b{w}\b", clause, re.I)}
        # A clause about other attacking types ("but weak to Fire") is not about this verdict
        if t and named and t not in named:
            continue
        for answer, rx in TYPE_WORDS.items():
            for m in rx.finditer(clause):
                if answer == "resists" and m.group(0).lower() == "not very effective":
                    neg = False
                elif answer == "immune" and re.match(r"no |not ", m.group(0), re.I):
                    neg = False
                else:
                    neg = negated(clause, m.start())
                if (answer != verdict.answer) == neg:
                    continue
                # positive claim of a different answer, or a denial of the right one
                return f"wording that says {'not ' if neg else ''}{answer} when the result is {verdict.answer}: \"{clause}\""
    return None


# ---------------------------------------------------------------- team groups and rules
GROUP_WORDS = {
    "immune": re.compile(r"\bimmun\w*|\bno damage\b|\bunaffected\b", re.I),
    "resist": re.compile(r"\bresist\w*|\bnot very effective\b|\bswitch(?:es|ing)? (?:in|into)\b|\btakes? (?:it|them|those|these) well\b", re.I),
    "weak": re.compile(r"\bweak(?:ness|nesses)?\b|\bsuper[\s-]effective\b|\bvulnerab\w*", re.I),
    "neutral": re.compile(r"\bneutral\w*\b", re.I),
}


def group_clash(text, verdict):
    """A team member placed in a different weak / neutral / resist / immune group than the team type result has it.
    Resisting includes immunities, so "Gholdengo resists Fighting" is fine for an immune Gholdengo."""
    groups = verdict.groups or {}
    if not groups:
        return None
    members = [n for names in groups.values() for n in names]
    name_rx = re.compile("|".join(rf"\b{re.escape(n)}\b" for n in sorted(members, key=len, reverse=True)), re.I)
    # "Kingambit resists Ghost attacks because it is weak to them": a clause that names no member but says "it" or
    # "they" is about the last member named (the 2026 11 26 coverage audit's broken answer)
    last = []
    for clause in clauses(text):
        # "Gholdengo is immune, Hatterene takes 0.25x" is two claims; "Venusaur, Dragapult and Alomomola resist" is one
        # claim about a list, so a comma part holding only names joins the part after it
        pending = ""
        for part in clause.split(","):
            if not name_rx.sub("", part).strip(" .'\"").lower().replace("and", "").replace("or", "").replace("both", "").replace("all", "").strip():
                pending += part + ","
                continue
            segment, pending = pending + part, ""
            named = [n for n in members if re.search(rf"\b{re.escape(n)}\b", segment, re.I)]
            if named:
                last = named
            elif last and re.search(r"\b(?:it|its|it's|they|them|both)\b", segment, re.I):
                named = last
            else:
                continue
            for group, rx in GROUP_WORDS.items():
                m = rx.search(segment)
                if not m or not asserted(segment, m.start()):
                    continue
                if negated(segment, m.start()):
                    break
                ok = set(groups.get(group, [])) | (set(groups.get("immune", [])) if group == "resist" else set())
                wrong = [n for n in named if n not in ok]
                if wrong:
                    return f"a claim that {wrong[0]} is {group}, but the result says otherwise: \"{segment.strip()}\""
                break
    return None


def yes_no_clash(text, verdict):
    """For a yes or no rules result, an opening that says the opposite."""
    if verdict.answer not in ("yes", "no"):
        return None
    first = clauses(text)[:1]
    if not first:
        return None
    opening = first[0]
    says_yes = re.match(r"\s*(?:yes|yep|yeah|absolutely|it does|they do)\b", opening, re.I)
    says_no = re.match(r"\s*(?:no|nope|not)\b", opening, re.I) or bool(NEG.search(NOT_NEG.sub(" ", opening)))
    if verdict.answer == "yes" and says_no and not says_yes:
        return f"an opening that says no when the rule says yes: \"{opening}\""
    if verdict.answer == "no" and (says_yes or not says_no):
        return f"an opening that says yes when the rule says no: \"{opening}\""
    return None


# Recommendations of a member that loses one on one (the checks and matchup claim check in agents/grounded.py)
RECOMMEND = re.compile(r"\b(answer|counter|handle|best|deal with|check|beat|use|great|ideal|recommend|switch|option|"
                       r"take (?:out|down)|viable|good|strong|effective|key|reliable|bring|send|lead with|pivot)", re.I)
# Double negatives that read like caution but recommend ("don't hesitate", "does not fear"): removed before checking
POSITIVE_IDIOM = re.compile(r"\b(?:don't|do not|never) (?:hesitate|be afraid|worry)\w*|\bno reason not to\b|\bnot afraid\b|"
                            r"\b(?:does not|doesn't|don't|do not|need not|needn't) (?:fear|mind|care about)\b|\bnot (?:only|just)\b|"
                            r"\bwithout (?:fear|risk)\b|\bno risk\b", re.I)
NEGATOR = re.compile(r"\b(?:not|never|no|avoid\w*|don't|doesn't|isn't|aren't|won't|cannot|can't|shouldn't|wouldn't|"
                     r"stop|skip|instead of|rather than|unlike|except|over|than|nor)\b|n't\b", re.I)
# Wording that puts the clause's own subject on the losing side, so it isn't a recommendation
LOSS = re.compile(r"\b(?:lose|loses|losing|lost to|struggles?|struggling|weak|vulnerable|threat\w*|careful|risk\w*|ohko\w*|"
                  r"dies|faints?|outclassed|walled|danger\w*|liability|keep \w+ (?:away|out|back)|stay away)\b", re.I)
CLAUSE = re.compile(r"[;,]|\b(?:but|however|while|whereas|although|though|and|so|instead|rather|because|since|unless)\b", re.I)
# Softer ways of recommending: "consider using X", "X works to your advantage", "a solid pick"
RECOMMEND_SOFT = re.compile(r"\b(?:consider\w*|using|rely(?:ing)? on|go with|opt for|choose|pick|works? well|advantage|"
                            r"solid|excellent|perfect|favou?rable|anchor)\b", re.I)
# Claims that a member lives through the opponent's attacks: wrong for a member the opponent OHKOs
SURVIVE_CUE = re.compile(r"\b(?:survives?|surviving|withstands?|withstanding|tanks?|tanking|"
                         r"take[sn]? (?:a|the|its|one|that) hits?|lives? (?:through|a|the|one))\b", re.I)
# A clause with no member of its own that still talks about the last one named: "..., making it a viable option",
# "Corviknight, with its bulk, could be a good option"
PRONOUN = re.compile(r"\b(?:it|its|it's|they|them|their|who|which)\b", re.I)
CONTINUES = re.compile(r"^\s*(?:could|can|would|should|will|may|might|is|makes|making|works|provides|gives|offers)\b", re.I)
NOT_THE_PICK = {"over", "than", "of", "not", "unlike", "except", "avoid", "avoiding"}


def _clauses(sentence):
    """(start, text) for each clause, so a clause knows where it sits in the sentence."""
    out, start = [], 0
    for m in CLAUSE.finditer(sentence):
        out.append((start, sentence[start:m.start()]))
        start = m.end()
    out.append((start, sentence[start:]))
    return out


def recommends_loser(sentence, losers, members, ohko=()):
    """A team member that the sentence recommends against this opponent although it loses the one on one, or None.
    Each un-negated recommend word is credited to the nearest member in its clause, or to the last member named
    before it when the clause only refers back to one ("making it a viable option"). A claim that a member survives
    counts when the opponent OHKOs it (`ohko`). "over X" or "instead of X" marks X as the alternative, not the pick."""
    sentence = POSITIVE_IDIOM.sub(" ", sentence)
    low_sentence = sentence.lower()
    named = []
    for n in members:
        for m in re.finditer(rf"\b{re.escape(n.lower())}\b", low_sentence):
            if not set(low_sentence[:m.start()].split()[-2:]) & NOT_THE_PICK:
                named.append((m.start(), n))
    for start, clause in _clauses(sentence):
        if LOSS.search(clause):
            continue
        spots = [(p - start, n) for p, n in named if start <= p < start + len(clause)]
        carried = None
        if not spots and (PRONOUN.search(clause) or CONTINUES.match(clause)):
            earlier = [(p, n) for p, n in named if p < start]
            carried = max(earlier)[1] if earlier else None
        if not spots and not carried:
            continue
        cues = [(c, False) for c in RECOMMEND.finditer(clause)] + [(c, False) for c in RECOMMEND_SOFT.finditer(clause)]
        cues += [(c, True) for c in SURVIVE_CUE.finditer(clause)]
        for cue, survives in cues:
            head = clause[:cue.start()].split()[-3:]
            if any(NEGATOR.fullmatch(w.strip(".,!?").lower()) or w.lower().endswith("n't") for w in head):
                continue
            who = min(spots, key=lambda s: abs(s[0] - cue.start()))[1] if spots else carried
            if who in (ohko if survives else losers):
                return who
    return None
