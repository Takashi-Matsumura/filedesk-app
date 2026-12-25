import { fetchResult, nameFrom, remove, upload } from "@/lib/server/files";
import { download, json, own } from "@/lib/server/handler";

/** ?replace=1 は、すでにあるファイルとの差し替え */
export const PUT = own(async (s, request) => {
  const replace = new URL(request.url).searchParams.get("replace") === "1";
  return json({ ok: true, label: await upload(s, nameFrom(request), Buffer.from(await request.arrayBuffer()), replace) });
});

export const DELETE = own(async (s, request) => {
  await remove(s, nameFrom(request));
  return json({ ok: true });
});

export const GET = own(async (s, request) => {
  const name = nameFrom(request);
  return download(await fetchResult(s, name, new URL(request.url).searchParams.get("ok") === "1"), name);
});
