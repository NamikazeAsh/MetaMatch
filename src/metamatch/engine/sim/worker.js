// Plays simulated games for sim/server.js, in a worker thread (or the main thread for tests).
// A game: side a's three (lead first) and set variants against side b's, a seed, and which stone holder Mega
// Evolves on each side. Format: [Gen 9 Champions] BSS Reg M-D (Flat Rules, bring 3 of 6, level 50).
const path = require('path');
const {Battle, Teams, Dex} = require('pokemon-showdown');
const {Bot, makeRng} = require('./bot');

const FORMAT = 'gen9championsbssregmd';
const DEX = Dex.mod('champions');
const MAX_STEPS = 1500;   // choices per game before it's called a draw (endless Protect or switch loops)

// A Showdown set from the Python side's dict: base forme for Mega holders (the stone does the evolving)
function toSet(s) {
  const sp = DEX.species.get(s.species || s.name);
  const species = sp.exists && (sp.isMega || /-Mega/.test(sp.name)) ? sp.baseSpecies : (sp.exists ? sp.name : s.species);
  return {
    name: '', species, item: s.item || '', ability: s.ability || '', moves: (s.moves || []).slice(0, 4),
    nature: s.nature || 'Serious', gender: '', level: 50,
    evs: Object.assign({hp: 0, atk: 0, def: 0, spa: 0, spd: 0, spe: 0}, s.evs || {}),
    ivs: {hp: 31, atk: 31, def: 31, spa: 31, spd: 31, spe: 31},
  };
}

// The six a side shows at preview, with the three it brings first (lead first)
function sideTeam(members, picks, variants) {
  const chosen = picks.map((m, i) => toSet(members[m][variants ? variants[i] : 0]));
  const rest = members.map((v, i) => i).filter(i => !picks.includes(i)).map(i => toSet(members[i][0]));
  return Teams.pack(chosen.concat(rest));
}

function randomChoice(side, rng) {
  const req = side.activeRequest;
  if (!req || req.wait) return null;
  if (req.teamPreview) return 'default';
  if (req.forceSwitch) {
    const ok = req.side.pokemon.map((p, i) => [p, i + 1]).filter(([p]) => !p.active && !p.condition.endsWith(' fnt'));
    return ok.length ? 'switch ' + ok[Math.floor(rng() * ok.length)][1] : 'pass';
  }
  const moves = req.active[0].moves.map((m, i) => [m, i + 1]).filter(([m]) => !m.disabled);
  return moves.length ? 'move ' + moves[Math.floor(rng() * moves.length)][1] : 'move 1';
}

// Strongest hit every turn, never switches by choice: the baseline the heuristic bot must beat
function maxDamageChoice(bot) {
  const req = bot.side.activeRequest;
  if (!req || req.wait || req.teamPreview || req.forceSwitch) return bot.choose();
  const me = bot.side.active[0], foe = bot.side.foe.active[0];
  const usable = req.active[0].moves.map((m, i) => ({id: m.id, slot: i + 1, disabled: m.disabled})).filter(m => !m.disabled);
  if (!foe || !usable.length) return 'move 1';
  let best = usable[0], top = -1;
  for (const m of usable) {
    const d = bot.damage(me, {}, foe, {}, m.id);
    if (d > top) { top = d; best = m; }
  }
  return `move ${best.slot}${req.active[0].canMegaEvo ? ' mega' : ''}`;
}

// One game. Returns {winner: 'a' | 'b' | null, turns, error?}
function playGame(teams, job, botOpts = {}) {
  const battle = new Battle({formatid: FORMAT, seed: [job.seed & 0xffff, (job.seed >>> 16) & 0xffff, 0x4d4d, 0x5353]});
  battle.setPlayer('p1', {name: 'a', team: sideTeam(teams.a, job.a, job.va)});
  battle.setPlayer('p2', {name: 'b', team: sideTeam(teams.b, job.b, job.vb)});
  const kinds = [job.bot_a || botOpts.a || 'heuristic', job.bot_b || botOpts.b || 'heuristic'];
  const megas = [job.mega_a, job.mega_b].map((m, i) => (m == null ? null : toSet((i ? teams.b : teams.a)[m][0]).species));
  const bots = [0, 1].map(i => new Bot(battle, i, {seed: job.seed, megaSpecies: megas[i], temperature: botOpts.temperature,
                                                   lookahead: kinds[i] === 'lookahead'}));
  const rng = makeRng(job.seed + 99);
  let steps = 0;
  try {
    while (!battle.ended && steps++ < MAX_STEPS) {
      let moved = false;
      for (let i = 0; i < 2; i++) {
        const side = battle.sides[i];
        if (!side.activeRequest || side.activeRequest.wait || side.isChoiceDone()) continue;
        const kind = kinds[i];
        const c = kind === 'random' ? randomChoice(side, rng) : kind === 'maxdamage' ? maxDamageChoice(bots[i]) : bots[i].choose();
        if (c == null) continue;
        if (!battle.choose(side.id, c)) battle.choose(side.id, 'default');
        moved = true;
        if (battle.ended) break;
      }
      if (!moved && !battle.ended) {
        for (const side of battle.sides) if (!side.isChoiceDone()) battle.choose(side.id, 'default');
      }
    }
  } catch (e) {
    return {winner: null, turns: battle.turn, error: String(e && e.message || e).slice(0, 200)};
  }
  const err = battle.log.find(l => l.startsWith('|error|'));
  const winner = battle.winner === 'a' ? 'a' : battle.winner === 'b' ? 'b' : null;
  const out = {winner, turns: battle.turn, lookaheads: bots[0].lookaheads + bots[1].lookaheads};
  if (!battle.ended) out.error = 'unfinished';
  else if (err) out.error = err.slice(0, 200);
  return out;
}

module.exports = {playGame, toSet, FORMAT};

// As a worker thread: {teams, jobs, bot} in, one result per job out
const {parentPort, isMainThread} = require('worker_threads');
if (!isMainThread && parentPort) {
  parentPort.on('message', msg => {
    const results = msg.jobs.map(job => playGame(msg.teams, job, msg.bot || {}));
    parentPort.postMessage({key: msg.key, results});
  });
}
