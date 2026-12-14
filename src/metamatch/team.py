import re
import json
from .utils import fetch_pokemon_data, calculate_speed, fetch_move_data, sp_to_ev, parse_header
from .type_chart import TYPE_CHART
from . import config
from .engine.dex import dex_for_format, pokeapi_stats

# Abilities that make their holder immune to one attacking type
ABILITY_IMMUNITIES = {
    'levitate': 'ground', 'earth eater': 'ground',
    'volt absorb': 'electric', 'lightning rod': 'electric', 'motor drive': 'electric',
    'water absorb': 'water', 'storm drain': 'water', 'dry skin': 'water',
    'flash fire': 'fire', 'well-baked body': 'fire',
    'sap sipper': 'grass',
}
# Defensive abilities that multiply one type's damage (Showdown's ability text)
ABILITY_SCALES = {
    'thick fat': {'fire': 0.5, 'ice': 0.5},
    'heatproof': {'fire': 0.5},
    'water bubble': {'fire': 0.5},
    'purifying salt': {'ghost': 0.5},
    'fluffy': {'fire': 2.0},
}

# One "252 Atk" piece of an EVs or IVs line. Tolerates stray symbols ("252+ Atk", "252 Atk+") and extra spaces,
# so a hand edited paste never crashes the page
EV_PART = re.compile(r'\s*(\d+)\D*?\s+([A-Za-z]+)')
STAT_ALIASES = {'hp': 'HP', 'atk': 'Atk', 'def': 'Def', 'spa': 'SpA', 'spd': 'SpD', 'spe': 'Spe'}


def get_move_metadata(move_name):
    return fetch_move_data(move_name)


def looks_like_champions(teamRaw):
    """Heuristic: Champions exports have no Tera Type and every EVs line sums to at most 66 stat points."""
    if 'Tera Type:' in teamRaw:
        return False
    totals = []
    for line in teamRaw.split('\n'):
        line = line.strip()
        if line.startswith('EVs:'):
            vals = [p.strip().split(' ')[0] for p in line.split('EVs:')[1].split('/')]
            totals.append(sum(int(v) for v in vals if v.isdigit()))
    return bool(totals) and max(totals) <= config.CHAMPIONS_SP_TOTAL


def readTeam(teamRaw, format_id=config.DEFAULT_FORMAT):
    team = {}
    game = config.format_game(format_id)
    dex = dex_for_format(format_id)
    # Blocks are split on blank lines (whitespace only lines count)
    teamRaw = [b for b in re.split(r'\n[ \t]*\n', teamRaw.replace('\r\n', '\n').strip()) if b.strip()]
    
    types = ["normal", "fire", "water", "electric", "grass", "ice","fighting", "poison", "ground", "flying", "psychic", "bug","rock", "ghost", "dragon", "dark", "steel", "fairy"]
    team_weakness = {t: {"weak": 0, "resist": 0, "immune": 0, "pokemon": []} for t in types}
    
    # Natures that raise or lower Speed
    speed_plus = ["Timid", "Jolly", "Hasty", "Naive"]
    speed_minus = ["Brave", "Relaxed", "Quiet", "Sassy"]

    for i, block in enumerate(teamRaw):
        lines = block.strip().split('\n')
        poke_data = {
            'Pokemon': '',
            'Type': [],
            'Base Stats': {},
            'Speed': 0,       # final Speed stat, item included
            'Item': '',
            'Ability': '',
            'Shiny': False,
            'Tera Type': '',
            'EVs': {},        # Champions: EV equivalents of SP, so role thresholds still apply
            'SP': {},         # Champions stat points as exported
            'IVs': {},        # only the IVs the paste lists (Showdown omits 31s); Champions has none
            'Format': format_id,
            'Nature': '',
            'Moves': [],
            'Roles': [],
            'Comments': [],
            'Damage To': {},
            'Damage From': {}
        }

        # The paste, line by line
        poke_data['Pokemon'], poke_data['Item'] = parse_header(lines[0])
        for line in lines[1:]:
            line = line.strip()
            if line.startswith('Ability:'):
                poke_data['Ability'] = line.split('Ability:')[1].strip()
            elif line.startswith('Shiny:'):
                poke_data['Shiny'] = line.split('Shiny:')[1].strip().lower() == 'yes'
            elif line.startswith('Tera Type:'):
                poke_data['Tera Type'] = line.split('Tera Type:')[1].strip()
            elif line.startswith('EVs:'):
                for ev in line.split('EVs:')[1].split('/'):
                    m = EV_PART.match(ev)
                    if m:
                        val, stat = min(int(m.group(1)), 255), STAT_ALIASES.get(m.group(2).lower(), m.group(2))
                        if game == "champions":
                            # Champions exports keep the 'EVs:' label but the values are stat points
                            poke_data['SP'][stat] = val
                            poke_data['EVs'][stat] = sp_to_ev(val)
                        else:
                            poke_data['EVs'][stat] = val
            elif line.startswith('IVs:') and game != "champions":
                for iv in line.split('IVs:')[1].split('/'):
                    m = EV_PART.match(iv)
                    if m:
                        poke_data['IVs'][STAT_ALIASES.get(m.group(2).lower(), m.group(2))] = min(int(m.group(1)), 31)
            elif line.endswith('Nature'):
                poke_data['Nature'] = line.replace('Nature', '').strip()
            elif line.startswith('-'):
                move_name = line.strip('-').strip()
                dex_move = dex.move(move_name) if dex else None
                if dex_move:
                    move_data = {'type': dex_move['type'], 'power': dex_move['basePower'] or None,
                                 'accuracy': None, 'category': dex_move['category']}
                else:
                    move_data = get_move_metadata(move_name)
                poke_data['Moves'].append({
                    'name': move_name,
                    **move_data
                })

        # Types and base stats from the bundled dex (PokeAPI as fallback).
        # A held Mega Stone means the Pokemon battles as its Mega forme, with that forme's ability.
        species = dex.species(poke_data['Pokemon']) if dex else None
        # A paste that names the Mega forme itself ("Gengar-Mega @ Gengarite", as some builders write it) is the same
        # set as the base species holding its stone, so it is read the same way: base name, Mega forme and ability
        if species and species.get('baseSpecies') and '-Mega' in species['name'] and dex.species(species['baseSpecies']):
            poke_data['Pokemon'] = dex.species(species['baseSpecies'])['name']
            poke_data['Forme'] = species['name']
            if species['abilities']:
                poke_data['Mega Ability'] = species['abilities'][0]
        if species:
            mega = None if poke_data.get('Forme') else dex.mega_forme(species['name'], poke_data['Item'])
            if mega:
                species = dex.species(mega)
                poke_data['Forme'] = mega
                if species['abilities']:
                    poke_data['Mega Ability'] = species['abilities'][0]
            api_data = {'types': species['types'], 'stats': pokeapi_stats(species['baseStats'])}
        else:
            api_data = fetch_pokemon_data(poke_data['Pokemon'])
        if api_data:
            poke_data['Type'] = api_data['types']
            poke_data['Base Stats'] = api_data['stats']

            # Real Speed from base, investment, IVs, nature and item
            base_spe = api_data['stats'].get('speed', 100)
            ev_spe = poke_data['SP' if game == "champions" else 'EVs'].get('Spe', 0)
            nature_mod = 1.0
            if poke_data['Nature'] in speed_plus: nature_mod = 1.1
            elif poke_data['Nature'] in speed_minus: nature_mod = 0.9
            
            iv_spe = poke_data['IVs'].get('Spe', 31)
            poke_data['Speed'] = calculate_speed(base_spe, ev_spe, iv_spe, nature_mod, poke_data['Item'], game)
        else:
            # Neither the dex nor PokeAPI knows it
            poke_data['Type'] = [] 
            poke_data['Speed'] = 0

        # Type matchups, then the immunities abilities and Air Balloon add
        dmg_from, dmg_to = damageRelations(poke_data['Type'])

        ability = (poke_data.get('Mega Ability') or poke_data['Ability']).lower()
        item = poke_data['Item'].lower()

        if ability in ABILITY_IMMUNITIES:
            dmg_from[ABILITY_IMMUNITIES[ability]] = 0.0
        if item == 'air balloon':
            dmg_from['ground'] = 0.0

        # Abilities that scale one type's damage without granting an immunity
        for scaled, factor in ABILITY_SCALES.get(ability, {}).items():
            dmg_from[scaled] = dmg_from.get(scaled, 1.0) * factor

        poke_data['Damage From'] = dmg_from
        poke_data['Damage To'] = dmg_to

        for dmg in dmg_from:
            if dmg_from[dmg] > 1:
                team_weakness[dmg]['weak'] += 1
                team_weakness[dmg]['pokemon'].append(poke_data['Pokemon'])
            elif dmg_from[dmg] == 0:
                team_weakness[dmg]['immune'] += 1
            elif dmg_from[dmg] < 1:
                team_weakness[dmg]['resist'] += 1

        team[i] = poke_data


    return team,team_weakness


def detectRole(team):
    
    # The shared move lists (engine/moves.py): pivots, hazards and priority come from Showdown's move data
    from metamatch.engine import moves as move_lists
    hazard_moves, removal_moves, setup_moves = set(move_lists.HAZARDS), set(move_lists.REMOVAL), move_lists.SETUP
    support_moves = {"Wish", "Protect", "Heal Bell", "Aromatherapy", "Thunder Wave", "Taunt", "Toxic", "Leech Seed", "Encore", "Light Screen", "Reflect", "Aurora Veil", "Memento", "Parting Shot", "Healing Wish", "Lunar Dance"}
    pivot_moves = set(move_lists.PIVOTS)
    recovery_moves = set(move_lists.RECOVERY)
    status_moves = {"Will-O-Wisp", "Toxic", "Thunder Wave", "Sleep Powder", "Spore", "Glare", "Nuzzle"}
    trapping_moves = {"Block", "Mean Look", "Spider Web", "Shadow Tag", "Arena Trap", "Magnet Pull"}
    ko_moves = {"Destiny Bond", "Explosion", "Self-Destruct", "Final Gambit", "Memento"}
    cleric_moves = {"Heal Bell", "Aromatherapy", "Refresh", "Natural Cure"}
    screen_moves = {"Light Screen", "Reflect", "Aurora Veil"}
    trickroom_moves = {"Trick Room"}
    weather_setter_abilities = {"drizzle", "drought", "sand stream", "snow warning", "orichalcum pulse", "hadron engine"}
    weather_abilities = {"swift swim": "rain", "chlorophyll": "sun", "sand rush": "sand", "sand force": "sand", "sand veil": "sand", "snow cloak": "snow", "solar power": "sun", "slush rush": "snow"}
    choice_items = {"choice scarf": "Speed Control","choice band": "Physical Breaker","choice specs": "Special Breaker"}
    offensive_items = {"life orb", "expert belt", "muscle band", "wise glasses"}
    utility_items = {"mental herb", "lum berry", "sitrus berry", "wiki berry", "mago berry", "aguav berry", "figy berry", "iapapa berry"}

    # Paradox abilities only count as weather abuse when the team brings the field that powers them
    team_abilities = {str(p.get("Mega Ability") or p.get("Ability", "")).lower() for p in team.values()}
    if team_abilities & {"drought", "orichalcum pulse"}:
        weather_abilities["protosynthesis"] = "sun"
    if team_abilities & {"electric surge", "hadron engine"}:
        weather_abilities["quark drive"] = "electric"

    for poke in team:
        raw_moves = team[poke].get("Moves", [])
        move_names = []
        for move in raw_moves:
            if isinstance(move, dict):
                name = move.get("name")
                if name:
                    move_names.append(name)
            elif isinstance(move, str):
                move_names.append(move)
        moves = set(move_names)

        item = team[poke]["Item"].lower()
        ability = team[poke].get("Ability", "").lower()
        ptypes = {t.lower() for t in team[poke].get("Type", [])}
        evs = team[poke]["EVs"]
        
        # Core roles
        if any(move in moves for move in hazard_moves):
            team[poke]["Roles"].append("Hazard Setter")
        if any(move in moves for move in removal_moves):
            team[poke]["Roles"].append("Hazard Remover")
        if any(move in moves for move in setup_moves):
            team[poke]["Roles"].append("Setup Sweeper")
        if any(move in moves for move in support_moves):
            team[poke]["Roles"].append("Support")
        if any(move in moves for move in pivot_moves):
            team[poke]["Roles"].append("Pivot")
        
        # Phazers
        phazing_moves = {"Roar", "Whirlwind", "Dragon Tail", "Circle Throw", "Yawn", "Perish Song", "Red Card"}
        if any(move in moves for move in phazing_moves) or item == "red card":
            team[poke]["Roles"].append("Forced Switcher")

        # Stallbreakers: Taunt, Encore and the like on a set with real attacking investment
        stallbreak_moves = {"Taunt", "Encore", "Substitute", "Disable", "Torment"}
        if any(move in moves for move in stallbreak_moves):
            if evs.get("Atk", 0) > 100 or evs.get("SpA", 0) > 100:
                team[poke]["Roles"].append("Stallbreaker")

        # Defensive roles
        if any(move in moves for move in recovery_moves):
            if evs.get('HP', 0) > 100 or evs.get('Def', 0) > 200 or evs.get('SpD', 0) > 200:
                team[poke]["Roles"].append("Wall")
        if (evs.get('HP', 0) + evs.get('Def', 0) + evs.get('SpD', 0)) >= 400:
            team[poke]["Roles"].append("Tank")
        if item == "assault vest":
            team[poke]["Roles"].append("Special Tank")
        if any(move in moves for move in status_moves) and (evs.get('HP', 0) > 150 or evs.get('Def', 0) > 150):
            team[poke]["Roles"].append("Status Spreader")
        
        # Offensive roles
        if evs.get("Atk", 0) >= 252:
            team[poke]["Roles"].append("Physical Sweeper")
        if evs.get("SpA", 0) >= 252:
            team[poke]["Roles"].append("Special Sweeper")
        if evs.get("Spe", 0) >= 252 and (evs.get("Atk", 0) >= 200 or evs.get("SpA", 0) >= 200):
            team[poke]["Roles"].append("Fast Sweeper")
        # A priority attack (Thunderclap, Grassy Glide with Grassy Surge...) picks off weakened foes before they move
        own = [team[poke].get("Ability"), team[poke].get("Mega Ability")]
        if any(move_lists.is_priority(move, own) for move in moves):
            team[poke]["Roles"].append("Priority User")
            team[poke]["Roles"].append("Revenge Killer")
        
        # Specialized roles
        if item in choice_items:
            team[poke]["Roles"].append(choice_items[item])
        if item == "life orb" or item in offensive_items:
            team[poke]["Roles"].append("Wallbreaker")
        if "prankster" in ability and any(move in moves for move in support_moves):
            team[poke]["Roles"].append("Prankster Support")
        if item == "focus sash" and evs.get("Spe", 0) >= 200:
            team[poke]["Roles"].append("Lead")
        if "intimidate" in ability:
            team[poke]["Roles"].append("Intimidate Support")
        if item == "rocky helmet" or ability in ["rough skin", "iron barbs"]:
            team[poke]["Roles"].append("Contact Punisher")
        if "magic bounce" in ability or "mirror armor" in ability:
            team[poke]["Roles"].append("Status Absorber")
        if evs.get("HP", 0) >= 252 and (evs.get("Atk", 0) >= 100 or evs.get("SpA", 0) >= 100):
            team[poke]["Roles"].append("Bulky Attacker")
            
        # Weather/Terrain setters
        weather_moves = {"Sunny Day", "Rain Dance", "Sandstorm", "Hail", "Snow"}
        terrain_moves = {"Electric Terrain", "Grassy Terrain", "Misty Terrain", "Psychic Terrain"}
        
        if any(move in moves for move in weather_moves) or ability in [a.lower() for a in weather_setter_abilities]:
            team[poke]["Roles"].append("Weather Setter")
        if any(move in moves for move in terrain_moves):
            team[poke]["Roles"].append("Terrain Setter")
            
        # Advanced utility roles
        if any(move in moves for move in trapping_moves) or "shadow tag" in ability or "arena trap" in ability or "magnet pull" in ability:
            team[poke]["Roles"].append("Trapper")
        if any(move in moves for move in ko_moves):
            team[poke]["Roles"].append("Sacrificial")
        if any(move in moves for move in cleric_moves) or "natural cure" in ability:
            team[poke]["Roles"].append("Cleric")
        if any(move in moves for move in screen_moves):
            team[poke]["Roles"].append("Screen Setter")
        if any(move in moves for move in trickroom_moves):
            team[poke]["Roles"].append("Trick Room Setter")
            
        # Mixed attackers
        if evs.get("Atk", 0) >= 100 and evs.get("SpA", 0) >= 100:
            team[poke]["Roles"].append("Mixed Attacker")
            
        # Weather abusers, then roles that come from typing, items and abilities
        if ability in weather_abilities:
            team[poke]["Roles"].append("Weather Abuser")
        if "ghost" in ptypes:
            team[poke]["Roles"].append("Spin Blocker")
        if item == "heavy-duty boots" or "magic guard" in ability:
            team[poke]["Roles"].append("Hazard Immune")
        if "regenerator" in ability:
            team[poke]["Roles"].append("Pivot")  # Regenerator rewards switching out
        if "guts" in ability or "quick feet" in ability:
            team[poke]["Roles"].append("Status Absorber")
        if evs.get("HP", 0) <= 4 and evs.get("Def", 0) <= 4 and evs.get("SpD", 0) <= 4:
            team[poke]["Roles"].append("Glass Cannon")
            
        # Utility items
        if item in utility_items:
            team[poke]["Roles"].append("Utility")
            
        # Z-Crystals (older generations only)
        if item.startswith("z-"):
            team[poke]["Roles"].append("Z-Move User")
            
        # Speed control
        if evs.get("Spe", 0) >= 252 and any(move in moves for move in {"Sticky Web", "Thunder Wave", "Icy Wind"}):
            team[poke]["Roles"].append("Speed Control")
            
        # Baton Pass chains
        if "Baton Pass" in moves and any(move in setup_moves for move in moves):
            team[poke]["Roles"].append("Baton Passer")
            
            
        team[poke]["Roles"] = list(dict.fromkeys(team[poke]["Roles"]))   # first seen order, the same every run
        
    return team


def addComments(team):
    
    tera_types = ["normal", "fire", "water", "electric", "grass", "ice","fighting", "poison", "ground", "flying", "psychic", "bug","rock", "ghost", "dragon", "dark", "steel", "fairy"]
    
    for poke in team:
        
        if len(team[poke]["Moves"]) != 4:
            team[poke]["Comments"].append("Missing moves")
        if config.format_game(team[poke].get("Format")) == "champions":
            sp = team[poke].get("SP", {})
            if sum(sp.values()) > config.CHAMPIONS_SP_TOTAL:
                team[poke]["Comments"].append(f"Over {config.CHAMPIONS_SP_TOTAL} stat points")
            elif sum(sp.values()) < config.CHAMPIONS_SP_TOTAL:
                team[poke]["Comments"].append("Missing stat points")
            if any(v > config.CHAMPIONS_SP_MAX for v in sp.values()):
                team[poke]["Comments"].append(f"Stat above {config.CHAMPIONS_SP_MAX} points")
        else:
            if sum(team[poke]["EVs"].values()) != 508:
                team[poke]["Comments"].append("Missing EV values")
            if team[poke]["Tera Type"].lower() not in tera_types:
                team[poke]["Comments"].append("Has improper tera type")
        if team[poke]["Item"] == "":
            team[poke]["Comments"].append("Has no item")


def damageRelations(ptypes):
    damage_d = {}
    attack_d = {}
    all_types = list(TYPE_CHART.keys())
    lower_to_title = {t.lower(): t for t in all_types}

    for raw_ptype in ptypes:
        ptype_lower = raw_ptype.lower()
        ptype = lower_to_title.get(ptype_lower)
        if not ptype:
            continue

        # Incoming damage against this defending type
        for atk_type in all_types:
            mult = TYPE_CHART.get(atk_type, {}).get(ptype, 1.0)
            if mult != 1.0:
                atk_key = atk_type.lower()
                damage_d[atk_key] = damage_d.get(atk_key, 1.0) * mult

    # Outgoing STAB pressure: best multiplier any of the attacker's own types gets into each defending type
    own_types = [lower_to_title[t.lower()] for t in ptypes if t.lower() in lower_to_title]
    if own_types:
        for def_type in all_types:
            mult = max(TYPE_CHART.get(t, {}).get(def_type, 1.0) for t in own_types)
            if mult != 1.0:
                attack_d[def_type.lower()] = mult

    return damage_d, attack_d


def coverageCheck(team):
    
    coverage = {'Normal': False,'Fire': False,'Water': False,'Electric': False,'Grass': False,'Ice': False,'Fighting': False,
    'Poison': False,'Ground': False,'Flying': False,'Psychic': False,'Bug': False,'Rock': False,
    'Ghost': False,'Dragon': False,'Dark': False,'Steel': False,'Fairy': False}
    
    # A type is covered when some damaging move on the team hits it super effectively
    for poke in team:
        for move in team[poke]['Moves']:
            m_type = move.get('type')
            if move.get('category') == 'Status' or m_type not in TYPE_CHART:
                continue
            for def_type in coverage:
                if TYPE_CHART[m_type].get(def_type, 1.0) >= 2.0:
                    coverage[def_type] = True

    return coverage


def save_analysis(team, coverage, team_weakness):
    with open(config.JSON_DIR / "team.json", "w") as f:
        json.dump(team, f, indent=2)
    with open(config.JSON_DIR / "coverage.json", "w") as f:
        json.dump(coverage, f, indent=2)
    with open(config.JSON_DIR / "team_weak.json","w") as f:
        json.dump(team_weakness,f,indent=2)


if __name__ == "__main__":
    teamRaw = """Araquanid @ Mental Herb  
    Ability: Water Bubble  
    Shiny: Yes  
    Tera Type: Ghost  
    EVs: 252 HP / 252 Def / 4 SpD  
    Impish Nature  
    - Lunge  
    - Liquidation  
    - Sticky Web  
    - Endeavor

    Cinderace @ Shuca Berry  
    Ability: Blaze  
    Tera Type: Fairy
    EVs: 252 Atk / 4 Def / 252 Spe  
    Jolly Nature  
    - Swords Dance  
    - Pyro Ball  
    - Gunk Shot  
    - Sucker Punch  

    Kingambit @ Black Glasses  
    Ability: Supreme Overlord  
    Tera Type: Dark  
    EVs: 252 Atk / 4 SpD / 252 Spe  
    Adamant Nature  
    - Swords Dance  
    - Kowtow Cleave  
    - Iron Head  
    - Sucker Punch  

    Dragonite @ Lum Berry  
    Ability: Multiscale  
    Tera Type: Ground  
    EVs: 252 Atk / 4 SpD / 252 Spe  
    Adamant Nature      
    - Earthquake  
    - Dragon Tail  

    Iron Treads @ Booster  
    Ability: Quark Drive  
    Tera Type: Ghost  
    EVs: 252 Atk / 4 SpD / 252 Spe  
    Adamant Nature  
    - Rapid Spin  
    - Iron Head  
    - Supercell Slam  

    Pecharunt @ Air Balloon  
    Ability: Poison Puppeteer  
    Tera Type: Fighting  
    EVs: 252 SpA / 4 SpD / 252 Spe  
    Timid Nature  
    - Nasty Plot  
    - Shadow Ball  
    - Malignant Chain 
    - Tera Blast
    """ 

    team,team_weakness = readTeam(teamRaw)
    detectRole(team)
    addComments(team)
    coverage = coverageCheck(team)
    save_analysis(team, coverage, team_weakness)
