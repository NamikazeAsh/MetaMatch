from . import auditor as auditor_module
from .team import coverageCheck


ITEM_ABILITY_SYNERGIES = {
    "Drought":      {"must": ["Heat Rock"],              "reason": "Heat Rock extends sun from 5 to 8 turns"},
    "Drizzle":      {"must": ["Damp Rock"],              "reason": "Damp Rock extends rain from 5 to 8 turns"},
    "Sand Stream":  {"must": ["Smooth Rock"],            "reason": "Smooth Rock extends sand from 5 to 8 turns"},
    "Snow Warning": {"must": ["Icy Rock"],               "reason": "Icy Rock extends snow from 5 to 8 turns"},
    "Guts":         {"must": ["Flame Orb", "Toxic Orb"], "reason": "Guts requires a status condition to activate the Atk boost"},
    "Poison Heal":  {"must": ["Toxic Orb"],              "reason": "Toxic Orb is required to trigger Poison Heal recovery"},
    "Magic Guard":  {"prefer": ["Life Orb"],             "reason": "Magic Guard ignores Life Orb recoil, so the 1.3x boost is free"},
}

# Roles nearly every singles team wants. Cleric and Speed Control were dropped: Heal Bell and
# Aromatherapy are gone in SV, and "Speed Control" had no consistent definition across modules.
ROLE_TEXT = {
    "Hazard Setter": ("Hazard setter", "Stealth Rock or Spikes on one member wears down everything that switches in."),
    "Hazard Remover": ("Hazard removal", "Rapid Spin or Defog stops rocks from chipping your team on every switch."),
    "Pivot": ("Pivot", "U-turn, Volt Switch or Flip Turn lets you deal damage and switch out safely."),
}
CORE_ROLES = set(ROLE_TEXT)


def _and(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def get_suggestions(team):
    """
    Fully deterministic team analysis. No LLM.
    Checks item-ability synergies, role gaps, type coverage, and Smogon usage warnings.
    """
    audit_res = auditor_module.audit_team(team)

    # Team level: one line per core role plus type coverage, each marked ok or missing
    team_analysis = []
    for role, (label, why) in ROLE_TEXT.items():
        who = [p["Pokemon"] for p in team.values() if role in p.get("Roles", [])]
        team_analysis.append({"label": label, "ok": bool(who),
                              "text": f"{_and(who)}." if who else f"Missing. {why}"})
    try:
        uncovered = sorted(t for t, covered in coverageCheck(team).items() if not covered)
        team_analysis.append({"label": "Coverage", "ok": not uncovered,
                              "text": f"Nothing on the team hits {_and(uncovered)} super effectively." if uncovered
                              else "Something on the team hits every type super effectively."})
    except Exception:
        pass

    # Per member: a list of findings, empty when the set looks standard
    pokemon_specific = {}
    for p in team.values():
        name = p["Pokemon"]
        issues = []
        rule = ITEM_ABILITY_SYNERGIES.get(p.get("Ability", ""))
        if rule:
            allowed = rule.get("must") or rule.get("prefer", [])
            if p.get("Item") not in allowed:
                issues.append(f"{p['Ability']} works best with {' or '.join(allowed)}: {rule['reason']}.")
        for w in audit_res.get("warnings", []):
            if w["pokemon"] == name:
                more = f" Most run {w['suggestion']}." if w["category"] == "Item" else                     (f" More common: {w['suggestion']}." if w["suggestion"] else "")
                issues.append(f"{w['current']} is on only {w['usage']:.1f}% of {name} sets.{more}")
        pokemon_specific[name] = issues

    return {
        "team_analysis": team_analysis,
        "pokemon_specific": pokemon_specific,
    }
