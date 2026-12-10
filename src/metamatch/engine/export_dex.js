// Exports species, moves and items from the pinned @smogon/calc data to data/json/dex_<game>.json,
// so Python gets types, base stats, Mega formes and move data without hitting PokeAPI.
// Run: node src/metamatch/engine/export_dex.js
const fs = require('fs');
const path = require('path');
const calc = require('@smogon/calc');

const OUT_DIR = path.resolve(__dirname, '..', '..', '..', 'data', 'json');
const GAMES = {sv: 9, champions: 0};

for (const [game, num] of Object.entries(GAMES)) {
  // Champions also gets what the newest regulation added, borrowed from Gen 9 (champions_additions.js)
  const gen = num === 0 ? require('./champions_additions').extend(calc.Generations.get(0), calc.Generations.get(9))
    : calc.Generations.get(num);
  const dex = {species: {}, moves: {}, items: {}, abilities: [...gen.abilities].map(a => a.name), typeChart: {}};
  for (const t of gen.types) {
    if (t.name === '???' || t.name === 'Stellar') continue;
    dex.typeChart[t.name] = Object.fromEntries(Object.entries(t.effectiveness).filter(([d]) => d !== '???' && d !== 'Stellar'));
  }
  for (const s of gen.species) {
    dex.species[s.name] = {
      types: s.types,
      baseStats: s.baseStats,
      abilities: Object.values(s.abilities || {}),
      ...(s.baseSpecies ? {baseSpecies: s.baseSpecies} : {}),
      ...(s.otherFormes ? {otherFormes: s.otherFormes} : {}),
    };
  }
  for (const m of gen.moves) {
    if (m.name === '(No Move)') continue;
    // Champions data leaves category off status moves
    dex.moves[m.name] = {type: m.type, category: m.category || 'Status', basePower: m.basePower || 0, priority: m.priority || 0};
    // Stages the user's attacking stat drops after each use (Draco Meteor 2, Make It Rain 1), for KO counts over turns
    let drops = 0;
    try { drops = new calc.Move(gen, m.name).dropsStats || 0; } catch (e) { drops = 0; }
    if (drops) dex.moves[m.name].selfDrop = drops;
  }
  for (const i of gen.items) {
    dex.items[i.name] = i.megaStone ? {megaStone: i.megaStone} : {};
  }
  const file = path.join(OUT_DIR, `dex_${game}.json`);
  fs.writeFileSync(file, JSON.stringify(dex));
  console.log(`${file}: ${Object.keys(dex.species).length} species, ${Object.keys(dex.moves).length} moves, ${Object.keys(dex.items).length} items`);
}
