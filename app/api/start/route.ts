import { Fail } from "@/lib/server/fail";
import { json, open } from "@/lib/server/handler";
import { cookie, findSession, startSession } from "@/lib/server/sessions";

export const POST = open(async (request) => {
  if (findSession(request.headers.get("cookie"))) throw new Fail(409, "すでに始まっています");
  return json({ ok: true }, 200, { "Set-Cookie": cookie((await startSession()).sid) });
});
