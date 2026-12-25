import { desk } from "@/lib/server/backend";
import { json, own } from "@/lib/server/handler";

export const POST = own(async (s) => {
  await desk(s, "POST", "/stop");
  return json({ ok: true });
});
