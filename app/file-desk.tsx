"use client";

import { useCallback, useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { api, ApiError, message, post, type Ai, type Message, type State } from "./api-client";
import { plainText } from "./plain-text";

const main = "rounded-md bg-brand px-4 py-1.5 text-white disabled:opacity-50";
const sub = "rounded-md border border-brand px-4 py-1.5 text-brand disabled:opacity-50";

type Question = { text: string; choices: { label: string; run: () => Promise<void> }[] };

export function FileDesk() {
  /** undefined: 確認中、null: 始めていない */
  const [state, setState] = useState<State | null>();
  const [error, setError] = useState("");
  const [question, setQuestion] = useState<Question | null>(null);
  const [text, setText] = useState("");
  const [working, setWorking] = useState(false);
  const active = useRef(false);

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
      const blob = await (await api("GET", `files/${encodeURIComponent(name)}${query}`)).blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) {
      if (!(e instanceof ApiError && e.need)) throw e;
      setQuestion({
        text: e.message,
        choices:
          e.need === "confirm"
            ? [{ label: "分かりました。受け取る", run: () => receive(name, "?ok=1") }]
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

  async function send(files: File[]) {
    try {
      for (const f of files)
        await api("PUT", `files/${encodeURIComponent(f.name)}`, f).catch((e) => {
          throw new Error(`${f.name}: ${message(e)}`);
        });
    } finally {
      await refresh();
    }
  }

  /** 作業環境を消して、新しく作る。会話もファイルも残らないので、先に確かめる */
  function askRestart() {
    setQuestion({
      text: "ファイルと会話をすべて消し、新しい作業環境で始めます。結果は受け取りましたか？",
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
  const locked = working || busy || !state?.ready;

  return (
    <div className="mx-auto max-w-4xl px-5 pb-28 leading-7 text-neutral-800">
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
              label="終了してファイルを消す"
              disabled={working}
              onClick={() =>
                setQuestion({
                  text: "ファイルと会話をすべて消します。結果は受け取りましたか？",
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

      <p role="alert" className="font-bold text-red-700">
        {error}
      </p>

      {state === null && (
        <main>
          <p>Excel などのファイルを渡し、してほしいことを文章で書くと、AI が作業します。</p>
          <ul className="my-4 list-disc pl-6">
            <li>顧客情報、個人情報、パスワードなどは入れないでください。</li>
            <li>終了するか、1時間使わないと、ファイルと会話は消えます。結果は先に受け取ってください。</li>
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
          <h2 className="mt-6 mb-2 text-lg font-bold">1. ファイル</h2>
          <label className={`${main} inline-block focus-within:outline-3 ${locked ? "opacity-50" : "cursor-pointer"}`}>
            ファイルを選ぶ
            <input
              id="file"
              type="file"
              multiple
              className="sr-only"
              disabled={locked}
              onChange={(e) => {
                const files = [...(e.target.files ?? [])];
                e.target.value = "";
                void act(() => send(files));
              }}
            />
          </label>
          <table className="mt-3 w-full">
            <tbody id="files">
              {state.files.map((f) => (
                <tr key={f.name} className="border-b border-neutral-200">
                  <td className="py-2 break-all">{f.name}</td>
                  <td className={`px-2 whitespace-nowrap ${f.status === "元のまま" ? "" : "font-bold text-brand"}`}>{f.status}</td>
                  <td className="px-2">{f.label && `ラベル: ${f.label}`}</td>
                  <td className="px-2 text-right whitespace-nowrap">{Math.ceil(f.size / 1024)} KB</td>
                  <td className="py-1.5 text-right">
                    <IconButton icon="download" label="受け取る" about={f.name} disabled={locked || !f.ok} onClick={() => act(() => receive(f.name))} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <h2 className="mt-7 mb-2 text-lg font-bold">2. 依頼</h2>
          <textarea
            id="text"
            aria-label="依頼"
            rows={3}
            maxLength={8000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="例: 状態が「未」の行だけを抜き出して、新しいファイルを作ってください"
            className="mb-2 w-full rounded-md border border-neutral-400 p-2"
          />
          <button
            id="ask"
            className={main}
            disabled={locked || !text.trim()}
            onClick={() =>
              act(async () => {
                await post("ask", { text: text.trim() });
                setText("");
                await refresh();
              })
            }
          >
            依頼する
          </button>
          {busy && (
            <IconButton
              id="stop"
              icon="stop"
              label="作業を中断する"
              align="left"
              danger
              className="ml-2"
              disabled={working}
              onClick={() =>
                act(async () => {
                  await post("stop");
                  await refresh();
                })
              }
            />
          )}
          <div className="mt-4 mb-1 flex min-h-7 flex-wrap items-center gap-x-2">
            {(busy || !state.ready) && (
              <span aria-hidden className="size-5 shrink-0 animate-spin rounded-full border-3 border-brand/25 border-t-brand motion-reduce:animate-pulse" />
            )}
            <p id="doing" role="status" className="font-bold text-brand">
              {busy ? `${state.job.doing}…（${state.job.steps}回目の操作）` : state.ready ? "" : "準備しています…"}
            </p>
            {/* 何度も変わるので、読み上げの対象（role="status"）には入れない */}
            {busy && state.job.elapsed !== undefined && state.job.quiet !== undefined && (
              <span id="times" tabIndex={0} aria-describedby="times-tip" className="group relative cursor-help text-sm text-neutral-600 tabular-nums">
                {duration(state.job.elapsed)} / {duration(state.job.quiet)}
                <Tip id="times-tip" align="left">
                  左: 依頼してからの経過時間
                  <br />
                  右: AI が最後に反応してからの時間
                </Tip>
              </span>
            )}
          </div>
          <Log messages={state.job.messages} busy={busy} />
        </main>
      )}

      {state && (
        <footer className={`fixed inset-x-0 bottom-0 border-t text-sm ${state.ai ? "border-neutral-200 bg-white" : "border-amber-300 bg-amber-100"}`}>
          <div className="mx-auto max-w-4xl px-5 py-2">
            {state.ai ? (
              <AiStatus ai={state.ai} />
            ) : (
              <div id="old" className="flex flex-wrap items-center gap-x-3 gap-y-2">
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

const duration = (s: number) => (s < 60 ? `${s}秒` : `${Math.floor(s / 60)}分${s % 60}秒`);

const ICONS = {
  restart: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5",
  download: "M12 3v12M7 10l5 5 5-5M4 20h16",
  stop: "M12 2.5a9.5 9.5 0 1 0 0 19 9.5 9.5 0 0 0 0-19zM10 10h4v4h-4zM11 12h2", // 丸の中に、塗りつぶした四角
};

/** マウスを載せるか、キーボードで選ぶと出る説明。親に group と relative を付けて使う */
function Tip({ id, align = "right", children }: { id?: string; align?: "left" | "right"; children: ReactNode }) {
  return (
    <span
      id={id}
      role="tooltip"
      className={`pointer-events-none invisible absolute top-full z-20 mt-1 rounded bg-neutral-800 px-2.5 py-1 text-left text-xs leading-5 font-normal whitespace-nowrap text-white group-hover:visible group-focus-visible:visible group-has-[:focus-visible]:visible ${align === "left" ? "left-0" : "right-0"}`}
    >
      {children}
    </span>
  );
}

/** 補助の操作。目立たせず、アイコンだけにする。danger は、作業を止めるなど、すぐに見つけてほしいものを赤く大きくする。about は、同じボタンが並ぶときに読み上げで区別するためのもの */
function IconButton({ icon, label, about, align, danger, className = "", ...rest }: { icon: keyof typeof ICONS; label: string; about?: string; align?: "left" | "right"; danger?: boolean } & ComponentProps<"button">) {
  return (
    <span className={`group relative inline-block align-middle ${className}`}>
      <button
        type="button"
        aria-label={about ? `${about} を${label}` : label}
        className={`grid size-10 place-items-center rounded-md disabled:opacity-40 disabled:hover:bg-transparent ${danger ? "text-red-700 hover:bg-red-100" : "text-neutral-600 hover:bg-brand-soft hover:text-brand disabled:hover:text-neutral-600"}`}
        {...rest}
      >
        <svg aria-hidden viewBox="0 0 24 24" className={danger ? "size-7" : "size-5"} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
          <path d={ICONS[icon]} />
        </svg>
      </button>
      <Tip align={align}>{label}</Tip>
    </span>
  );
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
        {ai.model !== ai.name && <span className="text-neutral-500">（{ai.model}）</span>}
      </span>
      <span className={ai.state === "down" ? "font-bold text-red-700" : "text-neutral-600"}>{note}</span>
    </p>
  );
}

/** 1回の依頼と、それに対する返答 */
type Turn = { request?: string; took?: number; steps?: number; notes?: string[]; replies: Message[] };

function turns(messages: Message[]) {
  const all: Turn[] = [];
  for (const m of messages) {
    if (m.who === "user") all.push({ request: m.text, took: m.took, steps: m.steps, notes: m.notes, replies: [] });
    else if (all.length) all[all.length - 1].replies.push(m);
    else all.push({ replies: [m] });
  }
  return all;
}

/** 新しいものほど上に出す。いちばん新しい依頼は開いておき、前の依頼は折りたたむ */
function Log({ messages, busy }: { messages: Message[]; busy: boolean }) {
  const all = turns(messages);
  if (!all.length) return null;
  const past = all.slice(0, -1);
  return (
    <div id="log">
      <section id="current">
        <TurnView key={past.length} turn={all[all.length - 1]} busy={busy} />
      </section>
      {past.length > 0 && (
        <section id="past" className="mt-8">
          <h3 className="mb-2 font-bold">前の依頼</h3>
          {past
            .map((t, i) => (
              <details key={i} className="border-t border-neutral-200 py-2">
                <summary className="cursor-pointer truncate">{t.request}</summary>
                <div className="pt-2">
                  <TurnView turn={t} busy={false} />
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
function TurnView({ turn, busy }: { turn: Turn; busy: boolean }) {
  const latest = turn.replies.findLast((m) => m.who !== "step");
  const steps = turn.replies.filter((m) => m !== latest);
  return (
    <>
      {turn.request !== undefined && (
        <div className="sticky top-0 bg-white pb-2">
          <div className="request max-h-32 overflow-y-auto rounded-lg bg-brand-soft px-4 py-2.5 break-words whitespace-pre-wrap">
            <span className="mr-2 font-bold text-brand">依頼</span>
            {turn.request}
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
        {turn.took !== undefined && (
          <p className="took text-right text-sm text-neutral-600 tabular-nums">
            処理時間 {duration(turn.took)}（操作 {turn.steps ?? 0}回）
          </p>
        )}
        {steps.length > 0 && (
          <details className="steps">
            <summary className="cursor-pointer py-1 text-sm text-neutral-600">途中の経過（{steps.length}件）</summary>
            <div className="space-y-2 pt-1">{steps.map((m, i) => (m.who === "step" ? <Step key={i} {...m} /> : <Bubble key={i} {...m} latest={false} />)).reverse()}</div>
          </details>
        )}
      </div>
    </>
  );
}

/** 操作の履歴の1行。左は、依頼してからの時間 */
function Step({ text, at = 0 }: Message) {
  return (
    <p className="step flex gap-3 px-4 text-sm text-neutral-600">
      <span className="w-20 shrink-0 text-right tabular-nums">{duration(at)}</span>
      <span>{text}</span>
    </p>
  );
}

/** 答えは HTML として扱わず、文字のまま出す。太字の記号だけを読みやすくする */
function Bubble({ who, text, latest }: Message & { latest: boolean }) {
  const look = who === "system" ? "bg-amber-100" : latest ? "border-2 border-brand" : "bg-neutral-100 text-neutral-600";
  const parts = who === "agent" ? plainText(text).split(/\*\*([^*\n]+)\*\*/) : [text];
  return <div className={`bubble rounded-lg px-4 py-2.5 break-words whitespace-pre-wrap ${look}`}>{parts.map((p, i) => (i % 2 ? <strong key={i}>{p}</strong> : p))}</div>;
}

function Ask({ question, onClose, onPick }: { question: Question; onClose: () => void; onPick: (run: () => Promise<void>) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);
  return (
    <dialog ref={ref} onClose={onClose} className="m-auto max-w-lg rounded-lg border border-neutral-400 p-6 backdrop:bg-black/30">
      <p className="mb-4">{question.text}</p>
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
