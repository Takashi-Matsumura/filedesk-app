"""Web アプリの試験。./run.sh start と ./run.sh web のあと、openpyxl のある python3 で動かす。実際の利用者がいないときに行う"""
import concurrent.futures as cf, http.client, io, json, os, pathlib, subprocess, sys, time, urllib.parse, zipfile
from openpyxl import Workbook, load_workbook
from where import ours
bad = 0; G = ["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"]
def ok(n, c, x=""):
    global bad; bad += not c; print("OK  " if c else "NG  ", n, "" if c else str(x)[:500], flush=True)
class C:
    def __init__(s, sid=None): s.sid = sid
    def r(s, m, p, b=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", 8120, timeout=90); H = {"X-App": "1", **({"Cookie": "sid=" + s.sid} if s.sid else {}), **{k.replace("_", "-"): v for k, v in h.items()}}
        c.request(m, p, json.dumps(b) if isinstance(b, dict) else b, {k: v for k, v in H.items() if v is not None}); r = c.getresponse(); d = r.read(); s.h = r.headers; ck = r.getheader("Set-Cookie") or ""
        if "sid=" in ck and p == "/api/start": s.sid = ck.split("sid=")[1].split(";")[0]; s.ck = ck
        c.close()
        try: return r.status, json.loads(d)
        except ValueError: return r.status, d
    def put(s, n, b): return s.r("PUT", "/api/files/" + urllib.parse.quote(n, safe=""), b)
    def get(s, n, q=""): return s.r("GET", "/api/files/" + urllib.parse.quote(n, safe="") + q)
    def state(s): return s.r("GET", "/api/state")[1]
    def start(s):
        assert s.r("POST", "/api/start")[0] == 200
        for _ in range(50):
            if s.state().get("ready"): return s
            time.sleep(.2)
    def ask(s, t, wait=240):
        x = s.r("POST", "/api/ask", {"text": t}); e = time.time() + wait
        while s.state()["job"]["state"] == "busy" and time.time() < e: time.sleep(1)
        return x, s.state()["job"]["messages"][-1]["text"]
def book(lab=None, rows=(("品名", "状態", "金額"), ("机", "済", 1000), ("椅子", "未", 2500), ("棚", "未", 4000))):
    w = Workbook(); [w.active.append(r) for r in rows]; b = io.BytesIO(); w.save(b)
    if lab is None: return b.getvalue()
    from openpyxl.packaging.custom import StringProperty as P
    for k, v in (("Enabled", "true"), ("Name", ("一般", "機密")[lab])): w.custom_doc_props.append(P(name=f"MSIP_Label_{G[lab]}_{k}", value=v))
    b = io.BytesIO(); w.save(b); return b.getvalue()
def lab(b): z = zipfile.ZipFile(io.BytesIO(b)); return [i for i in range(2) if "docProps/custom.xml" in z.namelist() and G[i] in z.read("docProps/custom.xml").decode()]
def inn(c, cmd):
    """確認のため、作業環境の中で直接操作する（エージェントが勝手なことをした場合の代わり）"""
    for i in subprocess.run(["docker", "ps", "-q", "-f", "label=qwen.role=work"], capture_output=True, text=True).stdout.split():
        if subprocess.run(["docker", "exec", i, "test", "-e", "/work/" + c.mark], capture_output=True).returncode == 0: return subprocess.run(["docker", "exec", "-i", i, "bash", "-c", "cd /work; " + cmd], capture_output=True, text=True)
a, b, c = [C().start() for _ in range(3)]
try:
    print("--- 入口"); X = C()
    ok("Cookie の設定", "HttpOnly" in a.ck and "SameSite=Strict" in a.ck)
    ok("始めていない人は使えない", all(X.r(m, p, d)[0] == 401 for m, p, d in (("GET", "/api/state", None), ("GET", "/api/files/a.xlsx", None), ("POST", "/api/ask", {"text": "x"}), ("POST", "/api/end", {}))) and C("0" * 64).r("GET", "/api/state")[0] == 401)
    ok("ほかのサイトからの操作を断る", a.r("POST", "/api/end", {}, X_App=None)[0] == 403 and a.r("POST", "/api/end", {}, Origin="https://example.com")[0] == 403 and a.r("GET", "/api/state", Host="example.com")[0] == 403)
    ok("管理役や OpenCode へは届かない", all(a.r("GET", p)[0] == 404 for p in ("/workspaces", "/api/session", "/api/pty", "/api/../state", "/static/../app.py", "/app.py")))
    print("--- 渡す"); a.mark = "備品.xlsx"; c.mark = "一般.xlsx"
    ok("Excel を渡す", a.put("備品.xlsx", book(0)) == (200, {"ok": True, "label": "一般"})); ok("同じ名前は断る", a.put("備品.xlsx", book())[0] == 409); ok("使えない種類を断る", a.put("x.exe", b"MZ")[0] == 415 and a.put("x", b"a")[0] == 415)
    ok("使えない名前を断る", all(a.put(n, b"a")[0] in (400, 415) for n in ("../x.csv", ".git/x.csv", ".x.csv", "a\\b.csv", "a\nb.csv", "あ" * 130 + ".csv")))
    ok("暗号化や壊れたファイルを断る", a.put("暗号.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 900)[0] == 415); ok("大きすぎるファイルを断る", a.r("PUT", "/api/files/big.csv", None, Content_Length=str(21 << 20))[0] == 413)
    pv = lambda s, n: s.r("GET", "/api/preview/" + urllib.parse.quote(n, safe="")); s, d = pv(a, "備品.xlsx"); ok("プレビューで中身が見える", s == 200 and [c["t"] for c in d["sheets"][0]["rows"][1]] == ["机", "済", "1000"], (s, d))
    g = lambda s, n: s.r("GET", "/api/pictures/" + urllib.parse.quote(n, safe="")); ok("グラフの受付も本人だけで、グラフがなければ空", g(a, "備品.xlsx") == (200, {"pictures": [], "more": False}) and g(b, "備品.xlsx")[0] == 404 and g(X, "備品.xlsx")[0] == 401 and g(a, "a.csv")[0] == 415)
    ok("プレビューも本人だけ", pv(b, "備品.xlsx")[0] == 404 and pv(X, "備品.xlsx")[0] == 401 and pv(a, "../desk.py")[0] in (400, 404, 415) and pv(a, "x.sh")[0] == 415)
    ok("ほかの人のファイルは見えない", [f["name"] for f in b.state()["files"]] == [] and b.get("備品.xlsx")[0] == 404)
    print("--- 依頼と受け取り（3人同時）"); b.put("長い.csv", b"a\n1\n"); c.put("一般.xlsx", book(0)); c.put("機密.xlsx", book(1))
    def ja(): return a.ask("「備品.xlsx」から、状態が「未」の行だけを抜き出して「未一覧.xlsx」を作ってください。最後に金額の合計を数式で入れてください。")
    def jb():
        b.r("POST", "/api/ask", {"text": "1から300までの数字を、1つずつ日本語の説明を付けて書いてください。"}); time.sleep(4); x = b.r("POST", "/api/ask", {"text": "x"})[0], b.put("y.csv", b"1")[0]; b.r("POST", "/api/stop", {}); time.sleep(3); return x, b.state()["job"]
    def jc(): return c.ask("「一般.xlsx」と「機密.xlsx」の表を縦につなげて「合算.xlsx」を作ってください。")
    with cf.ThreadPoolExecutor(3) as e: ra, rb, rc = [f.result() for f in [e.submit(x) for x in (ja, jb, jc)]]
    s, d = a.get("未一覧.xlsx"); ok("結果を受け取る", s == 200, (s, d, ra))
    if s == 200:
        v = [[x.value for x in r] for r in load_workbook(io.BytesIO(d), data_only=True).active.iter_rows()]; ok("中身が正しい", ["椅子", "未", 2500] in [r[:3] for r in v] and ["棚", "未", 4000] in [r[:3] for r in v] and any(6500 in r for r in v) and not any("机" in r for r in v), v); ok("元と同じラベルが付く", lab(d) == [0], lab(d)); ok("更新日時が正しい", b"+00:00Z" not in zipfile.ZipFile(io.BytesIO(d)).read("docProps/core.xml"))
    m = [x for x in a.state()["job"]["messages"] if x["who"] == "user"][-1]; ok("できたファイルの名前が分かる", m.get("files") == ["未一覧.xlsx"], m)
    ok("元のファイルは変わらない", [f["status"] for f in a.state()["files"] if f["name"] == "備品.xlsx"] == ["元のまま"]); ok("作業中の依頼と追加を断る", rb[0] == (409, 409), rb); ok("中断できる", rb[1]["state"] == "idle" and "中断" in rb[1]["messages"][-1]["text"], rb[1])
    x = b.ask("「長い.csv」の1行目の文字だけを答えてください。", 60); ok("中断のあとも続けられる", x[0][0] == 200 and "a" in x[1], x)
    print("--- 秘密度ラベル"); s, d = c.get("合算.xlsx"); ok("ラベルが違うときは、選ぶまで渡さない", s == 409 and d.get("need") == "pick" and len(d["choices"]) == 2, (s, d, rc))
    if s == 409: c.r("POST", "/api/pick", {"name": "合算.xlsx", "source": "機密.xlsx"}); s, d = c.get("合算.xlsx"); ok("選んだラベルで受け取る", s == 200 and lab(d) == [1], (s, d if s != 200 else lab(d)))
    inn(a, "cp 備品.xlsx 外した.xlsx; python3 - <<'P'\nimport openpyxl\nw=openpyxl.load_workbook('備品.xlsx')\nfor n in list(w.custom_doc_props.names): del w.custom_doc_props[n]\nw.save('備品.xlsx')\nP\necho 1 > 一覧.csv; ln -s /etc/passwd p.txt; mkdir d; mkfifo f.csv; echo x > x.sh; truncate -s 30M big.csv")
    s, d = a.get("備品.xlsx"); ok("外されたラベルを付け直す", s == 200 and lab(d) == [0], (s, d)); inn(c, "cp 一般.xlsx t.xlsx; cp 機密.xlsx 一般.xlsx"); ok("差し替えられたラベルでは渡さない", c.get("一般.xlsx")[0] == 409)
    s, d = a.get("一覧.csv"); ok("ラベルを付けられない種類は、確かめてから渡す", s == 409 and d.get("need") == "confirm" and a.get("一覧.csv", "?ok=1") == (200, 1) or a.get("一覧.csv", "?ok=1")[0] == 200 and s == 409, (s, d))
    n = [f["name"] for f in a.state()["files"]]; ok("リンクや特殊なファイルは出さない", "p.txt" not in n and "f.csv" not in n and all(a.get(x)[0] in (404, 413, 415) for x in ("p.txt", "f.csv", "x.sh", "big.csv", "d")), n)
    print("--- 消す、差し替える、続ける"); d = C().start()
    try:
        U = lambda n: "/api/files/" + urllib.parse.quote(n, safe=""); row = lambda n: next((f for f in d.state()["files"] if f["name"] == n), None); d.mark = "表.xlsx"; new = book(rows=(("品名", "状態", "金額"), ("机", "済", 7)))
        d.put("表.xlsx", book()); d.put("[ab].csv", b"1\n"); d.put("a.csv", b"2\n"); ok("差し替え", d.r("PUT", U("表.xlsx") + "?replace=1", new)[0] == 200 and d.get("表.xlsx")[1] == new and row("表.xlsx")["status"] == "元のまま", row("表.xlsx")); ok("ないファイルは差し替えられない", d.r("PUT", U("ない.csv") + "?replace=1", b"1")[0] == 404)
        ok("消すのは指定した1つだけ", d.r("DELETE", U("[ab].csv"))[0] == 200 and not row("[ab].csv") and row("a.csv")["status"] == "元のまま", d.state()["files"]); ok("ほかの人や、ほかのサイトからは消せない", b.r("DELETE", U("表.xlsx"))[0] == 404 and X.r("DELETE", U("表.xlsx"))[0] == 401 and d.r("DELETE", U("表.xlsx"), X_App=None)[0] == 403 and bool(row("表.xlsx"))); ok("消したあと、同じ名前で渡せる", d.r("DELETE", U("a.csv"))[0] == 200 and d.put("a.csv", b"3\n")[0] == 200 and d.get("a.csv")[0] == 200)
        inn(d, "python3 -c \"import openpyxl; w=openpyxl.load_workbook('表.xlsx'); w.active['C2']=8; w.save('表.xlsx'); w.save('結果.xlsx')\""); q = pv(d, "表.xlsx")[1]; z = pv(d, "結果.xlsx")[1]; m = lambda x: [c.get("o") for r in x["sheets"][0]["rows"] for c in r if c.get("m")]; ok("変わったセルが分かる", q["base"] == z["base"] == "表.xlsx" and m(q) == m(z) == ["7"] and q["sheets"][0]["changed"] == 1, (q, z))
        ok("渡したときの中身に戻す", row("表.xlsx")["status"] == "変更" and b.r("POST", "/api/revert", {"name": "表.xlsx"})[0] == 404 and X.r("POST", "/api/revert", {"name": "表.xlsx"})[0] == 401 and d.r("POST", "/api/revert", {"name": "表.xlsx"})[0] == 200 and row("表.xlsx")["status"] == "元のまま" and d.get("表.xlsx")[1] == new, row("表.xlsx")); ok("渡していないファイルや、使えない名前は戻せない", d.r("POST", "/api/revert", {"name": "結果.xlsx"})[0] == 404 and d.r("POST", "/api/revert", {"name": "../x.csv"})[0] == 400 and d.r("POST", "/api/revert", {})[0] == 400)
        ok("受け取ったかどうかが分かる", row("結果.xlsx")["got"] is False and d.get("結果.xlsx")[0] == 200 and row("結果.xlsx")["got"] is True); time.sleep(1); inn(d, "cp 表.xlsx 結果.xlsx; touch 結果.xlsx"); ok("受け取ったあとで変わると、受け取り前に戻る", row("結果.xlsx")["got"] is False)
        time.sleep(3); x = d.state()["left"]; ok("続けると、残り時間が戻る", d.r("POST", "/api/stay", {})[0] == 200 and d.state()["left"] > x and X.r("POST", "/api/stay", {})[0] == 401, x)
        d.put("密.xlsx", book(1)); d.ask("はい", 60); ok("依頼に使ったあとは、ラベルの違うものに差し替えられない", d.r("PUT", U("密.xlsx") + "?replace=1", book())[0] == 409 and d.r("PUT", U("密.xlsx") + "?replace=1", book(1))[0] == 200)
        ok("消したファイルのラベルも、結果に付く", d.r("DELETE", U("密.xlsx"))[0] == 200 and d.put("密.xlsx", book())[0] == 409 and d.get("結果.xlsx")[0] == 200 and lab(d.get("結果.xlsx")[1]) == [1], row("結果.xlsx"))
    finally: d.r("POST", "/api/end", {})
    print("--- 終わり"); t = a.sid; a.r("POST", "/api/end", {}); ok("終わると使えない", C(t).r("GET", "/api/state")[0] == 401 and c.state()["ready"])
finally: [x.r("POST", "/api/end", {}) for x in (a, b, c)]
left = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split(); ok("作業環境が残らない", set(ours(left)) == {"qw-manager", "qw-web"}, left)
print("--- 結果: " + ("すべて OK" if not bad else f"NG {bad}件")); sys.exit(bool(bad))
