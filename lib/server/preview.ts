import type { Cell, Pictures, Preview, Sheet } from "../preview";
import { drawable, previewable } from "../kinds";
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
  if (c.m === true) {
    o.m = true;
    o.o = text(c.o, 310);
  }
  return o;
}
const count = (v: unknown) => (Number.isInteger(v) && (v as number) > 0 ? (v as number) : 0);
const sheet = (s: Record<string, unknown>): Sheet => ({
  name: text(s.name, 100),
  rows: (Array.isArray(s.rows) ? s.rows.slice(0, 200) : []).map((r) => list(r, 40).map(cell)),
  more: s.more === true,
  added: s.new === true,
  changed: count(s.changed),
  removed: count(s.removed),
});

/** 受け取る前に見る、中身の簡単な表示。作業環境から返るものは信用せず、決まった形の文字と色だけを通す */
export async function preview(s: Session, name: string): Promise<Preview> {
  if (!previewable(name)) throw new Fail(415, "この種類のファイルはプレビューできません。ダウンロードして確かめてください");
  let d: Record<string, unknown>;
  try {
    d = JSON.parse((await desk(s, "GET", `/preview/${encodeName(name)}`)).toString()) ?? {};
  } catch (e) {
    throw e instanceof Fail ? e : new Fail(502, "プレビューを作れませんでした。ダウンロードして確かめてください");
  }
  if (d.kind === "table") return { kind: "table", sheets: list(d.sheets, 30).map(sheet), pictures: d.pictures === true, moreSheets: d.moreSheets === true, base: text(d.base, 130), gone: Array.isArray(d.gone) ? d.gone.slice(0, 30).map((n) => text(n, 100)) : [] };
  return { kind: "text", text: text(d.text, 60_000), more: d.more === true };
}

/** 小さすぎず大きすぎない PNG だけを通す。種類は名乗りではなく中身で確かめる */
function png(v: unknown): string | undefined {
  if (typeof v !== "string") return;
  const b = Buffer.from(v, "base64");
  if (b.length < 33 || b.subarray(0, 8).toString("latin1") !== "\x89PNG\r\n\x1a\n" || b.subarray(12, 16).toString("latin1") !== "IHDR") return;
  const [w, h] = [b.readUInt32BE(16), b.readUInt32BE(20)];
  if (w > 0 && h > 0 && w <= 5000 && h <= 5000) return `data:image/png;base64,${b.toString("base64")}`;
}

/** Excel のグラフ、図形、画像と、Word などの各ページ。表や文字より時間がかかるので、別に受け取る */
export async function pictures(s: Session, name: string): Promise<Pictures> {
  if (!drawable(name)) throw new Fail(415, "この種類のファイルは、絵では表示できません");
  let d: Record<string, unknown>;
  try {
    d = JSON.parse((await desk(s, "GET", `/pictures/${encodeName(name)}`)).toString()) ?? {};
  } catch (e) {
    throw e instanceof Fail ? e : new Fail(502, "絵にできませんでした");
  }
  const pictures = list(d.pictures, 20).flatMap((p) => {
    const src = png(p.png);
    return src ? [{ sheet: text(p.sheet, 100), src }] : [];
  });
  return { pictures, more: d.more === true };
}
