/** AI の答えによく出る書き方だけを読み分ける。HTML は作らない。分からないものは、文字のまま残す */
export type Block =
  | { kind: "text"; text: string }
  | { kind: "code"; text: string }
  | { kind: "heading"; level: number; text: string }
  | { kind: "list"; items: { mark: string; depth: number; text: string }[] }
  | { kind: "table"; head: string[]; rows: string[][]; right: boolean[] }
  | { kind: "rule" };

const ITEM = /^(\s*)([-*+•]|\d{1,3}[.)])\s+(\S.*)$/;
const HEADING = /^ {0,3}(#{1,6})\s+(\S.*)$/;
const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const FENCE = /^\s*```/;
const DASHES = /^:?-+:?$/;

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\|/, "")
    .replace(/(?<!\\)\|$/, "")
    .split(/(?<!\\)\|/)
    .map((c) =>
      c
        .trim()
        .replace(/\\\|/g, "|")
        .replace(/<br\s*\/?>/gi, "\n"),
    );

/** i 行目が表の見出しなら、次の区切りの行のセルを返す */
function divider(lines: string[], i: number) {
  if (!lines[i].includes("|") || !lines[i + 1]?.includes("-")) return;
  const d = cells(lines[i + 1]);
  return d.every((c) => DASHES.test(c)) && d.length === cells(lines[i]).length ? d : undefined;
}

export function blocks(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const all: Block[] = [];
  let text: string[] = [];
  const flush = () => {
    const t = text.join("\n").replace(/^\n+|\s+$/g, "");
    if (t) all.push({ kind: "text", text: t });
    text = [];
  };
  const add = (b: Block) => {
    flush();
    all.push(b);
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (FENCE.test(line)) {
      const end = lines.findIndex((l, j) => j > i && FENCE.test(l));
      const to = end < 0 ? lines.length : end;
      add({ kind: "code", text: lines.slice(i + 1, to).join("\n") });
      i = to;
      continue;
    }
    const d = divider(lines, i);
    if (d) {
      const head = cells(line);
      const rows: string[][] = [];
      for (i += 2; i < lines.length && lines[i].includes("|"); i++) rows.push(cells(lines[i]));
      i--;
      add({ kind: "table", head, rows, right: d.map((c) => /[^:]:$/.test(c) && !c.startsWith(":")) });
      continue;
    }
    if (RULE.test(line)) {
      add({ kind: "rule" });
      continue;
    }
    const h = HEADING.exec(line);
    if (h) {
      add({ kind: "heading", level: h[1].length, text: h[2].replace(/\s+#+\s*$/, "").trimEnd() });
      continue;
    }
    if (ITEM.test(line)) {
      const items: { mark: string; depth: number; text: string }[] = [];
      for (; i < lines.length; i++) {
        const m = ITEM.exec(lines[i]);
        if (m && !RULE.test(lines[i])) items.push({ mark: /\d/.test(m[2]) ? m[2] : "•", depth: Math.min(4, Math.floor(m[1].replace(/\t/g, "    ").length / 2)), text: m[3].trimEnd() });
        else if (/^\s+\S/.test(lines[i]) && !FENCE.test(lines[i]) && !divider(lines, i)) items[items.length - 1].text += `\n${lines[i].trim()}`;
        else if (!(lines[i].trim() === "" && ITEM.test(lines[i + 1] ?? ""))) break;
      }
      i--;
      add({ kind: "list", items });
      continue;
    }
    text.push(line);
  }
  flush();
  return all;
}

/** 金額や割合など、右にそろえると読みやすいもの */
export const numeric = (t: string) => /^\*{0,2}[-+−△▲¥￥$]*\d[\d,]*(?:\.\d+)?\s*(?:%|％|円|件|個|人|千円|万円)?\*{0,2}$/.test(t);
