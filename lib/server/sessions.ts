import { randomBytes } from "node:crypto";
import { returnable } from "../kinds";
import { deskState, manager, type DeskState, type Workspace } from "./backend";
import { Fail } from "./fail";
import type { Labels } from "./labels";

/** 使わないまま、この秒数がたったら作業環境を消す（仮の値） */
export const IDLE = Number(process.env.FILEDESK_IDLE ?? 3600);
/** 画面が開いている間は、裏のタブでも1分に1回は様子を見に来る。この秒数のあいだ来なければ、画面が閉じられたとみなす（仮の値） */
const AWAY = Number(process.env.FILEDESK_AWAY ?? 300);
/** 満員のときに席を空けてもらうまでの秒数。依頼をした人には長めに待つ */
const AWAY_FULL = AWAY * 3;
const SWEEP = 30_000;

export type Session = {
  sid: string;
  id: string;
  key: string;
  /** 渡されたファイルと、そのときの秘密度ラベル */
  sources: Map<string, Labels>;
  /** 元のファイルのラベルが違うときに、利用者が選んだ「どのファイルに合わせるか」 */
  picks: Map<string, string>;
  /** 依頼に使われた可能性がある、渡されたファイル */
  used: Set<string>;
  /** 依頼のあとで消されたファイルのラベル。結果に中身が残っているかもしれないので、消しても忘れない */
  kept: Map<string, Labels>;
  /** 結果を最後に受け取った時刻 */
  got: Map<string, number>;
  last: number;
  /** 画面が最後に様子を見に来た時刻。last と違い、画面が自動で呼ぶものも数える */
  seen: number;
};

// 受付ごとに別々に読み込まれても、同じものを見るようにする。メモリにだけ持つ
const shared = globalThis as unknown as { filedesk?: { sessions: Map<string, Session>; started: boolean } };
const store = (shared.filedesk ??= { sessions: new Map(), started: false });

export const COOKIE = "sid";
export const cookie = (value: string, more = "") => `${COOKIE}=${value}; Path=/; HttpOnly; SameSite=Strict${more}`;

export function findSession(header: string | null): Session | undefined {
  const m = /(?:^|;\s*)sid=([0-9a-f]{64})(?:;|$)/.exec(header ?? "");
  return m ? store.sessions.get(m[1]) : undefined;
}

/** 結果を受け取ったあとで変わっていないか */
export const received = (s: Session, name: string, age: number) => (s.got.get(name) ?? 0) > Date.now() - age * 1000;

export async function startSession(): Promise<Session> {
  const create = () => manager<Workspace>("POST", "/workspaces", { owner: `web-${randomBytes(6).toString("hex")}` });
  const w = await create().catch(async (e) => {
    if (!(e instanceof Fail && e.code === 429)) throw e;
    if (!(await makeRoom())) throw new Fail(429, `${e.message}。ほかの人が終わるまで、少し待ってから、もう一度押してください`);
    return create();
  });
  const s: Session = { sid: randomBytes(32).toString("hex"), id: w.id, key: w.password, sources: new Map(), picks: new Map(), used: new Set(), kept: new Map(), got: new Map(), last: Date.now(), seen: Date.now() };
  store.sessions.set(s.sid, s);
  return s;
}

export async function endSession(s: Session) {
  store.sessions.delete(s.sid);
  await remove(s.id);
}

async function remove(id: string) {
  try {
    await manager("DELETE", `/workspaces/${id}`);
  } catch (e) {
    if (!(e instanceof Fail && e.code === 404)) throw e;
  }
}

const away = (s: Session) => (Date.now() - s.seen) / 1000;

/** 画面が閉じられていて、消しても失うものがなければ終わらせる。確かめられないときや、確かめている間に戻ってきたときは残す */
async function endIfSpare(s: Session, spare: (d: DeskState) => boolean) {
  const seen = s.seen;
  const ok = await deskState(s).then((d) => d.job.state !== "busy" && spare(d), () => false);
  if (!ok || s.seen !== seen || !store.sessions.has(s.sid)) return false;
  await endSession(s);
  return true;
}
/** 渡しただけで、まだ何も依頼していない。元のファイルは利用者の手元にある */
const untouched = (d: DeskState) => d.job.messages.length === 0;

/** 満員のとき、閉じられてから長いものを1つ終わらせる。受け取っていない結果があるものは残す */
async function makeRoom() {
  const old = [...store.sessions.values()].filter((s) => away(s) > AWAY_FULL).sort((a, b) => a.seen - b.seen);
  for (const s of old) if (await endIfSpare(s, (d) => d.files.every((f) => f.status === "元のまま" || !returnable(f.name) || received(s, f.name, f.age)))) return true;
  return false;
}

let swept = Date.now();
async function sweep() {
  // この Mac がスリープしていた間は、だれも様子を見に来られない。閉じられたとはみなさない
  if (Date.now() - swept > SWEEP * 3) for (const s of store.sessions.values()) s.seen = Math.max(s.seen, Date.now());
  swept = Date.now();
  for (const s of store.sessions.values()) {
    const idle = (Date.now() - s.last) / 1000;
    if (idle <= IDLE) {
      if (away(s) > AWAY) await endIfSpare(s, untouched).catch(() => console.error("作業環境を消せませんでした"));
      continue;
    }
    // 作業中なら待つ。様子が分からないまま倍の時間がたったら消す
    const busy = await deskState(s).then((d) => d.job.state === "busy", () => idle <= IDLE * 2);
    if (!busy) await endSession(s).catch(() => console.error("作業環境を消せませんでした"));
  }
  // 利用者とのつながりが失われた作業環境（起動し直す前のものなど）を消す
  const alive = new Set([...store.sessions.values()].map((s) => s.id));
  const now = Date.now() / 1000;
  for (const w of await manager<{ id: string; owner: string; created: number }[]>("GET", "/workspaces"))
    if (w.owner.startsWith("web-") && !alive.has(w.id) && now - w.created > 60) await remove(w.id);
}

/** サーバーの起動時に1回だけ呼ばれる。前回の利用の残りを消し、見回りを始める */
export async function startup() {
  if (store.started) return;
  store.started = true;
  try {
    for (const w of await manager<{ id: string; owner: string }[]>("GET", "/workspaces")) if (w.owner.startsWith("web-")) await remove(w.id);
  } catch {
    console.error("管理役につながりません。作業環境の仕組みが動いているかを確かめてください");
  }
  setInterval(() => void sweep().catch(() => console.error("見回りに失敗しました")), SWEEP).unref();
}
