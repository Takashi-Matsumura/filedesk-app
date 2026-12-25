import { checkName, revert } from "@/lib/server/files";
import { json, own, strings } from "@/lib/server/handler";

/** AI が書き換えたファイルを、渡されたときの中身に戻す */
export const POST = own(async (s, request) => {
  await revert(s, checkName((await strings(request, "name")).name));
  return json({ ok: true });
});
