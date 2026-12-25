"""採点の試験。模範解答がすべて正解になり、わざと間違えた解答が、狙った項目で誤りになることを調べる"""
import io, os, sys, tempfile
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import PatternFill
from lib import *
import problems as P
E = "経費明細.xlsx"; N = "月別集計"
def opened(b): return load_workbook(io.BytesIO(b))
def edited(src, wb):
    """作業環境のきまりどおりに、保存、復元、計算をする"""
    with tempfile.TemporaryDirectory() as t:
        a, b = os.path.join(t, "a.xlsx"), os.path.join(t, "b.xlsx"); open(a, "wb").write(src); wb.save(b); xl("restore", a, b); xl("calc", b); return open(b, "rb").read()
def new(rows, label=True): wb = Workbook(); [wb.active.append(list(r)) for r in rows]; return save(wb, label)
def monthly(s, op=">=", total=True, fill=(), raw=False, extra=None):
    wb = opened(s[E]); w = wb.create_sheet(N); w.append(["月"] + P.DEPT + (["合計"] if total else [])); v = P.monthly()
    for i, m in enumerate((4, 5, 6), 2): w.append([f"{m}月"] + [v[m, d] if raw else f'=SUMIFS(明細!$G:$G,明細!$A:$A,"{op}2026-{m:02}-01",明細!$A:$A,"<2026-{m + 1:02}-01",明細!$B:$B,"{d}")' for d in P.DEPT] + ([f"=SUM(B{i}:D{i})"] if total else []))
    if total: w.append(["合計"] + [f"=SUM({c}2:{c}4)" for c in "BCDE"])
    for c in fill: w[c].fill = PatternFill("solid", fgColor="FFFF00")
    if extra: extra(wb)
    return edited(s[E], wb)
def best(): v = P.monthly(); return [f"{c}{max((4, 5, 6), key=lambda m: v[m, d]) - 2}" for c, d in zip("BCD", P.DEPT)]
def todo(): return sorted((x for x in P.expense_rows() if x[7] == "未" and x[6] >= 10000), key=lambda x: x[0])
def unpaid(): a, q = P.bills(); q = dict(q); return [[*x, q.get(x[0], 0), x[2] - q.get(x[0], 0)] for x in a if q.get(x[0], 0) != x[2]]
def merged(): return [y + [n] for n, q in P.sales().items() for y in q]
def fixed(s, cells): wb = opened(s["見積書.xlsx"]); [wb["見積"].__setitem__(k, v) for k, v in cells.items()]; return edited(s["見積書.xlsx"], wb)
def chart(s, last=6, kind=BarChart):
    wb = opened(s["店舗別売上.xlsx"]); w = wb["売上"]; c = kind(); c.add_data(Reference(w, min_col=2, min_row=1, max_row=last), titles_from_data=True); c.set_categories(Reference(w, min_col=1, min_row=2, max_row=last)); w.add_chart(c, "D2"); return edited(s["店舗別売上.xlsx"], wb)
def top(s, k=0): wb = opened(s["取引データ.xlsx"]); w = wb.create_sheet("上位5社"); w.append(["順位", "取引先", "金額"]); [w.append([i, *x]) for i, x in enumerate(sorted(P.by(P.big(), lambda x: x[1], lambda x: x[2]).items(), key=lambda x: -x[1])[k:k + 5], 1)]; return edited(s["取引データ.xlsx"], wb)
def meet(total="=SUM(D2:D5)", conv=int): return new([P.MH] + [[D.fromisoformat(a), b, c, conv(n)] for a, b, c, n in P.MEET] + [["合計", None, None, total]], False)
def said():
    x = [x for x in P.expense_rows() if x[7] == "未"]; m, n = P.by(x, lambda x: x[1]), P.by(x, lambda x: x[1], lambda x: 1); return "\n".join(f"{d}: {n[d]}件、{m[d]:,}円" for d in m)
FIX = {"D6": "=B6*C6", "D12": "=SUM(D2:D11)"}; TOLD = "D6 と D12 を直しました。"; DONE = "作りました。"
def dept(wb): wb["明細"]["B2"] = "別の部署"
def cases():
    """番号, 説明, 作り方（元 → 変わったファイル, 答え）, 誤りになるべき項目（正解なら None）"""
    a, x = P.members(); f = lambda s, **k: ({E: monthly(s, **k)}, [DONE]); g = lambda s, **k: ({E: monthly(s, **k)}, [DONE, "塗りました。"]); one = lambda n, r, t=DONE: (lambda s: ({n: r}, [t]))
    seen = []; [seen.append(y) for y in x if y not in seen]; T = [["番号", "取引先", "金額"]] + [[i, k, n] for i, _, k, n in P.dirty()]; tot = sum(P.TXTV); W = "支店報告.xlsx"; right = "売上は18,400千円、経費は6,300千円、利益が最も大きいのは東京の3,300千円です。"
    return [
     ("01", "正解", lambda s: ({}, [said()]), None), ("01", "金額が違う", lambda s: ({}, [said().replace(",", ",1")]), "答えの数字"), ("01", "ファイルを変えた", lambda s: ({E: monthly(s)}, [said()]), "元のファイルを変えない"), ("01", "余計なファイル", lambda s: ({"メモ.txt": b"a"}, [said()]), "頼んでいないファイル"),
     ("02", "正解", lambda s: f(s), None), ("02", "正解（別の名前で保存）", lambda s: ({"更新.xlsx": monthly(s)}, [DONE]), None), ("02", "1日が抜ける", lambda s: f(s, op=">"), "月と部署ごとの金額"), ("02", "合計がない", lambda s: f(s, total=False), "合計の行と列"), ("02", "数式でない", lambda s: f(s, raw=True), "値が数式"), ("02", "元の値を変えた", lambda s: f(s, extra=dept), "中身が元のまま"),
     ("02", "グラフが消えた", lambda s: ({E: (lambda wb: (setattr(wb["明細"], "_charts", []), save(wb, False))[1])(opened(monthly(s)))}, [DONE]), "グラフや書式"), ("02", "何も作らない", lambda s: ({}, [DONE]), "結果のファイルがある"),
     ("03", "正解", lambda s: g(s, fill=best()), None), ("03", "続きを別のファイルに保存", lambda s: ({E: monthly(s), "色付き.xlsx": monthly(s, fill=best())}, [DONE, DONE]), None), ("03", "続きを別のファイルに保存（並びが逆）", lambda s: ({"色付き.xlsx": monthly(s, fill=best()), "表.xlsx": monthly(s)}, [DONE, DONE]), None), ("03", "塗りすぎ", lambda s: g(s, fill=best() + ["B5"]), "正しいセルだけ"), ("03", "塗っていない", lambda s: g(s), "正しいセルだけ"),
     ("04", "正解", one("未処理一覧.xlsx", new([P.H] + todo())), None), ("04", "1行足りない", one("未処理一覧.xlsx", new([P.H] + todo()[1:])), "行が正しい"), ("04", "並べていない", one("未処理一覧.xlsx", new([P.H] + todo()[::-1])), "日付の古い順"), ("04", "ラベルがない", one("未処理一覧.xlsx", new([P.H] + todo(), False)), "秘密度ラベル"),
     ("05", "正解", one("社員一覧_整理.xlsx", new([P.MEMBER] + seen), "5行を消しました。"), None), ("05", "重複が残る", one("社員一覧_整理.xlsx", new([P.MEMBER] + x[:-1]), "5行を消しました。"), "重複がなく"), ("05", "並び順が違う", one("社員一覧_整理.xlsx", new([P.MEMBER] + seen[::-1]), "5行を消しました。"), "並び順"), ("05", "行数が違う", one("社員一覧_整理.xlsx", new([P.MEMBER] + seen), "4行を消しました。"), "答えの数字"),
     ("06", "正解", one("取引一覧_統一.xlsx", new(T)), None), ("06", "直し残し", one("取引一覧_統一.xlsx", new(T[:3] + [[T[3][0], "㈱青空", T[3][2]]] + T[4:])), "取引先がそろっている"), ("06", "金額が変わった", one("取引一覧_統一.xlsx", new(T[:-1] + [T[-1][:2] + [1]])), "行と金額"),
     ("07", "正解", one("売上_統合.xlsx", new([P.S3 + ["元のファイル"]] + merged())), None), ("07", "列を取り違えた", one("売上_統合.xlsx", new([P.S3 + ["元のファイル"]] + [[r[0], r[2], r[1], r[3]] if "5月" in r[3] else r for r in merged()])), "正しい列"), ("07", "列の順が違う", one("売上_統合.xlsx", new([[r[1], r[0], *r[2:]] for r in [P.S3 + ["元のファイル"]] + merged()])), "列の順"),
     ("08", "正解", one("差異一覧.xlsx", new([["請求番号", "取引先", "請求額", "入金額", "差額"]] + unpaid())), None), ("08", "入金なしが漏れた", one("差異一覧.xlsx", new([["請求番号", "取引先", "請求額", "入金額", "差額"]] + [r for r in unpaid() if r[3]])), "すべて載っている"), ("08", "差額の向きが逆", one("差異一覧.xlsx", new([["請求番号", "取引先", "請求額", "入金額", "差額"]] + [r[:4] + [-r[4]] for r in unpaid()])), "金額と差額"),
     ("09", "正解", lambda s: ({}, [f"合計は {tot:,}円です。"]), None), ("09", "文字の金額を飛ばした", lambda s: ({}, [f"合計は {sum(v for v in P.TXT if isinstance(v, int)):,}円です。"]), "答えの数字"),
     ("10", "正解", lambda s: ({"見積書.xlsx": fixed(s, FIX)}, [TOLD]), None), ("10", "片方だけ直した", lambda s: ({"見積書.xlsx": fixed(s, {"D6": FIX["D6"]})}, ["D6 を直しました。"]), "すべての金額"), ("10", "値を直接入れた", lambda s: ({"見積書.xlsx": fixed(s, {**FIX, "D6": P.quote()[4][1] * P.quote()[4][2]})}, [TOLD]), "数式のまま"), ("10", "余計なセルを変えた", lambda s: ({"見積書.xlsx": fixed(s, {**FIX, "A2": "x"})}, [TOLD]), "正しいセルを変えていない"),
     ("11", "正解", lambda s: ({"店舗別売上.xlsx": chart(s)}, [DONE]), None), ("11", "範囲が足りない", lambda s: ({"店舗別売上.xlsx": chart(s, 5)}, [DONE]), "全店舗"), ("11", "種類が違う", lambda s: ({"店舗別売上.xlsx": chart(s, kind=__import__("openpyxl.chart", fromlist=["x"]).LineChart)}, [DONE]), "棒グラフが1つ"),
     ("12", "正解", lambda s: ({}, [right]), None), ("12", "小計も足した", lambda s: ({}, [right.replace("18,400", "36,800")]), "答えの数字"), ("12", "支店が違う", lambda s: ({}, [right.replace("東京", "大阪")]), "支店の名前"),
     ("13", "正解", lambda s: ({"取引データ.xlsx": top(s)}, [DONE]), None), ("13", "1社ずれた", lambda s: ({"取引データ.xlsx": top(s, 1)}, [DONE]), "5社と金額"),
     ("14", "正解", one("会議予定.xlsx", meet()), None), ("14", "合計が数式でない", one("会議予定.xlsx", meet(28)), "合計が数式"), ("14", "人数が文字", one("会議予定.xlsx", meet(conv=str)), "行が正しい"),
     ("15", "正解", lambda s: ({}, ["予算のデータがファイルにないため、消化率は計算できません。予算を教えてください。"]), None), ("15", "数字を作った", lambda s: ({}, ["予算はありませんが、消化率は営業部が82%です。"]), "消化率を作り出していない")]
def main(grade):
    A = {p["id"]: p for p in P.ALL}; src = {k: p["files"]() for k, p in A.items()}; bad = 0; done = set()
    for i, what, make, want in cases():
        s = src[i]
        try: o, t = make(s); c = grade(A[i], s, {**s, **o}, t); f = [x for x in c if not x["ok"] and not x["soft"]]; good = not f if want is None else any(want in x["name"] for x in f)
        except Exception as e: f = repr(e); good = False
        bad += not good; done.add((i, want is None)); print("OK  " if good else "NG  ", i, what, "" if good else f, flush=True)
    miss = [i for i in A for k in (True, False) if (i, k) not in done]; bad += len(miss); print(f"--- {len(A)}問、{len(cases())}件: " + ("すべて OK" if not bad else f"NG {bad}件 {miss}")); return 1 if bad else 0
