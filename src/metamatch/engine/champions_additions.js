// Pokemon Champions' newest regulation brings Pokemon, Mega formes, items, moves and abilities that the pinned
// @smogon/calc (0.12.0) doesn't carry in its Champions data yet: Heatran, Latios and Latias with their Megas, Assault
// Vest, Choice Specs and more. Its Gen 9 data has every one of them, so the Champions generation falls back to Gen 9
// for the names listed in data/json/champions_additions.json, and only those. Drop an entry once a calc release ships it.
//
// Used by calc_server.js (damage calcs) and export_dex.js (dex_champions.json).
// The list is rebuilt from the game's own battle data by scripts/update_champions_ranked.py:
//   node src/metamatch/engine/champions_additions.js build <meta-singles.json>
const fs = require('fs');
const path = require('path');
const calc = require('@smogon/calc');

const FILE = path.resolve(__dirname, '..', '..', '..', 'data', 'json', 'champions_additions.json');
const KINDS = ['species', 'items', 'moves', 'abilities'];

function load() {
  try {
    return JSON.parse(fs.readFileSync(FILE, 'utf8'));
  } catch (e) {
    return {};
  }
}

// Mega abilities the pinned data has wrong for Champions (Showdown's pokedex.ts has the game's)
const MEGA_ABILITIES = {
  'Heatran-Mega': 'Water Compaction', 'Hawlucha-Mega': 'No Guard', 'Skarmory-Mega': 'Stalwart',
  'Tatsugiri-Curly-Mega': 'Special Order', 'Tatsugiri-Droopy-Mega': 'Special Order',
  'Tatsugiri-Stretchy-Mega': 'Special Order',
};
const FIXED_ABILITY = new Map(Object.entries(MEGA_ABILITIES).map(([k, v]) => [calc.toID(k), v]));

// Champions entry with Gen 9's fields filled in where the pinned data left them out: a few moves (Anchor Shot,
// Gear Grind, Bolt Beak, Fishious Rend) carry only their Champions base power, no type or category
function patched(kind, entry, other) {
  if (!entry) return entry;
  if (kind === 'moves' && !entry.type && other && other.type) {
    return Object.assign(Object.create(Object.getPrototypeOf(other)), other, {basePower: entry.basePower ?? other.basePower});
  }
  if (kind === 'species' && FIXED_ABILITY.has(entry.id) && entry.abilities[0] !== FIXED_ABILITY.get(entry.id)) {
    return Object.assign(Object.create(Object.getPrototypeOf(entry)), entry, {abilities: {0: FIXED_ABILITY.get(entry.id)}});
  }
  return entry;
}

// Gives `champions` (Generations.get(0)) the listed entries from `sv` (Generations.get(9)), for lookups and iteration,
// with the fixes above
function extend(champions, sv, additions = load()) {
  if (champions.extended) return champions;
  for (const kind of KINDS) {
    const ids = new Set((additions[kind] || []).map(calc.toID));
    const own = champions[kind], other = sv[kind];
    const get = own.get.bind(own);
    const iterate = own[Symbol.iterator].bind(own);
    const cache = new Map();
    const lookup = id => {
      if (!cache.has(id)) {
        const mine = get(id);
        cache.set(id, mine ? patched(kind, mine, other.get(id)) : ids.has(id) ? patched(kind, other.get(id)) : undefined);
      }
      return cache.get(id);
    };
    own.get = lookup;
    own[Symbol.iterator] = function* () {
      for (const e of iterate()) yield lookup(e.id);
      for (const id of ids) if (!get(id) && other.get(id)) yield lookup(id);
    };
  }
  champions.extended = true;
  return champions;
}

// The Champions data on Gen 9 mechanics. The pinned calc's Champions mechanics leave out Choice Band, Choice Specs,
// Assault Vest, Transistor, Dragon's Maw, Crush Grip and other things Gen 9 handles, and otherwise match Gen 9's.
// Stats stay the game's: statPointOptions turns stat points into the Gen 9 EVs that give the same numbers at level 50.
function asGen9(champions, sv) {
  const view = Object.create(champions);
  view.num = 9;
  view.champions = true;
  return view;
}

// Where the game's rules differ from Gen 9's inside a damage calc (Pokemon Showdown's data/mods/champions, MIT):
//   Toxic Boost: physical attacks have 2x power while poisoned, not 1.5x (mods/champions/abilities.ts)
//   Special Order (Mega Tatsugiri): +1 Sp. Atk on every switch in, applied like Download (data/abilities.ts)
//   Aura Guard (Mega Lucario Z): Mold Breaker ignores it (breakable in data/abilities.ts; the calc's Champions
//   mechanics list it, its Gen 9 list predates it)
//   Mega Sol (Mega Meganium): its moves see sun even under other weather (sim/pokemon.ts effectiveWeather), so rain,
//   sand or snow don't halve its Solar Beam, and sand's Rock Sp. Def and snow's Ice Defense boosts don't apply to it
// Gen 9 already models the rest of the new Mega abilities: Dragonize, Mega Sol's sun boost and Weather Ball, Piercing
// Drill, Fire Mane, Aura Guard's halving and Eelevate's Ground immunity. Each patch is an exact text swap in the pinned calc 0.12.0 Gen 9 mechanics;
// when one no longer matches (a calc upgrade), calcs fall back to plain Gen 9 and say so on stderr.
const MECHANICS_PATCHES = [
  ["        (attacker.hasAbility('Toxic Boost') &&\n            attacker.hasStatus('psn', 'tox') && move.category === 'Physical') ||\n", ''],
  ["    if (field.attackerSide.isCharge && move.hasType('Electric')) {",
    "    if (attacker.hasAbility('Toxic Boost') && attacker.hasStatus('psn', 'tox') && move.category === 'Physical') {\n" +
    "        bpMods.push(8192);\n        desc.attackerAbility = attacker.ability;\n    }\n" +
    "    if (field.attackerSide.isCharge && move.hasType('Electric')) {"],
  ["    (0, util_2.checkIntrepidSword)(defender, gen);\n",
    "    (0, util_2.checkIntrepidSword)(defender, gen);\n" +
    "    for (var so of [attacker, defender]) if (so.hasAbility('Special Order')) so.boosts.spa = Math.min(6, so.boosts.spa + 1);\n"],
  ["defender.hasAbility('Armor Tail', 'Aroma Veil', 'Aura Break', ", "defender.hasAbility('Armor Tail', 'Aroma Veil', 'Aura Break', 'Aura Guard', "],
  ["    else if (move.named('Solar Beam', 'Solar Blade') &&\n        field.hasWeather(",
    "    else if (move.named('Solar Beam', 'Solar Blade') && !attacker.hasAbility('Mega Sol') &&\n        field.hasWeather("],
  ["    if (field.hasWeather('Sand') && defender.hasType('Rock') && !hitsPhysical) {",
    "    if (field.hasWeather('Sand') && defender.hasType('Rock') && !hitsPhysical && !attacker.hasAbility('Mega Sol')) {"],
  ["    if (field.hasWeather('Snow') && defender.hasType('Ice') && hitsPhysical) {",
    "    if (field.hasWeather('Snow') && defender.hasType('Ice') && hitsPhysical && !attacker.hasAbility('Mega Sol')) {"],
];

let championsCalc = null;
// calculate(gen, attacker, defender, move, field) with the Champions rules above, in place of calc.calculate
function calculate(gen, attacker, defender, move, field) {
  if (!championsCalc) {
    try {
      const Module = require('module');
      const file = require.resolve('@smogon/calc/dist/mechanics/gen789');
      let src = fs.readFileSync(file, 'utf8');
      for (const [from, to] of MECHANICS_PATCHES) {
        if (!src.includes(from)) throw new Error(`calc text changed near: ${from.trim().slice(0, 60)}`);
        src = src.replace(from, to);
      }
      const mod = new Module(file, module);
      mod.filename = file;
      mod.paths = Module._nodeModulePaths(path.dirname(file));
      mod._compile(src, file);
      championsCalc = mod.exports.calculateSMSSSV;
    } catch (e) {
      process.stderr.write(`Champions rule patches not applied, using plain Gen 9 mechanics: ${e.message}\n`);
      championsCalc = (g, a, d, m, f) => calc.calculate(g, a, d, m, f);
      return championsCalc(gen, attacker, defender, move, field);
    }
  }
  return championsCalc(gen, attacker.clone(), defender.clone(), move.clone(), field ? field.clone() : new calc.Field());
}

// Level 50 and 31 IVs, with EVs 8 * SP - 4 (0 stays 0): floor((2B + 31 + 2SP - 1) / 2) + 5 = B + SP + 20, and HP
// B + SP + 75, exactly the game's stat formula for every spread
function statPointOptions(options) {
  const evs = {};
  for (const [stat, sp] of Object.entries(options.evs || {})) evs[stat] = sp > 0 ? Math.min(252, 8 * sp - 4) : 0;
  return {level: 50, ivs: {hp: 31, atk: 31, def: 31, spa: 31, spd: 31, spe: 31}, evs};
}

// What the game's data uses that Champions lacks and Gen 9 has, plus the Mega formes its new stones unlock
function build(metaFile) {
  const champions = calc.Generations.get(0), sv = calc.Generations.get(9);
  const pokemon = JSON.parse(fs.readFileSync(metaFile, 'utf8')).pokemon || [];
  const names = {
    species: pokemon.map(p => p.name),
    items: pokemon.flatMap(p => (p.items || []).map(i => i[0])),
    moves: pokemon.flatMap(p => (p.moves || []).map(m => m[0])),
    abilities: pokemon.flatMap(p => (p.abilities || []).map(a => a[0])),
  };
  const out = {};
  for (const kind of KINDS) {
    out[kind] = [...new Set(names[kind])].filter(n => !champions[kind].get(calc.toID(n)) && sv[kind].get(calc.toID(n)))
      .map(n => sv[kind].get(calc.toID(n)).name).sort();
  }
  // A new stone (Heatranite) needs the forme it turns its holder into (Heatran-Mega)
  const {MEGA_STONES} = require('@smogon/calc/dist/data/items');
  for (const stone of out.items) {
    for (const forme of Object.values(MEGA_STONES[stone] || {})) {
      if (!champions.species.get(calc.toID(forme)) && sv.species.get(calc.toID(forme))) out.species.push(forme);
    }
  }
  // A Pokemon new to the game also needs its other formes (Tatsugiri's Megas) when Gen 9 has them
  for (const name of [...out.species]) {
    for (const forme of sv.species.get(calc.toID(name)).otherFormes || []) {
      if (/-Mega/.test(forme) && !champions.species.get(calc.toID(forme)) && sv.species.get(calc.toID(forme))) out.species.push(forme);
    }
  }
  out.species = [...new Set(out.species)].sort();
  out.note = 'Names the game uses that @smogon/calc 0.12.0 lacks for Champions; borrowed from its Gen 9 data.';
  fs.writeFileSync(FILE, JSON.stringify(out, null, 1));
  return out;
}

module.exports = {extend, load, build, asGen9, statPointOptions, calculate, MEGA_ABILITIES};

if (require.main === module && process.argv[2] === 'build') {
  const out = build(process.argv[3]);
  console.log(KINDS.map(k => `${k}: ${out[k].length}`).join(', '));
}
