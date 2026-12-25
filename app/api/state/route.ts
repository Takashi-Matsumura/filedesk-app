import { deskState } from "@/lib/server/backend";
import { labelNote, returnable } from "@/lib/server/files";
import { json, own } from "@/lib/server/handler";
import { IDLE } from "@/lib/server/sessions";

// 画面が自動で何度も呼ぶため、これだけでは「使っている」と数えない
export const GET = own(async (s) => {
  const d = await deskState(s);
  if (d.job.state === "busy") s.last = Date.now();
  return json({
    ready: d.ready,
    job: d.job,
    files: d.files.map((f) => ({ ...f, label: labelNote(s, f.name), ok: returnable(f.name) })),
    left: Math.max(0, Math.floor(IDLE - (Date.now() - s.last) / 1000)),
  });
}, false);
