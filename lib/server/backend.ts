import http from "node:http";
import { MAX_FILE } from "../kinds";
import { Fail } from "./fail";

const BASE = process.env.FILEDESK_RUN_DIR ?? "/run/qwen";

export type Workspace = { id: string; owner: string; password: string };
/** age は、最後に変わってからの秒数。rev は、中身が変わると変わる数（古いイメージの作業環境は返さない）。checks は、依頼で作られた・変わった Excel だけに付く、xl が確かめたことの種類 */
export type FileInfo = { name: string; size: number; status: string; age: number; rev?: number; checks?: unknown };
/** who が step のものは操作の履歴で、at は依頼からの秒数、file は操作していたファイル（分かるときだけ）、command は AI が使ったコマンド（自動の計算と、古いイメージの作業環境にはない）。took（秒）、steps（操作の回数）、notes（確かめてほしいこと）、files（作られた・変わったファイルの名前）は、終わった依頼（who が user のもの）にだけ付く */
export type Message = { who: "user" | "agent" | "system" | "step"; text: string; at?: number; file?: string; command?: string; took?: number; steps?: number; notes?: string[]; files?: string[] };
/** 使っている AI。name と model は設定、served は AI サーバーが実際に答えたモデル */
export type AiInfo = { name: string; model: string; served: string; state: "checking" | "ok" | "other" | "down" };
export type DeskState = {
  ready: boolean;
  files: FileInfo[];
  /** elapsed は依頼を始めてから、quiet は AI が最後に反応してからの秒数。作業中だけ返る */
  job: { state: "idle" | "busy"; steps: number; doing: string; messages: Message[]; elapsed?: number; quiet?: number };
  /** 古いイメージの作業環境は返さない */
  ai?: AiInfo;
};

/** ソケットファイルの先のプログラムに頼む。作業環境から返るものは信用せず、大きさを制限する */
function call(socketPath: string, method: string, path: string, body?: Buffer | string, key?: string): Promise<Buffer> {
  const lost = () => new Fail(502, "作業環境につながりません。「終了」を押して、始めからやり直してください");
  return new Promise((resolve, reject) => {
    const data = body === undefined ? undefined : Buffer.from(body);
    const req = http.request(
      { socketPath, method, path, timeout: 90_000, agent: false, headers: { ...(key ? { "X-Key": key } : {}), ...(data ? { "Content-Length": data.length } : {}) } },
      (res) => {
        const parts: Buffer[] = [];
        let size = 0;
        res.on("data", (d: Buffer) => {
          size += d.length;
          if (size > MAX_FILE) {
            reject(new Fail(413, "ファイルが大きすぎます"));
            req.destroy();
          } else parts.push(d);
        });
        res.on("error", () => reject(lost()));
        res.on("end", () => {
          const all = Buffer.concat(parts);
          const code = res.statusCode ?? 502;
          if (code < 300) return resolve(all);
          let message = "処理に失敗しました";
          try {
            message = String(JSON.parse(all.toString()).error).slice(0, 200);
          } catch {}
          reject(new Fail([400, 404, 409, 413, 429, 503, 507].includes(code) ? code : 502, message));
        });
      },
    );
    req.on("timeout", () => req.destroy(new Error("timeout")));
    req.on("error", () => reject(lost()));
    req.end(data);
  });
}

/** 管理役。できるのは、作業環境を作る・様子を見る・消すことだけ */
export async function manager<T>(method: "GET" | "POST" | "DELETE", path: string, body?: object): Promise<T> {
  return JSON.parse((await call(`${BASE}/manager.sock`, method, path, body && JSON.stringify(body))).toString()) as T;
}

/** 1人分の作業環境の窓口 */
export const desk = (w: { id: string; key: string }, method: "GET" | "PUT" | "POST" | "DELETE", path: string, body?: Buffer | string) =>
  call(`${BASE}/ws/${w.id}/api.sock`, method, path, body, w.key);

export const deskState = async (w: { id: string; key: string }) => JSON.parse((await desk(w, "GET", "/state")).toString()) as DeskState;
