"""プレビューの試験。run.sh exec 名前 python3 - < tests/preview-test.py。作業環境の中で動かす"""
import datetime as dt, importlib.util, io, json, subprocess, zipfile
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
s = importlib.util.spec_from_file_location("p", "/opt/qwen/preview.py"); P = importlib.util.module_from_spec(s); s.loader.exec_module(P); bad = 0
def ok(n, c, x=""):
    global bad; bad += not c; print("OK  " if c else "NG  ", n, "" if c else str(x)[:500])
def run(x, b): r = subprocess.run(["python3", "-I", "/opt/qwen/preview.py", x], input=b, capture_output=True, timeout=60); return json.loads(r.stdout) if r.returncode == 0 else None
for v, f, w in ((1234567, "#,##0", "1,234,567"), (-1234, "#,##0;[Red]-#,##0", "-1,234"), (-1234, '#,##0;"△"#,##0', "△1,234"), (0.256, "0.0%", "25.6%"), (0.5, "0%", "50%"), (1500, '"¥"#,##0', "¥1,500"), (1500, '#,##0"円"', "1,500円"), (1234567, "#,##0,", "1,235"), (2.5, "0.00", "2.50"), (2.5, "0.##", "2.5"), (2, "0.##", "2"), (12.0, "General", "12"), (0.1 + 0.2, "General", "0.3"), (7, "000", "7")):
    t = P.text(v, f); ok(f"数値 {f}", t == w if f != "000" else t.lstrip("0") == "7", (t, w))
D = dt.datetime(2026, 4, 1, 9, 5)
for f, w in (("yyyy-mm-dd", "2026-04-01"), ("yyyy/m/d", "2026/4/1"), ('yyyy"年"m"月"d"日"', "2026年4月1日"), ("m/d(aaa)", "4/1(水)"), ("yyyy/mm/dd hh:mm", "2026/04/01 09:05"), ("h:mm", "9:05"), ("mm:ss", "05:00"), ("[$-411]ggge年m月d日", "2026/04/01 09:05")): t = P.text(D, f); ok(f"日付 {f}", t == w, (t, w))
wb = Workbook(); w = wb.active; w.title = "明細"; w.append(["品名", "金額"]); w.append(["<b>机</b>", 1000]); w.append(["椅子", 2500]); w["A4"] = "合計"; w["B4"] = "=SUM(B2:B3)"; w["A1"].font = Font(bold=True); w["B3"].fill = PatternFill("solid", fgColor="FFFF00"); w["B2"].number_format = "#,##0"; c = BarChart(); c.add_data(Reference(w, min_col=2, min_row=1, max_row=3)); w.add_chart(c, "D2")
h = wb.create_sheet("隠し"); h["A1"] = "見えない"; h.sheet_state = "hidden"; l = wb.create_sheet("大きい"); [l.append([i] * 45) for i in range(300)]; b = io.BytesIO(); wb.save(b); r = run("xlsx", b.getvalue()); a = r["sheets"][0]["rows"]
ok("Excel の値と表示形式", [x["t"] for x in a[1]] == ["<b>机</b>", "1,000"] and a[1][1]["n"], a[1]); ok("太字と背景色", a[0][0].get("b") and a[2][1].get("c") == "#ffff00", a); ok("数式と、計算結果がないこと", a[3][1] == {"t": "（未計算）", "f": "=SUM(B2:B3)"}, a[3]); ok("グラフの数", r["charts"] == 1); ok("隠したシートは出さない", [x["name"] for x in r["sheets"]] == ["明細", "大きい"], [x["name"] for x in r["sheets"]])
z = r["sheets"][1]; ok("大きな表は途中まで", len(z["rows"]) == 200 and len(z["rows"][0]) == 40 and z["more"] and not r["sheets"][0]["more"])
open("/tmp/pv.xlsx", "wb").write(b.getvalue()); subprocess.run(["xl", "calc", "/tmp/pv.xlsx"], capture_output=True); x = run("xlsx", open("/tmp/pv.xlsx", "rb").read())["sheets"][0]["rows"][3][1]; ok("計算したあとは値が出る", x["t"] == "3500" and x["f"], x)
subprocess.run(["xl", "convert", "/tmp/pv.xlsx", "/tmp/pv.xls"], capture_output=True); x = run("xls", open("/tmp/pv.xls", "rb").read()); ok("古い Excel", x and [c["t"] for c in x["sheets"][0]["rows"][1]] == ["<b>机</b>", "1,000"], x and x["sheets"][0]["rows"][:2])
for n, e in (("UTF-8", "utf-8-sig"), ("Shift_JIS", "cp932"), ("UTF-16", "utf-16")): x = run("csv", "品名,金額\n机,1000\n".encode(e)); ok(f"CSV（{n}）", x and [c["t"] for c in x["sheets"][0]["rows"][1]] == ["机", "1000"], x)
from docx import Document
d = Document(); d.add_paragraph("はじめに"); t = d.add_table(rows=1, cols=2); t.rows[0].cells[0].text = "日付"; t.rows[0].cells[1].text = "人数"; d.add_paragraph("おわり"); b = io.BytesIO(); d.save(b); x = run("docx", b.getvalue()); ok("Word の文章と表が順に出る", x and x["text"].split("\n")[:2] == ["はじめに", "日付 | 人数"] and "おわり" in x["text"], x)
open("/tmp/pv.docx", "wb").write(b.getvalue()); subprocess.run(["xl", "convert", "/tmp/pv.docx", "/tmp/pv.pdf"], capture_output=True); x = run("pdf", open("/tmp/pv.pdf", "rb").read()); ok("PDF", x and "はじめに" in x["text"], x)
subprocess.run(["xl", "convert", "/tmp/pv.docx", "/tmp/pv.doc"], capture_output=True); x = run("doc", open("/tmp/pv.doc", "rb").read()); ok("古い Word", x and "はじめに" in x["text"], x)
b = io.BytesIO(); z = zipfile.ZipFile(b, "w"); X = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'; [z.writestr(f"ppt/slides/slide{i}.xml", f"<s {X}><a:p><a:r><a:t>{t}</a:t></a:r></a:p></s>") for i, t in ((10, "最後"), (2, "次"), (1, "最初"))]; z.close(); x = run("pptx", b.getvalue()); ok("PowerPoint は枚数の順", x and x["text"].index("最初") < x["text"].index("次") < x["text"].index("最後"), x)
ok("長い文章は途中まで", (lambda x: len(x["text"]) == 60000 and x["more"])(run("txt", b"a" * 70000))); ok("壊れたファイルと知らない種類は失敗にする", run("xlsx", b"PK\x03\x04broken") is None and run("exe", b"MZ") is None); ok("空のファイル", run("csv", b"")["sheets"][0]["rows"] == [])
print("すべて OK" if not bad else f"NG {bad}件"); raise SystemExit(bool(bad))
