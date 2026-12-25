// 開発サーバーを動かす。管理役と作業環境のソケットは仮想マシン（Colima か Docker Desktop）の中にあるので、Mac 側に同じ形の窓口を作って取り次ぐ。
// 先に runtime/run.sh start で管理役を動かしておく。ポートは PORT=3001 のように変えられる
import { execFileSync, spawn } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, rmSync } from "node:fs";
import net from "node:net";
import { homedir } from "node:os";

const PORT = process.env.PORT ?? "3000";
const RUN = `${homedir()}/.cache/filedesk-dev`; // ソケットのパスは短くないと使えない（macOS は約100文字まで）
const NAME = "qw-web"; // run.sh web と同じ名前。Web アプリは起動時に前回の作業環境を消すため、2つ同時には動かさない
// 動かす場所の決め方は runtime/run.sh と同じ
const VM = `${homedir()}/.colima/${process.env.FILEDESK_PROFILE ?? "filedesk"}`;
const RUNTIME = process.env.FILEDESK_RUNTIME || (existsSync(VM) ? "colima" : "desktop");
if (!["colima", "desktop"].includes(RUNTIME)) {
  console.error("FILEDESK_RUNTIME は colima か desktop にしてください");
  process.exit(1);
}
const env = { ...process.env, DOCKER_HOST: `unix://${RUNTIME === "colima" ? VM : `${homedir()}/.docker/run`}/docker.sock` };
const docker = (...a) => execFileSync("docker", a, { env, encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] }).trim();
const stop = (why) => {
  console.error(why);
  process.exit(1);
};

await new Promise((ok) => {
  const s = net.createServer().once("error", () => stop(`${PORT} 番は使用中です。PORT=3001 npm run dev のように、別の番号を指定してください`));
  s.listen(Number(PORT), "127.0.0.1", () => s.close(ok));
});
const names = docker("ps", "-a", "--format", "{{.Names}}").split("\n");
if (!names.includes("qw-manager")) stop("管理役が動いていません。先に runtime/run.sh start を実行してください");
if (names.includes(NAME)) stop("Web アプリか、別の開発サーバーが動いています（コンテナ qw-web）。止めてから、やり直してください");

// Web アプリと同じ権限（グループ 1500、ネットワークなし）の取り次ぎ役
docker("run", "-d", "--rm", "--init", "--name", NAME, "--user", "1700:1500", "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
  "--memory", "128m", "--pids-limit", "200", "--log-driver", "none", "-v", "/run/qwen:/run/qwen:ro", "--entrypoint", "sleep", "qwen-workspace:dev", "infinity");

const open = new Map();
/** Mac 側のソケット path への接続を、仮想マシンの中の同じ場所へ取り次ぐ。whole のときは、返事がそろってから渡す */
function relay(path, whole) {
  if (open.has(path)) return Promise.resolve();
  const server = net.createServer((c) => {
    const p = spawn("docker", ["exec", "-i", NAME, "socat", "-t", "0.05", "-", `UNIX-CONNECT:/run/qwen/${path}`], { env, stdio: ["pipe", "pipe", "ignore"] });
    c.on("error", () => p.kill()).on("close", () => p.kill());
    p.stdin.on("error", () => {});
    p.on("error", () => c.destroy());
    c.pipe(p.stdin);
    if (!whole) return void p.stdout.pipe(c);
    const parts = [];
    p.stdout.on("data", (d) => parts.push(d)).on("end", async () => {
      const all = Buffer.concat(parts);
      await whole(all.toString());
      c.end(all);
    });
  });
  open.set(path, server);
  return new Promise((ok, no) => server.once("error", no).listen(`${RUN}/${path}`, ok));
}
/** 管理役の返事に出てきた作業環境の窓口を、アプリに伝わる前に用意する */
async function follow(reply) {
  for (const [, id] of reply.matchAll(/"id": "([0-9a-f]{16})"/g)) {
    const path = `ws/${id}/api.sock`;
    if (/"deleted": true/.test(reply)) {
      open.get(path)?.close();
      open.delete(path);
      rmSync(`${RUN}/ws/${id}`, { recursive: true, force: true });
    } else {
      mkdirSync(`${RUN}/ws/${id}`, { recursive: true });
      await relay(path);
    }
  }
}

rmSync(RUN, { recursive: true, force: true });
mkdirSync(`${RUN}/ws`, { recursive: true });
chmodSync(RUN, 0o700);
await relay("manager.sock", follow);

// ログインがないので、この Mac の中だけで待ち受ける
const next = spawn("node_modules/.bin/next", ["dev", "-H", "127.0.0.1", "-p", PORT], {
  stdio: "inherit",
  env: { ...process.env, FILEDESK_RUN_DIR: RUN, FILEDESK_HOSTS: `localhost:${PORT},127.0.0.1:${PORT}` },
});
for (const s of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(s, () => next.kill("SIGTERM"));
next.on("exit", (code) => {
  try {
    docker("rm", "-f", NAME);
  } catch {}
  rmSync(RUN, { recursive: true, force: true });
  process.exit(code ?? 0);
});
