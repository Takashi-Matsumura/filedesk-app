"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { ACCEPT, extension, MAX_FILE, previewable } from "@/lib/kinds";
import { Answer } from "./answer";
import { api, ApiError, message, post, type Ai, type FileRow, type Message, type State } from "./api-client";
import { CHECKED } from "./checks";
import { BLANK, EXAMPLES, FILE_BLANK } from "./examples";
import { useNotice } from "./notice";
import { Peek } from "./peek";
import { PreviewDialog } from "./preview-dialog";
import { Icon, IconButton, main, sub, Tip } from "./ui";
import { zip } from "./zip";

/** 自動で終わるまでの残りがこの秒数になったら、目立つ案内を出す */
const SOON = 600;

type Question = { text: string; choices: { label: string; run: () => Promise<void> }[] };

export function FileDesk() {
  /** undefined: 確認中、null: 始めていない */
  const [state, setState] = useState<State | null>();
  const [error, setError] = useState("");
  const [question, setQuestion] = useState<Question | null>(null);
  const [text, setText] = useState("");
  const [working, setWorking] = useState(false);
  const active = useRef(false);
  const [sending, setSending] = useState("");
  const [preview, setPreview] = useState("");
  const [over, setOver] = useState(false);
  /** ファイルの欄を開いているか。1つもないときと、渡している間は、これに関係なく開く */
  const [open, setOpen] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const place = useRef<HTMLHeadingElement>(null);
  /** 依頼の欄、進み具合、いちばん新しい答えは続けて並んでいるので、ここを上に合わせればまとめて見える */
  const show = () => place.current?.scrollIntoView({ block: "start" });
  /** 依頼した回数。画面に依頼が出たあとで、その場所へ移る */
  const [asked, setAsked] = useState(0);
  useEffect(() => {
    if (asked) show();
  }, [asked]);
  /** 例や前の依頼を入れた直後の文章と、その前に利用者が書いていた分 */
  const filled = useRef({ text: "", before: "" });

  const refresh = useCallback(async () => {
    try {
      const s: State = await (await api("GET", "state")).json();
      active.current = true;
      setState(s);
      return s.job.state === "busy" || !s.ready ? 1500 : 10_000;
    } catch (e) {
      if (!(e instanceof ApiError && e.code === 401)) {
        setError(message(e));
        return 5000;
      }
      if (active.current) setError(e.message);
      active.current = false;
      setState(null);
      return 0;
    }
  }, []);

  // 作業中は短い間隔、それ以外は長い間隔で様子を見る
  const step = state && (state.job.state === "busy" || !state.ready) ? "fast" : state ? "slow" : state;
  useEffect(() => {
    if (step === null) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const tick = async () => {
      const wait = await refresh();
      if (!stopped && wait) timer = setTimeout(tick, wait);
    };
    timer = setTimeout(tick, step === "fast" ? 1500 : step === "slow" ? 10_000 : 0);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [step, refresh]);

  /** ボタンの処理。二重に押せないようにし、失敗を画面に出す */
  async function act(f: () => Promise<void>) {
    setError("");
    setWorking(true);
    try {
      await f();
    } catch (e) {
      setError(message(e));
    }
    setWorking(false);
  }

  async function receive(name: string, query = "") {
    try {
      save(await (await api("GET", `files/${encodeURIComponent(name)}${query}`)).blob(), name);
    } catch (e) {
      if (!(e instanceof ApiError && e.need)) throw e;
      setQuestion({
        text: e.message,
        choices:
          e.need === "confirm"
            ? [{ label: "分かりました。ダウンロードする", run: () => receive(name, "?ok=1") }]
            : e.choices.map((c) => ({
                label: `${c.label}（${c.source} と同じ）`,
                run: async () => {
                  await post("pick", { name, source: c.source });
                  await receive(name);
                },
              })),
      });
    }
  }

  /** 1つの ZIP にまとめて受け取る。ラベルの確認は1つずつ受け付けで行い、選んだり確かめたりする必要のあるものは入れない */
  async function receiveAll(names: string[]) {
    const files: { name: string; data: Uint8Array<ArrayBuffer> }[] = [];
    const left: string[] = [];
    for (const name of names)
      try {
        files.push({ name, data: new Uint8Array(await (await api("GET", `files/${encodeURIComponent(name)}`)).arrayBuffer()) });
      } catch (e) {
        left.push(`${name}: ${e instanceof ApiError && e.need ? "秘密度ラベルの確認が必要なため、1つずつダウンロードしてください" : message(e)}`);
      }
    const now = new Date();
    const two = (n: number) => String(n).padStart(2, "0");
    if (files.length) save(zip(files, now), `結果_${now.getFullYear()}${two(now.getMonth() + 1)}${two(now.getDate())}-${two(now.getHours())}${two(now.getMinutes())}.zip`);
    await refresh();
    if (left.length) throw new Error(`まとめられなかったファイルがあります\n${left.join("\n")}`);
  }

  /** 渡せないものがあっても、残りは渡す。理由はまとめて出す。同じ名前のものは、差し替えるかを確かめる */
  async function send(files: File[], replace = false) {
    const bad: string[] = [];
    const same = replace ? [] : files.filter((f) => state?.files.some((x) => x.name === f.name.normalize("NFC")));
    files = files.filter((f) => !same.includes(f));
    for (const [i, f] of files.entries()) {
      setSending(`${f.name} を渡しています…（${i + 1} / ${files.length}）`);
      try {
        if (!ACCEPT.includes(extension(f.name))) throw new Error("この種類は渡せません");
        if (f.size > MAX_FILE) throw new Error("大きすぎます（20MB まで）");
        await api("PUT", `files/${encodeURIComponent(f.name)}${replace ? "?replace=1" : ""}`, f);
      } catch (e) {
        bad.push(`${f.name}: ${message(e)}`);
      }
    }
    setSending("");
    await refresh();
    if (!replace && !bad.length) setOpen(false); // 渡し終えたら畳み、依頼の欄を上に出す
    if (same.length)
      setQuestion({
        text: `同じ名前のファイルがあります。新しいものに差し替えますか？ いまの中身は消えます。\n${same.map((f) => `・${f.name}`).join("\n")}`,
        choices: [{ label: "差し替える", run: () => send(same, true) }],
      });
    if (bad.length) throw new Error(bad.join("\n"));
  }

  function askDelete(row: FileRow) {
    setQuestion({
      text: `「${row.name}」を消します。元に戻せません。${waiting.includes(row) ? "この結果は、まだダウンロードしていません。" : ""}`,
      choices: [
        {
          label: "消す",
          run: async () => {
            await api("DELETE", `files/${encodeURIComponent(row.name)}`);
            await refresh();
          },
        },
      ],
    });
  }

  /** 渡されたときの中身に戻す */
  function askRevert(row: FileRow) {
    setQuestion({
      text: `「${row.name}」を、渡したときの中身に戻します。AI が直した内容は消えます。${waiting.includes(row) ? "この結果は、まだダウンロードしていません。" : ""}`,
      choices: [
        {
          label: "渡したときに戻す",
          run: async () => {
            await post("revert", { name: row.name });
            await refresh();
          },
        },
      ],
    });
  }

  async function ask() {
    await post("ask", { text: text.trim() });
    setText("");
    await refresh();
    setAsked((n) => n + 1);
  }

  /** ファイルの名前を、依頼文のカーソルのところに入れる */
  function insertName(name: string) {
    const el = area.current;
    if (!el) return;
    const [from, to] = [el.selectionStart, el.selectionEnd];
    const add = `「${name}」`;
    flushSync(() => setText(text.slice(0, from) + add + text.slice(to)));
    el.focus();
    el.setSelectionRange(from + add.length, from + add.length);
  }

  function fillExample(example: string) {
    const tables = state?.files.filter((f) => ["xlsx", "xlsm", "xls", "csv", "tsv"].includes(extension(f.name))) ?? [];
    const file = tables.length === 1 ? tables[0] : undefined; // いくつもあるときは、利用者に選んでもらう
    fill(example.replace("{file}", () => (file ? `「${file.name}」` : "〔ファイル名〕")));
  }

  /** 例や前の依頼を入力欄に入れ、書き換えるところがあれば選んだ状態にする。利用者が書いた文章は消さず、後ろに足す */
  function fill(add: string) {
    const el = area.current;
    if (!el) return;
    const before = !text.trim() ? "" : filled.current.text === text ? filled.current.before : `${text.trimEnd()}\n`;
    filled.current = { text: before + add, before };
    flushSync(() => setText(before + add));
    selectBlank(before.length);
  }

  /** from から後ろの、次に書き換えるところを選ぶ。なければ文章の終わりに移る */
  function selectBlank(from: number) {
    const el = area.current;
    if (!el) return;
    const m = BLANK.exec(el.value.slice(from));
    const at = m ? from + m.index : el.value.length;
    el.focus();
    el.setSelectionRange(at, at + (m ? m[0].length : 0));
  }

  /** 〔ファイル名〕を、選んだファイルの名前に置き換える */
  function pickFile(name: string) {
    const m = FILE_BLANK.exec(text);
    if (!m) return;
    const next = `${text.slice(0, m.index)}「${name}」${text.slice(m.index + m[0].length)}`;
    // 選んだだけなら、例を押し直したときに入れ替えられるようにしておく
    if (filled.current.text === text) filled.current.text = next;
    flushSync(() => setText(next));
    selectBlank(FILE_BLANK.test(next) ? m.index : filled.current.text === next ? filled.current.before.length : 0);
  }

  /** 作業環境を消して、新しく作る。会話もファイルも残らないので、先に確かめる */
  function askRestart() {
    setQuestion({
      text: `ファイルと会話をすべて消し、新しい作業環境で始めます。\n${lost || "元に戻せません。"}`,
      choices: [
        {
          label: "消してやり直す",
          run: async () => {
            await post("end");
            active.current = false;
            setText("");
            try {
              await post("start");
            } finally {
              await refresh(); // 作れなかったときは、始める前の画面に戻る
            }
          },
        },
      ],
    });
  }

  const busy = state?.job.state === "busy";
  /** 作られた・変わったのに、まだ受け取っていないファイル */
  const waiting = state?.files.filter((f) => f.ok && f.status !== "元のまま" && !f.got) ?? [];
  const lost = waiting.length ? `まだダウンロードしていない結果があります: ${waiting.map((f) => f.name).join("、")}` : "";
  const some = !!state?.files.length;
  const shown = open || !some || !!sending;
  /** 依頼文に残っている〔ファイル名〕と、そこに入れられるファイル。「AとB」の B には、A と同じものを出さない */
  const slot = FILE_BLANK.exec(text);
  const picks = slot ? (state?.files.filter((f) => !text.slice(0, slot.index).endsWith(`「${f.name}」と`)) ?? []) : [];
  /** 畳んでいても分かるように、見出しに出す個数。AI が作ったものは分けて数える */
  const made = state?.files.filter((f) => f.status === "新規").length ?? 0;
  const given = (state?.files.length ?? 0) - made;
  const soon = !!state && !busy && state.left <= SOON;
  const locked = working || busy || !state?.ready;
  const notice = useNotice(state ? busy : undefined, state?.job.messages.at(-1)?.who === "system");

  // 枠の外に落としても、ブラウザがファイルを開いて画面が消えないようにする
  useEffect(() => {
    const block = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes("Files")) e.preventDefault();
    };
    window.addEventListener("dragover", block);
    window.addEventListener("drop", block);
    return () => {
      window.removeEventListener("dragover", block);
      window.removeEventListener("drop", block);
    };
  }, []);

  return (
    <div className={`mx-auto max-w-400 px-5 sm:px-8 leading-7 text-neutral-800 ${soon ? "pb-60" : "pb-28"}`}>
      <header className="mb-5 flex flex-wrap items-center gap-2 border-b-2 border-brand py-4">
        <h1 className="flex-1 text-xl font-bold">
          ファイルデスク <small className="font-normal text-neutral-500">試作</small>
        </h1>
        {state && (
          <>
            <span className="text-sm text-neutral-500">あと{Math.ceil(state.left / 60)}分で自動終了</span>
            <IconButton id="restart" icon="restart" label="最初からやり直す" disabled={working} onClick={askRestart} />
            <IconButton
              id="end"
              icon="trash"
              danger
              label="終了してファイルを消す"
              disabled={working}
              onClick={() =>
                setQuestion({
                  text: `ファイルと会話をすべて消します。\n${lost || "元に戻せません。"}`,
                  choices: [
                    {
                      label: "消して終了する",
                      run: async () => {
                        await post("end");
                        active.current = false;
                        setState(null);
                      },
                    },
                  ],
                })
              }
            />
          </>
        )}
      </header>

      <p role="alert" className="font-bold break-words whitespace-pre-line text-red-700">
        {error}
      </p>

      {state === null && (
        <main>
          <p>Excel などのファイルを渡し、してほしいことを文章で書くと、AI が作業します。</p>
          <ul className="my-4 list-disc pl-6">
            <li>顧客情報、個人情報、パスワードなどは入れないでください。</li>
            <li>終了するか、1時間使わないと、ファイルと会話は消えます。結果は先にダウンロードしてください。</li>
            <li>依頼する前にこの画面を閉じると、5分ほどで消えます。</li>
            <li>結果は、必ずご自身で確かめてから使ってください。</li>
          </ul>
          <button
            id="start"
            className={main}
            disabled={working}
            onClick={() =>
              act(async () => {
                await post("start");
                await refresh();
              })
            }
          >
            始める
          </button>
        </main>
      )}

      {state && (
        <main>
          {/* 畳んでいても、見出しの上に落とせば渡せる */}
          <section
            onDragOver={(e) => {
              e.preventDefault();
              e.dataTransfer.dropEffect = locked ? "none" : "copy";
              setOver(!locked);
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false);
            }}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              const files = [...e.dataTransfer.files];
              if (!locked && files.length) void act(() => send(files));
            }}
          >
            <h2 className="mt-6 mb-2 text-lg font-bold">
              {some ? (
                <button
                  id="fold"
                  type="button"
                  aria-expanded={shown}
                  aria-controls="file-area"
                  onClick={() => setOpen(!open)}
                  className={`-mx-2 flex w-[calc(100%+1rem)] flex-wrap items-center gap-x-3 rounded-md px-2 py-1 text-left hover:bg-brand-soft ${over && !shown ? "bg-brand-soft outline-2 outline-dashed outline-brand" : ""}`}
                >
                  <span>1. ファイル</span>
                  {over && !shown ? (
                    <span className="text-base font-normal">ここで離すと渡します</span>
                  ) : (
                    <span id="count" className="flex flex-wrap gap-x-3 text-base font-normal">
                      <span>
                        渡したファイル <strong className="text-brand">{given}個</strong>
                      </span>
                      {made > 0 && (
                        <span>
                          できたファイル <strong className="text-brand">{made}個</strong>
                        </span>
                      )}
                    </span>
                  )}
                  <svg
                    aria-hidden
                    viewBox="0 0 24 24"
                    className={`size-4 shrink-0 ${shown ? "rotate-180" : ""}`}
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={3}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M5 9l7 7 7-7" />
                  </svg>
                </button>
              ) : (
                "1. ファイル"
              )}
            </h2>
            {/* ファイルがあるときは、左に一覧、右に渡す場所を並べる。狭い画面では上下にする */}
            <div id="file-area" hidden={!shown} className={!shown ? "hidden" : some ? "grid gap-x-6 gap-y-3 sm:grid-cols-[minmax(0,1fr)_13rem] lg:grid-cols-[minmax(0,1fr)_20rem]" : ""}>
              <div
                id="drop"
                className={`rounded-lg border-2 border-dashed text-center ${some ? "flex flex-col items-center justify-center gap-1.5 px-2 py-2 sm:order-last" : "space-y-2 px-4 py-5"} ${over ? "border-brand bg-brand-soft" : "border-neutral-300"}`}
              >
                <p>{over ? "ここで離すと渡します" : some ? "ここにドラッグして追加" : "ここにファイルをドラッグするか、ボタンで選んでください"}</p>
                <label className={`${main} inline-block focus-within:outline-3 ${locked ? "opacity-50" : "cursor-pointer"}`}>
                  ファイルを選ぶ
                  <input
                    id="file"
                    type="file"
                    multiple
                    accept={ACCEPT.map((x) => `.${x}`).join(",")}
                    className="sr-only"
                    disabled={locked}
                    onChange={(e) => {
                      const files = [...(e.target.files ?? [])];
                      e.target.value = "";
                      void act(() => send(files));
                    }}
                  />
                </label>
                <p role="status" className={`text-neutral-600 ${some ? "text-xs leading-5" : "text-sm"} ${sending ? "break-all" : ""}`}>
                  {sending || (some ? "1つ 20MB まで。複数も可" : "Excel、Word、PowerPoint、PDF、CSV、テキスト（1つ 20MB まで。複数まとめて渡せます）")}
                </p>
              </div>
              {some && (
                // 多いときは、この中だけを動かす。下の余白は、最後の行の説明（Tip）が隠れないようにするため
                <ul id="files" className={state.files.length > 5 ? "max-h-84 overflow-y-auto pb-8" : ""}>
                  {state.files.map((f) => (
                    <li key={f.name} className="flex items-center gap-3 border-b border-neutral-200 py-1.5">
                      <div className="min-w-0 flex-1">
                        <button
                          type="button"
                          title="押すと、依頼文に名前が入ります"
                          disabled={busy}
                          onClick={() => insertName(f.name)}
                          className="text-left leading-6 break-all enabled:hover:text-brand enabled:hover:underline"
                        >
                          {f.name}
                        </button>
                        <p className="flex flex-wrap gap-x-3 text-sm leading-5 text-neutral-600">
                          <span className={f.status === "元のまま" ? "" : "font-bold text-brand"}>{f.status}</span>
                          {f.status !== "元のまま" && f.got && <span>ダウンロード済み</span>}
                          {f.label && <span>ラベル: {f.label}</span>}
                          <span className="whitespace-nowrap">{Math.ceil(f.size / 1024)} KB</span>
                        </p>
                      </div>
                      <div className="shrink-0 whitespace-nowrap">
                        {f.status === "変更" && <IconButton icon="undo" label="渡したときの中身に戻す" about={f.name} disabled={locked} onClick={() => askRevert(f)} />}
                        <IconButton icon="eye" label="中身を見る" about={f.name} disabled={!state.ready || !f.ok || !previewable(f.name)} onClick={() => setPreview(f.name)} />
                        <IconButton icon="download" label="ダウンロード" about={f.name} disabled={locked || !f.ok} onClick={() => act(() => receive(f.name))} />
                        <IconButton icon="trash" danger label="このファイルを消す" about={f.name} disabled={locked} onClick={() => askDelete(f)} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          {/* 答えが短くても、依頼の欄を画面の上まで動かせる高さにする */}
          <section className={state.job.messages.length ? "min-h-[calc(100dvh-7rem)]" : ""}>
            <h2 ref={place} id="request" className="mt-7 mb-2 scroll-mt-3 text-lg font-bold">
              2. 依頼
            </h2>
            {/* 作業中は次の依頼を書けないので、欄をたたんで隠す。書きかけの文章は残る。左右の余白は、選んだときの枠が切れないようにするため */}
            <div
              id="form"
              inert={busy}
              className={`-mx-1 grid transition-[grid-template-rows,opacity] duration-300 ease-out motion-reduce:transition-none ${busy ? "grid-rows-[0fr] opacity-0" : "grid-rows-[1fr]"}`}
            >
              <div className="min-h-0 overflow-hidden px-1">
                <div id="examples" className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-neutral-600">例から書く:</span>
                  {EXAMPLES.map((x) => (
                    <button
                      key={x.label}
                      type="button"
                      title={x.text.replace("{file}", "ファイル")}
                      onClick={() => fillExample(x.text)}
                      className="rounded-full border border-neutral-300 px-3 py-0.5 hover:border-brand hover:bg-brand-soft hover:text-brand"
                    >
                      {x.label}
                    </button>
                  ))}
                </div>
                <textarea
                  id="text"
                  ref={area}
                  aria-label="依頼"
                  rows={3}
                  maxLength={8000}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => {
                    // 変換を確定する Enter では送らない
                    if (e.key !== "Enter" || !(e.metaKey || e.ctrlKey) || e.nativeEvent.isComposing) return;
                    e.preventDefault();
                    if (!locked && text.trim()) void act(ask);
                  }}
                  placeholder="例: 状態が「未」の行だけを抜き出して、新しいファイルを作ってください"
                  className="mb-2 w-full rounded-md border border-neutral-400 p-2"
                />
                {slot && picks.length > 0 && (
                  <div id="picks" role="group" aria-label={`${slot[0]}に入れるファイル`} className="mb-3 flex max-h-40 flex-wrap items-center gap-2 overflow-y-auto text-sm">
                    <span className="text-amber-800">{slot[0]}に入れるファイルを選ぶ:</span>
                    {picks.map((f) => (
                      <button
                        key={f.name}
                        type="button"
                        title={f.name}
                        onClick={() => pickFile(f.name)}
                        className="max-w-full truncate rounded-md border border-brand px-3 py-1 text-brand hover:bg-brand-soft"
                      >
                        {f.name}
                      </button>
                    ))}
                  </div>
                )}
                <button id="ask" className={main} disabled={locked || !text.trim()} onClick={() => act(ask)} title="⌘ または Ctrl を押しながら Enter でも依頼できます">
                  依頼する
                </button>
                <span id="blank" role="status" className="ml-3 text-sm text-amber-800">
                  {BLANK.test(picks.length ? text.replace(new RegExp(FILE_BLANK, "g"), "") : text) && `${picks.length ? "ほかの" : ""}〔 〕の中を、ファイルに合わせて書き換えてください`}
                </span>
              </div>
            </div>
            <div key={busy ? "busy" : "idle"} className={`mb-1 flex min-h-7 flex-wrap items-center gap-x-2 ${busy ? "animate-appear motion-reduce:animate-none" : "mt-4"}`}>
              {(busy || !state.ready) && <span aria-hidden className="size-5 shrink-0 animate-spin rounded-full border-3 border-brand/25 border-t-brand motion-reduce:animate-pulse" />}
              <p id="doing" role="status" className="font-bold text-brand">
                {busy ? `${state.job.doing}…（${state.job.steps}回目の操作）` : state.ready ? "" : "準備しています…"}
              </p>
              {/* 何度も変わるので、読み上げの対象（role="status"）には入れない */}
              {busy && state.job.elapsed !== undefined && state.job.quiet !== undefined && (
                <span id="times" tabIndex={0} aria-describedby="times-tip" className="group relative cursor-help text-sm text-neutral-600 tabular-nums">
                  今の操作 {duration(current(state.job.messages, state.job.elapsed))} / 全体 {duration(state.job.elapsed)}
                  {state.job.quiet >= 60 && <span className="ml-2 text-amber-800">（AI の反応待ち {duration(state.job.quiet)}）</span>}
                  <Tip id="times-tip" align="left">
                    今の操作: 前の操作が終わってからの時間（AI が考えて、実行し終わるまで）
                    <br />
                    全体: 依頼してからの経過時間
                    <br />
                    AI の最後の反応: {duration(state.job.quiet)}前
                  </Tip>
                </span>
              )}
              {busy && (
                <IconButton
                  id="stop"
                  icon="stop"
                  label="作業を中断する"
                  align="left"
                  danger
                  disabled={working}
                  onClick={() =>
                    act(async () => {
                      await post("stop");
                      await refresh();
                    })
                  }
                />
              )}
              {busy && notice.can && <Bell on={notice.on} toggle={notice.toggle} />}
            </div>
            <Log
              messages={state.job.messages}
              busy={busy}
              files={state.files}
              locked={locked}
              onPreview={setPreview}
              onReceive={(name) => act(() => receive(name))}
              onReceiveAll={(names) => act(() => receiveAll(names))}
              onRevert={askRevert}
              onReuse={(t) => {
                show();
                fill(t);
              }}
            />
          </section>
        </main>
      )}

      {state && (
        <footer className={`fixed inset-x-0 bottom-0 z-10 border-t text-sm ${state.ai ? "border-neutral-200 bg-white" : "border-amber-300 bg-amber-100"}`}>
          {soon && (
            <div id="soon" className="border-b border-amber-300 bg-amber-100">
              <div className="mx-auto flex max-w-400 flex-wrap items-center gap-x-4 gap-y-2 px-5 sm:px-8 py-3">
                <div className="flex-1 basis-64">
                  {/* 残り時間は何度も変わるので、読み上げは最初の1文だけにする */}
                  <strong role="alert">まもなく、ファイルと会話が自動で消えます</strong>（あと{Math.ceil(state.left / 60)}分）
                  {lost && <p className="max-h-24 overflow-y-auto break-all">{lost}</p>}
                </div>
                <button
                  className={main}
                  disabled={working}
                  onClick={() =>
                    act(async () => {
                      await post("stay");
                      await refresh();
                    })
                  }
                >
                  続ける
                </button>
              </div>
            </div>
          )}
          <div className="mx-auto flex max-w-400 flex-wrap items-center justify-between gap-x-4 px-5 sm:px-8 py-2">
            {state.ai ? (
              <>
                <AiStatus ai={state.ai} />
                {busy && (
                  <button id="jump" type="button" onClick={show} className="font-bold text-brand underline tabular-nums">
                    作業中{state.job.elapsed !== undefined && ` ${duration(state.job.elapsed)}`}（様子を見る）
                  </button>
                )}
              </>
            ) : (
              <div id="old" className="flex w-full flex-wrap items-center gap-x-3 gap-y-2">
                <p className="flex-1">
                  <strong>生成 AI: 不明</strong>（古い作業環境を使っています）
                </p>
                <button className={main} disabled={working || busy} onClick={askRestart}>
                  新しい作業環境に切り替える
                </button>
              </div>
            )}
          </div>
        </footer>
      )}

      {preview && (
        <PreviewDialog
          key={preview}
          name={preview}
          canReceive={!locked}
          onClose={() => setPreview("")}
          onReceive={() => {
            setPreview("");
            void act(() => receive(preview));
          }}
        />
      )}

      {question && (
        <Ask
          question={question}
          onClose={() => setQuestion(null)}
          onPick={(run) => {
            setQuestion(null);
            void act(run);
          }}
        />
      )}
    </div>
  );
}

function save(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
}

const duration = (s: number) => (s < 60 ? `${s}秒` : `${Math.floor(s / 60)}分${s % 60}秒`);

/** 終わったら知らせるかの切り替え。通知を使えないときだけ、理由を横に小さく出す。作業が終われば、この部品ごと消える */
function Bell({ on, toggle }: { on: boolean; toggle: () => Promise<boolean> }) {
  const [blocked, setBlocked] = useState(false);
  return (
    <>
      <IconButton
        id="bell"
        icon={on ? "bell" : "bellOff"}
        label={on ? "終わったら知らせます（押すとやめる）" : "終わったら知らせる"}
        aria-pressed={on}
        align="left"
        onClick={async () => {
          setBlocked(false);
          setBlocked(!(await toggle()));
        }}
      />
      <span id="blocked" role="status" className="min-w-0 flex-1 basis-64 text-xs leading-4 text-red-700">
        {blocked && (
          <>
            通知が止められています。シークレットウィンドウでは使えません。
            <br />
            通常のウィンドウなら、アドレスの左の印から許可してください。
          </>
        )}
      </span>
    </>
  );
}

/** いま進めている操作にかかっている秒数。履歴の時刻は操作が終わったときのものなので、最後のものから数える */
function current(messages: Message[], elapsed: number) {
  const from = messages.findLastIndex((m) => m.who === "user");
  return Math.max(0, elapsed - (messages.slice(from + 1).findLast((m) => m.who === "step")?.at ?? 0));
}

/** 使っている生成 AI と、つながっているか。設定と違うモデルが動いているときは、実際のモデルも出す */
function AiStatus({ ai }: { ai: Ai }) {
  const [look, note] = {
    checking: ["bg-neutral-400", "確認しています"],
    ok: ["bg-brand", "接続中"],
    other: ["bg-amber-500", `設定と違うモデルが動いています: ${ai.served}`],
    down: ["bg-red-700", "接続できません。AI サーバーと中継が動いているかを確かめてください"],
  }[ai.state];
  return (
    <p id="ai" role="status" className="flex flex-wrap items-center gap-x-2 break-all">
      <span aria-hidden className={`size-2.5 rounded-full ${look}`} />
      <span>
        生成 AI: <strong>{ai.name}</strong>
        {ai.model !== ai.name && <span className="text-neutral-500 max-sm:hidden">（{ai.model}）</span>}
      </span>
      <span className={ai.state === "down" ? "font-bold text-red-700" : "text-neutral-600"}>{note}</span>
    </p>
  );
}

/** 1回の依頼と、それに対する返答 */
type Turn = { request?: string; took?: number; steps?: number; notes?: string[]; files?: string[]; replies: Message[] };

function turns(messages: Message[]) {
  const all: Turn[] = [];
  for (const m of messages) {
    if (m.who === "user") all.push({ request: m.text, took: m.took, steps: m.steps, notes: m.notes, files: m.files, replies: [] });
    else if (all.length) all[all.length - 1].replies.push(m);
    else all.push({ replies: [m] });
  }
  return all;
}

/** 答えの下に出す、できたファイルに必要なもの */
type Results = {
  files: FileRow[];
  locked: boolean;
  onPreview: (name: string) => void;
  onReceive: (name: string) => void;
  onReceiveAll: (names: string[]) => void;
  onRevert: (row: FileRow) => void;
  onReuse: (text: string) => void;
};

/** 新しいものほど上に出す。いちばん新しい依頼は開いておき、前の依頼は折りたたむ */
function Log({ messages, busy, ...results }: { messages: Message[]; busy: boolean } & Results) {
  // AI が使ったコマンドも出すか。ふだんは出さず、選んだ人には次からも出す
  const [detail, setDetail] = useState(() => localStorage.getItem("detail") === "1");
  const all = turns(messages);
  if (!all.length) return null;
  const more = {
    detail,
    onDetail: () => {
      localStorage.setItem("detail", detail ? "0" : "1");
      setDetail(!detail);
    },
  };
  const past = all.slice(0, -1);
  return (
    <div id="log">
      <section id="current">
        <TurnView key={past.length} turn={all[all.length - 1]} busy={busy} {...results} {...more} />
      </section>
      {past.length > 0 && (
        <section id="past" className="mt-8">
          <h3 className="mb-2 font-bold">前の依頼</h3>
          {past
            .map((t, i) => (
              <details key={i} className="border-t border-neutral-200 py-2">
                <summary className="cursor-pointer truncate">{t.request}</summary>
                <div className="pt-2">
                  <TurnView turn={t} busy={false} {...results} {...more} />
                </div>
              </details>
            ))
            .reverse()}
        </section>
      )}
    </div>
  );
}

/** 依頼は、返答を下まで読んでいる間も上に残す。いちばん新しい返答（終わったあとは最後の答え）だけを出し、それより前の返答と操作の履歴は「途中の経過」に新しい順でまとめる */
function TurnView({
  turn,
  busy,
  detail,
  onDetail,
  files,
  locked,
  onPreview,
  onReceive,
  onReceiveAll,
  onRevert,
  onReuse,
}: { turn: Turn; busy: boolean; detail: boolean; onDetail: () => void } & Results) {
  const latest = turn.replies.findLast((m) => m.who !== "step");
  const steps = turn.replies.filter((m) => m !== latest);
  const made = files.filter((f) => f.ok && f.status !== "元のまま" && turn.files?.includes(f.name));
  const now = busy ? working(turn, files) : undefined;
  return (
    <>
      {turn.request !== undefined && (
        <div className="sticky top-0 z-10 bg-white pb-2">
          <div className="flex items-start rounded-lg bg-brand-soft pr-1">
            <div className="request max-h-34 min-w-0 flex-1 overflow-y-auto py-2.5 pl-4 break-words whitespace-pre-wrap">
              <span className="mr-2 font-bold text-brand">依頼</span>
              {turn.request}
            </div>
            <IconButton icon="reuse" label="この依頼を直して、もう一度使う" className="mt-1" disabled={busy} onClick={() => onReuse(turn.request!)} />
          </div>
        </div>
      )}
      <div className="replies space-y-2">
        <div aria-live={busy ? "polite" : undefined}>{latest && <Bubble {...latest} latest />}</div>
        {turn.notes?.map((n, i) => (
          <p key={i} role="alert" className="note rounded-lg bg-amber-100 px-4 py-2.5 break-words whitespace-pre-wrap">
            <strong>確かめてください: </strong>
            {n}
          </p>
        ))}
        {made.length > 0 && (
          <div className="made rounded-lg bg-brand-soft px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="flex-1 font-bold text-brand">できたファイル</h3>
              {made.length > 1 && (
                <button type="button" className={`${sub} inline-flex items-center gap-1.5 bg-white`} disabled={locked} onClick={() => onReceiveAll(made.map((f) => f.name))}>
                  <Icon name="download" />
                  {made.length}個をまとめてダウンロード（ZIP）
                </button>
              )}
            </div>
            {made.map((f) => (
              <div key={f.name} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-1">
                <span className="flex-1 basis-60 break-all">
                  {f.name} <span className="text-sm whitespace-nowrap text-neutral-600">（{f.status}）</span>
                  <Checked file={f} />
                </span>
                {f.status === "変更" && <IconButton icon="undo" label="渡したときの中身に戻す" about={f.name} disabled={locked} onClick={() => onRevert(f)} />}
                <IconButton icon="eye" label="中身を見る" about={f.name} disabled={!previewable(f.name)} onClick={() => onPreview(f.name)} />
                <button type="button" className={`${main} inline-flex items-center gap-1.5`} aria-label={`${f.name} をダウンロード`} disabled={locked} onClick={() => onReceive(f.name)}>
                  <Icon name="download" />
                  ダウンロード
                </button>
              </div>
            ))}
          </div>
        )}
        {turn.took !== undefined && (
          <p className="took text-right text-sm text-neutral-600 tabular-nums">
            処理時間 {duration(turn.took)}（操作 {turn.steps ?? 0}回）
          </p>
        )}
        {/* 作業中は開いて、右に操作しているファイルを出す。終わったら畳む */}
        {(busy || steps.length > 0) && (
          <div className={busy ? "grid items-start gap-x-6 gap-y-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]" : ""}>
            <details className="steps" open={busy}>
              <summary className="cursor-pointer py-1 text-sm text-neutral-600">途中の経過（{steps.length}件）</summary>
              {steps.some((m) => m.command) && (
                <button type="button" aria-pressed={detail} onClick={onDetail} className="detail mb-1 px-4 text-sm text-brand underline">
                  {detail ? "コマンドを隠す" : "使ったコマンドも見る"}
                </button>
              )}
              <div className={`space-y-2 pt-1 ${busy ? "max-h-72 overflow-y-auto" : ""}`}>
                {steps.length ? (
                  (detail ? steps : gather(steps)).map((m, i) => (m.who === "step" ? <Step key={i} {...m} detail={detail} /> : <Bubble key={i} {...m} latest={false} />)).reverse()
                ) : (
                  <p className="px-4 text-sm text-neutral-600">AI が最初の操作を考えています</p>
                )}
              </div>
            </details>
            {now && <Peek name={now.name} rev={now.rev} note={now.note} fresh={now.status === "新規"} acted={now.note === "操作中"} onOpen={() => onPreview(now.name)} />}
          </div>
        )}
      </div>
    </>
  );
}

/** 自動の検算をしたか。AI の答えではなく、道具の記録から出す。検算していないときは、数字を確かめるよう促す */
function Checked({ file: { checks, name } }: { file: FileRow }) {
  if (!checks) return null;
  const id = `checked-${name}`;
  return (
    <span className={`checked flex flex-wrap items-center gap-x-1 text-sm ${checks.length ? "font-bold text-brand" : "text-amber-800"}`}>
      {checks.length > 0 && <Icon name="check" className="size-4" />}
      <span tabIndex={0} aria-describedby={id} className="group relative cursor-help">
        {checks.length ? checks.map((k) => CHECKED[k].text).join("、") : "自動の検算はしていません。数字を確かめてください"}
        <Tip id={id} align="left">
          {checks.length ? (
            <>
              {checks.map((k) => (
                <span key={k} className="block">
                  {CHECKED[k].about}
                </span>
              ))}
              依頼どおりの内容かは、中身を見て確かめてください
            </>
          ) : (
            "AI が自分で作ったか、書き換えた内容です"
          )}
        </Tip>
      </span>
    </span>
  );
}

/** 作業中に中身を見せるファイル。最後に操作したもの、まだなければ、依頼に名前があるもの、最初の1つの順に選ぶ */
function working(turn: Turn, files: FileRow[]) {
  const can = files.filter((f) => f.ok && previewable(f.name));
  const last = turn.replies.findLast((m) => m.file && can.some((f) => f.name === m.file))?.file;
  const file = can.find((f) => f.name === last) ?? can.find((f) => turn.request?.includes(f.name)) ?? can.find((f) => f.status !== "新規");
  return file && { ...file, note: last ? "操作中" : "依頼のファイル" };
}

/** 続けて行った同じ種類の操作を、1行にまとめる。時間は最後のもの。コマンドのないもの（自動の計算）は、ファイル名を出すのでまとめない */
function gather(steps: Message[]) {
  const all: (Message & { times: number })[] = [];
  for (const m of steps) {
    const last = all.at(-1);
    if (m.command && last?.command && last.text === m.text) all[all.length - 1] = { ...m, times: last.times + 1 };
    else all.push({ ...m, times: 1 });
  }
  return all;
}

/** 操作の履歴の1行。左は、依頼してからの時間 */
function Step({ text, at = 0, file, command, times = 1, detail }: Message & { times?: number; detail: boolean }) {
  return (
    <div className="step flex gap-3 px-4 text-sm text-neutral-600">
      <span className="w-20 shrink-0 text-right tabular-nums">{duration(at)}</span>
      <div className="min-w-0 flex-1 break-words">
        {text}
        {times > 1 && `（${times}回）`}
        {/* ファイル名はコマンドに含まれるので、コマンドがないとき（自動の計算など）だけ出す */}
        {command ? detail && <Command text={command} /> : file && <span className="ml-2 text-neutral-500">{file}</span>}
      </div>
    </div>
  );
}

/** AI が使ったコマンド。長いものは 1 行目だけを出し、押すと全体を出す */
function Command({ text }: { text: string }) {
  const [first, ...rest] = text.split("\n");
  const box = "command mt-0.5 rounded bg-neutral-100 px-2 py-1 font-mono text-xs text-neutral-700";
  if (!rest.length && first.length <= 60) return <code className={`${box} block break-all`}>{first}</code>;
  return (
    <details className={`${box} group/command`}>
      <summary className="cursor-pointer truncate group-open/command:text-neutral-500" title="押すと、コマンドの全体を表示します">
        <span className="group-open/command:hidden">
          {first}
          {rest.length > 0 && `（全${rest.length + 1}行）`}
        </span>
        <span className="hidden group-open/command:inline">コマンドの全体</span>
      </summary>
      <pre className="mt-1 max-h-60 overflow-auto break-all whitespace-pre-wrap">{text}</pre>
    </details>
  );
}

function Bubble({ who, text, latest }: Message & { latest: boolean }) {
  const look = who === "system" ? "bg-amber-100" : latest ? "border-2 border-brand" : "bg-neutral-100 text-neutral-600";
  return <div className={`bubble rounded-lg px-4 py-2.5 break-words ${who === "agent" ? "" : "whitespace-pre-wrap"} ${look}`}>{who === "agent" ? <Answer text={text} copy={latest} /> : text}</div>;
}

function Ask({ question, onClose, onPick }: { question: Question; onClose: () => void; onPick: (run: () => Promise<void>) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);
  return (
    <dialog ref={ref} onClose={onClose} className="m-auto max-w-lg rounded-lg border border-neutral-400 p-6 backdrop:bg-black/30">
      <p className="mb-4 max-h-[50dvh] overflow-y-auto break-words whitespace-pre-line">{question.text}</p>
      <div className="flex flex-wrap gap-2">
        {question.choices.map((c) => (
          <button key={c.label} className={main} onClick={() => onPick(c.run)}>
            {c.label}
          </button>
        ))}
        <button className={sub} onClick={onClose}>
          やめる
        </button>
      </div>
    </dialog>
  );
}
