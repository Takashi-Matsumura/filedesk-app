#!/usr/bin/env python3
"""検証問題を、画面と同じ受付を通して AI に解かせ、自動で採点する。開発用で、アプリ本体と本番のイメージには入らない。
  python3 bench/run.py                       15問のうち、最後の確認用を除く12問を1回ずつ
  python3 bench/run.py --times 3 --final     すべての問題を3回ずつ
  python3 bench/run.py --only 02,05          選んだ問題だけ
  python3 bench/run.py --selftest            採点が正しいかを調べる（AI は使わない）
先にアプリを動かしておく。npm run dev の画面を使うときは --url http://127.0.0.1:3000 を付ける。openpyxl などの追加は要らない"""
import argparse, datetime, http.client, io, json, pathlib, re, statistics, subprocess, sys, tarfile, time, unicodedata, urllib.parse
HERE = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "runtime/tests"))
import where  # noqa: F401  DOCKER_HOST を決める
IMAGE = "qwen-workspace:dev"; ASK_LIMIT = 45 * 60   # アプリの上限（40分）より長く待つ
BOOT = "import io,runpy,sys,tarfile; tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read())).extractall('/tmp/b',filter='data'); sys.argv=['/tmp/b/box.py']+sys.argv[1:]; o=sys.stdout; sys.stdout=sys.stderr; c=0\ntry: runpy.run_path('/tmp/b/box.py',run_name='__main__')\nexcept SystemExit as e: c=e.code or 0\nt=tarfile.open(fileobj=o.buffer,mode='w|'); t.add('/tmp/b/back','.'); t.close(); o.flush(); sys.exit(c)"
def box(cmd, files=None, show=False):
    """作業環境と同じイメージの、ネットワークのないコンテナで動かす。Colima では Mac のフォルダが見えないので、標準入出力で受け渡す"""
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for n, d in {**{f.name: f.read_bytes() for f in HERE.glob("*.py")}, **(files or {})}.items(): i = tarfile.TarInfo(n); i.size = len(d); t.addfile(i, io.BytesIO(d))
    r = subprocess.run(["docker", "run", "--rm", "-i", "--network", "none", "--memory", "3g", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--log-driver", "none", "--entrypoint", "python3", IMAGE, "-I", "-c", BOOT, cmd], input=b.getvalue(), stdout=subprocess.PIPE, stderr=None if show else subprocess.PIPE)
    if show: return r.returncode, {}
    if r.returncode: raise SystemExit("コンテナでの処理に失敗しました: " + r.stderr.decode()[-1500:])
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t: return 0, {unicodedata.normalize("NFC", m.name.removeprefix("./")): t.extractfile(m).read() for m in t if m.isfile()}
class Stop(Exception): pass
class App:
    def __init__(s, url): u = urllib.parse.urlsplit(url); s.host, s.port, s.sid = u.hostname, u.port or 80, None
    def r(s, m, p, b=None):
        c = http.client.HTTPConnection(s.host, s.port, timeout=120)
        try:
            c.request(m, p, json.dumps(b) if isinstance(b, dict) else b, {"X-App": "1", **({"Cookie": "sid=" + s.sid} if s.sid else {})}); r = c.getresponse(); d = r.read(); k = r.getheader("Set-Cookie") or ""
        except OSError as e: raise Stop(f"アプリにつながりません（{e}）")
        finally: c.close()
        if p == "/api/start" and "sid=" in k: s.sid = k.split("sid=")[1].split(";")[0]
        return r.status, d
    def j(s, m, p, b=None):
        c, d = s.r(m, p, b)
        try: v = json.loads(d)
        except ValueError: v = {}
        if c != 200: raise Stop(f"{m} {p.split('?')[0].rsplit('/', 1)[0]} が {c}: {v.get('error', '')}")
        return v
    def state(s): return s.j("GET", "/api/state")
    def until(s, f, limit, every=2):
        e = time.monotonic() + limit
        while time.monotonic() < e:
            v = s.state()
            if f(v): return v
            time.sleep(every)
        raise Stop(f"{limit // 60}分待っても終わりませんでした")
NAME = re.compile(r"[^/\\\x00-\x1f\x7f.][^/\\\x00-\x1f\x7f]{0,120}")   # アプリの checkName と同じ規則
def store(d, out):
    """作業環境から返る名前は信用しない。結果のフォルダの直下にだけ書く"""
    d.mkdir(parents=True)
    for n, b in out.items():
        q = d / n
        if not NAME.fullmatch(n) or q.resolve().parent != d.resolve(): raise ValueError("ファイル名が使えません")
        q.write_bytes(b)
def path(n): return "/api/files/" + urllib.parse.quote(n, safe="")
def solve(app, p, src):
    """1問を、新しい作業環境で解かせる"""
    o = {"id": p["id"], "answers": [], "took": 0, "steps": 0, "notes": [], "error": ""}; out = {}
    try:
        app.j("POST", "/api/start", {}); v = app.until(lambda v: v["ready"] and v.get("ai") and v["ai"]["state"] != "checking", 90, 1)
        if v["ai"]["state"] != "ok": raise Stop(f"AI の状態が正常ではありません（{v['ai']['state']}、返ってきた名前: {v['ai']['served']}）")
        o["ai"] = v["ai"]["name"]
        for n, b in src.items(): app.j("PUT", path(n), b)
        for t in p["asks"]:
            app.j("POST", "/api/ask", {"text": t}); m = app.until(lambda v: v["job"]["state"] == "idle", ASK_LIMIT)["job"]["messages"]
            i = max(k for k, x in enumerate(m) if x["who"] == "user"); u, a = m[i], [x for x in m[i:] if x["who"] in ("agent", "system")]
            o["took"] += u.get("took", 0); o["steps"] += u.get("steps", 0); o["notes"] += u.get("notes") or []; o["answers"].append(a[-1]["text"] if a else "")
            if a and a[-1]["who"] == "system": raise Stop(a[-1]["text"])
        for f in app.state()["files"]:
            if not isinstance(f["name"], str) or not NAME.fullmatch(f["name"]): o["notes"].append(f"使えない名前のファイルがあった: {f['name']!r:.80}"); continue
            if not f["ok"]: out[f["name"]] = b""; continue   # 渡せない種類は、あることだけを残す
            c, d = app.r("GET", path(f["name"]) + "?ok=1")
            if c == 200: out[f["name"]] = d
            else: o["notes"].append(f"「{f['name']}」を受け取れなかった（{c}）")
    except Stop as e: o["error"] = str(e)
    finally:
        if app.sid:
            try: app.r("POST", "/api/stop", {}); app.r("POST", "/api/end", {})
            except Stop: pass
            app.sid = None
    return o, out
def good(r): return not r["error"] and all(c["ok"] or c["soft"] for c in r["checks"])
def clock(s): return f"{s // 60}分{s % 60}秒" if s >= 60 else f"{s}秒"
def report(rs, info):
    cell = lambda t: str(t).replace("|", "｜").replace("\n", " "); T = {p["id"]: p for p in info["problems"]}; n = sum(map(good, rs))
    o = ["# 検証問題の結果", "", f"- 日時: {info['at']}", f"- AI: {'、'.join(sorted({r['ai'] for r in rs if r.get('ai')})) or '不明'}", f"- 版: {info['git']}", f"- 正解: **{n} / {len(rs)}**", "", "| 問題 | 内容 | 正解 | 時間（中央値） | 操作（中央値） |", "|---|---|---:|---:|---:|"]
    for i in dict.fromkeys(r["id"] for r in rs):
        q = [r for r in rs if r["id"] == i]; d = [r for r in q if not r["error"]]; o.append(f"| {i}{' ※' if T[i]['final'] else ''} | {T[i]['title']} | {sum(map(good, q))} / {len(q)} | {clock(int(statistics.median(r['took'] for r in d))) if d else '—'} | {statistics.median(r['steps'] for r in d) if d else '—'} |")
    o += ["", "※ 最後の確認用。この結果に合わせてアプリや指示を直さない。", "", "## 正解でなかったもの、気づいたこと", ""]
    for r in rs:
        x = [f"実行できなかった: {r['error']}"] * bool(r["error"]) + [f"{'（参考）' if c['soft'] else ''}{c['name']} → {c['detail']}" for c in r["checks"] if not c["ok"]] + [f"画面の注意: {t}" for t in r["notes"]]
        if x: o += [f"- **{r['id']} の{r['n']}回目**"] + [f"  - {cell(t)}" for t in x]
    return "\n".join(o + ([] if o[-1] else ["なし"])) + "\n"
def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("--url", default="http://127.0.0.1:8120"); a.add_argument("--times", type=int, default=1); a.add_argument("--only", default=""); a.add_argument("--final", action="store_true", help="最後の確認用の問題も含める"); a.add_argument("--selftest", action="store_true"); a = a.parse_args()
    if a.selftest: return box("selftest", show=True)[0]
    f = box("files")[1]; P = json.loads(f["list.json"]); only = {x.strip() for x in a.only.split(",") if x.strip()}
    if only - {p["id"] for p in P}: raise SystemExit(f"ない問題です: {sorted(only - {p['id'] for p in P})}")
    todo = [p for p in P if (p["id"] in only if only else a.final or not p["final"])]; git = lambda *x: subprocess.run(["git", "-C", str(HERE), *x], capture_output=True, text=True).stdout.strip()
    now = datetime.datetime.now(); info = {"at": now.strftime("%Y-%m-%d %H:%M"), "git": git("rev-parse", "--short", "HEAD") + ("（変更中）" if git("status", "--porcelain") else ""), "problems": P}; D = HERE / "results" / now.strftime("%Y%m%d-%H%M%S"); rs = []; app = App(a.url); print(f"{len(todo)}問を{a.times}回ずつ。結果: {D}", flush=True)
    for n in range(1, a.times + 1):
        for p in todo:
            src = {k.split("/", 1)[1]: b for k, b in f.items() if k.startswith(p["id"] + "/")}; r, out = solve(app, p, src); r["n"] = n
            r["checks"] = [] if r["error"] else json.loads(box("grade", {"in/run.json": json.dumps(r).encode(), **{"in/src/" + k: b for k, b in src.items()}, **{"in/out/" + k: b for k, b in out.items()}})[1]["checks.json"])
            d = D / f"{p['id']}-{n}"; store(d, out); rs.append(r)
            (D / "result.json").write_text(json.dumps({**info, "runs": rs}, ensure_ascii=False, indent=1)); (D / "report.md").write_text(report(rs, info))   # 途中で止めても、そこまでの結果が残るようにする
            print(f"{'正解' if good(r) else '実行できず' if r['error'] else '誤り'}  {p['id']} {p['title']}（{n}回目、{clock(r['took'])}、操作{r['steps']}回）{r['error']}", flush=True)
            if r["error"] and ("つながりません" in r["error"] or "AI の状態" in r["error"]): print("続けられないので、ここで止めます"); return 2
    print(f"正解 {sum(map(good, rs))} / {len(rs)}"); return 0 if all(map(good, rs)) else 1
if __name__ == "__main__": sys.exit(main())
