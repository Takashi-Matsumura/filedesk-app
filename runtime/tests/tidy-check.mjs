// 閉じられた作業環境を片付ける仕組みの試験。コンテナは使わず、偽の管理役と作業環境を相手に、Web アプリを 3001 番で動かす（1分ほど）
//   node runtime/tests/tidy-check.mjs [--sleep]   同じフォルダの開発サーバは、先に止めておく。--sleep は、Mac のスリープの代わりに100秒止める試験も行う
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import http from "node:http";

const LIMIT = 5, AWAY = 5, PORT = 3001;
const dir = mkdtempSync("/tmp/fd-"); // ソケットのパスには長さの上限があるので、短い場所に置く
const wait = (s) => new Promise((r) => setTimeout(r, s * 1000));
let bad = 0;
const ok = (name, good, more = "") => (bad += !good, console.log(good ? "OK  " : "NG  ", name, good ? "" : more));

/** 作業環境。job と files を試験の途中で書き換える */
const desks = new Map();
function create(owner) {
  const id = (desks.size + 1).toString(16).padStart(16, "0"), t0 = Date.now(), d = { id, owner, created: t0 / 1000, alive: true, state: "idle", messages: [], files: [], broken: false };
  mkdirSync(`${dir}/ws/${id}`, { recursive: true });
  d.server = http.createServer((q, r) => {
    q.resume();
    if (d.broken) return r.writeHead(500).end("{}");
    if (q.url.startsWith("/files/")) return r.end("a,b\n");
    r.end(JSON.stringify({ ready: true, files: d.files.map((f) => ({ ...f, age: (Date.now() - t0) / 1000 })), job: { state: d.state, steps: 0, doing: "", messages: d.messages } }));
  }).listen(`${dir}/ws/${id}/api.sock`);
  desks.set(id, d);
  return { id, owner, password: "test" };
}
const live = () => [...desks.values()].filter((d) => d.alive);
const manager = http.createServer((q, r) => {
  let body = "";
  q.on("data", (b) => (body += b)).on("end", () => {
    if (q.method === "GET") return r.end(JSON.stringify(live().map(({ id, owner, created }) => ({ id, owner, created }))));
    if (q.method === "DELETE") return (desks.get(q.url.split("/").at(-1)).alive = false), r.end("{}");
    if (live().length >= LIMIT) return r.writeHead(429).end(JSON.stringify({ error: `同時に使えるのは ${LIMIT} 人までです` }));
    r.end(JSON.stringify(create(JSON.parse(body).owner)));
  });
}).listen(`${dir}/manager.sock`);

const web = spawn("node_modules/.bin/next", ["dev", "-H", "127.0.0.1", "-p", String(PORT)], { stdio: ["ignore", "ignore", "inherit"], detached: true, env: { ...process.env, FILEDESK_RUN_DIR: dir, FILEDESK_AWAY: String(AWAY), FILEDESK_HOSTS: `127.0.0.1:${PORT}` } });
const signal = (s) => { try { process.kill(-web.pid, s); } catch {} };
const call = (method, path, sid) => fetch(`http://127.0.0.1:${PORT}/api/${path}`, { method, headers: { "X-App": "1", ...(sid ? { Cookie: `sid=${sid}` } : {}) }, ...(method === "POST" ? { body: "{}" } : {}) });
const timers = [];
async function start(open = false) {
  const r = await call("POST", "start");
  if (!r.ok) return { code: r.status, error: (await r.json()).error };
  const u = { code: 200, sid: /sid=([0-9a-f]+)/.exec(r.headers.get("set-cookie"))[1], desk: [...desks.values()].at(-1) };
  if (open) timers.push(setInterval(() => call("GET", "state", u.sid).catch(() => {}), 1500)); // 画面を開いたままの人
  return u;
}
try {
  for (let i = 0; i < 60 && !(await fetch(`http://127.0.0.1:${PORT}/api/state`).then((r) => r.status === 401, () => false)); i++) await wait(0.5);
  const untouched = await start(), open = await start(true), asked = await start(), unread = await start(), busy = await start();
  for (const u of [untouched, open, asked, unread, busy]) u.desk.files = [{ name: "表.csv", size: 4, status: "元のまま" }];
  for (const u of [asked, unread, busy]) u.desk.messages = [{ who: "user", text: "x" }];
  unread.desk.files.push({ name: "結果.csv", size: 4, status: "新規" });
  asked.desk.files.push({ name: "作業用.py", size: 4, status: "新規" }); // 受け取れない種類は、残っていてもかまわない
  busy.desk.state = "busy";
  const early = await start();
  ok("満員で、閉じられてすぐのときは断る", early.code === 429 && early.error.includes("少し待って"), JSON.stringify(early));
  for (let i = 0; i < 45 && untouched.desk.alive; i++) await wait(1);
  ok("依頼する前に閉じられたものは、早く片付く", !untouched.desk.alive);
  ok("開いたままの人と、依頼したものは残る", [open, asked, unread, busy].every((u) => u.desk.alive));
  const next = await start(true), more = await start(true);
  ok("満員なら、閉じられて失うもののない1つを片付けて始められる", next.code === 200 && more.code === 200 && !asked.desk.alive, JSON.stringify([next.code, more]));
  const none = await start();
  ok("受け取っていない結果、作業中、開いたままの人は残し、断る", none.code === 429 && [open, unread, busy, next, more].every((u) => u.desk.alive), JSON.stringify(none));
  const got = await call("GET", `files/${encodeURIComponent("結果.csv")}`, unread.sid);
  busy.desk.state = "idle";
  busy.desk.broken = true;
  await wait(AWAY * 3 + 1);
  const last = await start(true);
  ok("結果を受け取ったあとなら片付く", got.ok && last.code === 200 && !unread.desk.alive, JSON.stringify([got.status, last]));
  ok("様子を確かめられないものは残す", (await start()).code === 429 && busy.desk.alive);
  if (process.argv.includes("--sleep")) {
    signal("SIGSTOP");
    await wait(100);
    signal("SIGCONT");
    await wait(4);
    ok("スリープから戻っても、開いている人のものは消えない", [open, next, more, last].every((u) => u.desk.alive));
  }
} finally {
  timers.forEach(clearInterval);
  signal("SIGTERM");
  manager.close();
  for (const d of desks.values()) d.server.close();
  rmSync(dir, { recursive: true, force: true });
}
console.log(bad ? `NG ${bad}件` : "すべて OK");
process.exit(bad ? 1 : 0);
