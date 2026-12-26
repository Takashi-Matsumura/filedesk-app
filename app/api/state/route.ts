import { CHECKS } from "@/app/checks";
import { returnable } from "@/lib/kinds";
import { deskState, type AiInfo } from "@/lib/server/backend";
import { labelNote } from "@/lib/server/files";
import { json, own } from "@/lib/server/handler";
import { IDLE, received } from "@/lib/server/sessions";

/** 作業環境から返るものは信用せず、形と長さをそろえる */
function aiInfo(a?: AiInfo): AiInfo | null {
  if (!a) return null;
  const text = (v: unknown) => String(v ?? "").slice(0, 200);
  const state = (["checking", "ok", "other"] as const).find((x) => x === a.state) ?? "down";
  return { name: text(a.name), model: text(a.model), served: text(a.served), state };
}

const checks = (v: unknown) => (Array.isArray(v) ? CHECKS.filter((k) => v.includes(k)) : null);

// 画面が自動で何度も呼ぶため、これだけでは「使っている」と数えない
export const GET = own(async (s) => {
  const d = await deskState(s);
  if (d.job.state === "busy") s.last = Date.now();
  return json({
    ready: d.ready,
    job: d.job,
    ai: aiInfo(d.ai),
    files: d.files.map((f) => ({
      name: f.name,
      size: f.size,
      status: f.status,
      rev: Number(f.rev) || 0,
      got: received(s, f.name, f.age),
      label: labelNote(s, f.name),
      ok: returnable(f.name),
      checks: checks(f.checks),
    })),
    left: Math.max(0, Math.floor(IDLE - (Date.now() - s.last) / 1000)),
  });
}, false);
