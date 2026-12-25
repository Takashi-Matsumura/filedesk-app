// 答えの読み分けと、まとめて受け取る ZIP の試験。node runtime/tests/ui-check.mjs
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { isDeepStrictEqual as same } from "node:util";
import { blocks, numeric } from "../../app/markdown.ts";
import { zip } from "../../app/zip.ts";

let bad = 0;
const ok = (name, good, got = "") => (bad += !good, console.log(good ? "OK  " : "NG  ", name, good ? "" : JSON.stringify(got)));
const is = (name, source, want) => ok(name, same(blocks(source), want), blocks(source));

is("ただの文章", "1行目\n2行目\n\n次の段落", [{ kind: "text", text: "1行目\n2行目\n\n次の段落" }]);
is("表", "結果:\n| 部署 | 金額 |\n|---|---:|\n| 営業部 | 1,000 |\n| 総務部 | 200 |\n以上です", [{ kind: "text", text: "結果:" }, { kind: "table", head: ["部署", "金額"], rows: [["営業部", "1,000"], ["総務部", "200"]], right: [false, true] }, { kind: "text", text: "以上です" }]);
is("両端の線がない表と、セルの中の線・改行", "a | b\n--|--\nx\\|y | 1<br>2", [{ kind: "table", head: ["a", "b"], rows: [["x|y", "1\n2"]], right: [false, false] }]);
is("列の多い行も、内容を捨てない", "|a|\n|-|\n|1|2|", [{ kind: "table", head: ["a"], rows: [["1", "2"]], right: [false] }]);
is("区切りの行がなければ、表にしない", "A | B のどちらか\n- 1", [{ kind: "text", text: "A | B のどちらか" }, { kind: "list", items: [{ mark: "•", depth: 0, text: "1" }] }]);
is("列の数が違えば、表にしない", "a | b\n---", [{ kind: "text", text: "a | b" }, { kind: "rule" }]);
is("見出し", "## 集計 #\n#タグ", [{ kind: "heading", level: 2, text: "集計" }, { kind: "text", text: "#タグ" }]);
is("箇条書き", "- a\n  - b\n    続き\n\n1. c\n終わり", [{ kind: "list", items: [{ mark: "•", depth: 0, text: "a" }, { mark: "•", depth: 1, text: "b\n続き" }, { mark: "1.", depth: 0, text: "c" }] }, { kind: "text", text: "終わり" }]);
is("プログラムの中は読み分けない", "```py\n# a\n| b |\n```\n後", [{ kind: "code", text: "# a\n| b |" }, { kind: "text", text: "後" }]);
is("閉じていないプログラム", "```\nx", [{ kind: "code", text: "x" }]);
is("HTML は文字のまま", "<img src=x onerror=alert(1)>", [{ kind: "text", text: "<img src=x onerror=alert(1)>" }]);
is("空", "", []);
ok("数字の見分け", ["1,234", "-5", "△1,000", "12.5%", "¥300", "1,000円", "**8**"].every(numeric) && !["", "4月", "A1", "2026-04-01", "1-2"].some(numeric));
const started = performance.now();
for (const x of ["|", "- ", "|-", "* * ", "**a", " ", "# #"]) blocks(x.repeat(20000 / x.length));
for (const x of ["|\n", "- a\n", "|-|\n", "```\n", "a|b\n-|-\n"]) blocks(x.repeat(20000 / x.length));
ok("おかしな長い答えでも固まらない", performance.now() - started < 1500, performance.now() - started);

const dir = mkdtempSync(join(tmpdir(), "fd-zip-"));
try {
  const files = [{ name: "集計結果（4月）.xlsx", data: crypto.getRandomValues(new Uint8Array(60000)) }, { name: "空.csv", data: new Uint8Array() }, { name: "a b.txt", data: new TextEncoder().encode("中身\n") }];
  files.forEach((f, i) => writeFileSync(join(dir, `${i}`), f.data));
  writeFileSync(join(dir, "z.zip"), Buffer.from(await zip(files, new Date(2026, 11, 26, 6, 30, 10)).arrayBuffer()));
  const check = `import sys,zipfile,json
z=zipfile.ZipFile(sys.argv[1]+"/z.zip"); i=z.infolist()
print(json.dumps([z.testzip(),[x.filename for x in i],[list(x.date_time) for x in i][0],all(z.read(x)==open(f"{sys.argv[1]}/{n}","rb").read() for n,x in enumerate(i))]))`;
  const got = JSON.parse(execFileSync("python3", ["-I", "-c", check, dir]));
  ok("ZIP の名前、日時、中身", same(got, [null, files.map((f) => f.name), [2026, 12, 26, 6, 30, 10], true]), got);
  ok("unzip でも開ける", execFileSync("unzip", ["-tq", join(dir, "z.zip")]).toString().includes("No errors"));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
console.log(bad ? `NG ${bad}件` : "すべて OK");
process.exit(bad ? 1 : 0);
