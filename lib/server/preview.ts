import type { Cell, Preview, Sheet } from "../preview";
import { previewable } from "../kinds";
import { desk } from "./backend";
import { Fail } from "./fail";
import { encodeName } from "./handler";
import type { Session } from "./sessions";

const text = (v: unknown, max: number) => (typeof v === "string" ? v.slice(0, max) : "");
const list = (v: unknown, max: number): Record<string, unknown>[] => (Array.isArray(v) ? v.slice(0, max).map((x) => (typeof x === "object" && x !== null ? x : {})) : []);

function cell(c: Record<string, unknown>): Cell {
  const o: Cell = { t: text(c.t, 301) };
  if (c.n === true) o.n = true;
  if (c.b === true) o.b = true;
  if (typeof c.c === "string" && /^#[0-9a-f]{6}$/.test(c.c)) o.c = c.c;
  if (typeof c.f === "string") o.f = text(c.f, 300);
  return o;
}
const sheet = (s: Record<string, unknown>): Sheet => ({
  name: text(s.name, 100),
  rows: (Array.isArray(s.rows) ? s.rows.slice(0, 200) : []).map((r) => list(r, 40).map(cell)),
  more: s.more === true,
});

/** 受け取る前に見る、中身の簡単な表示。作業環境から返るものは信用せず、決まった形の文字と色だけを通す */
export async function preview(s: Session, name: string): Promise<Preview> {
  if (!previewable(name)) throw new Fail(415, "この種類のファイルはプレビューできません。受け取って確かめてください");
  let d: Record<string, unknown>;
  try {
    d = JSON.parse((await desk(s, "GET", `/preview/${encodeName(name)}`)).toString()) ?? {};
  } catch (e) {
    throw e instanceof Fail ? e : new Fail(502, "プレビューを作れませんでした。受け取って確かめてください");
  }
  if (d.kind === "table") return { kind: "table", sheets: list(d.sheets, 30).map(sheet), charts: Number.isInteger(d.charts) ? (d.charts as number) : 0, moreSheets: d.moreSheets === true };
  return { kind: "text", text: text(d.text, 60_000), more: d.more === true };
}
