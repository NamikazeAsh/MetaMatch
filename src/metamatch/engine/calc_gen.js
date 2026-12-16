// The calc generations MetaMatch uses, shared by the damage calc sidecar (calc_server.js) and the battle
// simulator's bot (sim/bot.js).
// Champions falls back to Gen 9 for what the newest regulation added (champions_additions.js). The calc's
// Champions mechanics (0.12.0) skip Choice Band, Choice Specs, Assault Vest, Transistor and more, so Champions
// calcs run on Gen 9 mechanics over the Champions data (see champions_additions.asGen9), with the game's own rule
// changes patched in (Toxic Boost 2x, Special Order; see champions_additions.calculate)
const calc = require('@smogon/calc');
const additions = require('./champions_additions');

const SV = calc.Generations.get(9);
const CHAMPIONS = additions.extend(calc.Generations.get(0), SV);
const GENS = {sv: SV, champions: additions.asGen9(CHAMPIONS, SV)};

// calculate(gen, attacker, defender, move, field) with each game's own rules
function calculate(gen, attacker, defender, move, field) {
  return (gen.champions ? additions.calculate : calc.calculate)(gen, attacker, defender, move, field);
}

module.exports = {calc, additions, GENS, calculate};
