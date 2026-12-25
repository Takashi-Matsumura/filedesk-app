import { Fail } from "./fail";
import { readParts } from "./zip";

/** 秘密度ラベルの {番号: 名前} */
export type Labels = Record<string, string>;

const PART_LIMIT = 1024 * 1024;
const TAG = /<(\/?)([\w.:-]+)((?:\s+[\w.:-]+\s*=\s*(?:"[^"<]*"|'[^'<]*'))*)\s*(\/?)>/y;
const plain = (s: string) =>
  s.replace(/&(?:#(\d+)|#x([\da-f]+)|(lt|gt|amp|quot|apos));/gi, (_, d, h, n) =>
    n ? { lt: "<", gt: ">", amp: "&", quot: '"', apos: "'" }[n as string]! : String.fromCodePoint(d ? Number(d) : parseInt(h, 16)));

type Element = { name: string; attributes: Record<string, string>; text: string };

/** 小さな XML の読み取り。必要な形だけを受け付け、少しでも外れたら失敗にする */
function elements(data: Buffer): Element[] {
  const xml = new TextDecoder("utf-8", { fatal: true }).decode(data).replace(/^<\?xml[^>]*\?>/, "");
  const out: Element[] = [];
  const open: Element[] = [];
  let at = 0;
  while (at < xml.length) {
    if (xml[at] !== "<") {
      const next = xml.indexOf("<", at);
      const text = plain(xml.slice(at, next < 0 ? undefined : next));
      for (const e of open) e.text += text;
      at = next < 0 ? xml.length : next;
      continue;
    }
    TAG.lastIndex = at;
    const m = TAG.exec(xml);
    if (!m) throw new Error("xml");
    at = TAG.lastIndex;
    const name = m[2].split(":").pop()!;
    if (m[1]) {
      if (open.pop()?.name !== name) throw new Error("xml");
      continue;
    }
    const attributes: Record<string, string> = {};
    for (const a of m[3].matchAll(/([\w.:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) attributes[a[1]] = plain(a[2] ?? a[3]);
    const e = { name, attributes, text: "" };
    out.push(e);
    if (!m[4]) open.push(e);
  }
  if (open.length) throw new Error("xml");
  return out;
}

/** 作業環境の道具 xl と同じ見方で、2種類の保存場所を調べる */
export function readLabels(file: Buffer, name: string): Labels {
  try {
    const parts = readParts(file, ["docProps/custom.xml", "docMetadata/LabelInfo.xml"], PART_LIMIT);
    const custom = parts.get("docProps/custom.xml");
    const info = parts.get("docMetadata/LabelInfo.xml");
    const values = new Map<string, string>();
    for (const e of custom ? elements(custom) : [])
      if (e.name === "property" && e.attributes.name?.startsWith("MSIP_Label_")) values.set(e.attributes.name.slice(11).toLowerCase(), e.text);
    let ids = (info ? elements(info) : [])
      .filter((e) => e.name === "label" && e.attributes.enabled === "1" && (e.attributes.removed ?? "0") !== "1")
      .map((e) => (e.attributes.id ?? "").replace(/[{}]/g, "").toLowerCase());
    if (!ids.length) ids = [...values].filter(([k, v]) => k.endsWith("_enabled") && v.toLowerCase() === "true").map(([k]) => k.slice(0, 36));
    return Object.fromEntries(ids.map((id) => [id, (values.get(`${id}_name`) ?? id).slice(0, 60)]));
  } catch {
    throw new Fail(415, `「${name}」を開けません。壊れているか、パスワードや暗号化が付いています`);
  }
}

export const labelText = (l: Labels) => Object.values(l).join("、");
export const labelKey = (l: Labels) => Object.keys(l).sort().join(",");
