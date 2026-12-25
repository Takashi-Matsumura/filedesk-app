export type FileRow = { name: string; size: number; status: string; label: string; ok: boolean };
export type Message = { who: "user" | "agent" | "system"; text: string };
export type State = { ready: boolean; left: number; files: FileRow[]; job: { state: "idle" | "busy"; steps: number; doing: string; messages: Message[] } };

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

export async function api(method: "GET" | "POST" | "PUT", path: string, body?: BodyInit) {
  const r = await fetch(`/api/${path}`, { method, body, headers: method === "GET" ? {} : { "X-App": "1" } }).catch(() => {
    throw new ApiError(0, "通信に失敗しました");
  });
  if (r.ok) return r;
  const e = await r.json().catch(() => ({}));
  throw new ApiError(r.status, e.error ?? "通信に失敗しました", e.need, e.choices);
}
export const post = (path: string, body: object = {}) => api("POST", path, JSON.stringify(body));
export const message = (e: unknown) => (e instanceof Error ? e.message : "失敗しました");
