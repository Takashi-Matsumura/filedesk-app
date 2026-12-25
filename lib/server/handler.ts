import { MAX_FILE } from "../kinds";
import { Fail } from "./fail";
import { allowedHost } from "./hosts";
import { findSession, type Session } from "./sessions";

const HEADERS = { "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'" };
export const json = (body: object, status = 200, headers: Record<string, string> = {}) => Response.json(body, { status, headers: { ...HEADERS, ...headers } });

export function download(data: Buffer, name: string) {
  return new Response(new Uint8Array(data), {
    headers: { ...HEADERS, "Content-Type": "application/octet-stream", "Content-Length": String(data.length), "Content-Disposition": `attachment; filename*=UTF-8''${encodeName(name)}` },
  });
}
export const encodeName = (n: string) => encodeURIComponent(n).replace(/['()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);

/** すべての受付に共通の確認。どの受付も、必ずこれを通す */
function check(request: Request) {
  const host = request.headers.get("host");
  if (!allowedHost(host)) throw new Fail(403, "この名前では使えません");
  if (request.method === "GET") return;
  const origin = request.headers.get("origin");
  let same = origin === null;
  try {
    same ||= new URL(origin!).host === host;
  } catch {}
  if (request.headers.get("x-app") !== "1" || !same) throw new Fail(403, "この画面以外からの操作はできません");
  const length = request.headers.get("content-length") ?? "0";
  if (request.headers.has("transfer-encoding") || !/^\d+$/.test(length) || Number(length) > MAX_FILE) throw new Fail(413, "ファイルが大きすぎます（20MB まで）");
}

async function run(request: Request, f: () => Promise<Response>) {
  try {
    check(request);
    return await f();
  } catch (e) {
    if (e instanceof Fail) return json({ error: e.message, ...e.more }, e.code);
    console.error("処理に失敗:", e instanceof Error ? e.name : "不明"); // ファイル名や依頼の内容は記録しない
    return json({ error: "処理に失敗しました" }, 500);
  }
}

export const open = (f: (request: Request) => Promise<Response>) => (request: Request) => run(request, () => f(request));

/** 作業を始めた本人だけが使える受付 */
export const own = (f: (session: Session, request: Request) => Promise<Response>, touch = true) => (request: Request) =>
  run(request, () => {
    const s = findSession(request.headers.get("cookie"));
    if (!s) throw new Fail(401, "作業が始まっていないか、時間が過ぎて終わりました");
    s.seen = Date.now();
    if (touch) s.last = Date.now();
    return f(s, request);
  });

export async function strings<K extends string>(request: Request, ...keys: K[]): Promise<Record<K, string>> {
  const b: unknown = await request.json().catch(() => null);
  if (typeof b !== "object" || b === null || keys.some((k) => typeof (b as Record<string, unknown>)[k] !== "string")) throw new Fail(400, "依頼の形が正しくありません");
  return b as Record<K, string>;
}
