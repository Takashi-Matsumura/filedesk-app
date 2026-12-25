import { connection } from "next/server";
import { FileDesk } from "./file-desk";

export default async function Page() {
  await connection(); // CSP の nonce は開くたびに変わるので、毎回作る
  return <FileDesk />;
}
