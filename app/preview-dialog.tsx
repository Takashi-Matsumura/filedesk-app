"use client";

import { useEffect, useRef, useState } from "react";
import { drawable, extension } from "@/lib/kinds";
import type { Cell, Pictures, Preview, Sheet } from "@/lib/preview";
import { api, message } from "./api-client";
import { Icon, main, sub } from "./ui";

/** 受け取る前に中身を見る画面。中身は HTML として扱わず、文字と色、画像だけを出す */
export function PreviewDialog({ name, canReceive, onReceive, onClose }: { name: string; canReceive: boolean; onReceive: () => void; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Preview>();
  const [error, setError] = useState("");
  const [at, setAt] = useState(0);
  /** undefined: 描いている、null: 描けなかった */
  const [drawing, setDrawing] = useState<Pictures | null>();
  /** Word などを、ページの見た目ではなく文字で見る */
  const [plain, setPlain] = useState(false);

  useEffect(() => {
    ref.current?.showModal();
    let gone = false;
    api("GET", `preview/${encodeURIComponent(name)}`)
      .then((r) => r.json())
      .then(async (d: Preview) => {
        if (gone) return;
        setData(d);
        // 変わったシートがあれば、そこから見せる
        if (d.kind === "table")
          setAt(
            Math.max(
              0,
              d.sheets.findIndex((s) => d.base && (s.added || s.changed > 0 || s.removed > 0)),
            ),
          );
        if (d.kind === "table" ? !d.pictures : !drawable(name)) return setDrawing({ pictures: [], more: false });
        // 表や文字を先に出し、時間のかかる絵はあとから出す。描けなくても、表や文字は見られるようにする
        const p: Pictures | null = await api("GET", `pictures/${encodeURIComponent(name)}`)
          .then((r) => r.json())
          .catch(() => null);
        if (!gone) setDrawing(p);
      })
      .catch((e) => gone || setError(message(e)));
    return () => {
      gone = true;
    };
  }, [name]);

  const sheet = data?.kind === "table" ? data.sheets[at] : undefined;
  const only = data?.kind === "table" && data.sheets.length === 1;
  const drawn = (s?: Sheet) => (s && drawing?.pictures.filter((p) => only || p.sheet === s.name)) || [];
  const here = drawn(sheet);
  const pages = (data?.kind === "text" && drawing?.pictures) || [];
  const look = pages.length > 0 && !plain;
  /** 変わったセルを順に見る。sheet が変わると、最初から数える */
  const [turn, setTurn] = useState(0);
  const grid = useRef<HTMLDivElement>(null);
  function next() {
    const cells = grid.current?.querySelectorAll<HTMLElement>("td[data-changed]");
    if (!cells?.length) return;
    const i = turn % cells.length;
    cells.forEach((c, j) => c.toggleAttribute("data-here", i === j));
    cells[i].scrollIntoView({ block: "center", inline: "center" });
    setTurn(i + 1);
  }
  const notes = data && [
    (sheet?.more || (data.kind === "text" && !look && data.more)) && "大きいため、途中まで表示しています",
    look && drawing?.more && `多いため、${pages.length}ページまで表示しています`,
    data.kind === "table" && drawing?.more && "グラフや図が多いため、一部だけ表示しています",
    data.kind === "table" && data.moreSheets && "シートが多いため、一部だけ表示しています",
    drawing === undefined && (data.kind === "table" ? "グラフや図を描いています…" : "ページの見た目を作っています…"),
    drawing === null && (data.kind === "table" ? "グラフや図は表示できませんでした。ダウンロードして確かめてください" : "ページの見た目は表示できませんでした。ダウンロードして確かめてください"),
    here.length > 0 && "グラフと図は LibreOffice で描画しています",
    look && extension(name) !== "pdf" && "このプレビューは LibreOffice で描画しています",
    data.kind === "table" && drawable(name) && "Excel での見た目とは、色や書式、グラフが少し違うことがあります",
    look &&
      (extension(name) === "pdf"
        ? "書体が、実際の見た目と少し違うことがあります"
        : extension(name) === "pptx"
          ? "PowerPoint での見た目とは、書体や配置が少し違うことがあります"
          : "Word での見た目とは、書体や改ページが少し違うことがあります"),
    data.kind === "text" && !look && drawable(name) && "文字だけの表示です。図や書式は出ません",
  ];

  return (
    <dialog
      ref={ref}
      id="preview"
      aria-labelledby="preview-name"
      onClose={onClose}
      className="m-auto h-[88dvh] w-[min(94vw,76rem)] max-w-none rounded-lg border border-neutral-400 p-0 backdrop:bg-black/30"
    >
      <div className="flex h-full flex-col">
        <h2 id="preview-name" className="border-b border-neutral-200 px-5 py-3 font-bold break-all">
          {name}
        </h2>
        {data?.kind === "table" && data.sheets.length > 1 && (
          <div role="group" aria-label="シート" className="flex shrink-0 gap-1 overflow-x-auto border-b border-neutral-200 px-5 pt-2">
            {data.sheets.map((s, i) => (
              <button
                key={i}
                type="button"
                aria-pressed={i === at}
                onClick={() => {
                  setAt(i);
                  setTurn(0);
                }}
                className={tab(i === at)}
              >
                {s.name}
                {data.base && (s.added || s.changed > 0 || s.removed > 0) && <span className="text-xs">{s.added ? "（追加）" : "（変更あり）"}</span>}
                {drawn(s).length > 0 && <span className="text-xs">（図あり）</span>}
              </button>
            ))}
          </div>
        )}
        {pages.length > 0 && (
          <div role="group" aria-label="見かた" className="flex shrink-0 gap-1 border-b border-neutral-200 px-5 pt-2">
            {[false, true].map((p) => (
              <button key={String(p)} type="button" aria-pressed={plain === p} onClick={() => setPlain(p)} className={tab(plain === p)}>
                {p ? "文字だけ" : "ページ"}
              </button>
            ))}
          </div>
        )}
        {data?.kind === "table" && data.base && sheet && (
          <div id="changes" className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-b border-neutral-200 px-5 py-1.5 text-sm">
            <p className="flex-1 basis-64 break-all">{compared(data.base, sheet, data.gone, name)}</p>
            {sheet.changed > 0 && (
              <button type="button" onClick={next} className="rounded-md border border-brand px-3 py-0.5 text-brand">
                次の変更へ
              </button>
            )}
          </div>
        )}
        <div className="flex min-h-0 flex-1 flex-col md:flex-row">
          <div key={look ? "pages" : at} ref={grid} tabIndex={0} aria-label="ファイルの中身" role="region" className="relative min-h-0 min-w-0 flex-1 overflow-auto">
            {error ? (
              <p role="alert" className="p-5 font-bold text-red-700">
                {error}
              </p>
            ) : !data ? (
              <p role="status" className="flex items-center gap-2 p-5 font-bold text-brand">
                <span aria-hidden className="size-5 animate-spin rounded-full border-3 border-brand/25 border-t-brand motion-reduce:animate-pulse" />
                中身を読んでいます…
              </p>
            ) : look ? (
              <div id="pages" className="space-y-4 bg-neutral-200 p-4">
                {pages.map((p, i) => (
                  // eslint-disable-next-line @next/next/no-img-element -- data: URL なので、変換の仕組みは使わない
                  <img key={i} src={p.src} alt={`${i + 1}ページ目（文字は「文字だけ」で読めます）`} className="mx-auto max-w-full bg-white shadow md:max-w-[52rem]" />
                ))}
              </div>
            ) : data.kind === "text" ? (
              <pre className="p-5 font-sans text-sm leading-6 whitespace-pre-wrap">{data.text || "（文字がありません）"}</pre>
            ) : sheet?.rows.length ? (
              <Grid sheet={sheet} />
            ) : (
              <p className="p-5 text-neutral-600">（空のシートです）</p>
            )}
          </div>
          {here.length > 0 && (
            <div
              key={`p${at}`}
              id="pictures"
              tabIndex={0}
              role="region"
              aria-label="グラフと図"
              className="max-h-[45%] shrink-0 space-y-4 overflow-auto border-t border-neutral-200 p-4 md:max-h-none md:w-[45%] md:border-t-0 md:border-l"
            >
              {here.map((p, i) => (
                // eslint-disable-next-line @next/next/no-img-element -- data: URL なので、変換の仕組みは使わない
                <img key={i} src={p.src} alt={`グラフまたは図 ${i + 1}（${sheet?.name || name}）`} className="mx-auto max-w-full border border-neutral-200" />
              ))}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-neutral-200 px-5 py-3">
          <p className="flex-1 basis-64 text-xs leading-5 text-neutral-600">
            {notes &&
              notes
                .filter(Boolean)
                .map((n) => (`${n}`.endsWith("…") ? `${n} ` : `${n}。`))
                .join("")}
          </p>
          <button type="button" className={`${main} inline-flex items-center gap-1.5`} disabled={!canReceive} onClick={onReceive}>
            <Icon name="download" />
            ダウンロード
          </button>
          <button type="button" className={sub} onClick={onClose}>
            閉じる
          </button>
        </div>
      </div>
    </dialog>
  );
}

const tab = (on: boolean) => `rounded-t-md px-3 py-1.5 text-sm whitespace-nowrap ${on ? "bg-brand text-white" : "text-neutral-600 hover:bg-brand-soft"}`;

/** 元のファイルと比べた結果の説明。表示している範囲だけを比べている */
function compared(base: string, s: Sheet, gone: string[], name: string) {
  const from = base === name ? "渡したとき" : `「${base}」`;
  const what = s.added
    ? "このシートは、新しく追加されました"
    : [s.changed > 0 && `変わったセルが ${s.changed} 個（橙色の枠）`, s.removed > 0 && `なくなった行が ${s.removed} 行`].filter(Boolean).join("、") ||
      `このシート${s.more ? "の表示している範囲" : ""}に、変わったところはありません`;
  return `${from}と比べて: ${what}。${gone.length ? `なくなったシート: ${gone.join("、")}。` : ""}`;
}

/** 0 → A、26 → AA */
const column = (i: number): string => (i < 26 ? "" : column(Math.floor(i / 26) - 1)) + String.fromCharCode(65 + (i % 26));
/** 背景が暗いときは、文字を白くする */
const dark = (c: string) => parseInt(c.slice(1, 3), 16) * 0.3 + parseInt(c.slice(3, 5), 16) * 0.59 + parseInt(c.slice(5, 7), 16) * 0.11 < 130;
const paint = (c: Cell) => (c.c ? { backgroundColor: c.c, color: dark(c.c) ? "#fff" : undefined } : undefined);

export function Grid({ sheet, small }: { sheet: Sheet; small?: boolean }) {
  const width = Math.max(...sheet.rows.map((r) => r.length));
  const head = "sticky z-10 border-r border-b border-neutral-300 bg-neutral-100 px-2 text-center font-normal text-neutral-500";
  return (
    <table className={`border-separate border-spacing-0 tabular-nums ${small ? "text-xs leading-5" : "text-sm leading-6"}`}>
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
                <td
                  key={x}
                  data-changed={c.m}
                  title={[c.m && `元: ${c.o}`, c.f && `数式: ${c.f}`].filter(Boolean).join("\n") || undefined}
                  style={paint(c)}
                  className={`max-w-80 truncate border-r border-b border-neutral-200 px-2 ${c.n ? "text-right" : ""} ${c.b ? "font-bold" : ""} ${c.m ? "outline-2 -outline-offset-2 outline-orange-500 data-here:outline-4 data-here:-outline-offset-4" : ""}`}
                >
                  {c.t}
                  {c.m && <span className="sr-only">（変更。元: {c.o}）</span>}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
