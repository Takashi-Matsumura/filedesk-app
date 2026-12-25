import { desk } from "@/lib/server/backend";
import { json, own, strings } from "@/lib/server/handler";

export const POST = own(async (s, request) => {
  const { text } = await strings(request, "text");
  await desk(s, "POST", "/ask", JSON.stringify({ text }));
  return json({ ok: true });
});
