/** 道具 xl が確かめたことの種類 */
export const CHECKS = ["sum", "stack", "tidy"] as const;
export type Check = (typeof CHECKS)[number];
/** できたファイルの横に出す言葉と、その説明 */
export const CHECKED: Record<Check, { text: string; about: string }> = {
  sum: { text: "集計を検算済み", about: "集計の表を、1行ずつの足し算と比べて確かめました" },
  stack: { text: "行数と合計を照合済み", about: "まとめた表の行数と合計を、元の表と比べて確かめました" },
  tidy: { text: "変更箇所を確認済み", about: "直したセルのほかは、値が変わっていないことを確かめました" },
};
