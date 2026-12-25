/** 渡せるファイル。画面とサーバーの両方で使う */
export const ACCEPT = ["xlsx", "xlsm", "xls", "csv", "tsv", "docx", "doc", "pptx", "pdf", "txt"];
export const MAX_FILE = 20 * 1024 * 1024;
export const extension = (n: string) => (n.includes(".") ? n.split(".").pop()!.toLowerCase() : "");
/** 絵で見られるファイル。Excel はグラフと図、それ以外は各ページ */
export const drawable = (n: string) => ["xlsx", "xlsm", "xls", "docx", "doc", "pptx", "pdf"].includes(extension(n));
/** 中身を見られるファイル（画像は受け取って確かめる） */
export const previewable = (n: string) => [...ACCEPT, "md"].includes(extension(n));

const RETURN = new Set([...ACCEPT, "png", "md"]);
/** 利用者が受け取れるファイル */
export const returnable = (n: string) => RETURN.has(extension(n));
