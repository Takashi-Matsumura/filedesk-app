import type { Check } from "./checks";

/** got は、いまの中身を受け取り済みか。rev は、中身が変わると変わる数。checks は、依頼で作られた・変わった Excel で自動で確かめたこと。空なら何も確かめていない。null は対象外か、分からないもの */
export type FileRow = { name: string; size: number; status: string; rev: number; got: boolean; label: string; ok: boolean; checks: Check[] | null };
/** who が step のものは操作の履歴で、at は依頼からの秒数、file は操作していたファイル（分かるときだけ）、command は AI が使ったコマンド（自動の計算と、古いイメージの作業環境にはない）。took（秒）、steps（操作の回数）、notes（確かめてほしいこと）、files（作られた・変わったファイルの名前）は、終わった依頼（who が user のもの）にだけ付く */
export type Message = { who: "user" | "agent" | "system" | "step"; text: string; at?: number; file?: string; command?: string; took?: number; steps?: number; notes?: string[]; files?: string[] };
export type Ai = { name: string; model: string; served: string; state: "checking" | "ok" | "other" | "down" };
export type State = {
  ready: boolean;
  left: number;
  files: FileRow[];
  job: { state: "idle" | "busy"; steps: number; doing: string; messages: Message[]; elapsed?: number; quiet?: number };
  ai: Ai | null;
};

export class ApiError extends Error {
  constructor(
    readonly code: number,
    message: string,
    readonly need?: "pick" | "confirm",
    readonly choices: { source: string; label: string }[] = [],
  ) {
    super(message);
  }
}

export async function api(method: "GET" | "POST" | "PUT" | "DELETE", path: string, body?: BodyInit) {
  const r = await fetch(`/api/${path}`, { method, body, headers: method === "GET" ? {} : { "X-App": "1" } }).catch(() => {
    throw new ApiError(0, "通信に失敗しました");
  });
  if (r.ok) return r;
  const e = await r.json().catch(() => ({}));
  throw new ApiError(r.status, e.error ?? "通信に失敗しました", e.need, e.choices);
}
export const post = (path: string, body: object = {}) => api("POST", path, JSON.stringify(body));
export const message = (e: unknown) => (e instanceof Error ? e.message : "失敗しました");
