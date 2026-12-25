import { nameFrom } from "@/lib/server/files";
import { json, own } from "@/lib/server/handler";
import { preview } from "@/lib/server/preview";

export const GET = own(async (s, request) => json(await preview(s, nameFrom(request))));
