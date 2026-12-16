// The heuristic bot that plays simulated Champions singles battles (sim/worker.js).
//
// Each turn it plays every option it has (each usable move, each switch) one turn forward on paper against the
// foe's strongest attack, using @smogon/calc for damage (calc_gen.js, the same Champions setup as the app's calcs),
// and scores the position that results: HP left on both sides, KOs, and who wins the matchup still on the field.
// It then picks by a softmax over those scores, so close options are mixed like a person would, and clear ones
// almost never missed.
//
// What it knows: both teams' full sets (the simulator draws the opponent's from ladder usage, so the bot reads
// sets perfectly).
//
// Lookahead (opts.lookahead): when a support move is on the table (screens, Topsy-Turvy, Disable, status, setup,
// Protect...) or its two best options are close, the bot stops guessing and plays each of its options against each
// of the foe's likely replies for one real turn on a copy of the battle in Showdown's own engine, then scores where
// each pair lands. Every move, ability and item then works as the game has it, with no rule written for it. The copy
// gets its own dice, so the bot never sees the real battle's coming rolls.
const path = require('path');
const {calc, additions, GENS, calculate} = require(path.join(__dirname, '..', 'calc_gen'));
const {getFinalSpeed} = require('@smogon/calc/dist/mechanics/util');
const {Battle, PRNG} = require('pokemon-showdown');

const GEN = GENS.champions;
const WEATHER = {sunnyday: 'Sun', desolateland: 'Harsh Sunshine', raindance: 'Rain', primordialsea: 'Heavy Rain',
  sandstorm: 'Sand', snowscape: 'Snow', snow: 'Snow', hail: 'Hail', deltastream: 'Strong Winds'};
const TERRAIN = {electricterrain: 'Electric', grassyterrain: 'Grassy', psychicterrain: 'Psychic', mistyterrain: 'Misty'};
const STATUS_IMMUNE_ABILITY = {
  brn: ['waterveil', 'waterbubble', 'thermalexchange', 'comatose', 'purifyingsalt', 'goodasgold', 'magicbounce'],
  par: ['limber', 'comatose', 'purifyingsalt', 'goodasgold', 'magicbounce'],
  psn: ['immunity', 'pastelveil', 'comatose', 'purifyingsalt', 'goodasgold', 'magicbounce'],
  tox: ['immunity', 'pastelveil', 'comatose', 'purifyingsalt', 'goodasgold', 'magicbounce'],
  slp: ['insomnia', 'vitalspirit', 'sweetveil', 'comatose', 'purifyingsalt', 'goodasgold', 'magicbounce'],
};
const STATUS_IMMUNE_TYPE = {brn: ['Fire'], par: ['Electric'], psn: ['Poison', 'Steel'], tox: ['Poison', 'Steel'], slp: []};
const PROTECT = new Set(['protect', 'detect', 'kingsshield', 'spikyshield', 'banefulbunker', 'silktrap', 'burningbulwark']);
const KO_BONUS = 0.3;       // a KO is worth more than the HP it takes
const MATCHUP_W = 0.5;      // weight of who wins the matchup left on the field
const SWITCH_COST = 0.08;   // tempo lost by a switch
const MAX_SWITCHES = 3;     // in a row, so two bots can't trade switches forever
const ENV = typeof process !== 'undefined' ? process.env : {};
const CLOSE = +(ENV.LA_CLOSE || 0.15);   // two best options this close: look ahead instead of trusting the paper turn
const MIN_W = +(ENV.LA_MINW || 0.6);     // weight of an option's worst reply against the average reply
const SAMPLES = +(ENV.LA_SAMPLES || 1);  // copies played per option and reply (each with its own dice)
const FOE_STATUS = ENV.LA_FOESTATUS !== '0';   // a foe with a support move is reason enough to look
const MAX_REPLIES = 4;      // foe replies tried per option in a lookahead
const WIN_VALUE = 10;       // a lookahead turn that ends the battle
const ABILITY_ON = ['slowstart', 'flashfire'];   // abilities the calc only applies when told they're active

// The calc lists some Pokemon only by forme ("Aegislash-Both", the Stance Change forme that attacks as Blade and
// defends as Shield), the same lookup calc_server.js does
const formes = new Map();
function calcSpecies(name) {
  if (GEN.species.get(calc.toID(name))) return name;
  if (!formes.has(name)) {
    let found = ['Both', 'Shield'].map(f => `${name}-${f}`).find(n => GEN.species.get(calc.toID(n))) || null;
    if (!found) {
      for (const s of GEN.species) {
        if (s.name.startsWith(`${name}-`)) { found = s.name; break; }
      }
    }
    formes.set(name, found || name);
  }
  return formes.get(name);
}

function makeRng(seed) {
  let s = (seed >>> 0) || 1;
  return () => {
    s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
}

class Bot {
  constructor(battle, sideIdx, opts = {}) {
    this.battle = battle;
    this.side = battle.sides[sideIdx];
    this.temp = opts.temperature ?? 0.03;
    this.megaSpecies = opts.megaSpecies || null;   // the stone holder to Mega Evolve, by species
    this.rng = opts.rng || makeRng((opts.seed || 1) * 2 + sideIdx + 1);
    this.cache = opts.cache || new Map();
    this.monCache = opts.monCache || new Map();
    this.lookahead = !!opts.lookahead;
    this.lookaheads = 0;
    this.switchStreak = 0;
    this.calcErrors = 0;
  }

  // The calc's view of a Pokemon. `over`: {species, boosts, status} to look at it as it would be after a move
  mon(p, over = {}) {
    const species = over.species || p.species.name;
    const boosts = over.boosts || p.boosts;
    const status = over.status ?? p.status;
    const ability = over.species && over.species !== p.species.name
      ? this.battle.dex.species.get(over.species).abilities[0] : this.battle.dex.abilities.get(p.ability).name;
    const item = this.battle.dex.items.get(p.item).name || undefined;
    const abilityOn = ABILITY_ON.some(v => p.volatiles[v]);
    const key = `${p.fullname}|${species}|${ability}|${item}|${status}|${abilityOn}|${boosts.atk},${boosts.def},${boosts.spa},${boosts.spd},${boosts.spe}`;
    let m = this.monCache.get(key);
    if (m === undefined) {
      try {
        m = new calc.Pokemon(GEN, calcSpecies(species), {
          ...additions.statPointOptions({evs: p.set.evs}),
          nature: p.set.nature || 'Serious', ability, item, status: status || '', abilityOn,
          boosts: {atk: boosts.atk, def: boosts.def, spa: boosts.spa, spd: boosts.spd, spe: boosts.spe},
        });
      } catch (e) {
        m = null;
        this.calcErrors++;
      }
      this.monCache.set(key, m);
    }
    return m;
  }

  field(attSide, defSide, mods = {}) {
    const f = this.battle.field;
    const sideOf = s => ({
      isReflect: !!s.sideConditions.reflect, isLightScreen: !!s.sideConditions.lightscreen,
      isAuroraVeil: !!s.sideConditions.auroraveil,
      isTailwind: !!s.sideConditions.tailwind || (mods.tailwind === s),
    });
    return new calc.Field({
      gameType: 'Singles', weather: WEATHER[f.weather], terrain: TERRAIN[f.terrain],
      isGravity: !!f.pseudoWeather.gravity, attackerSide: sideOf(attSide), defenderSide: sideOf(defSide),
    });
  }

  // Expected damage (HP) of one move: the middle of the roll times accuracy
  damage(att, attOver, def, defOver, moveId) {
    const move = this.battle.dex.moves.get(moveId);
    if (move.category === 'Status' || (!move.basePower && !move.damageCallback && !move.damage && move.id !== 'seismictoss' && move.id !== 'nightshade')) return 0;
    const a = this.mon(att, attOver), d = this.mon(def, defOver);
    if (!a || !d) return 0;
    const f = this.battle.field;
    const key = `${a === null ? '' : att.fullname}|${JSON.stringify(attOver)}|${def.fullname}|${JSON.stringify(defOver)}|${moveId}|${f.weather}|${f.terrain}|${!!att.side.foe.sideConditions.reflect}${!!att.side.foe.sideConditions.lightscreen}${!!att.side.foe.sideConditions.auroraveil}|${att.status}${def.status}|${att.boosts.atk}${att.boosts.spa}${def.boosts.def}${def.boosts.spd}|${att.species.name}|${def.species.name}|${ABILITY_ON.some(v => att.volatiles[v])}`;
    let v = this.cache.get(key);
    if (v === undefined) {
      try {
        const r = calculate(GEN, a, d, new calc.Move(GEN, move.name), this.field(att.side, def.side));
        const [lo, hi] = r.range();
        const acc = move.accuracy === true ? 1 : (move.accuracy || 100) / 100;
        v = (lo + hi) / 2 * acc;
      } catch (e) {
        v = 0;
        this.calcErrors++;
      }
      this.cache.set(key, v);
    }
    return v;
  }

  // The usable moves of a Pokemon: from the request for our own, from its move slots (and Choice lock) for the foe
  movesOf(p) {
    const lock = p.volatiles.choicelock && p.volatiles.choicelock.move;
    return p.moveSlots.filter(s => s.pp > 0 && !s.disabled && (!lock || s.id === lock)).map(s => s.id);
  }

  best(att, attOver, def, defOver, moves) {
    let top = {move: null, dmg: 0};
    for (const id of moves || this.movesOf(att)) {
      const dmg = this.damage(att, attOver, def, defOver, id);
      if (dmg > top.dmg) top = {move: id, dmg};
    }
    return top;
  }

  speed(p, over = {}, mods = {}) {
    const m = this.mon(p, over);
    if (!m) return p.getStat('spe');
    let s;
    try {
      s = getFinalSpeed(GEN, m, this.field(p.side, p.side.foe, mods), this.field(p.side, p.side.foe, mods).attackerSide);
    } catch (e) {
      s = p.getStat('spe');
    }
    if ((over.status ?? p.status) === 'par' && p.status !== 'par') s = Math.floor(s / 2);
    return s;
  }

  // True when `a` using moveA acts before `b` using moveB
  first(a, aOver, moveA, b, bOver, moveB, mods = {}) {
    const pa = moveA ? this.priority(a, moveA) : 0, pb = moveB ? this.priority(b, moveB) : 0;
    if (pa !== pb) return pa > pb;
    const sa = this.speed(a, aOver, mods), sb = this.speed(b, bOver, mods);
    const tr = !!this.battle.field.pseudoWeather.trickroom !== !!mods.trickroom;
    if (sa === sb) return true;
    return tr ? sa < sb : sa > sb;
  }

  priority(p, moveId) {
    const move = this.battle.dex.moves.get(moveId);
    let pr = move.priority || 0;
    const ab = p.ability;
    if (ab === 'prankster' && move.category === 'Status') pr += 1;
    if (ab === 'galewings' && move.type === 'Flying' && p.hp === p.maxhp) pr += 1;
    if (ab === 'triage' && move.flags && move.flags.heal) pr += 3;
    if (moveId === 'grassyglide' && this.battle.field.terrain === 'grassyterrain') pr += 1;
    return pr;
  }

  // Who wins the one on one left on the field, in (-1, 1), from turns to KO each way and who moves first
  matchup(x, xo, xhp, f, fo, fhp, mods = {}) {
    if (xhp <= 0) return -1;
    if (fhp <= 0) return 1;
    const mine = this.best(x, xo, f, fo), theirs = this.best(f, fo, x, xo);
    const extraMine = ((fo.poison || 0) + this.residual(f)) * f.maxhp;
    const extraTheirs = ((xo.poison || 0) + this.residual(x)) * x.maxhp;
    const tMe = Math.ceil(fhp / Math.max(1e-6, mine.dmg + extraMine)) + (xo.asleep || this.sleepTurns(x));
    const tFoe = Math.ceil(xhp / Math.max(1e-6, theirs.dmg + extraTheirs)) + (fo.asleep || this.sleepTurns(f));
    const xFirst = this.first(x, xo, mine.move, f, fo, theirs.move, mods);
    const margin = Math.min(tFoe, 20) - Math.min(tMe, 20) + (xFirst ? 0.5 : -0.5);
    return Math.tanh(margin / 1.5);
  }

  // Share of max HP a Pokemon loses each turn to status, seeds and weather, less what its item gives back
  residual(p) {
    let r = 0;
    const ab = p.ability;
    if (p.status === 'psn' && ab !== 'poisonheal') r += 1 / 8;
    if (p.status === 'tox' && ab !== 'poisonheal') r += Math.min(15, (p.statusState.stage || 0) + 1) / 16;
    if (p.status === 'brn') r += ab === 'heatproof' ? 1 / 32 : 1 / 16;
    if (p.volatiles.leechseed) r += 1 / 8;
    if (p.volatiles.saltcure) r += p.hasType(['Water', 'Steel']) ? 1 / 4 : 1 / 8;
    if (this.battle.field.weather === 'sandstorm' && !p.hasType(['Rock', 'Ground', 'Steel']) &&
        !['overcoat', 'sandveil', 'sandrush', 'sandforce', 'magicguard'].includes(ab) && p.item !== 'safetygoggles') r += 1 / 16;
    if (ab === 'magicguard') r = 0;
    if (p.item === 'leftovers') r -= 1 / 16;
    if (p.item === 'blacksludge') r += p.hasType('Poison') ? -1 / 16 : 1 / 8;
    if (ab === 'poisonheal' && (p.status === 'psn' || p.status === 'tox')) r -= 1 / 8;
    return r;
  }

  sleepTurns(p) {
    if (p.status !== 'slp' || p.ability === 'comatose') return 0;
    return Math.max(1, p.statusState.time || 1);
  }

  // Position value for us: HP share of our alive Pokemon minus theirs, KOs, and the matchup on the field
  value(state) {
    let v = 0;
    for (const p of this.side.pokemon) v += (state.hp.get(p) ?? p.hp) / p.maxhp;
    for (const p of this.side.foe.pokemon) v -= (state.hp.get(p) ?? p.hp) / p.maxhp;
    v += KO_BONUS * (state.kos || 0);
    v += MATCHUP_W * this.matchup(state.me, state.meOver, state.hp.get(state.me) ?? state.me.hp,
      state.foe, state.foeOver, state.hp.get(state.foe) ?? state.foe.hp, state.mods);
    return v;
  }

  // One turn forward on paper for one of our options; the foe uses its strongest attack on whoever is in
  play(opt, me, foe, megaOver) {
    const dex = this.battle.dex;
    const hp = new Map();
    let target = opt.switchTo || me;
    let meOver = opt.switchTo ? {} : {...megaOver};
    const foeOver = {};
    const mods = {};
    let kos = 0;
    const foeHit = this.best(foe, foeOver, target, meOver);
    if (opt.switchTo) {
      const dmg = Math.min(target.hp, foeHit.dmg);
      hp.set(target, target.hp - dmg + 0);
      if (hp.get(target) <= 0) kos -= 1;
      return {hp, me: target, meOver, foe, foeOver, kos, mods, cost: SWITCH_COST};
    }
    const move = dex.moves.get(opt.move);
    const myDmg = this.damage(me, meOver, foe, foeOver, opt.move);
    const meFirst = this.first(me, meOver, opt.move, foe, foeOver, foeHit.move);
    let foeHp = foe.hp, myHp = me.hp;
    let foeActs = true;
    const acc = move.accuracy === true ? 1 : (move.accuracy || 100) / 100;
    const hitMe = () => {
      if (foeActs && foeHp > 0) myHp -= foeHit.dmg;
    };
    const act = () => {
      if (myHp <= 0) return;
      if (move.category !== 'Status') {
        foeHp -= myDmg;
        if (opt.move === 'fakeout' && meFirst && myDmg > 0) foeActs = false;
        return;
      }
      if (PROTECT.has(opt.move)) {
        foeActs = false;
        return;
      }
      this.status(move, me, foe, meOver, foeOver, mods, acc, () => (myHp = Math.min(me.maxhp, myHp + me.maxhp * (move.heal ? move.heal[0] / move.heal[1] : 0))));
    };
    if (meFirst) {
      act();
      hitMe();
    } else {
      hitMe();
      act();
    }
    if (foeHp <= 0) kos += 1;
    if (myHp <= 0) kos -= 1;
    hp.set(me, Math.max(0, myHp));
    hp.set(foe, Math.max(0, foeHp));
    let cost = 0;
    if (move.category === 'Status' && !PROTECT.has(opt.move) && !opt.useful) cost = 0.05;
    if (PROTECT.has(opt.move) && me.lastMove && PROTECT.has(me.lastMove.id)) cost = 1;   // a second Protect in a row fails
    if (opt.move === 'fakeout' && me.activeMoveActions > 0) cost = 1;
    return {hp, me, meOver, foe, foeOver, kos, mods, cost};
  }

  // Status moves, as changes to the position: boosts, healing, a status on the foe, hazards, speed control
  status(move, me, foe, meOver, foeOver, mods, acc, heal) {
    const id = move.id;
    const boosts = (move.target === 'self' || move.target === 'adjacentAllyOrSelf') && move.boosts ? move.boosts
      : move.self && move.self.boosts ? move.self.boosts : null;
    if (boosts) {
      const b = {...(meOver.boosts || me.boosts)};
      for (const [k, n] of Object.entries(boosts)) if (k in b) b[k] = Math.max(-6, Math.min(6, b[k] + n));
      meOver.boosts = b;
      return;
    }
    if (move.heal && move.target === 'self') {
      heal();
      return;
    }
    if (id === 'rest') {
      heal();
      meOver.asleep = 2;
      return;
    }
    const st = move.status || (id === 'yawn' ? 'slp' : null);
    if (st && !foe.status && this.canStatus(foe, st, move)) {
      if (acc < 0.5) return;
      if (st === 'slp') foeOver.asleep = (id === 'yawn' ? 1 : 2) * acc;
      else if (st === 'psn' || st === 'tox') foeOver.poison = (st === 'tox' ? 0.15 : 0.125) * acc;
      else foeOver.status = st;
      return;
    }
    if (move.sideCondition === 'tailwind') mods.tailwind = me.side;
    if (move.pseudoWeather === 'trickroom') mods.trickroom = true;
    if (move.sideCondition && ['stealthrock', 'spikes', 'toxicspikes', 'stickyweb'].includes(move.sideCondition)) {
      if (!foe.side.sideConditions[move.sideCondition]) {
        const left = foe.side.pokemon.filter(p => !p.fainted && !p.isActive).length;
        foeOver.hazard = left * (move.sideCondition === 'stealthrock' ? 0.12 : 0.08);
      }
    }
  }

  canStatus(foe, st, move) {
    if ((STATUS_IMMUNE_ABILITY[st] || []).includes(foe.ability)) return false;
    if (foe.getTypes().some(t => STATUS_IMMUNE_TYPE[st].includes(t))) return false;
    if (move.type && !this.battle.dex.getImmunity(move.type, foe.getTypes()) && move.id !== 'toxic') return false;
    if (move.flags && move.flags.powder && foe.hasType('Grass')) return false;
    if (st === 'slp' && foe.side.pokemon.some(p => p.status === 'slp')) return false;   // Sleep Clause
    if (this.battle.field.terrain === 'mistyterrain' || (st === 'slp' && this.battle.field.terrain === 'electricterrain')) return false;
    return true;
  }

  score(state) {
    let v = this.value(state) - (state.cost || 0);
    // Changes the value function doesn't see directly
    v += (state.foeOver.hazard || 0);
    if (state.meOver.asleep) v -= 0.15 * state.meOver.asleep;
    return v;
  }

  softmax(options) {
    const top = Math.max(...options.map(o => o.score));
    const w = options.map(o => Math.exp((o.score - top) / this.temp));
    let r = this.rng() * w.reduce((a, b) => a + b, 0);
    for (let i = 0; i < options.length; i++) {
      r -= w[i];
      if (r <= 0) return options[i];
    }
    return options[options.length - 1];
  }

  // The side's move options on the paper turn: [{choice, score, status}] (status: a support move), or null when
  // there's no real decision (a forced switch, Struggle, recharge)
  options(req) {
    const mons = this.side.pokemon;
    const bench = req.side.pokemon.map((p, i) => ({p: mons[i], slot: i + 1, req: p}))
      .filter(x => !x.req.active && !x.p.fainted && x.p.hp > 0);
    const foe = this.side.foe.active[0];
    const act = req.active && req.active[0];
    const me = this.side.active[0];
    if (!act || !me || !foe || foe.fainted) return null;
    const usable = act.moves.map((m, i) => ({id: m.id, slot: i + 1, disabled: m.disabled})).filter(m => !m.disabled);
    if (!usable.length || usable[0].id === 'struggle' || usable[0].id === 'recharge') return null;
    // Mega Evolve the chosen stone holder as soon as it can (one Mega per battle)
    let megaOver = {};
    let mega = '';
    if (act.canMegaEvo && (!this.megaSpecies || this.megaSpecies === me.baseSpecies.name)) {
      const forme = this.battle.actions.canMegaEvo(me);
      if (forme) {
        megaOver = {species: forme};
        mega = ' mega';
      }
    }
    const out = [];
    for (const m of usable) {
      const state = this.play({move: m.id}, me, foe, megaOver);
      out.push({choice: `move ${m.slot}${mega}`, score: this.score(state),
                status: this.battle.dex.moves.get(m.id).category === 'Status'});
    }
    if (!act.trapped && !act.maybeTrapped && this.switchStreak < MAX_SWITCHES) {
      for (const b of bench) {
        const state = this.play({switchTo: b.p}, me, foe, megaOver);
        out.push({choice: `switch ${b.slot}`, score: this.score(state), status: false});
      }
    }
    return out;
  }

  // The choice string for the side's current request
  choose() {
    const req = this.side.activeRequest;
    if (!req || req.wait) return null;
    if (req.teamPreview) return 'default';
    const foe = this.side.foe.active[0];
    if (req.forceSwitch) {
      const mons = this.side.pokemon;
      const bench = req.side.pokemon.map((p, i) => ({p: mons[i], slot: i + 1, req: p}))
        .filter(x => !x.req.active && !x.p.fainted && x.p.hp > 0);
      if (!bench.length) return 'pass';
      if (!foe || foe.fainted) return `switch ${bench[0].slot}`;
      const ranked = bench.map(x => ({x, score: this.matchup(x.p, {}, x.p.hp, foe, {}, foe.hp) + 0.3 * x.p.hp / x.p.maxhp}));
      ranked.sort((a, b) => b.score - a.score);
      this.switchStreak = 0;
      return `switch ${ranked[0].x.slot}`;
    }
    let options = this.options(req);
    if (!options) return 'move 1';
    const active = this.side.active[0];
    this.prevHp = this.lastActive === active ? this.curHp : undefined;
    this.curHp = active ? active.hp : undefined;
    this.lastActive = active;
    if (this.lookahead && this.worthLooking(options)) {
      const looked = this.look(options);
      if (looked) options = looked;
    }
    const pick = this.softmax(options);
    this.switchStreak = pick.choice.startsWith('switch') ? this.switchStreak + 1 : 0;
    return pick.choice;
  }

  // Look ahead when the paper turn is least trustworthy: a support move on either side, or a close call
  worthLooking(options) {
    if (options.length < 2) return false;
    if (options.some(o => o.status)) return true;
    const foe = this.side.foe.active[0];
    if (FOE_STATUS && foe && this.movesOf(foe).some(id => this.battle.dex.moves.get(id).category === 'Status')) return true;
    const top = options.map(o => o.score).sort((a, b) => b - a);
    return top[0] - top[1] < CLOSE;
  }

  // The foe's likely replies: its two best on its own paper turn, plus its support moves, at most MAX_REPLIES
  replies() {
    const foeSide = this.side.foe;
    const req = foeSide.activeRequest;
    if (!req || req.wait || req.forceSwitch || req.teamPreview) return null;
    const foeBot = new Bot(this.battle, this.battle.sides.indexOf(foeSide), {cache: this.cache, monCache: this.monCache,
                                                                              rng: this.rng});
    const opts = foeBot.options(req);
    if (!opts || !opts.length) return null;
    const ranked = [...opts].sort((a, b) => b.score - a.score);
    const picks = ranked.slice(0, 2);
    for (const o of ranked) if (o.status && !picks.includes(o) && picks.length < MAX_REPLIES) picks.push(o);
    return picks.map(o => o.choice);
  }

  // Each option against each likely reply for one turn in Showdown's engine, on copies of the battle with their own
  // dice. An option's score: mostly its worst case over the replies, partly their average, so a line the foe can
  // punish isn't picked on hope. Null when the copies can't be played (the caller keeps the paper scores).
  look(options) {
    const replies = this.replies();
    if (!replies) return null;
    const me = this.battle.sides.indexOf(this.side);
    const state = this.battle.toJSON();
    state.log = [];
    const text = JSON.stringify(state);
    const out = [];
    for (const o of options) {
      const vals = [];
      for (const r of replies) {
        let sum = 0, n = 0;
        for (let k = 0; k < SAMPLES; k++) {
          const v = this.playCopy(text, me, o.choice, r);
          if (v !== null) { sum += v; n++; }
        }
        if (n) vals.push(sum / n);
      }
      if (!vals.length) continue;
      const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
      out.push({choice: o.choice, score: MIN_W * Math.min(...vals) + (1 - MIN_W) * mean - this.stall(o.choice), status: o.status});
    }
    if (out.length < 2) return null;
    this.lookaheads++;
    return out;
  }

  // A one turn look always likes healing more than it should (the turn after, the foe hits again): a heal used
  // last turn that didn't gain HP since is a stall that loses, so it's marked down
  stall(choice) {
    const m = /^move (\d)/.exec(choice);
    const me = this.side.active[0];
    if (!m || !me || !me.lastMove) return 0;
    const slot = me.moveSlots[Number(m[1]) - 1];
    if (!slot || slot.id !== me.lastMove.id) return 0;
    const move = this.battle.dex.moves.get(slot.id);
    if (!(move.heal || move.id === 'rest' || move.id === 'roost' || move.id === 'recover')) return 0;
    // HP now against HP at our last decision, before that heal: no real gain means the heal is being out damaged
    const before = this.prevHp ?? me.hp;
    return me.hp <= before + me.maxhp * 0.1 ? 0.35 : 0;
  }

  // One turn on a copy: our choice and theirs, then the position's value for us, or null if the engine refuses
  playCopy(text, me, mine, theirs) {
    let c;
    try {
      c = Battle.fromJSON(JSON.parse(text));
      const r = () => Math.floor(this.rng() * 65536);
      c.prng = new PRNG(`${r()},${r()},${r()},${r()}`);
      c.makeChoices(...(me === 0 ? [mine, theirs] : [theirs, mine]));
    } catch (e) {
      return null;
    }
    if (c.ended) return c.winner === this.side.name ? WIN_VALUE : c.winner ? -WIN_VALUE : 0;
    const ev = new Bot(c, me, {cache: this.cache, monCache: this.monCache, rng: this.rng});
    return ev.positionValue();
  }

  // Where the battle stands for us, after a real turn: HP share of both sides, KOs, hazards still to hurt the side
  // that switches, and who wins the matchup on the field (each side's best healthy member when its active fainted)
  positionValue() {
    const mine = this.side.pokemon, theirs = this.side.foe.pokemon;
    let v = 0;
    for (const p of mine) v += p.hp / p.maxhp - (p.fainted || !p.hp ? KO_BONUS : 0);
    for (const p of theirs) v -= p.hp / p.maxhp - (p.fainted || !p.hp ? KO_BONUS : 0);
    v += this.hazards(this.side.foe) - this.hazards(this.side);
    const pickActive = (side, vs) => {
      const a = side.active[0];
      if (a && !a.fainted && a.hp > 0) return a;
      const alive = side.pokemon.filter(p => !p.fainted && p.hp > 0);
      if (!alive.length) return null;
      if (!vs || vs.fainted) return alive[0];
      return alive.reduce((b, p) => (this.quick(p, vs) > this.quick(b, vs) ? p : b), alive[0]);
    };
    const foeOn = this.side.foe.active[0];
    const x = pickActive(this.side, foeOn && !foeOn.fainted ? foeOn : null);
    const f = pickActive(this.side.foe, x);
    if (x && f) v += MATCHUP_W * this.matchup(x, {}, x.hp, f, {}, f.hp);
    return v;
  }

  // A cheap read of who wins one on one, for picking a replacement in positionValue
  quick(p, vs) {
    return this.matchup(p, {}, p.hp, vs, {}, vs.hp) + 0.3 * p.hp / p.maxhp;
  }

  // What the hazards on a side will take from its healthy benched Pokemon, as a share of a Pokemon
  hazards(side) {
    const sc = side.sideConditions;
    if (!sc.stealthrock && !sc.spikes && !sc.toxicspikes && !sc.stickyweb) return 0;
    let v = 0;
    for (const p of side.pokemon) {
      if (p.isActive || p.fainted || !p.hp || p.item === 'heavydutyboots' || p.ability === 'magicguard') continue;
      if (sc.stealthrock) v += 0.125 * Math.pow(2, this.battle.dex.getEffectiveness('Rock', p));
      if (sc.spikes && p.isGrounded()) v += [0, 1 / 8, 1 / 6, 1 / 4][sc.spikes.layers || 1];
      if (sc.toxicspikes && p.isGrounded() && !p.hasType(['Poison', 'Steel'])) v += 0.06;
      if (sc.stickyweb && p.isGrounded()) v += 0.05;
    }
    return v;
  }
}

module.exports = {Bot, makeRng};
