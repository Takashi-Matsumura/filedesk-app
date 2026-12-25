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
for f, w in (("yyyy-mm-dd", "2026-04-01"), ("mm-dd-yy", "2026/4/1"), ("m/d/yy h:mm", "2026/4/1 9:05"), ("yyyy/m/d", "2026/4/1"), ('yyyy"年"m"月"d"日"', "2026年4月1日"), ("m/d(aaa)", "4/1(水)"), ("yyyy/mm/dd hh:mm", "2026/04/01 09:05"), ("h:mm", "9:05"), ("mm:ss", "05:00"), ("[$-411]ggge年m月d日", "2026/04/01 09:05")): t = P.text(D, f); ok(f"日付 {f}", t == w, (t, w))
wb = Workbook(); w = wb.active; w.title = "明細"; w.append(["品名", "金額"]); w.append(["<b>机</b>", 1000]); w.append(["椅子", 2500]); w["A4"] = "合計"; w["B4"] = "=SUM(B2:B3)"; w["A1"].font = Font(bold=True); w["B3"].fill = PatternFill("solid", fgColor="FFFF00"); w["B2"].number_format = "#,##0"; c = BarChart(); c.add_data(Reference(w, min_col=2, min_row=1, max_row=3)); w.add_chart(c, "D2")
h = wb.create_sheet("隠し"); h["A1"] = "見えない"; h.sheet_state = "hidden"; l = wb.create_sheet("大きい"); [l.append([i] * 45) for i in range(300)]; b = io.BytesIO(); wb.save(b); r = run("xlsx", b.getvalue()); a = r["sheets"][0]["rows"]
ok("Excel の値と表示形式", [x["t"] for x in a[1]] == ["<b>机</b>", "1,000"] and a[1][1]["n"], a[1]); ok("太字と背景色", a[0][0].get("b") and a[2][1].get("c") == "#ffff00", a); ok("数式と、計算結果がないこと", a[3][1] == {"t": "（未計算）", "f": "=SUM(B2:B3)"}, a[3]); ok("グラフがあると分かる", r["pictures"] is True and run("csv", b"a,b")["pictures"] is False); ok("隠したシートは出さない", [x["name"] for x in r["sheets"]] == ["明細", "大きい"], [x["name"] for x in r["sheets"]])
z = r["sheets"][1]; ok("大きな表は途中まで", len(z["rows"]) == 200 and len(z["rows"][0]) == 40 and z["more"] and not r["sheets"][0]["more"])
open("/tmp/pv.xlsx", "wb").write(b.getvalue()); subprocess.run(["xl", "calc", "/tmp/pv.xlsx"], capture_output=True); x = run("xlsx", open("/tmp/pv.xlsx", "rb").read())["sheets"][0]["rows"][3][1]; ok("計算したあとは値が出る", x["t"] == "3500" and x["f"], x)
subprocess.run(["xl", "convert", "/tmp/pv.xlsx", "/tmp/pv.xls"], capture_output=True); x = run("xls", open("/tmp/pv.xls", "rb").read()); ok("古い Excel", x and [c["t"] for c in x["sheets"][0]["rows"][1]] == ["<b>机</b>", "1,000"], x and x["sheets"][0]["rows"][:2])
for n, e in (("UTF-8", "utf-8-sig"), ("Shift_JIS", "cp932"), ("UTF-16", "utf-16")): x = run("csv", "品名,金額\n机,1000\n".encode(e)); ok(f"CSV（{n}）", x and [c["t"] for c in x["sheets"][0]["rows"][1]] == ["机", "1000"], x)
from docx import Document
d = Document(); d.add_paragraph("はじめに"); t = d.add_table(rows=1, cols=2); t.rows[0].cells[0].text = "日付"; t.rows[0].cells[1].text = "人数"; d.add_paragraph("おわり"); b = io.BytesIO(); d.save(b); x = run("docx", b.getvalue()); ok("Word の文章と表が順に出る", x and x["text"].split("\n")[:2] == ["はじめに", "日付 | 人数"] and "おわり" in x["text"], x)
open("/tmp/pv.docx", "wb").write(b.getvalue()); subprocess.run(["xl", "convert", "/tmp/pv.docx", "/tmp/pv.pdf"], capture_output=True); x = run("pdf", open("/tmp/pv.pdf", "rb").read()); ok("PDF", x and "はじめに" in x["text"], x)
subprocess.run(["xl", "convert", "/tmp/pv.docx", "/tmp/pv.doc"], capture_output=True); x = run("doc", open("/tmp/pv.doc", "rb").read()); ok("古い Word", x and "はじめに" in x["text"], x)
b = io.BytesIO(); z = zipfile.ZipFile(b, "w"); X = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'; [z.writestr(f"ppt/slides/slide{i}.xml", f"<s {X}><a:p><a:r><a:t>{t}</a:t></a:r></a:p></s>") for i, t in ((10, "最後"), (2, "次"), (1, "最初"))]; z.close(); x = run("pptx", b.getvalue()); ok("PowerPoint は枚数の順", x and x["text"].index("最初") < x["text"].index("次") < x["text"].index("最後"), x)
def pics(x, b): r = subprocess.run(["python3", "-I", "/opt/qwen/preview.py", x, "pictures"], input=b, capture_output=True, timeout=60); return json.loads(r.stdout)["pictures"] if r.returncode == 0 else None
import base64
from openpyxl.chart import LineChart, PieChart
def book(*sheets):
    wb = Workbook(); wb.remove(wb.active)
    for n, K in sheets:
        w = wb.create_sheet(n); [w.append([a, v]) for a, v in (("店", "売上"), ("東", 3), ("西", 5))]
        for i, k in enumerate(K): c = k(); c.add_data(Reference(w, min_col=2, min_row=1, max_row=3), titles_from_data=True); c.set_categories(Reference(w, min_col=1, min_row=2, max_row=3)); w.add_chart(c, f"D{2 + 16 * i}")
    b = io.BytesIO(); wb.save(b); return b.getvalue()
m = book(("売上&<1>", (BarChart, LineChart)), ("なし", ()), ("円", (PieChart,))); x = pics("xlsx", m); ok("グラフがシートごとに分かれる", x and [p["sheet"] for p in x] == ["売上&<1>", "売上&<1>", "円"], x and [p["sheet"] for p in x])
from PIL import Image
I = [Image.open(io.BytesIO(base64.b64decode(p["png"]))).convert("RGB") for p in x]; ok("中身のある絵になっている", all(i.width > 200 and len(i.getcolors(1 << 24)) > 10 for i in I) and len({p["png"] for p in x}) == 3, [i.size for i in I])
x = pics("xlsx", book(("一つ", (BarChart,)))); ok("シートが1つのときも出る", x and len(x) == 1, x); ok("グラフがなければ空", pics("xlsx", book(("一つ", ()))) == [])
open("/tmp/g.xlsx", "wb").write(m); subprocess.run(["xl", "convert", "/tmp/g.xlsx", "/tmp/g.xls"], capture_output=True); x = pics("xls", open("/tmp/g.xls", "rb").read()); ok("古い Excel のグラフ", x and len(x) == 3, x and len(x))
x = pics("xlsx", book(("多い", (BarChart,) * 25))); ok("グラフは20個まで", x and len(x) == 20, x and len(x)); ok("Excel でないものと壊れたものは失敗にする", pics("csv", b"a") is None and not pics("xlsx", b"PK\x03\x04broken"))
def pages(x, b): r = subprocess.run(["python3", "-I", "/opt/qwen/preview.py", x, "pictures"], input=b, capture_output=True, timeout=60); return json.loads(r.stdout) if r.returncode == 0 else None
def ink(p): i = Image.open(io.BytesIO(base64.b64decode(p["png"]))).convert("L"); return i.size, sum(i.histogram()[:128])
def word(n):
    d = Document()
    for i in range(n): d.add_heading(f"{i + 1}章", 1); d.add_paragraph("本文です。" * 20); i < n - 1 and d.add_page_break()
    b = io.BytesIO(); d.save(b); return b.getvalue()
w = word(3); x = pages("docx", w); ok("Word のページ", x and len(x["pictures"]) == 3 and not x["more"] and all(max(s) == 1400 and k > 500 for s, k in map(ink, x["pictures"])), x and [ink(p) for p in x["pictures"]])
open("/tmp/w.docx", "wb").write(w); [subprocess.run(["xl", "convert", "/tmp/w.docx", "/tmp/w." + e], capture_output=True) for e in ("pdf", "doc")]
for e, n in (("pdf", "PDF"), ("doc", "古い Word")): x = pages(e, open("/tmp/w." + e, "rb").read()); ok(f"{n} のページ", x and len(x["pictures"]) == 3 and all(ink(p)[1] > 500 for p in x["pictures"]), x and len(x["pictures"]))
x = pages("docx", word(23)); ok("20ページまでで、続きがあると分かる", x and len(x["pictures"]) == 20 and x["more"], x and (len(x["pictures"]), x["more"]))
R = "http://schemas.openxmlformats.org"; O = R + "/officeDocument/2006/relationships"; N = f'xmlns:a="{R}/drawingml/2006/main" xmlns:r="{O}" xmlns:p="{R}/presentationml/2006/main"'; T = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
def rel(*a): return f'<Relationships xmlns="{R}/package/2006/relationships">' + "".join(f'<Relationship Id="r{i}" Type="{O}/{t}" Target="{g}"/>' for i, (t, g) in enumerate(a, 1)) + "</Relationships>"
def slide(t): return f'<p:sld {N}><p:cSld><p:spTree>{T}<p:sp><p:nvSpPr><p:cNvPr id="2" name="t"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="900000" y="900000"/><a:ext cx="7000000" cy="2000000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:p><a:r><a:rPr lang="ja-JP" sz="6000"/><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
CT = "application/vnd.openxmlformats-officedocument.presentationml."; b = io.BytesIO(); z = zipfile.ZipFile(b, "w")
z.writestr("[Content_Types].xml", f'<Types xmlns="{R}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/ppt/presentation.xml" ContentType="{CT}presentation.main+xml"/>' + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{CT}slide+xml"/>' for i in (1, 2)) + "</Types>")
z.writestr("_rels/.rels", rel(("officeDocument", "ppt/presentation.xml"))); z.writestr("ppt/_rels/presentation.xml.rels", rel(("slide", "slides/slide1.xml"), ("slide", "slides/slide2.xml"))); z.writestr("ppt/presentation.xml", f'<p:presentation {N}><p:sldIdLst><p:sldId id="256" r:id="r1"/><p:sldId id="257" r:id="r2"/></p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'); [z.writestr(f"ppt/slides/slide{i}.xml", slide(t)) for i, t in ((1, "発表の題名"), (2, "まとめ"))]; z.close()
x = pages("pptx", b.getvalue()); ok("PowerPoint のページ", x and len(x["pictures"]) == 2 and all(k > 500 for _, k in map(ink, x["pictures"])), x and [ink(p) for p in x["pictures"]]); ok("壊れた文書は失敗にする", pages("pdf", b"%PDF-broken") is None and pages("txt", b"a") is None)
import tempfile
def diff(new, olds, x="xlsx", sure=False):
    with tempfile.TemporaryDirectory() as d:
        [open(f"{d}/{i}", "wb").write(b) for i, (_, b) in enumerate(olds)]; json.dump([{"name": n, "sure": sure} for n, _ in olds], open(d + "/list.json", "w")); r = subprocess.run(["python3", "-I", "/opt/qwen/preview.py", x, "diff", d], input=new, capture_output=True, timeout=60); return json.loads(r.stdout) if r.returncode == 0 else r.stderr.decode()
def tb(rows, more=(), fill=None, title="表"):
    w = Workbook(); w.active.title = title; [w.active.append(r) for r in rows]; [w.create_sheet(n).append(["x"]) for n in more]
    if fill: w.active[fill].fill = PatternFill("solid", fgColor="FFFF00")
    b = io.BytesIO(); w.save(b); return b.getvalue()
def hit(r, i=0): return [(y, x, c["o"]) for y, q in enumerate(r["sheets"][i]["rows"]) for x, c in enumerate(q) if c.get("m")]
R0 = [["品名", "数", "計"]] + [[f"品{i}", i, f"=B{i + 1}*2"] for i in range(1, 9)]; O = [("元.xlsx", tb(R0))]; ch = lambda f: (lambda r: (f(r), r)[1])([list(q) for q in R0])
r = diff(tb(R0), O, sure=True); ok("比較: 同じなら印なし", r["base"] == "元.xlsx" and hit(r) == [] and r["sheets"][0]["removed"] == 0, r)
r = diff(tb(ch(lambda r: r[3].__setitem__(1, 99))), O, sure=True); ok("比較: 変わった値と元の値", hit(r) == [(3, 1, "3")], hit(r))
r = diff(tb(ch(lambda r: r.insert(3, ["追加", 5, "=B4*2"]))), O, sure=True); ok("比較: 行を足しても、足した行だけ", {y for y, _, _ in hit(r)} == {3} and len(hit(r)) == 3, hit(r))
r = diff(tb(ch(lambda r: (r.insert(3, ["追加", 5, "=B4*2"]), r[6].__setitem__(2, "=B7*3")))), O, sure=True); ok("比較: 行がずれても、違う数式は分かる", (6, 2) in [h[:2] for h in hit(r)], hit(r))
r = diff(tb(ch(lambda r: r.pop(4))), O, sure=True); ok("比較: 減った行を数える", r["sheets"][0]["removed"] == 1 and hit(r) == [], (r["sheets"][0]["removed"], hit(r)))
def done(b): open("/tmp/k.xlsx", "wb").write(b); subprocess.run(["xl", "calc", "/tmp/k.xlsx"], capture_output=True, check=True); return open("/tmp/k.xlsx", "rb").read()
K = [("元.xlsx", done(O[0][1]))]; V = ch(lambda r: (r[2].__setitem__(1, 99), r.pop(5))); [q.__setitem__(2, f"=B{i + 1}*2") for i, q in enumerate(V) if i]
r = diff(tb(V), K); ok("比較: 計算前でも、行を減らした結果の元を見つける", r.get("base") == "元.xlsx" and hit(r) == [(2, 1, "2")] and r["sheets"][0]["removed"] == 1, (r.get("base"), hit(r)))
r = diff(done(tb(V)), K); ok("比較: 計算し直して変わった値も示す", hit(r) == [(2, 1, "2"), (2, 2, "4")], hit(r))
r = diff(tb(ch(lambda r: [q.insert(1, "新" if i == 0 else "ア") for i, q in enumerate(r)])), O, sure=True); ok("比較: 列を足しても、足した列だけ", {x for _, x, _ in hit(r)} == {1}, hit(r))
r = diff(tb(R0, fill="B3"), O, sure=True); ok("比較: 色だけの変更", hit(r) == [(2, 1, "色や太字だけの変更")], hit(r))
r = diff(tb(ch(lambda r: r[2].__setitem__(2, 4))), O, sure=True); ok("比較: 数式が値に変わった", [h[:2] for h in hit(r)] == [(2, 2)], hit(r))
r = diff(tb(R0, ["集計"]), O, sure=True); ok("比較: 足されたシート", r["sheets"][1].get("new") and not r["sheets"][0].get("new") and hit(r) == [], r); r = diff(tb(R0), [("元.xlsx", tb(R0, ["メモ"]))], sure=True); ok("比較: なくなったシート", r["gone"] == ["メモ"], r.get("gone"))
r = diff(tb(ch(lambda r: r[3].__setitem__(1, 99))), [("別.xlsx", tb([["a", "b"], [1, 2]])), *O]); ok("比較: 別の名前で保存した結果の、元を見つける", r.get("base") == "元.xlsx" and len(hit(r)) == 1, r.get("base")); r = diff(tb([["a"], ["b"]]), O); ok("比較: 関係のない表とは比べない", "base" not in r, r.get("base"))
r = diff("a,b\n1,3\n".encode(), [("元.csv", "a,b\n1,2\n".encode())], "csv", True); ok("比較: CSV", hit(r) == [(1, 1, "2")], r); r = diff(tb(R0), [("壊れた.xlsx", b"PK")], sure=True); ok("比較: 元が壊れていても中身は見える", isinstance(r, dict) and "base" not in r and len(r["sheets"][0]["rows"]) == 9, r)
ok("長い文章は途中まで", (lambda x: len(x["text"]) == 60000 and x["more"])(run("txt", b"a" * 70000))); ok("壊れたファイルと知らない種類は失敗にする", run("xlsx", b"PK\x03\x04broken") is None and run("exe", b"MZ") is None); ok("空のファイル", run("csv", b"")["sheets"][0]["rows"] == [])
print("すべて OK" if not bad else f"NG {bad}件"); raise SystemExit(bool(bad))
