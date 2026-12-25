"use client";

import { useEffect, useRef, useState } from "react";
import type { Cell, Picture, Preview, Sheet } from "@/lib/preview";
import { api, message } from "./api-client";
import { main, sub } from "./ui";

/** 受け取る前に中身を見る画面。中身は HTML として扱わず、文字と色だけを出す */
export function PreviewDialog({ name, canReceive, onReceive, onClose }: { name: string; canReceive: boolean; onReceive: () => void; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Preview>();
  const [error, setError] = useState("");
  const [at, setAt] = useState(0);
  /** undefined: 描いている、null: 描けなかった */
  const [pictures, setPictures] = useState<Picture[] | null>();

  useEffect(() => {
    ref.current?.showModal();
    let gone = false;
    api("GET", `preview/${encodeURIComponent(name)}`)
      .then((r) => r.json())
      .then(async (d: Preview) => {
        if (gone) return;
        setData(d);
        if (d.kind !== "table" || !d.pictures) return setPictures([]);
        // 表を先に出し、時間のかかるグラフはあとから足す。描けなくても、表は見られるようにする
        const p = await api("GET", `pictures/${encodeURIComponent(name)}`).then((r) => r.json(), () => null);
        if (!gone) setPictures(p && p.pictures);
      })
      .catch((e) => gone || setError(message(e)));
    return () => {
      gone = true;
    };
  }, [name]);

  const sheet = data?.kind === "table" ? data.sheets[at] : undefined;
  const only = data?.kind === "table" && data.sheets.length === 1;
  const drawn = (s?: Sheet) => (s && pictures?.filter((p) => only || p.sheet === s.name)) || [];
  const here = drawn(sheet);
  const notes = data && [
    (sheet?.more || (data.kind === "text" && data.more)) && "大きいため、途中まで表示しています",
    data.kind === "table" && data.moreSheets && "シートが多いため、一部だけ表示しています",
    pictures === undefined && "グラフや図を描いています…",
    pictures === null && "グラフや図は表示できませんでした。受け取って確かめてください",
    data.kind === "table" ? "色や書式、グラフは、Excel での見た目と少し違うことがあります" : "文字だけの表示です。図や書式は出ません",
  ];

  return (
    <dialog ref={ref} id="preview" aria-labelledby="preview-name" onClose={onClose} className="m-auto h-[88dvh] w-[min(94vw,76rem)] max-w-none rounded-lg border border-neutral-400 p-0 backdrop:bg-black/30">
      <div className="flex h-full flex-col">
        <h2 id="preview-name" className="border-b border-neutral-200 px-5 py-3 font-bold break-all">
          {name}
        </h2>
        {data?.kind === "table" && data.sheets.length > 1 && (
          <div role="group" aria-label="シート" className="flex shrink-0 gap-1 overflow-x-auto border-b border-neutral-200 px-5 pt-2">
            {data.sheets.map((s, i) => (
              <button key={i} type="button" aria-pressed={i === at} onClick={() => setAt(i)} className={`rounded-t-md px-3 py-1.5 text-sm whitespace-nowrap ${i === at ? "bg-brand text-white" : "text-neutral-600 hover:bg-brand-soft"}`}>
                {s.name}
                {drawn(s).length > 0 && <span className="text-xs">（図あり）</span>}
              </button>
            ))}
          </div>
        )}
        <div className="flex min-h-0 flex-1 flex-col md:flex-row">
          <div key={at} tabIndex={0} aria-label="ファイルの中身" role="region" className="min-h-0 min-w-0 flex-1 overflow-auto">
            {error ? (
              <p role="alert" className="p-5 font-bold text-red-700">
                {error}
              </p>
            ) : !data ? (
              <p role="status" className="flex items-center gap-2 p-5 font-bold text-brand">
                <span aria-hidden className="size-5 animate-spin rounded-full border-3 border-brand/25 border-t-brand motion-reduce:animate-pulse" />
                中身を読んでいます…
              </p>
            ) : data.kind === "text" ? (
              <pre className="p-5 font-sans text-sm leading-6 whitespace-pre-wrap">{data.text || "（文字がありません）"}</pre>
            ) : sheet?.rows.length ? (
              <Grid sheet={sheet} />
            ) : (
              <p className="p-5 text-neutral-600">（空のシートです）</p>
            )}
          </div>
          {here.length > 0 && (
            <div key={`p${at}`} id="pictures" tabIndex={0} role="region" aria-label="グラフと図" className="max-h-[45%] shrink-0 space-y-4 overflow-auto border-t border-neutral-200 p-4 md:max-h-none md:w-[45%] md:border-t-0 md:border-l">
              {here.map((p, i) => (
                // eslint-disable-next-line @next/next/no-img-element -- data: URL なので、変換の仕組みは使わない
                <img key={i} src={p.src} alt={`グラフまたは図 ${i + 1}（${sheet?.name || name}）`} className="mx-auto max-w-full border border-neutral-200" />
              ))}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-neutral-200 px-5 py-3">
          <p className="flex-1 basis-64 text-xs leading-5 text-neutral-600">{notes && notes.filter(Boolean).join("。").replaceAll("…。", "… ") + "。"}</p>
          <button type="button" className={main} disabled={!canReceive} onClick={onReceive}>
            受け取る
          </button>
          <button type="button" className={sub} onClick={onClose}>
            閉じる
          </button>
        </div>
      </div>
    </dialog>
  );
}

/** 0 → A、26 → AA */
const column = (i: number): string => (i < 26 ? "" : column(Math.floor(i / 26) - 1)) + String.fromCharCode(65 + (i % 26));
/** 背景が暗いときは、文字を白くする */
const dark = (c: string) => parseInt(c.slice(1, 3), 16) * 0.3 + parseInt(c.slice(3, 5), 16) * 0.59 + parseInt(c.slice(5, 7), 16) * 0.11 < 130;
const look = (c: Cell) => (c.c ? { backgroundColor: c.c, color: dark(c.c) ? "#fff" : undefined } : undefined);

function Grid({ sheet }: { sheet: Sheet }) {
  const width = Math.max(...sheet.rows.map((r) => r.length));
  const head = "sticky z-10 border-r border-b border-neutral-300 bg-neutral-100 px-2 text-center font-normal text-neutral-500";
  return (
    <table className="border-separate border-spacing-0 text-sm leading-6 tabular-nums">
      <thead>
        <tr>
          <th className={`${head} top-0 left-0 z-20`} />
          {Array.from({ length: width }, (_, i) => (
            <th key={i} scope="col" className={`${head} top-0`}>
              {column(i)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {sheet.rows.map((r, y) => (
          <tr key={y}>
            <th scope="row" className={`${head} left-0`}>
              {y + 1}
            </th>
            {Array.from({ length: width }, (_, x) => {
              const c = r[x] ?? { t: "" };
              return (
                <td key={x} title={c.f ? `数式: ${c.f}` : undefined} style={look(c)} className={`max-w-80 truncate border-r border-b border-neutral-200 px-2 ${c.n ? "text-right" : ""} ${c.b ? "font-bold" : ""}`}>
                  {c.t}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
