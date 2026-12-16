// Battle simulator sidecar: one JSON request per stdin line, one JSON response per stdout line.
// Request:  {"id", "teams": {"a": [[set, ...variants] x6], "b": [[set, ...variants] x6]},
//            "jobs": [{"a": [i, j, k], "va": [..], "b": [x, y, z], "vb": [..], "mega_a", "mega_b", "seed"}],
//            "bot": {"temperature", "a": "heuristic" | "maxdamage" | "random", "b": ...}}
//           a and b list member indexes into the teams, lead first; va and vb pick each one's set variant.
// Response: {"id", "ok": true, "results": [{"winner": "a" | "b" | null, "turns", "error"?}]} in job order,
//           or {"id", "ok": false, "error"}.
// The games of one request are spread over a pool of worker threads (SIM_WORKERS, default 6: more gave no speed
// on a 6 core laptop).
const readline = require('readline');
const os = require('os');
const path = require('path');
const {Worker} = require('worker_threads');

const N = Math.max(1, +process.env.SIM_WORKERS || Math.min(6, Math.max(1, os.cpus().length - 1)));
const CHUNK = 8;   // games per message to a worker
const workers = [];
const idle = [];
const queue = [];   // [{key, teams, jobs, bot, done}]
let nextKey = 1;
const pending = new Map();

function spawn() {
  const w = new Worker(path.join(__dirname, 'worker.js'));
  w.on('message', msg => {
    const task = pending.get(msg.key);
    pending.delete(msg.key);
    if (task) task.done(msg.results);
    idle.push(w);
    pump();
  });
  w.on('error', e => {
    process.stderr.write(`sim worker crashed: ${e && e.stack || e}\n`);
    for (const [key, task] of pending) {
      if (task.worker === w) {
        pending.delete(key);
        task.done(task.jobs.map(() => ({winner: null, turns: 0, error: 'worker crashed'})));
      }
    }
    const i = workers.indexOf(w);
    if (i >= 0) workers.splice(i, 1);
    const j = idle.indexOf(w);
    if (j >= 0) idle.splice(j, 1);
    spawn();
    pump();
  });
  workers.push(w);
  idle.push(w);
}

function pump() {
  while (idle.length && queue.length) {
    const w = idle.pop();
    const task = queue.shift();
    task.worker = w;
    pending.set(task.key, task);
    w.postMessage({key: task.key, teams: task.teams, jobs: task.jobs, bot: task.bot});
  }
}

function run(req) {
  return new Promise(resolve => {
    const jobs = req.jobs || [];
    const results = new Array(jobs.length);
    let left = Math.ceil(jobs.length / CHUNK);
    if (!left) return resolve([]);
    for (let start = 0; start < jobs.length; start += CHUNK) {
      const slice = jobs.slice(start, start + CHUNK);
      queue.push({key: nextKey++, teams: req.teams, jobs: slice, bot: req.bot, done: res => {
        res.forEach((r, i) => (results[start + i] = r));
        if (--left === 0) resolve(results);
      }});
    }
    pump();
  });
}

for (let i = 0; i < N; i++) spawn();

// Requests are answered in the order they arrive
let chain = Promise.resolve();
const rl = readline.createInterface({input: process.stdin});
rl.on('line', line => {
  chain = chain.then(async () => {
    let id = null;
    try {
      const req = JSON.parse(line);
      id = req.id;
      if (req.op === 'ping') {
        process.stdout.write(JSON.stringify({id, ok: true, workers: workers.length}) + '\n');
        return;
      }
      const results = await run(req);
      process.stdout.write(JSON.stringify({id, ok: true, results}) + '\n');
    } catch (e) {
      process.stdout.write(JSON.stringify({id, ok: false, error: String(e.message || e)}) + '\n');
    }
  });
});
rl.on('close', () => chain.then(() => process.exit(0)));
