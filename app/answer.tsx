"use client";

import { useRef, useState } from "react";
import { blocks, numeric, type Block } from "./markdown";
import { plainText } from "./plain-text";
import { IconButton } from "./ui";

/** AI の答え。HTML としては扱わず、表や見出しだけを部品として組み立てる */
export function Answer({ text, copy }: { text: string; copy: boolean }) {
  const body = useRef<HTMLDivElement>(null);
  const [copied, setCopied] = useState(false);

  /** 表は、Excel に貼るとセルに分かれるように、書式付きの形でも渡す。画面に出ているものだけを写す */
  async function put() {
    const el = body.current;
    if (!el) return;
    const as = (type: string, s: string) => ({ [type]: new Blob([s], { type }) });
    try {
      await navigator.clipboard.write([new ClipboardItem({ ...as("text/plain", el.innerText), ...as("text/html", el.innerHTML) })]);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {} // 許されていないブラウザでは、選んで写してもらう
  }
  return (
    <div className={copy ? "flex items-start gap-2" : ""}>
      <div ref={body} className="min-w-0 flex-1 space-y-2">
        {blocks(plainText(text)).map((b, i) => (
          <Part key={i} block={b} />
        ))}
      </div>
      {copy && typeof window !== "undefined" && window.isSecureContext && "ClipboardItem" in window && (
        <IconButton icon={copied ? "check" : "copy"} label={copied ? "コピーしました" : "答えをコピーする"} className="-mt-1.5 -mr-2 shrink-0" onClick={put} />
      )}
    </div>
  );
}

/** 太字の記号だけを読みやすくする */
const bold = (t: string) => t.split(/\*\*([^*\n]+)\*\*/).map((p, i) => (i % 2 ? <strong key={i}>{p}</strong> : p));

function Part({ block: b }: { block: Block }) {
  if (b.kind === "rule") return <hr className="border-neutral-300" />;
  if (b.kind === "heading") return <p className={`pt-1 font-bold ${b.level < 3 ? "text-lg" : ""}`}>{bold(b.text)}</p>;
  if (b.kind === "code") return <pre className="overflow-x-auto rounded bg-neutral-100 px-3 py-2 text-sm leading-6 whitespace-pre">{b.text}</pre>;
  if (b.kind === "text") return <p className="whitespace-pre-wrap">{bold(b.text)}</p>;
  if (b.kind === "list")
    return (
      <ul>
        {b.items.map((m, i) => (
          // 記号と文を続きの文字にしておくと、コピーしたときに行が分かれない
          <li key={i} className={["ml-0", "ml-5", "ml-10", "ml-15", "ml-20"][m.depth]}>
            <div className="pl-5 -indent-5 whitespace-pre-wrap">
              {m.mark} {bold(m.text)}
            </div>
          </li>
        ))}
      </ul>
    );
  const width = Math.max(b.head.length, ...b.rows.map((r) => r.length));
  const columns = Array.from({ length: width }, (_, i) => i);
  // 文字の列に混じった数字までは動かさない。見出しも、列に合わせる
  const right = columns.map((x) => b.right[x] || (b.rows.length > 0 && b.rows.every((r) => !r[x] || numeric(r[x])) && b.rows.some((r) => r[x])));
  const cell = (x: number) => `border border-neutral-300 px-2.5 py-1 align-top whitespace-pre-line ${right[x] ? "text-right tabular-nums" : "text-left"}`;
  return (
    <div className="answer-table overflow-x-auto" tabIndex={0} role="region" aria-label="答えの表">
      <table className="border-collapse text-sm leading-6">
        <thead>
          <tr className="bg-brand-soft">
            {columns.map((x) => (
              <th key={x} scope="col" className={cell(x)}>
                {bold(b.head[x] ?? "")}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {b.rows.map((r, y) => (
            <tr key={y}>
              {columns.map((x) => (
                <td key={x} className={cell(x)}>
                  {bold(r[x] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
