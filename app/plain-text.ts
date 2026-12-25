const TOOLS: Record<string, string> = {
  info: "ファイルを調べる機能",
  calc: "数式を計算する機能",
  check: "変更を確かめる機能",
  label: "ラベルを付ける機能",
  move: "グラフや図形をずらす機能",
  restore: "グラフや図形を元に戻す機能",
  convert: "形式を変換する機能",
};

/** エージェントの答えに出てくる作業環境の中の言葉を、利用者に分かる言葉にする。指示でも止めているが、必ず守られるわけではないため */
export const plainText = (text: string) =>
  text
    .replace(/`([^`\n]+)`/g, "$1")
    .replace(/(?<![\w./])\/(?:work|tmp)\/(?=[^\s/、。）」])/g, "")
    .replace(/(?:作業フォルダ\s*[（(]?\s*)?(?<![\w./])\/work\b\/?(?:\s*[）)])?/g, "作業フォルダ")
    .replace(/(?<![\w.])xl (info|calc|check|label|move|restore|convert)\b/g, (_, t: string) => TOOLS[t]);
