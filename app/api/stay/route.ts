import { json, own } from "@/lib/server/handler";

/** 自動で終わるまでの時間を、最初に戻す（own が、使ったこととして数える） */
export const POST = own(async () => json({ ok: true }));
