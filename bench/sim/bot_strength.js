// Bot strength check: the heuristic bot against random play and against a max damage bot, on the Champions Ranked
// sample teams (data/json/sample_teams.json). Mirror games: both sides get the same team and the same three in the
// same order, so only the play differs; the heuristic bot alternates sides.
//   node bench/sim/bot_strength.js [games=1000] [temperature]
// Targets (docs/research/sim_plan_2026_12_16.md): 95%+ against random, 60%+ against max damage.
const path = require('path');
const fs = require('fs');
const SIM = path.join(__dirname, '..', '..', 'src', 'metamatch', 'engine', 'sim');
const {Teams} = require(path.join(SIM, 'node_modules', 'pokemon-showdown'));
const {playGame} = require(path.join(SIM, 'worker.js'));
const {makeRng} = require(path.join(SIM, 'bot.js'));

const N = +process.argv[2] || 1000;
const temperature = process.argv[3] && !isNaN(+process.argv[3]) ? +process.argv[3] : undefined;
// Which bot to test and which rivals: node bench/sim/bot_strength.js 400 - lookahead heuristic,random
const HERO = process.argv[4] || 'heuristic';
const RIVALS = (process.argv[5] || 'random,maxdamage').split(',');
const samples = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'data', 'json', 'sample_teams.json'), 'utf8'))
  .filter(t => t.format === 'championsranked')
  .map(t => Teams.import(t.team).map(s => [{species: s.species, item: s.item, ability: s.ability, moves: s.moves,
    nature: s.nature, evs: s.evs}]));

function trio(rng) {
  const idx = [0, 1, 2, 3, 4, 5];
  for (let i = 5; i > 0; i--) { const j = Math.floor(rng() * (i + 1)); [idx[i], idx[j]] = [idx[j], idx[i]]; }
  return idx.slice(0, 3);
}

for (const rival of RIVALS) {
  const rng = makeRng(7);
  let won = 0, lost = 0, draws = 0, errors = 0, turns = 0;
  const t0 = Date.now();
  for (let g = 0; g < N; g++) {
    const ta = samples[g % samples.length], tb = ta;
    const heurIsA = g % 2 === 0;
    const picked = trio(rng);
    const job = {a: picked, b: picked, seed: 1000 + g, bot_a: heurIsA ? HERO : rival, bot_b: heurIsA ? rival : HERO};
    const r = playGame({a: ta, b: tb}, job, {temperature});
    turns += r.turns;
    if (r.error) { errors++; if (errors <= 3) console.log('error:', r.error); }
    if (!r.winner) draws++;
    else if ((r.winner === 'a') === heurIsA) won++;
    else lost++;
  }
  const sec = (Date.now() - t0) / 1000;
  console.log(`${HERO} vs ${rival}: won ${won}, lost ${lost}, draws ${draws}, errors ${errors} ` +
    `(${(100 * won / Math.max(1, won + lost)).toFixed(1)}% of decided), ${(turns / N).toFixed(1)} turns, ${(N / sec).toFixed(1)} games/s on one thread`);
}
