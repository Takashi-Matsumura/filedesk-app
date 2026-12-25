import { fetchResult, nameFrom, upload } from "@/lib/server/files";
import { download, json, own } from "@/lib/server/handler";

export const PUT = own(async (s, request) => json({ ok: true, label: await upload(s, nameFrom(request), Buffer.from(await request.arrayBuffer())) }));

export const GET = own(async (s, request) => {
  const name = nameFrom(request);
  return download(await fetchResult(s, name, new URL(request.url).searchParams.get("ok") === "1"), name);
});
