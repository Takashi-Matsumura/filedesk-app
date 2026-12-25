"""作業環境の窓口。Web アプリから使えるのはここにある操作だけで、OpenCode の API（端末や設定の操作を含む）は渡さない。
  GET /state   PUT|GET /files/名前   POST /ask {"text"}   POST /stop   POST /label {"name","source"}"""
import base64, hmac, http.client, http.server, json, os, re, signal, socketserver, stat, subprocess, threading, urllib.parse
W = "/work"; SOCK = "/run/api/api.sock"; KEY = os.environ["OPENCODE_PASSWORD"]; OC = ("127.0.0.1", 4096); MAX = 20 << 20; LIMIT = 1200
NAME = re.compile(r"[^/\\\x00-\x1f\x7f.][^/\\\x00-\x1f\x7f]{0,120}"); L = threading.RLock()
DOING = {"read": "ファイルを読んでいます", "write": "ファイルを作っています", "edit": "ファイルを直しています", "shell": "処理を実行しています", "bash": "処理を実行しています"}
J = {"state": "idle", "steps": 0, "doing": "", "messages": []}; run = {"p": None, "sid": None, "stopped": False}
class Fail(Exception):
    def __init__(s, code, msg): super().__init__(msg); s.code = code
def git(*a): return subprocess.run(["git", "-C", W, *a], capture_output=True, timeout=30)
def api(m, path):
    c = http.client.HTTPConnection(*OC, timeout=5)
    try: c.request(m, path, headers={"Authorization": "Basic " + base64.b64encode(("opencode:" + KEY).encode()).decode()}); r = c.getresponse(); r.read(); return r.status
    except OSError: return 0
    finally: c.close()
def name(q):
    n = urllib.parse.unquote(q)
    if not NAME.fullmatch(n): raise Fail(400, "ファイル名が使えません")
    return n
def files():
    old = set(git("ls-tree", "-z", "--name-only", "HEAD").stdout.decode(errors="replace").split("\0")); ch = set(git("diff", "-z", "--name-only", "HEAD").stdout.decode(errors="replace").split("\0")); o = []
    for e in sorted(os.scandir(W), key=lambda e: e.name):
        if NAME.fullmatch(e.name) and e.is_file(follow_symlinks=False): o.append({"name": e.name, "size": e.stat(follow_symlinks=False).st_size, "status": "新規" if e.name not in old else "変更" if e.name in ch else "元のまま"})
    return o[:200]
def read(n):
    try: fd = os.open(f"{W}/{n}", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError: raise Fail(404, "ファイルがありません")
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(fd)
        if not stat.S_ISREG(s.st_mode): raise Fail(404, "ファイルがありません")
        if s.st_size > MAX: raise Fail(413, "ファイルが大きすぎます")
        return f.read(MAX)
def work(text, head):
    a = ["opencode", "run", "--server", "http://%s:%d" % OC, "--auto", "--format", "json"] + (["--session", run["sid"]] if run["sid"] else []) + [head + text]   # 先頭に文字を付け、依頼文がオプションと解釈されないようにする
    said = False
    try:
        p = subprocess.Popen(a, cwd=W, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True); run["p"] = p; t = threading.Timer(LIMIT, stop); t.start()
        for l in p.stdout:
            try: e = json.loads(l)
            except ValueError: continue
            run["sid"] = e.get("sessionID") or run["sid"]; q = e.get("part") or {}
            with L:
                if e.get("type") == "tool_use": J["steps"] += 1; J["doing"] = DOING.get(q.get("tool"), "作業しています")
                elif e.get("type") == "text" and q.get("text", "").strip(): J["messages"].append({"who": "agent", "text": q["text"][:20000]}); said = True
        p.wait(); t.cancel()
    except Exception as e: print("失敗:", repr(e))
    with L:
        if run["stopped"]: J["messages"].append({"who": "system", "text": "作業を中断しました。途中のファイルが残っていることがあります。"})
        elif not said: J["messages"].append({"who": "system", "text": "答えが返りませんでした。もう一度依頼してください。"})
        J.update(state="idle", doing=""); run["p"] = None
def stop():
    with L:
        if J["state"] != "busy": return
        run["stopped"] = True; p = run["p"]
    if run["sid"]: api("POST", f"/api/session/{run['sid']}/interrupt")
    if p:
        try: os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError: pass
class H(http.server.BaseHTTPRequestHandler):
    timeout = 60
    def address_string(s): return "-"
    def log_message(s, *a): pass
    def out(s, code, b, t="application/json"): s.send_response(code); s.send_header("Content-Type", t); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def go(s):
        try:
            if not hmac.compare_digest(s.headers.get("X-Key", "").encode(), KEY.encode()): raise Fail(401, "使えません")
            n = int(s.headers.get("Content-Length") or 0)
            if n > MAX: raise Fail(413, "ファイルが大きすぎます（20MB まで）")
            b = s.rfile.read(n); k = (s.command, s.path)
            if k == ("GET", "/state"):
                with L: j = json.loads(json.dumps(J))
                r = {"ready": api("GET", "/api/session") == 200, "files": files(), "job": j}
            elif s.path.startswith("/files/") and s.command == "GET": return s.out(200, read(name(s.path[7:])), "application/octet-stream")
            elif s.path.startswith("/files/") and s.command == "PUT":
                f = name(s.path[7:])
                with L:
                    if J["state"] == "busy": raise Fail(409, "作業中は追加できません")
                    try: fd = os.open(f"{W}/{f}", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                    except FileExistsError: raise Fail(409, "同じ名前のファイルがあります")
                    try:
                        with os.fdopen(fd, "wb") as g: g.write(b)
                    except OSError: os.unlink(f"{W}/{f}"); raise Fail(507, "作業場所がいっぱいです")
                    git("add", "--", f); git("commit", "-qm", "受け取ったファイル", "--", f)
                r = {"ok": True}
            elif k == ("POST", "/ask"):
                t = json.loads(b).get("text")
                if not isinstance(t, str) or not t.strip() or len(t) > 8000: raise Fail(400, "依頼は 8000 文字までで書いてください")
                with L:
                    if J["state"] == "busy": raise Fail(409, "前の依頼を作業中です")
                    J["messages"].append({"who": "user", "text": t}); J.update(state="busy", steps=0, doing="考えています"); h = ("前の依頼は、利用者が中断しました。その続きはしないで、次の依頼だけを行ってください。\n" if run["stopped"] else "") + "依頼:\n"; run["stopped"] = False
                threading.Thread(target=work, args=(t, h), daemon=True).start(); r = {"ok": True}
            elif k == ("POST", "/stop"): stop(); r = {"ok": True}
            elif k == ("POST", "/label"):
                d = json.loads(b); f, g = name(d["name"]), name(d["source"]); q = git("log", "--diff-filter=A", "--format=%H", "--", g).stdout.decode().split()
                c = git("show", f"{q[-1]}:{g}") if q else None
                if not c or c.returncode: raise Fail(404, "元のファイルがありません")
                src = "/tmp/label-source" + os.path.splitext(g)[1]; open(src, "wb").write(c.stdout)
                x = subprocess.run(["xl", "label", f"{W}/{f}", src], capture_output=True, text=True, timeout=60); os.unlink(src)
                if x.returncode: raise Fail(409, "ラベルを付けられませんでした")
                r = {"ok": True}
            else: raise Fail(404, "ありません")
            code = 200
        except Fail as e: code, r = e.code, {"error": str(e)}
        except (ValueError, KeyError, AttributeError, TypeError): code, r = 400, {"error": "依頼の形が正しくありません"}
        except Exception as e: print("失敗:", repr(e)); code, r = 500, {"error": "処理に失敗しました"}
        s.out(code, json.dumps(r, ensure_ascii=False).encode())
    do_GET = do_PUT = do_POST = go
class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True
if os.path.exists(SOCK): os.unlink(SOCK)
os.umask(0o177); s = S(SOCK, H); os.umask(0o077); s.serve_forever()
