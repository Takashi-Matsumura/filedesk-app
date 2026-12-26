"use client";

import { useEffect, useRef, useState } from "react";
import { drawable } from "@/lib/kinds";
import type { Pictures, Preview } from "@/lib/preview";
import { api } from "./api-client";
import { play, touched } from "./motion";
import { Grid } from "./preview-dialog";
import { IconButton } from "./ui";

/** 小さな表示に出す行の数 */
const ROWS = 40;

/** 作業中に、操作しているファイルの中身を小さく出す。rev が変わるたびに読み直す。fresh は、AI が新しく作ったファイルか。acted は、この依頼で AI がもう操作したか。読めなかったときは、前の表示を残す（書いている途中のことがあるため） */
export function Peek({ name, rev, note, fresh, acted, onOpen }: { name: string; rev: number; note: string; fresh: boolean; acted: boolean; onOpen: () => void }) {
  const [got, setGot] = useState<{ name: string; data?: Preview; before?: Preview; quiet?: boolean; page?: string }>();
  /** 前に見た中身。ほかのファイルに移って戻ってきたときも、そのあいだに変わったところだけを光らせる */
  const seen = useRef(new Map<string, Preview>());
  const moved = useRef(acted);
  useEffect(() => {
    moved.current = acted;
  }, [acted]);
  const box = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let gone = false;
    // 続けて変わるときは、落ち着いてから1回だけ読む
    const timer = setTimeout(async () => {
      const path = encodeURIComponent(name);
      try {
        const data: Preview = await (await api("GET", `preview/${path}`)).json();
        if (gone) return;
        const before = seen.current.get(name);
        seen.current.set(name, data);
        // 操作の前に見えているのは、前の依頼までの変更なので、光らせない
        const quiet = !before && !moved.current;
        setGot((g) => ({ name, data, before, quiet, page: g?.name === name ? g.page : undefined }));
        if (data.kind === "table" || !drawable(name)) return;
        const p: Pictures = await (await api("GET", `pictures/${path}`)).json();
        if (!gone) setGot({ name, data, page: p.pictures[0]?.src });
      } catch {
        if (!gone) setGot((g) => (g?.name === name ? g : { name }));
      }
    }, 800);
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [name, rev]);

  const now = got?.name === name ? got : undefined;
  const data = now?.data;
  // 変わったシートがあれば、それを出す
  const sheet = data?.kind === "table" ? (data.sheets.findLast((s) => data.base && (s.added || s.changed > 0 || s.removed > 0)) ?? data.sheets[0]) : undefined;

  // 新しい中身が届くたびに、前に見たときから変わったセルを順に見せる
  const before = now?.before;
  const quiet = now?.quiet;
  useEffect(() => {
    if (sheet && !quiet && box.current && mark.current) return play(box.current, mark.current, touched(shorten(sheet), before, fresh));
  }, [sheet, before, quiet, fresh]);

  return (
    // isolate は、表の固定した行番号などが、画面の下の帯や依頼文の上に出ないようにするため
    <section id="peek" aria-label={`${note}: ${name}`} className="isolate flex h-80 min-w-0 animate-appear flex-col overflow-hidden rounded-lg border border-neutral-300 motion-reduce:animate-none">
      <div className="flex items-center gap-2 border-b border-neutral-200 bg-neutral-50 pl-3 text-sm">
        <p className="min-w-0 flex-1 truncate" title={name}>
          <span className="mr-2 text-neutral-600">{note}</span>
          <strong>{name}</strong>
          {sheet?.name && <span className="ml-2 text-neutral-600">{sheet.name}</span>}
        </p>
        <IconButton icon="eye" label="大きく見る" about={name} onClick={onOpen} />
      </div>
      <div className="relative min-h-0 flex-1">
        <div ref={box} tabIndex={0} role="region" aria-label="ファイルの中身" className="relative h-full overflow-auto">
          {!now ? (
            <p className="p-3 text-sm text-neutral-600">中身を読んでいます…</p>
          ) : !data ? (
            <p className="p-3 text-sm text-neutral-600">まだ表示できません</p>
          ) : now.page ? (
            // eslint-disable-next-line @next/next/no-img-element -- data: URL なので、変換の仕組みは使わない
            <img src={now.page} alt="1ページ目" key={now.page} className="w-full animate-appear bg-white motion-reduce:animate-none" />
          ) : data.kind === "text" ? (
            <pre className="p-3 font-sans text-xs leading-5 whitespace-pre-wrap">{data.text.slice(0, 3000) || "（文字がありません）"}</pre>
          ) : sheet?.rows.length ? (
            <Grid sheet={shorten(sheet)} small />
          ) : (
            <p className="p-3 text-sm text-neutral-600">（空のシートです）</p>
          )}
          <div ref={mark} aria-hidden className="pointer-events-none absolute top-0 left-0 z-30 opacity-0">
            <svg viewBox="0 0 16 16" className="size-4 fill-brand stroke-white">
              <path d="M1 1l13 5-6 2-2 6z" />
            </svg>
            <span className="ml-3 block w-fit rounded bg-brand px-1.5 text-xs leading-5 font-bold text-white shadow">AI</span>
          </div>
        </div>
        {/* 作業中だと分かるようにするだけの動き。AI が見ている場所を示すものではない */}
        <div aria-hidden className="pointer-events-none absolute inset-0 z-20 overflow-hidden motion-reduce:hidden">
          <div className="h-full animate-sweep bg-linear-to-b from-transparent from-70% to-brand/15" />
        </div>
      </div>
    </section>
  );
}

/** 変わったところが下のほうだけのときは、そこまで含める */
function shorten<T extends { rows: { m?: true }[][] }>(s: T): T {
  const first = s.rows.findIndex((r) => r.some((c) => c.m));
  return { ...s, rows: s.rows.slice(0, Math.max(ROWS, first + 10)) };
}
