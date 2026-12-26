"""作業環境の窓口。Web アプリから使えるのはここにある操作だけで、OpenCode の API（端末や設定の操作を含む）は渡さない。
  GET /state   PUT|GET|DELETE /files/名前   PUT /replace/名前   GET /preview/名前   GET /pictures/名前   POST /ask {"text"}   POST /stop   POST /revert {"name"}   POST /label {"name","source"}"""
import base64, hashlib, hmac, http.client, http.server, json, os, re, signal, socketserver, stat, subprocess, tempfile, threading, time, urllib.parse
W = "/work"; SOCK = "/run/api/api.sock"; KEY = os.environ["OPENCODE_PASSWORD"]; OC = ("127.0.0.1", 4096); MAX = 20 << 20; LIMIT = 2400   # LIMIT は、1回の依頼を打ち切るまでの秒数
AUTH = {"Authorization": "Basic " + base64.b64encode(("opencode:" + KEY).encode()).decode()}
NAME = re.compile(r"[^/\\\x00-\x1f\x7f.][^/\\\x00-\x1f\x7f]{0,120}"); L = threading.RLock()
DOING = {"read": "ファイルを読んでいます", "write": "ファイルを作っています", "edit": "ファイルを直しています", "shell": "処理を実行しています", "bash": "処理を実行しています", "execute": "処理を実行しています"}
# 操作の履歴に出す名前。コマンドや内部の場所は出さない。成功したとは限らないので、「〜しました」とは書かない
DID = {"read": "ファイルの読み取り", "write": "ファイルの作成", "edit": "ファイルの修正", "shell": "処理の実行", "bash": "処理の実行", "execute": "処理の実行"}
XL = {"info": "Excel の中身の確認", "calc": "数式の計算", "check": "失われたものがないかの確認", "restore": "グラフなどの復元", "move": "グラフの移動", "label": "秘密度ラベルの設定", "convert": "形式の変換", "sum": "集計", "stack": "表の結合", "tidy": "表記の統一"}
def did(q):
    """操作1回分の、履歴に出す名前"""
    st = q.get("state"); st = st if isinstance(st, dict) else {}; i = st.get("input"); c = i.get("command") if isinstance(i, dict) else None
    x = [XL[k] for k in dict.fromkeys(re.findall(r"(?:^|[;&|\n]\s*)xl\s+(\w+)", c)) if k in XL] if isinstance(c, str) else []
    if not x and isinstance(i, dict):   # AI が自分で書いたプログラムは、利用者のファイルと区別する
        if isinstance(c, str) and re.match(r"\s*(?:ls|find)\b[^\n]*$", c): x = ["ファイルの一覧の確認"]
        elif isinstance(i.get("code"), str) or isinstance(c, str) and re.search(r"\bpython3?\b", c): x = ["作業用プログラムの実行"]
        elif q.get("tool") in ("write", "edit") and re.search(r"\.(?:py|sh|js)$", str(i.get("path") or i.get("filePath") or "")): x = ["作業用プログラムの" + ("作成" if q["tool"] == "write" else "修正")]
    return ("、".join(x) or DID.get(q.get("tool"), "作業")) + ("（失敗）" if st.get("status") == "error" else "")
def how(q):
    """操作1回分の、AI が実際に使ったコマンド。コマンドでない道具は、道具の名前と対象を書く"""
    st = q.get("state"); i = st.get("input") if isinstance(st, dict) else None; i = i if isinstance(i, dict) else {}; t = i.get("command") or i.get("code")
    if not isinstance(t, str): t = " ".join([str(q.get("tool") or "")] + [i[k] for k in ("pattern", "path") if isinstance(i.get(k), str)])
    t = t.strip(); return t[:2000] + ("\n…（以下省略）" if len(t) > 2000 else "")
J = {"state": "idle", "steps": 0, "doing": "", "messages": []}; run = {"p": None, "sid": None, "stopped": False}
TOLD = {}   # 前の依頼のあとで、利用者が消したり、差し替えたり、戻したりしたファイル。次の依頼で AI に知らせる
# 使っている AI。name と model は設定、served は AI サーバーが実際に答えたモデル。state は checking / ok / other（設定と違うモデル） / down
M = json.load(open("/opt/qwen/opencode/opencode.json"))["providers"]["local"]["models"]["qwen4"]; A = {"name": M["name"], "model": M["modelID"], "served": "", "state": "checking"}
def watch():
    while True:
        c = http.client.HTTPConnection("127.0.0.1", 8110, timeout=5)
        try:
            c.request("GET", "/v1/models"); r = c.getresponse(); ids = [str(x["id"]) for x in json.loads(r.read(1 << 20))["data"]] if r.status == 200 else []
            n = {"served": A["model"], "state": "ok"} if A["model"] in ids else {"served": "、".join(ids[:3])[:200], "state": "other"} if ids else {"served": "", "state": "down"}
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError): n = {"served": "", "state": "down"}
        finally: c.close()
        with L: A.update(n)
        time.sleep(15 if n["state"] == "ok" else 5)
# 依頼を始めた時刻と、AI が最後に反応した時刻
C = {"start": 0.0, "last": 0.0}
def events():
    """OpenCode の通知を聞き続ける。考えている間も、文字が作られるたびに届くので、止まっていないことが分かる"""
    while True:
        c = http.client.HTTPConnection(*OC, timeout=5)
        try:
            c.request("GET", "/api/event", headers=AUTH); r = c.getresponse()
            if c.sock: c.sock.settimeout(None)
            while r.status == 200 and (l := r.readline(1 << 20)):
                if not l.startswith(b"data:"): continue
                try: e = json.loads(l[5:])
                except ValueError: continue
                if str(e.get("type")).startswith("session."): C["last"] = time.monotonic()
        except (OSError, http.client.HTTPException, AttributeError): pass
        finally: c.close()
        time.sleep(1)
class Fail(Exception):
    def __init__(s, code, msg): super().__init__(msg); s.code = code
def git(*a): return subprocess.run(["git", "--literal-pathspecs", "-C", W, *a], capture_output=True, timeout=30)
def api(m, path):
    c = http.client.HTTPConnection(*OC, timeout=5)
    try: c.request(m, path, headers=AUTH); r = c.getresponse(); r.read(); return r.status
    except OSError: return 0
    finally: c.close()
def name(q):
    n = urllib.parse.unquote(q)
    if not NAME.fullmatch(n): raise Fail(400, "ファイル名が使えません")
    return n
CK = {}   # 依頼で作られた・変わった Excel の、（そのときの rev、xl が確かめたこと）。あとで中身が変われば rev が合わなくなり、使われない
def files():
    old = set(git("ls-tree", "-z", "--name-only", "HEAD").stdout.decode(errors="replace").split("\0")); ch = set(git("diff", "-z", "--name-only", "HEAD").stdout.decode(errors="replace").split("\0")); o = []
    for e in sorted(os.scandir(W), key=lambda e: e.name):
        if NAME.fullmatch(e.name) and e.is_file(follow_symlinks=False): z = e.stat(follow_symlinks=False); o.append({"name": e.name, "size": z.st_size, "age": max(0, time.time() - z.st_mtime), "rev": z.st_mtime_ns // 1000000, "status": "新規" if e.name not in old else "変更" if e.name in ch else "元のまま", **({"checks": CK[e.name][1]} if CK.get(e.name, (None,))[0] == z.st_mtime_ns // 1000000 else {})})
    return o[:200]
def read(n):
    try: fd = os.open(f"{W}/{n}", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError: raise Fail(404, "ファイルがありません")
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(fd)
        if not stat.S_ISREG(s.st_mode): raise Fail(404, "ファイルがありません")
        if s.st_size > MAX: raise Fail(413, "ファイルが大きすぎます")
        return f.read(MAX)
def marks():
    """作業フォルダのファイルと、その中身の目印"""
    o = {}
    for f in files():
        try: o[f["name"]] = hashlib.sha256(read(f["name"])).digest()
        except Fail: pass   # 大きすぎるもの、途中で消えたもの
    return o
TABLES = ("xlsx", "xlsm", "xls", "csv", "tsv"); SHOWN = TABLES + ("docx", "doc", "pptx", "pdf", "txt", "md"); ext = lambda n: n.rsplit(".", 1)[-1].lower()
def revs(): return {f["name"]: f["rev"] for f in files() if ext(f["name"]) in SHOWN}
def script(path):
    """AI が作ったプログラムの中身。どのファイルを操作するかを知るためだけに読む"""
    try:
        with os.fdopen(os.open(os.path.join(W, path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f: return f.read(1 << 16).decode(errors="replace") if stat.S_ISREG(os.fstat(f.fileno()).st_mode) else ""
    except (OSError, ValueError): return ""
def target(q, old, new):
    """操作していたファイル。この操作で変わったものがあればそれ、なければ、操作の内容に最後に出てくるもの"""
    c = [n for n in new if old.get(n) != new[n]]
    if c: return max(c, key=new.get)
    st = q.get("state"); i = st.get("input") if isinstance(st, dict) else None; t = "\n".join(v for v in i.values() if isinstance(v, str))[:1 << 17] if isinstance(i, dict) else ""
    for x in (t, "\n".join(script(p) for p in re.findall(r"[^\s'\"=;|&<>()]+\.(?:py|sh|js)\b", t)[:3])):   # 名前がなければ、動かしたプログラムの中を見る
        if hit := [(x.rfind(n) + len(n), len(n), n) for n in new if n in x]: return max(hit)[2]
def bases(n, d):
    """プレビューで比べる元のファイルを d に置く。同じ名前の元があればそれ、なければ（別の名前で保存した結果）、渡された表のすべてを候補にする"""
    old = [x for x in git("ls-tree", "-z", "--name-only", "HEAD").stdout.decode(errors="replace").split("\0") if x]; o = []
    for x in [n] if n in old else [x for x in old if ext(x) in TABLES][:5]:
        r = git("show", f"HEAD:{x}")
        if r.returncode == 0 and len(r.stdout) <= MAX: open(f"{d}/{len(o)}", "wb").write(r.stdout); o.append({"name": x, "sure": x == n})
    json.dump(o, open(d + "/list.json", "w"))
PV = threading.Semaphore(2)
def preview(n, *more):
    """中身の簡単な表示。別のプログラムにして、壊れたファイルや大きなファイルで窓口が止まらないようにする"""
    b = read(n)
    if not PV.acquire(timeout=20): raise Fail(503, "ほかのプレビューを作っています。少し待ってから、もう一度押してください")
    try:
        with tempfile.TemporaryDirectory() as d:
            if not more and ext(n) in TABLES: bases(n, d); more = ("diff", d)
            r = subprocess.run(["python3", "-I", "/opt/qwen/preview.py", ext(n), *more], input=b, capture_output=True, timeout=60, cwd="/tmp")
    except subprocess.TimeoutExpired: raise Fail(413, "プレビューに時間がかかりすぎるため、やめました。ダウンロードして確かめてください")
    finally: PV.release()
    if r.returncode or len(r.stdout) > MAX: raise Fail(409, "プレビューを作れませんでした。ダウンロードして確かめてください")
    return r.stdout
def calc(n, dst):
    """xl calc を動かし、（終了コード、出力）を返す。中断や時間切れのときに、計算ソフトごと止められるようにする"""
    p = subprocess.Popen(["xl", "calc", f"{W}/{n}", dst], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    with L: run["p"] = p; late = run["stopped"]
    try:
        if late: raise subprocess.TimeoutExpired("xl", 0)
        out = p.communicate(timeout=200)[0]; return p.returncode, out
    except subprocess.TimeoutExpired:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        p.communicate(); raise
    finally:
        with L: run["p"] = None
def finish(before):
    """この依頼で作られた・変わった Excel に、計算結果を入れる。AI が忘れても、開いたときに数字が空にならないようにする。利用者に知らせることを返す"""
    notes = []; tmp = W + "/.calc-result"
    for n, h in marks().items():
        if not n.lower().endswith((".xlsx", ".xlsm")) or before.get(n) == h or run["stopped"]: continue
        with L: J["doing"] = "数式を計算しています"; C["last"] = time.monotonic()
        try:
            code, out = calc(n, tmp)
            if run["stopped"]: break
            if code == 0:
                if hashlib.sha256(open(tmp, "rb").read()).digest() != h: os.replace(tmp, f"{W}/{n}")
            # エラーのときは書き込まない。計算ソフトが知らない関数のエラーを、ファイルに残さないため
            elif code == 1 and (m := re.search(r"エラー \d+件: ([^。\n]*)", out)): notes.append(f"「{n}」の数式にエラーがあります。Excel で開いて確かめてください: {m[1][:300]}")
            else: notes.append(f"「{n}」の数式を計算できませんでした。Excel で開いて確かめてください")
            if "【要確認】" in out: notes.append(f"「{n}」に、間違っているかもしれない数式があります。金額が正しいか確かめてください:" + "".join("\n・" + l.strip() for l in out.split("【要確認】", 1)[1].split("\n")[1:] if l.strip())[:1500])
        except (OSError, subprocess.SubprocessError) as e:
            if run["stopped"]: break
            print("失敗:", repr(e)); notes.append(f"「{n}」の数式を計算できませんでした。Excel で開いて確かめてください")
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
        with L: J["messages"].append({"who": "step", "text": "数式の計算（自動）", "file": n, "at": int(time.monotonic() - C["start"])})
    return notes
def records():
    """xl が残した記録。AI も書ける場所なので、間違いに気づくためのもので、守りには使わない"""
    try:
        with os.fdopen(os.open("/tmp/.xl-log", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f: b = f.read(4 << 20) if stat.S_ISREG(os.fstat(f.fileno()).st_mode) else b""
    except OSError: return []
    o = []
    for l in b.decode(errors="replace").splitlines():
        try:
            r = json.loads(l); g = {"kind": str(r["kind"]), "name": str(r["name"]), "out": str(r["out"]), "cells": str(r.get("cells") or ""), "in": [str(x) for x in r["in"]], "notes": [str(x) for x in r["notes"]]}
            o.append(g)
        except (ValueError, KeyError, TypeError): pass
    return o
def proof(before, n0):
    """この依頼で作られた・変わった Excel を、xl の記録で元までたどる。利用者が渡したファイルから xl だけで作られていれば、確かめたことを残す。途中で AI が自分で書き換えていれば、空にする。ただし、色など、数字に関わらないところだけの変更なら残す。xl が見つけた注意も返す"""
    R = records(); by = {r["out"]: r for r in R}; new = R[n0:]; notes = []; rv = revs(); given = set()
    for x in git("ls-tree", "-z", "--name-only", "HEAD").stdout.decode(errors="replace").split("\0"):
        if x and (c := git("show", f"HEAD:{x}")).returncode == 0: given.add(hashlib.sha256(c.stdout).hexdigest())
    def trace(h):
        todo = [h]; used = []; seen = set(); ok = True
        while todo:
            x = todo.pop()
            if x in seen or x in given: continue
            seen.add(x); r = by.get(x)
            if r: used.append(r); todo += r["in"]
            else: ok = False
        return ok, used
    for n, h in marks().items():
        if not n.lower().endswith((".xlsx", ".xlsm")) or before.get(n) == h: continue
        ok, used = trace(h.hex())
        if not ok and not run["stopped"] and any(r["cells"] for r in R):   # 確かめたものと、値も数式も表示の形も同じか
            try: c = subprocess.run(["xl", "cells", f"{W}/{n}"], capture_output=True, text=True, timeout=60).stdout.strip()
            except subprocess.SubprocessError: c = ""
            for r in reversed(R):
                if c and r["cells"] == c and (t := trace(r["out"]))[0]: ok, used = t; break
        CK[n] = (rv.get(n), [k for k in ("sum", "stack", "tidy") if ok and any(r["kind"] == k for r in used)])
        t = [m for r in new if any(r is u for u in used) for m in r["notes"]] or [m for r in [r for r in new if r["name"] == n and r["kind"] != "keep"][-1:] for m in r["notes"]]   # AI があとで書き換えていても、最後に見つけた注意は伝える
        if t: notes.append(f"「{n}」を作るときに、次のことが見つかりました:" + "".join("\n・" + m for m in dict.fromkeys(t))[:1500])
    return notes
def work(text, head):
    a = ["opencode", "run", "--server", "http://%s:%d" % OC, "--auto", "--format", "json"] + (["--session", run["sid"]] if run["sid"] else []) + [head + text]   # 先頭に文字を付け、依頼文がオプションと解釈されないようにする
    said = False; notes = []; made = []; before = None; t = threading.Timer(LIMIT, stop)   # 上限には、終わったあとの計算も含める
    try:
        before = marks(); seen = revs(); n0 = len(records())
        p = subprocess.Popen(a, cwd=W, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True); run["p"] = p; t.start()
        for l in p.stdout:
            try: e = json.loads(l)
            except ValueError: continue
            run["sid"] = e.get("sessionID") or run["sid"]; q = e.get("part") or {}; on = {}
            if e.get("type") == "tool_use":
                try: new = revs(); f = target(q, seen, new); seen = new; on = {"file": f} if f else {}
                except Exception as x: print("失敗:", repr(x))   # 分からなくても、作業は続ける
            with L:
                if e.get("type") == "tool_use": J["steps"] += 1; J["doing"] = DOING.get(q.get("tool"), "作業しています"); J["messages"].append({"who": "step", "text": did(q), "at": int(time.monotonic() - C["start"]), "command": how(q), **on})
                elif e.get("type") == "text" and q.get("text", "").strip(): J["messages"].append({"who": "agent", "text": q["text"][:20000]}); said = True
        p.wait(); run["p"] = None; notes = finish(before)
    except Exception as e: print("失敗:", repr(e))
    finally: t.cancel()
    try: made = [n for n, h in marks().items() if before is not None and before.get(n) != h]   # この依頼で作られた・変わったファイル
    except Exception as e: print("失敗:", repr(e))
    try: notes = notes + (proof(before, n0) if before is not None else [])
    except Exception as e: print("失敗:", repr(e))
    with L:
        if run["stopped"]: J["messages"].append({"who": "system", "text": "作業を中断しました。途中のファイルが残っていることがあります。"})
        elif not said: J["messages"].append({"who": "system", "text": "答えが返りませんでした。もう一度依頼してください。"})
        next(m for m in reversed(J["messages"]) if m["who"] == "user").update(took=int(time.monotonic() - C["start"]), steps=J["steps"], notes=notes, files=made)   # かかった時間と、計算で分かったことを、依頼と一緒に残す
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
                with L: j = json.loads(json.dumps(J)); a = dict(A)
                if j["state"] == "busy": now = time.monotonic(); j.update(elapsed=int(now - C["start"]), quiet=int(now - C["last"]))
                r = {"ready": api("GET", "/api/session") == 200, "files": files(), "job": j, "ai": a}
            elif s.path.startswith("/files/") and s.command == "GET": return s.out(200, read(name(s.path[7:])), "application/octet-stream")
            elif s.path.startswith("/preview/") and s.command == "GET": return s.out(200, preview(name(s.path[9:])))
            elif s.path.startswith("/pictures/") and s.command == "GET": return s.out(200, preview(name(s.path[10:]), "pictures"))
            elif s.path.startswith("/files/") and s.command == "DELETE":
                f = name(s.path[7:])
                with L:
                    if J["state"] == "busy": raise Fail(409, "作業中は消せません")
                    read(f); os.unlink(f"{W}/{f}"); git("commit", "-qm", "消したファイル", "--", f); TOLD[f] = "消しました"
                r = {"ok": True}
            elif s.path.startswith("/replace/") and s.command == "PUT":
                f = name(s.path[9:]); tmp = W + "/.received"
                with L:
                    if J["state"] == "busy": raise Fail(409, "作業中は差し替えられません")
                    read(f)
                    try:
                        with open(tmp, "wb") as g: g.write(b)
                        os.replace(tmp, f"{W}/{f}")
                    except OSError:
                        if os.path.exists(tmp): os.unlink(tmp)
                        raise Fail(507, "作業場所がいっぱいです")
                    git("add", "--", f); git("commit", "-qm", "差し替えたファイル", "--", f); TOLD[f] = "新しいものに差し替えました"
                r = {"ok": True}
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
                    if f in TOLD: TOLD[f] = "新しいものに差し替えました"
                r = {"ok": True}
            elif k == ("POST", "/ask"):
                t = json.loads(b).get("text")
                if not isinstance(t, str) or not t.strip() or len(t) > 8000: raise Fail(400, "依頼は 8000 文字までで書いてください")
                with L:
                    if J["state"] == "busy": raise Fail(409, "前の依頼を作業中です")
                    J["messages"].append({"who": "user", "text": t}); J.update(state="busy", steps=0, doing="考えています"); C["start"] = C["last"] = time.monotonic(); h = ("前の依頼は、利用者が中断しました。その続きはしないで、次の依頼だけを行ってください。\n" if run["stopped"] else "") + "".join(f"利用者が「{n}」を{t}。前に読んだ内容は使わないでください。\n" for n, t in TOLD.items() if J["messages"][:-1]) + "依頼:\n"; run["stopped"] = False; TOLD.clear()
                threading.Thread(target=work, args=(t, h), daemon=True).start(); r = {"ok": True}
            elif k == ("POST", "/stop"): stop(); r = {"ok": True}
            elif k == ("POST", "/revert"):
                f = name(json.loads(b)["name"]); tmp = W + "/.received"
                with L:
                    if J["state"] == "busy": raise Fail(409, "作業中は戻せません")
                    c = git("show", f"HEAD:{f}")
                    if c.returncode: raise Fail(404, "渡されたファイルではないため、戻せません")
                    try:
                        with open(tmp, "wb") as g: g.write(c.stdout)
                        os.replace(tmp, f"{W}/{f}")
                    except OSError:
                        if os.path.exists(tmp): os.unlink(tmp)
                        raise Fail(507, "作業場所がいっぱいです")
                    TOLD[f] = "渡したときの中身に戻しました"
                r = {"ok": True}
            elif k == ("POST", "/label"):
                d = json.loads(b); f, g = name(d["name"]), name(d["source"]); q = git("log", "--format=%H", "--", g).stdout.decode().split()
                c = next((c for h in q if (c := git("show", f"{h}:{g}")).returncode == 0), None)   # 消したファイルでも、最後に渡されたものを使う
                if not c: raise Fail(404, "元のファイルがありません")
                src = "/tmp/label-source" + os.path.splitext(g)[1]; open(src, "wb").write(c.stdout)
                same = f in CK and CK[f][0] == revs().get(f)
                x = subprocess.run(["xl", "label", f"{W}/{f}", src], capture_output=True, text=True, timeout=60); os.unlink(src)
                if x.returncode: raise Fail(409, "ラベルを付けられませんでした")
                if same: CK[f] = (revs().get(f), CK[f][1])   # ラベルを付けても、確かめた中身は変わらない
                r = {"ok": True}
            else: raise Fail(404, "ありません")
            code = 200
        except Fail as e: code, r = e.code, {"error": str(e)}
        except (ValueError, KeyError, AttributeError, TypeError): code, r = 400, {"error": "依頼の形が正しくありません"}
        except Exception as e: print("失敗:", repr(e)); code, r = 500, {"error": "処理に失敗しました"}
        s.out(code, json.dumps(r, ensure_ascii=False).encode())
    do_GET = do_PUT = do_POST = do_DELETE = go
class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True
if os.path.exists(SOCK): os.unlink(SOCK)
os.umask(0o177); s = S(SOCK, H); os.umask(0o077); [threading.Thread(target=f, daemon=True).start() for f in (watch, events)]; s.serve_forever()
