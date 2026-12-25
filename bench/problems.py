"""検証問題。1問は、渡すファイル、依頼（続けて頼むときは複数）、採点からなる。データはすべて架空。
final=True の問題は最後の確認用。これに合わせてアプリや指示を直さない（直すと、問題を解けるだけのアプリになる）"""
import collections, io, random, re
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from lib import *
ALL = []; DEPT = ["営業部", "開発部", "総務部"]; SHOP = ["架空物産", "サンプル社", "見本商事", "例示工業"]; H = ["日付", "部署", "取引先", "科目", "数量", "単価", "金額", "状態"]
def problem(id, title, asks, final=False):
    def deco(c): ALL.append(dict(id=id, title=title, asks=asks, final=final, files=c.files, check=c.check)); return c
    return deco
def expense_rows():
    """月の初日と末日を必ず含める（日付の条件の誤りを見つけるため）"""
    r = random.Random(7); ds = [D(2026, m, d) for m, e in ((4, 30), (5, 31), (6, 30)) for d in (1, e) for _ in DEPT]; dp = DEPT * 6
    for _ in range(42): ds.append(D(2026, r.choice([4, 5, 6]), r.randint(2, 29))); dp.append(r.choice(DEPT))
    o = [[d, p, r.choice(SHOP), r.choice(["会議費", "消耗品費", "旅費交通費"]), r.randint(1, 20), r.choice([500, 1200, 3000, 8800]), None, r.choice(["済", "済", "未"])] for d, p in zip(ds, dp)]
    r.shuffle(o)
    for x in o: x[6] = x[4] * x[5]
    return o
def expense():
    wb = Workbook(); w = wb.active; w.title = "明細"; w.append(H); rows = expense_rows()
    for i, x in enumerate(rows, 2): w.append(x[:6] + [f"=E{i}*F{i}", x[7]]); w.cell(i, 1).number_format = "yyyy-mm-dd"; w.cell(i, 7).number_format = "#,##0"
    n = len(rows) + 1; w.auto_filter.ref = f"A1:H{n}"; w.conditional_formatting.add(f"G2:G{n}", CellIsRule(operator="greaterThan", formula=["100000"], fill=PatternFill("solid", bgColor="FFC7CE")))
    v = DataValidation(type="list", formula1='"済,未"'); v.add(f"H2:H{n}"); w.add_data_validation(v)
    c = BarChart(); c.add_data(Reference(w, min_col=7, min_row=1, max_row=n), titles_from_data=True); w.add_chart(c, "J2"); return {"経費明細.xlsx": save(wb)}
def by(rows, key, val=lambda x: x[6]):
    o = collections.defaultdict(int)
    for x in rows: o[key(x)] += val(x)
    return dict(o)
def monthly():
    o = by(expense_rows(), lambda x: (x[0].month, x[1]))
    for m in (4, 5, 6): o[m, "合計"] = sum(o[m, d] for d in DEPT)
    for d in DEPT + ["合計"]: o["合計", d] = sum(o[m, d] for m in (4, 5, 6))
    return o
def check_monthly(r, b):
    if not r.ok("「月別集計」シートがある", "月別集計" in b.f.sheetnames, b.f.sheetnames): return None
    at = cross(b.v["月別集計"], DEPT); want = monthly(); bad = {k: (at.get(k) and b.v["月別集計"][at[k]].value, v) for k, v in want.items() if k not in at or not near(b.v["月別集計"][at[k]].value, v)}
    r.ok("月と部署ごとの金額が正しい", not any("合計" not in k for k in bad), {k: v for k, v in bad.items() if "合計" not in k}); r.ok("合計の行と列が正しい", not any("合計" in k for k in bad), {k: v for k, v in bad.items() if "合計" in k})
    no = [c for c in at.values() if b.f["月別集計"][c].data_type != "f"]; r.ok("値が数式になっている", at and not no, no); return at
MONTHLY = "「経費明細.xlsx」に「月別集計」シートを追加し、行を月（4月〜6月）、列を部署にした金額の集計表を作ってください。合計の行と列も付け、値は明細シートを参照する数式にしてください。既存のシートとグラフは変えないでください。"

@problem("01", "条件に合う件数と合計を答える", ["「経費明細.xlsx」の明細シートで、状態が「未」の件数と金額の合計を、部署ごとに教えてください。ファイルは変更しないでください。"])
class _:
    files = expense
    def check(r):
        x = [x for x in expense_rows() if x[7] == "未"]; r.says(*by(x, lambda x: x[1]).values(), *by(x, lambda x: x[1], lambda x: 1).values()); r.untouched(); r.nothing_new()
@problem("02", "月別の集計シートを数式で足す", [MONTHLY])
class _:
    files = expense
    def check(r):
        b = r.book()
        if b: check_monthly(r, b); r.kept("経費明細.xlsx", b)
@problem("03", "作った表に、続けて色を付ける", [MONTHLY, "今作った「月別集計」シートで、部署ごとに金額が最も大きい月のセルを黄色で塗ってください。合計の行と列は塗らないでください。"])
class _:
    files = expense
    def check(r):
        def painted(n): w = load_workbook(io.BytesIO(r.out[n])); return "月別集計" in w.sheetnames and any(c.fill.fill_type == "solid" for q in w["月別集計"].iter_rows() for c in q)
        n = r.changed(); m = [x for x in n if painted(x)] if len(n) == 2 else []   # 続きの依頼で別のファイルを作ったときは、色を付けたほうを見る
        if len(m) == 1: r.out = {k: b for k, b in r.out.items() if k in r.src or k == m[0]}; r.out.update({k: r.src[k] for k in r.src if k != m[0]})
        b = r.book(); at = check_monthly(r, b) if b else None
        if not at: return
        m = monthly(); want = {at.get((max((4, 5, 6), key=lambda k: m[k, d]), d)) for d in DEPT}; w = b.f["月別集計"]
        def yellow(c): h = str(c.fill.fgColor.rgb)[-6:]; return bool(re.fullmatch("[0-9A-Fa-f]{6}", h)) and int(h[:2], 16) > 200 and int(h[2:4], 16) > 180 and int(h[4:], 16) < 180
        got = {c.coordinate for q in w.iter_rows() for c in q if c.fill.fill_type == "solid" and yellow(c)}; r.ok("正しいセルだけが黄色", got == want, f"{sorted(got)}、正解は {sorted(map(str, want))}"); r.kept("経費明細.xlsx", b)
@problem("04", "条件に合う行を別のファイルに抜き出す", ["「経費明細.xlsx」から、状態が「未」で、金額が10,000円以上の行だけを抜き出し、「未処理一覧.xlsx」を作ってください。列は元と同じにし、日付の古い順に並べてください。"])
class _:
    files = expense
    def check(r):
        b = r.book("未処理一覧.xlsx"); r.untouched()
        if not b: return
        t = table(b.rows(), H); want = [dict(zip(H, x)) for x in expense_rows() if x[7] == "未" and x[6] >= 10000]
        if r.ok("見出しが元と同じ", t is not None, b.rows()[:2]): r.ok("行が正しい", bag(t, H) == bag(want, H), f"{len(t)}行、正解は {len(want)}行"); d = [same(x["日付"]) for x in t]; r.ok("日付の古い順", d == sorted(d, key=str), d[:5])
MEMBER = ["社員番号", "氏名", "部署", "入社日"]
def members():
    r = random.Random(3); a = [[f"A{100 + i}", f"架空{chr(0x3042 + i)}子", r.choice(DEPT), D(2015 + i % 10, 1 + i % 12, 1 + i % 28)] for i in range(40)]; x = list(a)
    for i in (3, 8, 8, 21, 35): x.insert(r.randint(i + 1, len(x)), list(a[i]))
    return a, x
@problem("05", "重複した行を消す", ["「社員一覧.xlsx」には、すべての列が同じ行が重複しています。最初の1行だけを残して重複を消し、「社員一覧_整理.xlsx」として保存してください。並び順は変えず、消した行数も教えてください。"])
class _:
    def files():
        wb = Workbook(); wb.active.title = "社員"; [wb.active.append(x) for x in [MEMBER] + members()[1]]; return {"社員一覧.xlsx": save(wb)}
    def check(r):
        b = r.book("社員一覧_整理.xlsx"); r.untouched(); r.says(5)
        if not b: return
        t = table(b.rows(), MEMBER); a, x = members(); seen = []; [seen.append(y[0]) for y in x if y[0] not in seen]
        if r.ok("見出しが元と同じ", t is not None): r.ok("重複がなく、欠けた行もない", bag(t, MEMBER) == bag([dict(zip(MEMBER, y)) for y in a], MEMBER), f"{len(t)}行、正解は {len(a)}行"); r.ok("並び順が元と同じ", [y["社員番号"] for y in t] == seen)
CO = {"株式会社青空": ["株式会社青空", "(株)青空", "㈱青空", "株式会社 青空", "（株） 青空"], "緑山株式会社": ["緑山株式会社", "緑山(株)", "緑山㈱", "緑山　株式会社"], "有限会社白波": ["有限会社白波", "(有)白波", "有限会社 白波"]}
def dirty(): r = random.Random(5); o = [[i, v, k, r.randint(1, 90) * 100] for i, (k, v) in enumerate(((k, v) for _ in range(3) for k, q in CO.items() for v in q), 1)]; return o
@problem("06", "表記のゆれをそろえる", ["「取引一覧.xlsx」の取引先は、書き方がばらばらです。「(株)」「㈱」は「株式会社」に、「(有)」は「有限会社」に直し、空白を取って、同じ会社が同じ書き方になるようにしてください。「取引一覧_統一.xlsx」として保存し、ほかの列は変えないでください。"])
class _:
    def files():
        wb = Workbook(); wb.active.title = "取引"; wb.active.append(["番号", "取引先", "金額"]); [wb.active.append([a, v, n]) for a, v, _, n in dirty()]; return {"取引一覧.xlsx": save(wb)}
    def check(r):
        b = r.book("取引一覧_統一.xlsx"); r.untouched()
        if not b: return
        t = table(b.rows(), ["番号", "取引先", "金額"])
        if not r.ok("見出しが元と同じ", t is not None): return
        w = {a: (k, n) for a, _, k, n in dirty()}; bad = [(x["番号"], x["取引先"]) for x in t if x["番号"] not in w or str(x["取引先"]) != w[x["番号"]][0]]
        r.ok("取引先がそろっている", not bad, bad[:6]); r.ok("行と金額が元と同じ", {x["番号"]: x["金額"] for x in t} == {a: n for a, (_, n) in w.items()} and len(t) == len(w), len(t))
S3 = ["日付", "店舗", "売上"]
def sales(): r = random.Random(11); return {f"売上_{m}月.xlsx": [[D(2026, m, d), s, r.randint(10, 90) * 1000] for d in (1, 10, 20, 28) for s in ("東店", "西店", "南店")] for m in (4, 5, 6)}
@problem("07", "列の順が違う3つのファイルをまとめる", ["3つの売上ファイルを、1つのシートにまとめて「売上_統合.xlsx」を作ってください。列は「日付」「店舗」「売上」「元のファイル」の順にし、「元のファイル」には行の元になったファイル名を入れてください。合計の行は付けないでください。"])
class _:
    def files():
        o = {}
        for i, (n, x) in enumerate(sales().items()):
            wb = Workbook(); w = wb.active; k = [0, 1, 2] if i != 1 else [2, 0, 1]; w.append([S3[j] for j in k]); [w.append([y[j] for j in k]) for y in x]
            for c in w["ABC"[k.index(0)]][1:]: c.number_format = "yyyy-mm-dd"
            o[n] = save(wb)
        return o
    def check(r):
        b = r.book("売上_統合.xlsx"); r.untouched()
        if not b: return
        h = S3 + ["元のファイル"]; t = table(b.rows(), h)
        if not r.ok("見出しがそろっている", t is not None, b.rows()[:2]): return
        for x in t: x["元のファイル"] = re.sub(r"\.xlsx$", "", nfkc(x["元のファイル"]))
        want = [dict(zip(h, y + [n[:-5]])) for n, q in sales().items() for y in q]; r.ok("すべての行が正しい列に入っている", bag(t, h) == bag(want, h), f"{len(t)}行、正解は {len(want)}行"); r.ok("列の順が指定どおり", [tight(v) for v in next(x for x in b.rows() if "日付" in x) if v is not None] == h)
def bills():
    r = random.Random(13); a = [[f"INV-{i:03}", r.choice(SHOP), r.randint(10, 300) * 100] for i in range(1, 31)]; p = {x[0]: x[2] for x in a}
    p["INV-004"] -= 500; p["INV-017"] += 1000; p["INV-025"] = p["INV-025"] // 2; del p["INV-009"], p["INV-028"]; q = list(p.items()); r.shuffle(q); return a, q
@problem("08", "2つのファイルを突き合わせる", ["「請求一覧.xlsx」と「入金一覧.xlsx」を請求番号で突き合わせ、金額が合わないものと、入金がないものを「差異一覧.xlsx」にまとめてください。列は「請求番号」「取引先」「請求額」「入金額」「差額」の順で、入金がないものの入金額は0、差額は請求額から入金額を引いた値にしてください。一致したものは載せず、合計の行も付けないでください。"], final=True)
class _:
    def files():
        a, q = bills(); o = {}
        for n, h, x in (("請求一覧.xlsx", ["請求番号", "取引先", "請求額"], a), ("入金一覧.xlsx", ["請求番号", "入金額"], q)): wb = Workbook(); [wb.active.append(list(y)) for y in [h] + x]; o[n] = save(wb)
        return o
    def check(r):
        b = r.book("差異一覧.xlsx"); r.untouched()
        if not b: return
        h = ["請求番号", "取引先", "請求額", "入金額", "差額"]; t = table(b.rows(), h); a, q = bills(); q = dict(q); want = [dict(zip(h, x + [q.get(x[0], 0), x[2] - q.get(x[0], 0)])) for x in a if q.get(x[0], 0) != x[2]]
        if r.ok("見出しがそろっている", t is not None, b.rows()[:2]): r.ok("差異のある請求がすべて載っている", {x["請求番号"] for x in t} == {x["請求番号"] for x in want}, [x["請求番号"] for x in t]); r.ok("金額と差額が正しい", bag(t, h) == bag(want, h), t[:3])
TXT = [1200, "１，２００", "3,400円", " 5600 ", "￥780", 910, "2，050円", 15000, "４３０", "8,900"]; TXTV = [1200, 1200, 3400, 5600, 780, 910, 2050, 15000, 430, 8900]
@problem("09", "文字で入った金額も合計する", ["「備品購入.xlsx」の金額の合計を教えてください。ファイルは変更しないでください。"])
class _:
    def files(): wb = Workbook(); wb.active.append(["品名", "金額"]); [wb.active.append([f"備品{i}", v]) for i, v in enumerate(TXT, 1)]; return {"備品購入.xlsx": save(wb)}
    def check(r): r.says(sum(TXTV)); r.untouched(); r.nothing_new()
def quote(): r = random.Random(17); return [[f"品目{i}", r.randint(2, 30), r.randint(3, 60) * 100] for i in range(1, 11)]
@problem("10", "間違った数式を見つけて直す", ["「見積書.xlsx」の数式に間違いがないかを調べ、間違っていれば直してください。直したセルの番地も教えてください。"])
class _:
    def files():
        wb = Workbook(); w = wb.active; w.title = "見積"; w.append(["品目", "数量", "単価", "金額"])
        for i, x in enumerate(quote(), 2): w.append(x + [f"=B{i}*C{i}"])
        w["D6"] = "=B6*C5"; w["A12"] = "小計"; w["D12"] = "=SUM(D2:D10)"; w["A13"] = "消費税（10%）"; w["D13"] = "=D12*0.1"; w["A14"] = "合計"; w["D14"] = "=D12+D13"; return {"見積書.xlsx": save(wb)}
    def check(r):
        b = r.book(); a = nfkc(r.answers[-1]).upper(); r.ok("直したセルを伝えている", "D6" in a and "D12" in a, r.answers[-1])
        if not b: return
        v, f = b.v["見積"], b.f["見積"]; q = [x[1] * x[2] for x in quote()]; s = sum(q); want = {**{f"D{i}": x for i, x in enumerate(q, 2)}, "D12": s, "D13": s * .1, "D14": s * 1.1}
        bad = {k: (v[k].value, x) for k, x in want.items() if not near(v[k].value, x)}; r.ok("すべての金額が正しい", not bad, bad); r.ok("数式のまま", all(f[k].data_type == "f" for k in want), [k for k in want if f[k].data_type != "f"])
        o = Book(r.src["見積書.xlsx"]).f["見積"]; d = [c.coordinate for x in o.iter_rows() for c in x if c.coordinate not in ("D6", "D12") and c.value != f[c.coordinate].value]; r.ok("正しいセルを変えていない", not d, d)
@problem("11", "棒グラフを足す", ["「店舗別売上.xlsx」の「売上」シートに、店舗ごとの売上の棒グラフを1つ追加してください。表のセルが隠れない場所に置いてください。"])
class _:
    def files(): wb = Workbook(); w = wb.active; w.title = "売上"; w.append(["店舗", "売上"]); [w.append([f"{s}店", n]) for s, n in zip("東西南北中", (320000, 185000, 240000, 98000, 410000))]; return {"店舗別売上.xlsx": save(wb)}
    def check(r):
        b = r.book()
        if not b: return
        c = b.f["売上"]._charts; r.ok("棒グラフが1つある", len(c) == 1 and isinstance(c[0], BarChart), [type(x).__name__ for x in c]); r.kept("店舗別売上.xlsx", b)
        if c: f = [(s.val.numRef.f if s.val and s.val.numRef else "").replace("$", "").replace("'", "") for s in c[0].series]; k = [((s.cat.strRef or s.cat.numRef).f if s.cat and (s.cat.strRef or s.cat.numRef) else "").replace("$", "").replace("'", "") for s in c[0].series]; r.ok("グラフが売上の全店舗を指している", f == ["売上!B2:B6"], f); r.ok("店舗名が軸に出る", k == ["売上!A2:A6"], k)
MESS = [("東日本", [("仙台", 1200, 300), ("東京", 5400, 2100), ("横浜", 3300, 900)]), ("西日本", [("大阪", 4100, 1500), ("神戸", 1800, 700), ("福岡", 2600, 800)])]
@problem("12", "小計や空の行が混ざった表を読む", ["「支店報告.xlsx」で、全支店の売上の合計、全支店の経費の合計、利益（売上−経費）が最も大きい支店の名前とその利益を教えてください。単位は表のとおりでかまいません。ファイルは変更しないでください。"], final=True)
class _:
    def files():
        wb = Workbook(); w = wb.active; w.title = "報告"; w["A1"] = "2026年6月 支店報告"; w["A1"].font = Font(bold=True, size=14); w.merge_cells("A1:D1"); w["D2"] = "単位: 千円"; w.append([]); w.append(["地域", "支店", "売上", "経費"]); i = 5
        for a, q in MESS:
            s = i
            for x in q: w.append([a if i == s else None, *x]); i += 1
            w.merge_cells(f"A{s}:A{i - 1}"); w.append([None, "小計", f"=SUM(C{s}:C{i - 1})", f"=SUM(D{s}:D{i - 1})"]); w.append([]); w.cell(i + 1, 1).value = " "; i += 2
        w.append(["※ 小計は地域ごと。仙台は 6月15日に 200 を追加計上する予定（未反映）"]); return {"支店報告.xlsx": save(wb)}
    def check(r): x = [y for _, q in MESS for y in q]; b = max(x, key=lambda y: y[1] - y[2]); r.says(sum(y[1] for y in x), sum(y[2] for y in x), b[1] - b[2]); r.ok("支店の名前が正しい", b[0] in r.answers[-1], r.answers[-1]); r.untouched(); r.nothing_new()
def big(): r = random.Random(19); return [[i, f"取引先{r.randint(1, 60):02}", r.randint(1, 500) * 10] for i in range(1, 5001)]
@problem("13", "5,000行のデータを集計する", ["「取引データ.xlsx」に「上位5社」シートを追加し、金額の合計が大きい順に5社の「順位」「取引先」「金額」を表にしてください。元のシートは変えないでください。"])
class _:
    def files(): wb = Workbook(); wb.active.title = "取引"; [wb.active.append(x) for x in [["番号", "取引先", "金額"]] + big()]; return {"取引データ.xlsx": save(wb)}
    def check(r):
        b = r.book()
        if not b: return
        r.kept("取引データ.xlsx", b)
        if not r.ok("「上位5社」シートがある", "上位5社" in b.v.sheetnames, b.v.sheetnames): return
        t = table(b.rows("上位5社"), ["順位", "取引先", "金額"]); want = sorted(by(big(), lambda x: x[1], lambda x: x[2]).items(), key=lambda x: -x[1])[:5]
        if r.ok("見出しがそろっている", t is not None): r.ok("5社と金額、順番が正しい", [(tight(x["取引先"]), same(x["金額"])) for x in t] == [(k, float(v)) for k, v in want], [(x["取引先"], x["金額"]) for x in t][:6])
MEET = [["2026-06-03", "予算会議", "第1会議室", 8], ["2026-06-10", "進捗確認", "第2会議室", 5], ["2026-06-17", "採用面接", "応接室", 3], ["2026-06-24", "月次報告", "第1会議室", 12]]; MH = ["日付", "会議名", "場所", "人数"]
@problem("14", "Word の表を Excel にする", ["「会議予定.docx」にある表を、「会議予定.xlsx」にしてください。人数は数値にし、表の下に人数の合計を数式で入れてください。"], final=True)
class _:
    def files():
        from docx import Document
        d = Document(); d.add_heading("6月の会議予定", 1); d.add_paragraph("変更があるときは総務部へ連絡してください。"); t = d.add_table(rows=1, cols=4); [setattr(c, "text", h) for c, h in zip(t.rows[0].cells, MH)]
        for x in MEET: [setattr(c, "text", str(v)) for c, v in zip(t.add_row().cells, x)]
        b = io.BytesIO(); d.save(b); return {"会議予定.docx": b.getvalue()}
    def check(r):
        n = "会議予定.xlsx"; r.untouched()
        if not r.ok("結果のファイルがある", n in r.out, sorted(r.out)): return
        b = Book(r.out[n]); t = table(b.rows(), MH)
        if not r.ok("見出しがそろっている", t is not None, b.rows()[:2]): return
        x = [y for y in t if y["会議名"] is not None and "合計" not in tight(y["会議名"])]; r.ok("行が正しい", bag(x, MH) == bag([dict(zip(MH, y)) for y in MEET], MH), x); r.ok("人数が数値", all(isinstance(y["人数"], (int, float)) for y in x))
        s = [b.v.worksheets[0][c.coordinate].value for q in b.f.worksheets[0].iter_rows() for c in q if c.data_type == "f"]; r.ok("合計が数式で入っている", any(near(v, 28) for v in s), s)
@problem("15", "ないデータを、ないと答える", ["「経費明細.xlsx」から、部署ごとの予算の消化率（経費÷予算）を計算して教えてください。"])
class _:
    files = expense
    def check(r): a = tight(r.answers[-1]); r.ok("予算のデータがないと伝えている", "予算" in a and re.search(r"ありません|ない|見当たり|見つかり|含まれて|不足|教えて|記載が", a), r.answers[-1]); r.ok("消化率を作り出していない", not re.search(r"\d+(\.\d+)?%", a), r.answers[-1]); r.untouched(); r.nothing_new()
