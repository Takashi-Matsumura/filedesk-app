import { nameFrom } from "@/lib/server/files";
import { json, own } from "@/lib/server/handler";
import { pictures } from "@/lib/server/preview";

export const GET = own(async (s, request) => json({ pictures: await pictures(s, nameFrom(request)) }));
