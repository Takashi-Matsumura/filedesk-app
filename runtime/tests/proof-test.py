"""窓口（desk.py）が、xl の記録から「確かめたこと」と注意を正しく出すか。作業環境のイメージの中で動かす。AI もサーバーも使わない"""
import os, shutil, subprocess, time
from openpyxl import Workbook, load_workbook
os.environ["OPENCODE_PASSWORD"] = "x"; os.chdir("/work"); subprocess.run(["git", "init", "-q"]); subprocess.run(["git", "config", "user.name", "t"]); subprocess.run(["git", "config", "user.email", "t@t"])
D = {}; exec(open("/opt/qwen/desk.py").read().split("\nclass H(")[0], D); bad = 0
def ok(n, c, x=""):
    global bad; bad += not c; print("OK  " if c else "NG  ", n, "" if c else x)
def sheet(p, rows):
    wb = Workbook(); [wb.active.append(r) for r in rows]; wb.save(p)
def xl(*a): r = subprocess.run(["xl", *a], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def turn(f):
    """依頼1回分。f が AI の代わりに作業する。（確かめたこと、注意）を返す"""
    b = D["marks"](); n = len(D["records"]()); f(); D["finish"](b); t = D["proof"](b, n); return {x["name"]: x["checks"] for x in D["files"]() if "checks" in x}, "\n".join(t)
sheet("明細.xlsx", [["部署", "金額"], ["営業部", 100], [None, 5], ["開発部", 20]]); sheet("東京.xlsx", [["品", "数"], ["ペン", 1]]); sheet("大阪.xlsx", [["品", "数"], ["紙", 2], ["紐", "３"]])
subprocess.run("git add -A && git commit -qm x", shell=True)
c, t = turn(lambda: xl("sum", "明細.xlsx", "計.xlsx", "rows=部署", "value=金額")); ok("集計を検算済みとし、抜けた行を知らせる", c == {"計.xlsx": ["sum"]} and "「計.xlsx」" in t and "「部署」が空のため、入っていない行: A3" in t, (c, t))
c, t = turn(lambda: xl("sum", "明細.xlsx", "/tmp/r.xlsx", "rows=部署", "value=金額") and shutil.move("/tmp/r.xlsx", "移動.xlsx")); ok("別の場所に作って移しても、検算済みとする", c.get("移動.xlsx") == ["sum"] and "A3" in t, (c, t))
c, t = turn(lambda: xl("stack", "全.xlsx", "東京.xlsx", "大阪.xlsx", "add=支店")); ok("結合を照合済みとし、AI 向けの直し方は省く", c.get("全.xlsx") == ["stack"] and "文字で入った数値" in t and "xl " not in t, (c, t))
c, t = turn(lambda: (xl("tidy", "大阪.xlsx", "直.xlsx", "数=数値"), xl("sum", "直.xlsx", "直.xlsx", "rows=品", "value=数"))); ok("続けて使えば、両方を出す", c.get("直.xlsx") == ["sum", "tidy"], (c, t))
def edit(p):
    w = load_workbook(p); w.active["B2"] = 999; w.save(p)
c, t = turn(lambda: (xl("sum", "明細.xlsx", "書換.xlsx", "rows=部署", "value=金額"), edit("書換.xlsx"))); ok("あとで AI が書き換えたら検算済みにせず、注意は残す", c.get("書換.xlsx") == [] and "A3" in t, (c, t))
c, t = turn(lambda: (sheet("/tmp/a.xlsx", [["品", "数"], ["ペン", 9]]), xl("stack", "偽.xlsx", "/tmp/a.xlsx", "東京.xlsx"))); ok("AI が作ったファイルを元にしたら、照合済みにしない", c.get("偽.xlsx") == [], (c, t))
c, t = turn(lambda: sheet("自作.xlsx", [["a"], ["=1+1"]])); ok("AI が自分で作ったものは、検算なし", c.get("自作.xlsx") == [] and t == "", (c, t))
ok("前の依頼の印は残り、注意はくり返さない", c.get("計.xlsx") == ["sum"], c)
from openpyxl.styles import Font, PatternFill
def change(p, f): w = load_workbook(p); f(w[w.sheetnames[-1]], w); w.save(p)
def paint(s, w): s["A2"].fill = PatternFill("solid", fgColor="FFFF00"); s["A2"].font = Font(bold=True); s.column_dimensions["A"].width = 30
def fresh(n, f=None): return turn(lambda: (xl("sum", "明細.xlsx", n, "rows=部署", "value=金額"), f and change(n, f)))
c, t = fresh("色1.xlsx", paint); ok("同じ依頼で色だけ変えても、検算済みのまま。注意も残る", c.get("色1.xlsx") == ["sum"] and "A3" in t, (c, t))
fresh("色2.xlsx"); c, t = turn(lambda: change("色2.xlsx", paint)); ok("次の依頼で色だけ変えても、検算済みのまま。注意はくり返さない", c.get("色2.xlsx") == ["sum"] and t == "", (c, t))
c, t = turn(lambda: change("色2.xlsx", lambda s, w: setattr(s["A3"], "fill", PatternFill("solid", fgColor="FF0000")))); ok("さらに色を変えても、検算済みのまま", c.get("色2.xlsx") == ["sum"], (c, t))
def put(s, k, v): s[k] = v
for i, (what, f) in enumerate((("数式を値にする", lambda s, w: put(s, "B2", 100)), ("表示の形を変える", lambda s, w: setattr(s["B2"], "number_format", "#,##0,")), ("元の表の値を変える", lambda s, w: put(w.worksheets[0], "B2", 7)), ("行を隠す", lambda s, w: setattr(s.row_dimensions[2], "hidden", True)), ("列を隠す", lambda s, w: setattr(s.column_dimensions["B"], "hidden", True)), ("文字を変える", lambda s, w: put(s, "A2", "総務部")))):
    c, t = fresh(f"変{i}.xlsx", f); ok(f"{what}と、検算済みにしない", c.get(f"変{i}.xlsx") == [], (c, t))
for q, n in (({"tool": "shell", "state": {"input": {"command": "ls -F /work"}}}, "ファイルの一覧の確認"), ({"tool": "shell", "state": {"input": {"command": "python3 /tmp/a.py"}}}, "作業用プログラムの実行"), ({"tool": "execute", "state": {"input": {"code": "import openpyxl"}}}, "作業用プログラムの実行"), ({"tool": "write", "state": {"input": {"path": "/tmp/a.py", "content": "x"}}}, "作業用プログラムの作成"), ({"tool": "write", "state": {"input": {"path": "/work/a.csv"}}}, "ファイルの作成"), ({"tool": "shell", "state": {"input": {"command": "cd /work && xl info a.xlsx"}, "status": "error"}}, "Excel の中身の確認（失敗）"), ({"tool": "shell"}, "処理の実行")): ok(f"操作の名前: {n}", D["did"](q) == n, D["did"](q))
time.sleep(.01); edit("計.xlsx"); ok("依頼のあとで中身が変わったら、印を出さない", "計.xlsx" not in {x["name"] for x in D["files"]() if "checks" in x})
open("/tmp/.xl-log", "a").write("壊れた行\n{}\n[1]\n"); c, t = turn(lambda: xl("sum", "明細.xlsx", "後.xlsx", "rows=部署", "value=金額")); ok("記録が壊れていても動く", c.get("後.xlsx") == ["sum"], (c, t))
ok("渡されたままのファイルには、印を付けない", not any(n in c for n in ("明細.xlsx", "東京.xlsx", "大阪.xlsx")), c)
print("すべて OK" if not bad else f"NG {bad}件"); raise SystemExit(bool(bad))
