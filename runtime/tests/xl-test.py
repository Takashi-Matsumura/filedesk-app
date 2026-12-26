"""道具 xl の試験。作業環境の中で動かす: ./run.sh exec 名前 python3 - < tests/xl-test.py"""
import os, re, subprocess, tempfile, zipfile
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.image import Image
from PIL import Image as P
os.chdir(tempfile.mkdtemp()); bad = 0
def xl(*a): r = subprocess.run(["xl", *a], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def ok(n, c, x=""):
    global bad; bad += not c; print("OK  " if c else "NG  ", n, "" if c else x)
def patch(p, f):
    with zipfile.ZipFile(p) as z: d = {n: z.read(n) for n in z.namelist()}
    f(d)
    with zipfile.ZipFile(p, "w") as z: [z.writestr(k, v) for k, v in d.items()]
def read(p, n): return zipfile.ZipFile(p).read(n).decode()
def chart(w, at): c = BarChart(); c.add_data(Reference(w, min_col=2, min_row=1, max_row=9), titles_from_data=True); w.add_chart(c, at)
G1, G2 = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
def prop(d, g, name):
    x = "".join(f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{i}" name="MSIP_Label_{g}_{k}"><vt:lpwstr>{v}</vt:lpwstr></property>' for i, (k, v) in enumerate((("Enabled", "true"), ("Name", name)), 2))
    d["docProps/custom.xml"] = ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">' + x + "</Properties>").encode()
    link(d, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties", "docProps/custom.xml", "application/vnd.openxmlformats-officedocument.custom-properties+xml")
def info(d, g):
    d["docMetadata/LabelInfo.xml"] = f'<clbl:labelList xmlns:clbl="http://schemas.microsoft.com/office/2020/mipLabelMetadata"><clbl:label id="{{{g}}}" enabled="1" method="Standard" siteId="{{{g}}}" contentBits="0" removed="0"/></clbl:labelList>'.encode()
    link(d, "http://schemas.microsoft.com/office/2020/02/relationships/classificationlabels", "docMetadata/LabelInfo.xml", "application/vnd.ms-office.classificationlabels+xml")
def link(d, kind, n, t):
    d["_rels/.rels"] = d["_rels/.rels"].replace(b"</Relationships>", f'<Relationship Id="rL" Type="{kind}" Target="{n}"/></Relationships>'.encode())
    d["[Content_Types].xml"] = d["[Content_Types].xml"].replace(b"</Types>", f'<Override PartName="/{n}" ContentType="{t}"/></Types>'.encode())
BOX = '<xdr:twoCellAnchor xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><xdr:from><xdr:col>9</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>20</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:to><xdr:col>11</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>23</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="90" name="枠"/><xdr:cNvSpPr txBox="1"/></xdr:nvSpPr><xdr:spPr><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr><xdr:txBody><a:bodyPr/><a:p><a:r><a:t>見本の枠</a:t></a:r></a:p></xdr:txBody></xdr:sp><xdr:clientData/></xdr:twoCellAnchor>'
def box(d): n = "xl/drawings/drawing1.xml"; d[n] = re.sub(rb"(</(?:\w+:)?wsDr>)", lambda m: BOX.encode() + m[1], d[n])
P.new("RGB", (40, 20), "red").save("a.png"); P.new("RGB", (40, 20), "blue").save("b.png")
wb = Workbook(); w = wb.active; w.title = "表"; w.append(["名", "数"]); [w.append([f"n{i}", i]) for i in range(8)]; chart(w, "D2"); w.add_image(Image("a.png"), "D30"); wb.create_sheet("空"); wb.save("元.xlsx")
patch("元.xlsx", lambda d: (box(d), prop(d, G1, "一般"), info(d, G1)))
def edit(dst, f): wb = load_workbook("元.xlsx"); f(wb["表"]); wb.save(dst)
def widen(w): [w.cell(r, 4, r) for r in range(1, 10)]
edit("新.xlsx", widen); c, t = xl("check", "元.xlsx", "新.xlsx"); ok("openpyxl で消えた図形を見つける", c == 1 and "図形: 1 → 0" in t, t)
c, t = xl("restore", "元.xlsx", "新.xlsx"); ok("図形を戻す", c == 0 and "見本の枠" in "".join(read("新.xlsx", n) for n in zipfile.ZipFile("新.xlsx").namelist() if re.match(r"xl/drawings/drawing\d", n)), t)
ok("戻したあとも開ける", len(load_workbook("新.xlsx")["表"]._charts) == 1 and len(load_workbook("新.xlsx")["表"]._images) == 1)
c, t = xl("check", "元.xlsx", "新.xlsx"); ok("グラフに隠れたセルを見つける", c == 1 and "隠れたセル: 8個（D2" in t and "図形" not in t.replace("グラフや図形", ""), t)
xl("move", "新.xlsx", "表", "1"); c, t = xl("check", "元.xlsx", "新.xlsx"); ok("ずらすと隠れなくなる", c == 0, t)
def more(w): chart(w, "D50"); w.add_image(Image("b.png"), "D80")
edit("足.xlsx", more); c, t = xl("restore", "元.xlsx", "足.xlsx"); s = load_workbook("足.xlsx")["表"]; ok("編集で足したグラフと画像も残る", c == 0 and len(s._charts) == 2 and len(s._images) == 2 and xl("check", "元.xlsx", "足.xlsx")[0] == 0, t)
ok("画像の中身が正しい", sorted(P.open(i.ref).convert("RGB").getpixel((5, 5)) for i in s._images) == [(0, 0, 255), (255, 0, 0)])
with zipfile.ZipFile("足.xlsx") as z:
    N = set(z.namelist()); D = [n for n in N if n.endswith(".rels")]; miss = []
    for n in D:
        base = os.path.dirname(os.path.dirname(n))
        for t in re.findall(r'Target="([^"]+)"', z.read(n).decode()):
            q = t[1:] if t.startswith("/") else os.path.normpath(os.path.join(base, t))
            if q not in N: miss.append((n, t))
    ok("つながり先がそろっている", not miss and len(N) == len(z.namelist()), miss)
c, t = xl("convert", "足.xlsx", "足.pdf"); ok("LibreOffice で開ける", c == 0 and os.path.getsize("足.pdf") > 1000, t)
def new(p): wb = Workbook(); wb.active["A1"] = 1; wb.save(p)
def src(p, *f): new(p); patch(p, lambda d: [g(d) for g in f])
src("一般.xlsx", lambda d: prop(d, G1, "一般")); src("機密.xlsx", lambda d: prop(d, G2, "機密")); src("情報だけ.xlsx", lambda d: info(d, G2)); new("なし.xlsx")
new("x.xlsx"); c, t = xl("label", "x.xlsx", "一般.xlsx", "なし.xlsx"); ok("ラベルを付ける", c == 0 and "「一般」" in t and "一般" in xl("info", "x.xlsx")[1], t); ok("付けたあとも開ける", load_workbook("x.xlsx").active["A1"].value == 1)
new("y.xlsx"); c, t = xl("label", "y.xlsx", "一般.xlsx", "機密.xlsx"); ok("違うラベルが混ざると止まる", c != 0 and "利用者に確かめ" in t and "ラベル: なし" in xl("info", "y.xlsx")[1], t)
c, t = xl("label", "x.xlsx", "機密.xlsx"); ok("付いているラベルは変えない", c != 0 and "すでに別の" in t, t)
new("z.xlsx"); c, t = xl("label", "z.xlsx", "情報だけ.xlsx"); ok("新しい保存形式のラベルも付ける", c == 0 and G2 in read("z.xlsx", "docMetadata/LabelInfo.xml"), t)
wb = load_workbook("情報だけ.xlsx"); wb.active["A2"] = 2; wb.save("w.xlsx"); a = xl("check", "情報だけ.xlsx", "w.xlsx"); xl("restore", "情報だけ.xlsx", "w.xlsx"); ok("編集で消えたラベルを見つけて戻す", a[0] == 1 and "秘密度ラベル" in a[1] and xl("check", "情報だけ.xlsx", "w.xlsx")[0] == 0, a[1])
M = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'; RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
def rel(*x): return ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="{i}" Type="{RT}{k}" Target="{t}"/>' for i, k, t in x) + "</Relationships>").encode()
def pivot(d):
    a = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    d["xl/pivotTables/pivotTable1.xml"] = f'<pivotTableDefinition {M} name="P" cacheId="77" dataCaption="値"><location ref="A3:B12" firstHeaderRow="1" firstDataRow="1" firstDataCol="1"/><pivotFields count="2"><pivotField axis="axisRow" showAll="0"><items count="2"><item x="0"/><item t="default"/></items></pivotField><pivotField dataField="1" showAll="0"/></pivotFields><rowFields count="1"><field x="0"/></rowFields><dataFields count="1"><dataField name="合計" fld="1"/></dataFields></pivotTableDefinition>'.encode()
    d["xl/pivotCache/pivotCacheDefinition1.xml"] = f'<pivotCacheDefinition {M} r:id="rId1" recordCount="1"><cacheSource type="worksheet"><worksheetSource ref="A1:B9" sheet="表"/></cacheSource><cacheFields count="2"><cacheField name="名" numFmtId="0"><sharedItems count="1"><s v="n0"/></sharedItems></cacheField><cacheField name="数" numFmtId="0"><sharedItems containsSemiMixedTypes="0" containsString="0" containsNumber="1"/></cacheField></cacheFields></pivotCacheDefinition>'.encode()
    d["xl/pivotCache/pivotCacheRecords1.xml"] = f'<pivotCacheRecords {M} count="1"><r><x v="0"/><n v="0"/></r></pivotCacheRecords>'.encode()
    d["xl/pivotTables/_rels/pivotTable1.xml.rels"] = rel(("rId1", "pivotCacheDefinition", "../pivotCache/pivotCacheDefinition1.xml")); d["xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels"] = rel(("rId1", "pivotCacheRecords", "pivotCacheRecords1.xml"))
    d["xl/worksheets/_rels/sheet2.xml.rels"] = rel(("rId1", "pivotTable", "../pivotTables/pivotTable1.xml"))
    d["xl/_rels/workbook.xml.rels"] = d["xl/_rels/workbook.xml.rels"].replace(b"</Relationships>", f'<Relationship Id="rP" Type="{RT}pivotCacheDefinition" Target="pivotCache/pivotCacheDefinition1.xml"/></Relationships>'.encode())
    d["xl/workbook.xml"] = d["xl/workbook.xml"].replace(b"</workbook>", b'<pivotCaches><pivotCache xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" cacheId="77" r:id="rP"/></pivotCaches></workbook>')
    d["[Content_Types].xml"] = d["[Content_Types].xml"].replace(b"</Types>", "".join(f'<Override PartName="/xl/{n}1.xml" ContentType="{a}{k}+xml"/>' for n, k in (("pivotTables/pivotTable", "pivotTable"), ("pivotCache/pivotCacheDefinition", "pivotCacheDefinition"), ("pivotCache/pivotCacheRecords", "pivotCacheRecords"))).encode() + b"</Types>")
patch("元.xlsx", pivot); edit("軸.xlsx", lambda w: w.__setitem__("A20", "x")); c, t = xl("check", "元.xlsx", "軸.xlsx"); ok("書き直されたピボットテーブルを見つける", c == 1 and "ピボットテーブルの内部情報" in t, t)
c, t = xl("restore", "元.xlsx", "軸.xlsx"); a, b = zipfile.ZipFile("元.xlsx"), zipfile.ZipFile("軸.xlsx"); pv = [n for n in a.namelist() if "pivot" in n and n.endswith(".xml")]
ok("ピボットテーブルを元のまま戻す", c == 0 and len(pv) == 3 and all(n in b.namelist() and a.read(n) == b.read(n) for n in pv) and 'cacheId="77"' in read("軸.xlsx", "xl/workbook.xml") and len(load_workbook("軸.xlsx")["空"]._pivots) == 1 and xl("check", "元.xlsx", "軸.xlsx")[0] == 0, t)
xl("restore", "元.xlsx", "軸.xlsx"); n = lambda p: "".join(read(p, x) for x in zipfile.ZipFile(p).namelist() if re.match(r"xl/drawings/drawing\d", x)).count("Anchor>") ; ok("2回戻しても、図形が増えない", n("元.xlsx") == n("軸.xlsx"), (n("元.xlsx"), n("軸.xlsx")))
patch("元.xlsx", lambda d: d.__setitem__("xl/workbook.xml", d["xl/workbook.xml"].replace(b"<workbookPr", b'<fileVersion appName="xl" lastEdited="7" lowestEdited="7" rupBuild="1"/><workbookPr', 1)))
def more2(w): w["A21"] = " 前後の空白 "; w["B21"] = "=SUM(B2:B9)"; w.parent.create_sheet("足した"); w.parent["足した"]["A1"] = "n1"
edit("本.xlsx", more2); a = xl("check", "元.xlsx", "本.xlsx"); r = xl("restore", "元.xlsx", "本.xlsx"); k = xl("calc", "本.xlsx"); b = xl("check", "元.xlsx", "本.xlsx"); s = load_workbook("本.xlsx"); v = load_workbook("本.xlsx", data_only=True)
W = read("本.xlsx", "xl/workbook.xml"); ok("ブック全体の情報を戻す", "ブック全体" in a[1] and "fileVersion" in W and "fullCalcOnLoad" not in W and b[0] == 0, (a, r, k, b))
ok("文字列を一覧へ移しても値が同じ", s["表"]["A21"].value == " 前後の空白 " and s["足した"]["A1"].value == "n1" and s["表"]["A3"].value == "n1" and v["表"]["B21"].value == 28 and "inlineStr" not in read("本.xlsx", "xl/worksheets/sheet1.xml"), s["表"]["A21"].value)
ok("更新日時を正しく書く", all(re.search(r"modified[^>]*>[-\dT:]+Z<", read(p, "docProps/core.xml")) for p in ("本.xlsx", "x.xlsx")), read("本.xlsx", "docProps/core.xml"))
patch("本.xlsx", lambda d: d.__setitem__("docProps/core.xml", d["docProps/core.xml"].replace(b"Z</", b"+00:00Z</"))); c, t = xl("check", "元.xlsx", "本.xlsx"); ok("壊れた更新日時を見つける", c == 1 and "更新日時" in t, t)
raw = lambda p: open(p, "rb").read()
wb = Workbook(); w = wb.active; w["A1"] = 0.1; w["A2"] = 0.2; w["B1"] = "=A1+A2"; w["B2"] = '=IF(A1>1,"大","")'; w["B3"] = "=A1<A2"; w["B4"] = "=DATE(2026,4,1)"; w["B4"].number_format = "yyyy-mm-dd"; w["B5"] = '="x"&A1'; wb.save("計算.xlsx")
b0 = raw("計算.xlsx"); c, t = xl("calc", "計算.xlsx"); b1 = raw("計算.xlsx"); ok("計算結果がなければ書き込む", c == 0 and b0 != b1 and "書き込んでいません" not in t and abs(load_workbook("計算.xlsx", data_only=True).active["B1"].value - 0.3) < 1e-9, t)
c, t = xl("calc", "計算.xlsx"); ok("計算結果が同じなら、ファイルを変えない", c == 0 and raw("計算.xlsx") == b1 and "書き込んでいません" in t, t)
c, t = xl("calc", "計算.xlsx", "写し.xlsx"); ok("計算結果が同じでも、別の保存先には作る", c == 0 and raw("写し.xlsx") == b1 == raw("計算.xlsx"), t)
wb = load_workbook("計算.xlsx"); wb.active["A2"] = 5; wb.save("計算.xlsx"); c, t = xl("calc", "計算.xlsx"); ok("値を直して保存したあとは、計算し直して書き込む", c == 0 and "書き込んでいません" not in t and abs(load_workbook("計算.xlsx", data_only=True).active["B1"].value - 5.1) < 1e-9, t)
def total(p, f):
    wb = Workbook(); w = wb.active; w.title = "集計"
    for r in range(2, 5):
        for c in range(2, 5): w.cell(r, c, r * c)
    for k, v in f.items(): w[k] = v
    wb.save(p); return xl("calc", p)
GOOD = {**{f"{c}5": f"=SUM({c}2:{c}4)" for c in "BCD"}, **{f"E{r}": f"=SUM(B{r}:D{r})" for r in range(2, 6)}}
c, t = total("合計.xlsx", GOOD); ok("正しい合計には何も言わない", c == 0 and "要確認" not in t, t)
c, t = total("合計.xlsx", {**GOOD, "C5": "=SUM(B2:C4)", "D5": "=SUM(B2:D4)"}); ok("隣の列まで足した合計を見つける", "2件" in t and "集計!C5" in t and "集計!D5" in t and "集計!B5 =" not in t and "集計!E5" not in t, t)
c, t = total("合計.xlsx", {**GOOD, "E3": "=SUM(B2:D3)"}); ok("隣の行まで足した合計を見つける", "1件" in t and "集計!E3" in t, t)
c, t = total("合計.xlsx", {**GOOD, "C5": "=SUM(C2:C3)"}); ok("足し忘れた行を見つける", "1件" in t and "集計!C5" in t, t)
c, t = total("合計.xlsx", {**GOOD, "E5": "=SUM(B2:D4)"}); ok("表全体を足す総計には何も言わない", "要確認" not in t, t)
c, t = total("合計.xlsx", {**GOOD, **{f"{c}6": f"=SUM($B5:{c}5)" for c in "BCD"}, **{f"F{r}": f"=SUM(E$2:E{r})" for r in range(2, 5)}}); ok("累計には何も言わない", "要確認" not in t, t)
def cond(*f):
    wb = Workbook(); w = wb.active; w.title = "明細"
    for d in ((2026, 4, 1), (2026, 4, 30), (2026, 5, 1)): w.append([__import__("datetime").datetime(*d), 10])
    s = wb.create_sheet("集計"); s["A1"] = __import__("datetime").datetime(2026, 4, 1); s["A2"] = __import__("datetime").datetime(2026, 4, 30)
    for i, c in enumerate(f, 1): s.cell(i, 3, "=SUMIFS(明細!$B:$B, " + ", ".join("明細!$A:$A, " + x for x in c) + ")")
    wb.save("条件.xlsx"); return xl("calc", "条件.xlsx")[1]
for n, c in (("文字の日付", ('">2026-04-01"', '"<=2026-04-30"')), ("斜線の日付", ('">2026/4/1"', '"<=2026/4/30"')), ("つないだ日付", ('">"&"2026-04-01"', '"<="&"2026-04-30"')), ("DATE", ('">"&DATE(2026,4,1)', '"<"&DATE(2026,5,1)')), ("セルの日付", ('">"&$A$1', '"<="&$A$2'))):
    t = cond(c); ok(f"月の初日が抜ける条件を見つける（{n}）", "1件" in t and "初日のデータが入りません" in t and "集計!C1" in t, t)
for n, c in (("文字の日付", ('">=2026-04-01"', '"<2026-04-30"')), ("EOMONTH", ('">="&A1', '"<"&EOMONTH(A1,0)')), ("セルの日付", ('">="&A1', '"<"&A2'))):
    t = cond(c); ok(f"月の末日が抜ける条件を見つける（{n}）", "1件" in t and "末日のデータが入りません" in t, t)
t = cond(('">=2026-04-01"', '"<=2026-05-01"')); ok("次の月の初日が混ざる条件を見つける", "1件" in t and "次の月の初日" in t, t)
t = cond(('">=2026-04-01"', '"<=2026-04-30"'), ('">=2026-04-01"', '"<2026-05-01"'), ('">2026-03-31"', '"<2026-05-01"'), ('">="&DATE(2026,4,1)', '"<"&DATE(2026,5,1)'), ('">="&A1', '"<="&EOMONTH(A1,0)'), ('">="&A1', '"<"&EOMONTH(A1,0)+1'), ('">=2026-04-01"', '"<=2026-04-01"'), ('"<>2026-04-01"',), ('">2026-04-10"', '"<2026-04-20"'))
ok("正しい条件には何も言わない", "要確認" not in t and "エラーなし" in t, t)
# ---- よくある作業（sum、stack、tidy） ----
D = __import__("datetime").datetime
def sheet(p, rows, title="明細", more=None):
    wb = Workbook(); w = wb.active; w.title = title; [w.append(list(r)) for r in rows]
    if more: more(wb)
    wb.save(p)
def grid(p, s): return [[x for x in r] for r in load_workbook(p, data_only=True)[s].iter_rows(values_only=True)]
ROWS = [("日付", "部署", "数量", "単価", "金額"), (D(2026, 4, 1), "営業部", 2, 100, "=C2*D2"), (D(2026, 4, 30, 23, 0), "開発部", 1, 300, "=C3*D3"), (D(2026, 5, 1), "営業部", 3, 100, "=C4*D4"), (D(2026, 5, 31), "営業部", 1, 50, "=C5*D5")]
sheet("明.xlsx", ROWS, more=lambda wb: chart(wb.active, "H2")); patch("明.xlsx", box); H0 = open("明.xlsx", "rb").read()
c, t = xl("sum", "明.xlsx", "計.xlsx", "rows=部署", "cols=月:日付", "value=金額", "name=月別集計"); g = grid("計.xlsx", "月別集計") if c == 0 else t
ok("月ごと、部署ごとに集計する（月の初日と末日も入る）", c == 0 and g == [["部署", D(2026, 4, 1), D(2026, 5, 1), "合計"], ["営業部", 200, 350, 550], ["開発部", 300, 0, 300], ["合計", 500, 350, 850]] and "要確認" not in t, (t, g))
ok("集計は数式で入り、元のファイルは変わらない", str(load_workbook("計.xlsx")["月別集計"]["B2"].value).startswith("=SUMIFS(") and open("明.xlsx", "rb").read() == H0)
c, t = xl("check", "明.xlsx", "計.xlsx"); ok("集計しても、グラフと図形が残る", c == 0, t); c, t = xl("calc", "計.xlsx"); ok("集計の数式に、要確認が出ない", c == 0 and "要確認" not in t and "書き込んでいません" in t, t)
c, t = xl("info", "明.xlsx"); ok("info で、集計などのコマンドをファイルの名前入りで知らせる", c == 0 and "xl sum 明.xlsx 保存先.xlsx" in t and "SUMIFS" in t and "元のシートは変えない" in t and "xl tidy 明.xlsx" in t and "xl stack 保存先.xlsx 明.xlsx ほかの" in t, t)
c, t = xl("info", "明.xlsx", "計.xlsx"); ok("info に複数のファイルを渡すと、案内は1回で、結合に全部の名前が入る", c == 0 and t.count("xl sum ") == 1 and "xl stack 保存先.xlsx 明.xlsx 計.xlsx add=" in t, t)
sheet("空 白(1).xlsx", [("a",), (1,)]); c, t = xl("info", "空 白(1).xlsx"); ok("空白や記号のある名前は、引用符で囲んで知らせる", c == 0 and "xl sum '空 白(1).xlsx' 保存先.xlsx" in t, t)
c, t = xl("sum", "明.xlsx", "件.xlsx", "rows=部署"); ok("件数を数える", c == 0 and grid("件.xlsx", "部署別集計") == [["部署", "件数"], ["営業部", 3], ["開発部", 1], ["合計", 4]], t)
c, t = xl("sum", "明.xlsx", "x1.xlsx", "rows=部所", "value=金額"); ok("見出しが違うと、ある見出しを知らせて止まる", c == 2 and "日付、部署、数量" in t and not os.path.exists("x1.xlsx"), t)
c, t = xl("sum", "明.xlsx", "x1.xlsx", "rows=部署", "cols=日付", "value=金額"); ok("日付をそのまま指定すると、月ごとか日ごとかを選ばせて止まる", c == 2 and "cols=月:日付" in t and "cols=日:日付" in t and not os.path.exists("x1.xlsx"), t)
c, t = xl("sum", "明.xlsx", "日.xlsx", "rows=日:日付", "cols=部署", "value=金額", "name=日別"); g = grid("日.xlsx", "日別") if c == 0 else t; ok("日ごとに集計する（時刻が付いた日も入る）", c == 0 and g == [["日付", "営業部", "開発部", "合計"], [D(2026, 4, 1), 200, 0, 200], [D(2026, 4, 30), 0, 300, 300], [D(2026, 5, 1), 300, 0, 300], [D(2026, 5, 31), 50, 0, 50], ["合計", 550, 300, 850]], (t, g))
c, t = xl("calc", "日.xlsx"); ok("日ごとの集計の数式に、要確認が出ない", c == 0 and "要確認" not in t, t)
sheet("番号.xlsx", [("番号", "日", "額"), ("20260401", "2026/4/1", 1), ("20260402", "2026/4/2", 2)]); c, t = xl("sum", "番号.xlsx", "x5.xlsx", "rows=番号", "value=額"); a = xl("sum", "番号.xlsx", "x6.xlsx", "rows=日", "value=額"); ok("数字だけの番号は日付とみなさず、文字の日付は日付とみなす", c == 0 and a[0] == 2 and "rows=月:日" in a[1], t + a[1])
c, t = xl("sum", "計.xlsx", "計.xlsx", "rows=部署", "value=金額", "name=月別集計"); ok("同じ名前のシートがあれば止まる", c == 2 and "すでにあります" in t, t)
c, t = xl("sum", "明.xlsx", "x1.xlsx", "row=部署"); ok("指定を間違えると、使い方を出す", c == 2 and "rows=見出し" in t and "xl stack" not in t, t)
sheet("文字.xlsx", [("部署", "金額"), ("営業部", 100), ("営業部", "１，０００円")]); c, t = xl("sum", "文字.xlsx", "x1.xlsx", "rows=部署", "value=金額"); ok("文字で入った数値があると、直し方を知らせて止まる", c == 2 and "B3" in t and "xl tidy" in t and not os.path.exists("x1.xlsx"), t)
c, t = xl("tidy", "文字.xlsx", "数.xlsx", "金額=数値"); a = xl("sum", "数.xlsx", "数.xlsx", "rows=部署", "value=金額"); ok("数値に直してから、同じファイルに集計できる", c == a[0] == 0 and grid("数.xlsx", "部署別集計")[-1] == ["合計", 1100], t + a[1])
sheet("小計.xlsx", [("売上の一覧",), (None,), ("部署", "金額"), ("営業部", 100), ("小計", 100), ("営業部 ", 20), (None, 5), ("開発部", "未定"), ("合計", 125)])
c, t = xl("sum", "小計.xlsx", "x2.xlsx", "rows=部署", "value=金額"); ok("小計を除き、空の部署と未定の金額と似た名前を知らせる", c == 0 and grid("x2.xlsx", "部署別集計")[-1] == ["合計", 120] and all(x in t for x in ("2行は、集計から除きました", "A7", "合計: 5", "未定", "同じものかも")), t)
sheet("星.xlsx", [("品", "数"), ("A*", 1), ("AB", 2)]); c, t = xl("sum", "星.xlsx", "x3.xlsx", "rows=品", "value=数"); ok("数式と検算が合わないときは、保存しない", c == 2 and "検算が合わない" in t and not os.path.exists("x3.xlsx"), t)
sheet("売_東京.xlsx", [("月", "商品", "売上"), ("4月", "ペン", 10), ("5月", "ペン", "=5*4"), ("合計", None, "=SUM(C2:C3)")], "売上"); sheet("売_大阪.xlsx", [("商品", "月", "売上", "備考"), ("ノート", "4月", 7, "=1/0")], "売上")
c, t = xl("stack", "全.xlsx", "売_東京.xlsx", "売_大阪.xlsx", "add=支店"); g = grid("全.xlsx", "まとめ") if c == 0 else t
ok("見出しの順が違う表もつなぐ", c == 0 and g == [["支店", "月", "商品", "売上", "備考"], ["東京", "4月", "ペン", 10, None], ["東京", "5月", "ペン", 20, None], ["大阪", "4月", "ノート", 7, "#DIV/0!"]], (t, g)); ok("増えた見出しと除いた合計とエラーを知らせ、合計を出す", "D2 #DIV/0!" in t and "列を足しました）: 備考" in t and "1行は除きました" in t and "売上の合計 37" in t, t)
sheet("二枚.xlsx", [("a", "b"), (1, 2)], more=lambda wb: wb.create_sheet("他").append(["a", "b"])); c, t = xl("stack", "x4.xlsx", "二枚.xlsx"); ok("シートが複数あれば、選ばせる", c == 2 and "明細、他" in t, t)
for a in (("init", "-q"), ("add", "売_東京.xlsx"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")): subprocess.run(["git", *a], check=True)
c, t = xl("stack", "売_東京.xlsx", "売_大阪.xlsx"); ok("渡されたファイルを、つないだ結果で上書きしない", c == 2 and "上書きしません" in t, t)
sheet("名.xlsx", [("会社名", "電話", "日", "額", "番号"), ("（株）架空", "0312345678", "令和8年5月1日", "△1,200", "0012"), ("見本 ㈱", "０９０ー1234ー5678", "2026.5.2", "¥3,000", "0013"), ("例示（同）", "092-123-4567", D(2026, 5, 3), 5, "0014"), ("ＡＢ  商店 ", "0921234567", "5/4", "2万", "0015"), ("株式会社 架空", "0991234567", "20260505", "=1+1", "0016")])
c, t = xl("tidy", "名.xlsx", "直.xlsx", "会社名=会社名", "電話=電話", "日=日付", "額=数値", "番号=数値"); g = grid("直.xlsx", "明細")[1:] if c == 0 else [[t] * 5] * 5
ok("会社名をそろえる", [r[0] for r in g] == ["株式会社架空", "見本株式会社", "例示合同会社", "AB 商店", "株式会社架空"], g); ok("電話番号をそろえる（市外局番は同じ列にならい、分からなければ変えない）", [r[1] for r in g] == ["03-1234-5678", "090-1234-5678", "092-123-4567", "092-123-4567", "0991234567"], g)
ok("日付をそろえる（年がなければ変えない）", [r[2] for r in g] == [D(2026, 5, 1), D(2026, 5, 2), D(2026, 5, 3), "5/4", D(2026, 5, 5)], g); ok("数値に直す（番号と単位付きは変えない）", [r[3] for r in g] == [-1200, 3000, 5, "2万", 2] and [r[4] for r in g] == ["0012", "0013", "0014", "0015", "0016"], g)
ok("直せなかったセルと数式を知らせる", all(x in t for x in ("B6「0991234567」", "C5「5/4」", "D5「2万」", "数式のセルは変えていません: D6", "ほかのセルは変わっていません")), t); H0 = os.path.getmtime("直.xlsx"); c, t = xl("tidy", "直.xlsx", "直.xlsx", "会社名=会社名"); ok("直すところがなければ、保存しない", c == 0 and "直すところはありません" in t and os.path.getmtime("直.xlsx") == H0, t)
print("すべて OK" if not bad else f"NG {bad}件"); raise SystemExit(bool(bad))
