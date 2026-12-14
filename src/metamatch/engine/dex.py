"""
Offline Pokedex exported from the pinned @smogon/calc package (see export_dex.js).
Gives types, base stats, Mega formes, moves and display names for SV and Champions
without PokeAPI, and matches exactly what the damage calc uses.
"""
import json
import re
import unicodedata
from functools import lru_cache

from metamatch import config

# PokeAPI stat names, which the rest of the app already uses for "Base Stats"
POKEAPI_STATS = {"hp": "hp", "atk": "attack", "def": "defense", "spa": "special-attack", "spd": "special-defense", "spe": "speed"}


# Formes a Pokemon only takes mid battle (Showdown's battleOnly, Megas aside): teams register the base, and replays
# and the calc may name the forme. Aegislash-Both is the calc's own Stance Change forme.
BATTLE_ONLY = {
    "Aegislash-Blade": "Aegislash", "Aegislash-Both": "Aegislash", "Castform-Rainy": "Castform",
    "Castform-Snowy": "Castform", "Castform-Sunny": "Castform", "Mimikyu-Busted": "Mimikyu",
    "Morpeko-Hangry": "Morpeko", "Palafin-Hero": "Palafin", "Cramorant-Gulping": "Cramorant",
    "Cramorant-Gorging": "Cramorant", "Eiscue-Noice": "Eiscue", "Minior-Meteor": "Minior",
    "Wishiwashi-School": "Wishiwashi", "Darmanitan-Zen": "Darmanitan", "Meloetta-Pirouette": "Meloetta",
}


def to_id(name):
    """Showdown style id: 'Landorus-Therian' -> 'landorustherian'. Accents are dropped first, so 'Flabébé' finds
    'flabebe' the way Showdown's own aliases do."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", plain.lower())


class Dex:
    def __init__(self, data):
        self.species_data = data["species"]
        self.move_data = data["moves"]
        self.item_data = data["items"]
        self._species = {to_id(n): n for n in self.species_data}
        # A few Pokemon are only filed under formes (Aegislash-Shield, Aegislash-Blade): their plain name, which
        # usage stats and team preview use, points at the forme a battle starts in
        for n, d in self.species_data.items():
            base = d.get("baseSpecies") or ""
            plain = n.split("-")[0]
            if base.startswith(f"{plain}-") and to_id(plain) not in self._species:
                shield = f"{plain}-Shield"
                self._species[to_id(plain)] = shield if shield in self.species_data else base
        self._moves = {to_id(n): n for n in self.move_data}
        self._items = {to_id(n): n for n in self.item_data}
        self._abilities = {to_id(n): n for n in data.get("abilities", [])}
        # Abilities new to a game (Champions' Mega abilities such as Special Order) appear on their species before the
        # calc's own ability list has them, so their display names are taken from the species too
        for d in self.species_data.values():
            for a in d.get("abilities") or []:
                self._abilities.setdefault(to_id(a), a)
        self.type_chart = data.get("typeChart", {})  # attacking type -> defending type -> multiplier

    @property
    def ability_names(self):
        return list(self._abilities.values())

    def species(self, name):
        """{'name', 'types', 'baseStats', 'abilities', ...} or None."""
        display = self._species.get(to_id(name))
        return {"name": display, **self.species_data[display]} if display else None

    def move(self, name):
        display = self._moves.get(to_id(name))
        return {"name": display, **self.move_data[display]} if display else None

    def move_name(self, name):
        return self._moves.get(to_id(name))

    def item_name(self, name):
        return self._items.get(to_id(name))

    def ability_name(self, name):
        return self._abilities.get(to_id(name))

    def mega_forme(self, species_name, item):
        """The forme a held Mega Stone turns this species into, or None."""
        display = self._items.get(to_id(item))
        stones = self.item_data.get(display, {}).get("megaStone", {}) if display else {}
        species = self.species(species_name)
        return stones.get(species["name"]) if species else None


def mega_label(forme):
    """A forme as players say it: Raichu-Mega-Y -> Mega Raichu Y, Lucario-Mega-Z -> Mega Lucario Z. Other names come
    back as they are."""
    if "-Mega" not in (forme or ""):
        return forme
    base, _, rest = forme.partition("-Mega")
    return " ".join(["Mega", base] + [x for x in rest.split("-") if x])


@lru_cache(maxsize=2)
def get_dex(game="sv"):
    """Dex for 'sv' or 'champions', or None if the export hasn't been generated."""
    path = config.JSON_DIR / f"dex_{game}.json"
    try:
        with open(path, encoding="utf-8") as f:
            return Dex(json.load(f))
    except (OSError, json.JSONDecodeError):
        return None


def dex_for_format(format_id):
    return get_dex(config.format_game(format_id))


def pokeapi_stats(base_stats):
    """Calc stat keys ('spe') -> the PokeAPI keys ('speed') stored on analysed teams."""
    return {POKEAPI_STATS[k]: v for k, v in base_stats.items()}
