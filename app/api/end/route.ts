import { json, own } from "@/lib/server/handler";
import { cookie, endSession } from "@/lib/server/sessions";

export const POST = own(async (s) => {
  await endSession(s);
  return json({ ok: true }, 200, { "Set-Cookie": cookie("", "; Max-Age=0") });
});
