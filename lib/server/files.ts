import { desk } from "./backend";
import { Fail } from "./fail";
import { encodeName } from "./handler";
import { labelKey, labelText, readLabels, type Labels } from "./labels";
import type { Session } from "./sessions";

const OFFICE = new Set(["xlsx", "xlsm", "docx", "pptx"]);
const ACCEPT = new Set([...OFFICE, "xls", "doc", "csv", "tsv", "txt", "pdf"]);
const RETURN = new Set([...ACCEPT, "png", "md"]);

const extension = (n: string) => (n.includes(".") ? n.split(".").pop()!.toLowerCase() : "");
export const returnable = (n: string) => RETURN.has(extension(n));

export function checkName(name: string) {
  const n = name.normalize("NFC");
  if (!/^[^/\\\x00-\x1f\x7f.][^/\\\x00-\x1f\x7f]{0,120}$/u.test(n)) throw new Fail(400, "ファイル名が使えません");
  return n;
}
/** URL の最後の部分からファイル名を取り出す */
export function nameFrom(request: Request) {
  try {
    return checkName(decodeURIComponent(new URL(request.url).pathname.split("/").slice(3).join("/")));
  } catch (e) {
    throw e instanceof Fail ? e : new Fail(400, "ファイル名が使えません");
  }
}

export async function upload(s: Session, name: string, data: Buffer) {
  const x = extension(name);
  if (!ACCEPT.has(x)) throw new Fail(415, "渡せるのは Excel、Word、PowerPoint、CSV、テキスト、PDF だけです");
  const labels = OFFICE.has(x) ? readLabels(data, name) : {};
  await desk(s, "PUT", `/files/${encodeName(name)}`, data);
  s.sources.set(name, labels);
  return labelText(labels);
}

/** このファイルに付いているべきラベルと、そのラベルを持つ元のファイル。決められないときは、利用者に選んでもらう */
function expected(s: Session, name: string): { labels: Labels; source?: string } {
  const own = s.sources.get(name);
  if (own) return { labels: own, source: name };
  const kinds = new Map<string, { labels: Labels; source: string }>();
  for (const [source, labels] of s.sources) if (labelKey(labels)) kinds.set(labelKey(labels), { labels, source });
  if (kinds.size > 1) {
    const source = s.picks.get(name);
    if (!source)
      throw new Fail(409, "元のファイルの秘密度ラベルが違います。どれに合わせるかを選んでください", {
        need: "pick",
        choices: [...kinds.values()].map((k) => ({ source: k.source, label: labelText(k.labels) })),
      });
    return { labels: s.sources.get(source) ?? {}, source };
  }
  return kinds.values().next().value ?? { labels: {} };
}

/** 一覧に出すラベル。渡すときには fetchResult が必ずこのとおりにする */
export function labelNote(s: Session, name: string) {
  if (!returnable(name)) return "";
  try {
    const text = labelText(expected(s, name).labels);
    return text && !OFFICE.has(extension(name)) ? "付けられません" : text;
  } catch {
    return "受け取るときに選択";
  }
}

/** 結果を渡す前に、種類と秘密度ラベルを必ず確かめる。エージェントの言うことには頼らない */
export async function fetchResult(s: Session, name: string, confirmed: boolean) {
  if (!returnable(name)) throw new Fail(415, "この種類のファイルは受け取れません");
  const path = `/files/${encodeName(name)}`;
  let data = await desk(s, "GET", path);
  const want = expected(s, name);
  if (OFFICE.has(extension(name))) {
    if (labelKey(want.labels) && !labelKey(readLabels(data, name))) {
      await desk(s, "POST", "/label", JSON.stringify({ name, source: want.source }));
      data = await desk(s, "GET", path);
    }
    const got = readLabels(data, name);
    if (labelKey(got) !== labelKey(want.labels))
      throw new Fail(409, `「${name}」の秘密度ラベル（${labelText(got) || "なし"}）が、元のファイル（${labelText(want.labels) || "なし"}）と違うため、渡せません`);
  } else if (labelKey(want.labels) && !confirmed)
    throw new Fail(409, `この種類のファイルには秘密度ラベルを付けられません。元のファイルのラベルは「${labelText(want.labels)}」です。同じ扱いで管理してください`, { need: "confirm" });
  return data;
}
