import type { Preview, Sheet } from "@/lib/preview";

const GREEN = "#86d3a8";
export const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** 前に見たときから変わったセルの位置（行、列）。前がなければ、AI が足したシートか新しいファイルはすべて、ほかは元のファイルから変わったところ */
export function touched(sheet: Sheet, before: Preview | undefined, fresh: boolean): [number, number][] {
  const old = before?.kind === "table" ? before.sheets.find((s) => s.name === sheet.name) : undefined;
  return sheet.rows.flatMap((r, y) =>
    r.flatMap((c, x): [number, number][] => {
      const o = old?.rows[y]?.[x];
      // 数式が同じなら、値が違っても計算し直しただけなので、AI が触ったとはみなさない
      const hit = old ? (c.f || o?.f ? c.f !== o?.f : c.t !== (o?.t ?? "")) || c.c !== o?.c || c.b !== o?.b : c.m || ((fresh || sheet.added) && c.t !== "");
      return hit ? [[y, x]] : [];
    }),
  );
}

/** 変わったセルを順に光らせ、「AI」の印を動かす。枠の外のセルは、枠の中だけを動かして見せる。返す関数で止める */
export function play(box: HTMLElement, mark: HTMLElement, spots: [number, number][]) {
  const rows = box.querySelectorAll("tbody tr");
  const cells = spots.map(([y, x]) => rows[y]?.children[x + 1] as HTMLElement | undefined).filter((c) => !!c);
  if (!cells.length) return () => {};
  const at = cells.map((c) => {
    const [a, b] = [box.getBoundingClientRect(), c.getBoundingClientRect()];
    return { x: b.left - a.left + box.scrollLeft, y: b.top - a.top + box.scrollTop, w: b.width, h: b.height };
  });
  const follow = (p: (typeof at)[number]) => {
    if (box.matches(":hover")) return; // 利用者が見ているときは、勝手に動かさない
    if (p.y < box.scrollTop + 24 || p.y + p.h > box.scrollTop + box.clientHeight) box.scrollTop = p.y - box.clientHeight / 2;
    if (p.x < box.scrollLeft + 32 || p.x + p.w + 24 > box.scrollLeft + box.clientWidth) box.scrollLeft = Math.max(0, p.x + p.w - box.clientWidth + 40);
  };
  if (still()) {
    follow(at[0]);
    return () => {};
  }
  const time = Math.min(6000, Math.max(1000, cells.length * 150));
  const all = cells.map((c, i) =>
    c.animate([{ opacity: 0, backgroundColor: GREEN }, { opacity: 1, backgroundColor: GREEN, offset: 0.15 }, { opacity: 1 }], {
      duration: 1400,
      delay: (i / cells.length) * time,
      fill: "backwards",
      easing: "ease-out",
    }),
  );
  // 多いときは間を飛ばす。印が細かく震えて見えないようにするため
  const step = Math.ceil(at.length / 30);
  const path = at.filter((_, i) => i % step === 0 || i === at.length - 1);
  const places = path.map((p) => `translate(${p.x + p.w - 8}px, ${p.y + p.h - 8}px)`);
  all.push(
    mark.animate(places.length > 1 ? places.map((transform) => ({ transform })) : [{ transform: places[0] }, { transform: places[0] }], { duration: time, fill: "forwards", easing: "linear" }),
    mark.animate([{ opacity: 0 }, { opacity: 1, offset: 0.05 }, { opacity: 1, offset: 0.9 }, { opacity: 0 }], { duration: time + 1500 }),
  );
  let frame = 0;
  const start = performance.now();
  const tick = () => {
    const i = Math.floor(((performance.now() - start) / time) * at.length);
    follow(at[Math.min(i, at.length - 1)]);
    if (i < at.length) frame = requestAnimationFrame(tick);
  };
  tick();
  return () => {
    cancelAnimationFrame(frame);
    all.forEach((a) => a.cancel());
  };
}
