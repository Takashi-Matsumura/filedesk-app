import { Fail } from "@/lib/server/fail";
import { checkName } from "@/lib/server/files";
import { json, own, strings } from "@/lib/server/handler";

export const POST = own(async (s, request) => {
  const { name, source } = await strings(request, "name", "source");
  if (!s.sources.has(source) && !s.kept.has(source)) throw new Fail(400, "元のファイルがありません");
  s.picks.set(checkName(name), source);
  return json({ ok: true });
});
