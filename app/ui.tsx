import type { ComponentProps, ReactNode } from "react";

export const main = "rounded-md bg-brand px-4 py-1.5 text-white disabled:opacity-50";
export const sub = "rounded-md border border-brand px-4 py-1.5 text-brand disabled:opacity-50";

const ICONS = {
  restart: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5",
  download: "M12 3v12M7 10l5 5 5-5M4 20h16",
  undo: "M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
  reuse: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  copy: "M9 9h11v12H9zM5 15H4V3h11v2",
  check: "M5 13l4 4L19 7",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  bell: "M6 9a6 6 0 1 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9M10 20a2.2 2.2 0 0 0 4 0",
  bellOff: "M6 9a6 6 0 1 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9M10 20a2.2 2.2 0 0 0 4 0M3 3l18 18",
  stop: "M12 2.5a9.5 9.5 0 1 0 0 19 9.5 9.5 0 0 0 0-19zM10 10h4v4h-4zM11 12h2", // 丸の中に、塗りつぶした四角
};

/** マウスを載せるか、キーボードで選ぶと出る説明。親に group と relative を付けて使う */
export function Tip({ id, align = "right", children }: { id?: string; align?: "left" | "right"; children: ReactNode }) {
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

export function Icon({ name, className = "size-5" }: { name: keyof typeof ICONS; className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <path d={ICONS[name]} />
    </svg>
  );
}

/** 補助の操作。目立たせず、アイコンだけにする。danger は、消す、止めるなどを赤くする。止める印だけは、すぐに見つかるように大きくする。about は、同じボタンが並ぶときに読み上げで区別するためのもの */
export function IconButton({
  icon,
  label,
  about,
  align,
  danger,
  className = "",
  ...rest
}: { icon: keyof typeof ICONS; label: string; about?: string; align?: "left" | "right"; danger?: boolean } & ComponentProps<"button">) {
  return (
    <span className={`group relative inline-block align-middle ${className}`}>
      <button
        type="button"
        aria-label={about ? `${about}: ${label}` : label}
        className={`grid size-10 place-items-center rounded-md disabled:opacity-40 disabled:hover:bg-transparent ${danger ? "text-red-700 hover:bg-red-100" : "text-neutral-600 hover:bg-brand-soft hover:text-brand disabled:hover:text-neutral-600"}`}
        {...rest}
      >
        <Icon name={icon} className={icon === "stop" ? "size-7" : "size-5"} />
      </button>
      <Tip align={align}>{label}</Tip>
    </span>
  );
}
