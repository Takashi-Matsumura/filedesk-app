"use client";

import { useEffect, useRef, useState } from "react";
import { drawable } from "@/lib/kinds";
import type { Pictures, Preview } from "@/lib/preview";
import { api } from "./api-client";
import { Grid } from "./preview-dialog";
import { IconButton } from "./ui";

/** 小さな表示に出す行の数 */
const ROWS = 40;

/** 作業中に、操作しているファイルの中身を小さく出す。rev が変わるたびに読み直す。読めなかったときは、前の表示を残す（書いている途中のことがあるため） */
export function Peek({ name, rev, note, onOpen }: { name: string; rev: number; note: string; onOpen: () => void }) {
  const [got, setGot] = useState<{ name: string; data?: Preview; page?: string }>();
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let gone = false;
    // 続けて変わるときは、落ち着いてから1回だけ読む
    const timer = setTimeout(async () => {
      const path = encodeURIComponent(name);
      try {
        const data: Preview = await (await api("GET", `preview/${path}`)).json();
        if (gone) return;
        setGot((g) => ({ name, data, page: g?.name === name ? g.page : undefined }));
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

  // 最初に変わったセルを、この枠の中だけを動かして見せる
  useEffect(() => {
    const el = box.current;
    const cell = el?.querySelector<HTMLElement>("td[data-changed]");
    if (!el || !cell) return;
    const [a, b] = [el.getBoundingClientRect(), cell.getBoundingClientRect()];
    el.scrollBy({ top: b.top - a.top - a.height / 2, left: Math.max(0, b.right - a.right + 40) });
  }, [sheet]);

  return (
    <section id="peek" aria-label={`${note}: ${name}`} className="flex h-80 min-w-0 animate-appear flex-col overflow-hidden rounded-lg border border-neutral-300 motion-reduce:animate-none">
      <div className="flex items-center gap-2 border-b border-neutral-200 bg-neutral-50 pl-3 text-sm">
        <p className="min-w-0 flex-1 truncate" title={name}>
          <span className="mr-2 text-neutral-600">{note}</span>
          <strong>{name}</strong>
          {sheet?.name && <span className="ml-2 text-neutral-600">{sheet.name}</span>}
        </p>
        <IconButton icon="eye" label="大きく見る" about={name} onClick={onOpen} />
      </div>
      <div ref={box} tabIndex={0} role="region" aria-label="ファイルの中身" className="relative min-h-0 flex-1 overflow-auto">
        {!now ? (
          <p className="p-3 text-sm text-neutral-600">中身を読んでいます…</p>
        ) : !data ? (
          <p className="p-3 text-sm text-neutral-600">まだ表示できません</p>
        ) : now.page ? (
          // eslint-disable-next-line @next/next/no-img-element -- data: URL なので、変換の仕組みは使わない
          <img src={now.page} alt="1ページ目" className="w-full bg-white" />
        ) : data.kind === "text" ? (
          <pre className="p-3 font-sans text-xs leading-5 whitespace-pre-wrap">{data.text.slice(0, 3000) || "（文字がありません）"}</pre>
        ) : sheet?.rows.length ? (
          <Grid sheet={shorten(sheet)} small />
        ) : (
          <p className="p-3 text-sm text-neutral-600">（空のシートです）</p>
        )}
      </div>
    </section>
  );
}

/** 変わったところが下のほうだけのときは、そこまで含める */
function shorten<T extends { rows: { m?: true }[][] }>(s: T): T {
  const first = s.rows.findIndex((r) => r.some((c) => c.m));
  return { ...s, rows: s.rows.slice(0, Math.max(ROWS, first + 10)) };
}
