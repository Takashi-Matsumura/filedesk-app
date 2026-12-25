"""作業環境の管理役。できることは「作る・様子を見る・消す」だけ。
  POST   /workspaces {"owner": "…"}   作る（1人に1つ。すでにあれば 409）
  GET    /workspaces, /workspaces/ID   様子を見る
  DELETE /workspaces/ID                消して、何も残っていないことを確かめる
窓口はソケットファイル /run/qwen/manager.sock（グループ 1500 = Web アプリだけ）。状態は Docker のラベルに持ち、このプログラム自身は何も覚えない。
manager.py call メソッド パス [JSON] で、同じ窓口を手で呼べる（確認用）"""
import http.client, http.server, json, os, re, secrets, shutil, socket, socketserver, sys, threading, time, urllib.parse
BASE = "/run/qwen"; SOCK = BASE + "/manager.sock"; WS = BASE + "/ws"; GUARD = BASE + "/guard.ok"; WEB = 1500
IMAGE = os.environ.get("IMAGE", "qwen-workspace:dev"); RELAY = os.environ.get("RELAY", "192.168.65.254:8110"); NET = os.environ.get("NET", "filedesk"); LIMIT = int(os.environ.get("LIMIT", "4"))
OWNER = re.compile(r"[a-z0-9][a-z0-9._@-]{0,63}"); ID = re.compile(r"[0-9a-f]{16}"); LOCK = threading.Lock(); GiB = 1 << 30
class Unix(http.client.HTTPConnection):
    def __init__(s, path, timeout=60): super().__init__("localhost", timeout=timeout); s.path = path
    def connect(s): s.sock = socket.socket(socket.AF_UNIX); s.sock.settimeout(s.timeout); s.sock.connect(s.path)
class Fail(Exception):
    def __init__(s, code, msg): super().__init__(msg); s.code = code
def docker(m, path, body=None, ok=(200, 201, 204, 304), **q):
    c = Unix("/var/run/docker.sock"); u = path + ("?" + urllib.parse.urlencode(q) if q else "")
    try:
        c.request(m, u, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"}); r = c.getresponse(); b = r.read()
    finally: c.close()
    if r.status not in ok: raise RuntimeError(f"docker {m} {path}: {r.status} {b[:300].decode(errors='replace')}")
    return json.loads(b) if b.strip() else None
def flt(i=None): return json.dumps({"label": [f"qwen.id={i}" if i else "qwen.id"]})
def containers(i=None): return docker("GET", "/containers/json", all="1", filters=flt(i))
def volumes(i=None): return docker("GET", "/volumes", filters=flt(i)).get("Volumes") or []
def dirs(): return [d for d in os.listdir(WS)]
def hard(**k): return {"CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"], "ReadonlyRootfs": True, "LogConfig": {"Type": "none"}, "RestartPolicy": {"Name": "no"}, **k}
def vol(name, to, ro=False): return {"Type": "volume", "Source": name, "Target": to, "ReadOnly": ro}
def ready(i, pw):
    c = Unix(f"{WS}/{i}/api.sock", 3)
    try: c.request("GET", "/state", headers={"X-Key": pw}); r = c.getresponse(); return r.status == 200 and json.loads(r.read())["ready"]
    except OSError: return False
    except http.client.HTTPException: return False
    finally: c.close()
def create(owner):
    if not isinstance(owner, str) or not OWNER.fullmatch(owner): raise Fail(400, "owner の形が正しくありません")
    if not os.path.exists(GUARD): raise Fail(503, "通信先を絞る規則が入っていません。run.sh start をやり直してください")
    now = containers(); have = {c["Labels"]["qwen.id"] for c in now}
    if any(c["Labels"].get("qwen.owner") == owner for c in now): raise Fail(409, "この利用者の作業環境は、すでにあります")
    if len(have) >= LIMIT: raise Fail(429, f"同時に使えるのは {LIMIT} 人までです")
    i, pw = secrets.token_hex(8), secrets.token_hex(24); lab = lambda role: {"qwen.id": i, "qwen.owner": owner, "qwen.role": role}
    n = "qw-" + i; gate, api, pub = n + "-gate", n + "-api", f"{WS}/{i}"
    try:
        # ソケットの置き場は、作業環境ごとに別の、メモリ上の小さな領域
        for v in (gate, api): docker("POST", "/volumes/create", {"Name": v, "Driver": "local", "DriverOpts": {"type": "tmpfs", "device": "tmpfs", "o": "size=1m,uid=1000,mode=700"}, "Labels": lab("volume")})
        os.mkdir(pub, 0o750); os.chown(pub, 1000, WEB)
        def run(name, role, user, host, **k):
            docker("POST", "/containers/create", {"Image": IMAGE, "User": user, "Labels": lab(role), "HostConfig": host, **k}, name=name); docker("POST", f"/containers/{name}/start")
        small = dict(Memory=128 << 20, MemorySwap=128 << 20, PidsLimit=200)
        # 中継への取り次ぎ。この小さなコンテナだけが通信でき、行き先は中継だけ（run.sh の規則で制限）。名前の問い合わせは Docker が代わりに外へ出し、規則が効かないので、Dns で止める
        run(n + "-gate", "gate", "1000", hard(**small, NetworkMode=NET, Dns=["127.0.0.1"], Mounts=[vol(gate, "/run/gate")]), Entrypoint=["socat"], Cmd=["UNIX-LISTEN:/run/gate/gate.sock,fork,mode=600,unlink-early", "TCP:" + RELAY])
        run(n, "work", "1000", hard(NetworkMode="none", Memory=4 * GiB, MemorySwap=4 * GiB, NanoCpus=2 * 10**9, PidsLimit=512, Mounts=[vol(gate, "/run/gate", True), vol(api, "/run/api")],
            Tmpfs={"/work": "size=1g,uid=1000,mode=700", "/home/worker": "size=512m,uid=1000,mode=700", "/tmp": "size=1g,mode=1777"}), Hostname="work", Env=["OPENCODE_PASSWORD=" + pw])
        # Web アプリからの入口。作業環境が書ける場所を Web アプリに直接見せないため、間に置く
        run(n + "-door", "door", f"1000:{WEB}", hard(**small, NetworkMode="none", Mounts=[vol(api, "/run/api", True), {"Type": "bind", "Source": pub, "Target": "/run/pub"}]), Entrypoint=["socat"], Cmd=["UNIX-LISTEN:/run/pub/api.sock,fork,mode=660,unlink-early", "UNIX-CONNECT:/run/api/api.sock"])
        end = time.time() + 30
        while not ready(i, pw):
            if time.time() > end: raise RuntimeError("作業環境が30秒以内に使える状態になりませんでした")
            time.sleep(0.2)
    except Exception: wipe(i); raise
    return {**look(i), "password": pw}
def look(i):
    c = containers(i)
    if not c: raise Fail(404, "作業環境がありません")
    st = {x["Labels"]["qwen.role"]: x["State"] for x in c}; good = all(st.get(r) == "running" for r in ("gate", "work", "door"))
    return {"id": i, "owner": c[0]["Labels"]["qwen.owner"], "state": "running" if good else "broken", "created": min(x["Created"] for x in c), "socket": f"{WS}/{i}/api.sock"}
def wipe(i):
    for x in sorted(containers(i), key=lambda x: x["Labels"]["qwen.role"] != "work"): docker("DELETE", f"/containers/{x['Id']}", ok=(204, 404), force="1", v="1")
    for v in volumes(i): docker("DELETE", f"/volumes/{v['Name']}", ok=(204, 404))
    shutil.rmtree(f"{WS}/{i}", ignore_errors=True); left = [x["Names"][0] for x in containers(i)] + [v["Name"] for v in volumes(i)] + [d for d in dirs() if d == i]
    if left: raise RuntimeError("消し残りがあります: " + "、".join(left))
def ids(): return {c["Labels"]["qwen.id"] for c in containers()}
def tidy():
    """前回の途中で止まった、作りかけ・壊れたものを消す"""
    for i in ids() | {v["Labels"]["qwen.id"] for v in volumes()} | set(dirs()):
        if not ID.fullmatch(i): print("知らないものがあります:", i); continue
        try: ok = look(i)["state"] == "running" and len(volumes(i)) == 2 and i in dirs()
        except Fail: ok = False
        if not ok: print("片付けます:", i); wipe(i)
class H(http.server.BaseHTTPRequestHandler):
    timeout = 90
    def address_string(s): return "-"
    def log_message(s, f, *a): print(time.strftime("%F %T"), f % a)
    def go(s):
        try:
            p = s.path.split("/"); n = int(s.headers.get("Content-Length") or 0)
            if n > 4096: raise Fail(413, "大きすぎます")
            raw = s.rfile.read(n)
            if len(p) not in (2, 3) or p[:2] != ["", "workspaces"] or (len(p) == 3 and not ID.fullmatch(p[2])): raise Fail(404, "ありません")
            if len(p) == 2 and s.command == "GET": code, out = 200, [look(i) for i in sorted(ids())]
            elif len(p) == 2 and s.command == "POST":
                try: b = json.loads(raw)
                except ValueError: raise Fail(400, "JSON ではありません")
                if not isinstance(b, dict) or set(b) != {"owner"}: raise Fail(400, "指定できるのは owner だけです")
                with LOCK: code, out = 201, create(b["owner"])
            elif len(p) == 3 and s.command == "GET": code, out = 200, look(p[2])
            elif len(p) == 3 and s.command == "DELETE":
                with LOCK: look(p[2]); wipe(p[2]); code, out = 200, {"id": p[2], "deleted": True}
            else: raise Fail(405, "できません")
        except Fail as e: code, out = e.code, {"error": str(e)}
        except Exception as e: print("失敗:", repr(e)); code, out = 500, {"error": "処理に失敗しました"}
        b = json.dumps(out, ensure_ascii=False).encode(); s.send_response(code); s.send_header("Content-Type", "application/json"); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = go
class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True
if len(sys.argv) >= 4 and sys.argv[1] == "call":
    c = Unix(SOCK, 120); c.request(sys.argv[2], sys.argv[3], sys.argv[4].encode() if len(sys.argv) > 4 else None); r = c.getresponse(); print(r.read().decode()); sys.exit(0 if r.status < 300 else 1)
os.makedirs(WS, 0o750, exist_ok=True); [(os.chown(d, 0, WEB), os.chmod(d, 0o750)) for d in (BASE, WS)]
tidy()
if os.path.exists(SOCK): os.unlink(SOCK)
os.umask(0o117); s = S(SOCK, H); os.umask(0o022); os.chown(SOCK, 0, WEB); print("待ち受けを始めました"); s.serve_forever()
