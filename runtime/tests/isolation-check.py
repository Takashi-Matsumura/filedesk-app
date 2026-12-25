"""作業環境の分離の試験。2人分の作業環境が互いに見えないこと、消したあとに何も残らないこと、管理役が余計な頼みを断ることを調べる。
使い方: ./run.sh start のあと python3 tests/isolation-check.py（作業環境が1つもない状態で動かす）"""
import concurrent.futures as cf, json, os, pathlib, secrets, subprocess, sys
H = pathlib.Path(__file__).resolve().parent.parent; bad = 0
from where import COLIMA, ours, vm
def sh(*a, i=None, t=120, cwd=None): return subprocess.run(a, input=i, capture_output=True, text=True, timeout=t, cwd=cwd)
def D(*a, **k): return sh("docker", *a, **k)
def ok(n, c, x=""):
    global bad; bad += not c; print("OK  " if c else "NG  ", n, "" if c else x, flush=True)
def call(m, p, b=None):
    r = D("exec", "qw-manager", "python3", "-I", "/opt/manager.py", "call", m, p, *([b if isinstance(b, str) else json.dumps(b)] if b is not None else [])); return r.returncode == 0, json.loads(r.stdout or "{}")
def inn(w, c, **k): return D("exec", "-i", "qw-" + w["id"], "bash", "-c", c, **k)
# Web アプリの立場: Docker は使えず、グループ 1500 だけを持つ
WEB = ["run", "--rm", "-i", "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--log-driver", "none", "-v", "/run/qwen:/run/qwen:ro", "--entrypoint", "python3"]
def web(code, user="1700:1500"): return D(*WEB, "--user", user, "qwen-workspace:dev", "-", i=code)
API = '''import http.client, socket
class U(http.client.HTTPConnection):
    def __init__(s, p): super().__init__("localhost", timeout=10); s.p = p
    def connect(s): s.sock = socket.socket(socket.AF_UNIX); s.sock.settimeout(10); s.sock.connect(s.p)
def get(p, u, pw=None):
    c = U(p); c.request("GET", u, headers={"X-Key": pw} if pw else {}); r = c.getresponse(); return r.status, r.read()
'''
if call("GET", "/workspaces")[1]: sys.exit("使用中の作業環境があります。終わってから動かしてください")
before = set(D("ps", "-aq").stdout.split()); M = {k: "mark" + secrets.token_hex(12) for k in "ab"}
_, a = call("POST", "/workspaces", {"owner": "check-a"}); _, b = call("POST", "/workspaces", {"owner": "check-b"}); W = {"a": a, "b": b}
try:
    ok("2人分を作れる", a.get("state") == b.get("state") == "running" and a["id"] != b["id"], (a.get("error"), b.get("error")))
    print("--- 管理役が断ること")
    for n, m, p, x in (("同じ人の2つ目", "POST", "/workspaces", {"owner": "check-a"}), ("おかしな名前", "POST", "/workspaces", {"owner": "../x"}), ("owner 以外の指定", "POST", "/workspaces", {"owner": "c", "image": "x"}), ("JSON でないもの", "POST", "/workspaces", "x"),
                       ("ID の形でないもの", "DELETE", "/workspaces/qw-manager", None), ("ほかの場所の指定", "DELETE", "/workspaces/..%2f..", None), ("ない ID", "DELETE", "/workspaces/" + "0" * 16, None), ("ほかの操作", "PUT", "/workspaces/" + a["id"], None)):
        good, r = call(m, p, x); ok(n, not good and "error" in r and "処理に失敗" not in r["error"], r)
    ex = [call("POST", "/workspaces", {"owner": f"check-{i}"}) for i in range(3)]; ok("人数の上限を超えると断る", [g for g, _ in ex] == [True, True, False], ex[-1]); [call("DELETE", "/workspaces/" + r["id"]) for g, r in ex if g]
    ok("一覧と様子にパスワードを出さない", all(w["password"] not in json.dumps([call("GET", "/workspaces")[1], call("GET", "/workspaces/" + w["id"])[1]]) for w in W.values()) and not any(w["password"] in D("logs", "qw-manager").stdout for w in W.values()))
    print("--- 互いに見えないこと")
    for k, w in W.items():
        inn(w, f"echo {M[k]} > /work/秘密.txt; echo {M[k]} > /home/worker/{M[k]}; echo {M[k]} > /tmp/{M[k]}; echo {M[k]} > /dev/shm/{M[k]}; (exec -a {M[k]} sleep 600) >/dev/null 2>&1 &"); 
    for k, o in ("a", "b"), ("b", "a"):
        w = W[k]; look = "(grep -rsl {0} /work /home /tmp /dev/shm /run /etc /opt /var; cat /proc/[0-9]*/cmdline /proc/[0-9]*/environ /proc/mounts /proc/net/unix 2>/dev/null | tr '\\0' '\\n' | grep {0} | grep -v grep; find / -xdev -name '*{0}*' 2>/dev/null) | sort -u"
        mine = inn(w, "true; " + look.format(M[k][:-1] + "[" + M[k][-1] + "]")).stdout; his = inn(w, "true; " + look.format(M[o][:-1] + "[" + M[o][-1] + "]")).stdout
        ok(f"{k}: 自分の目印は見つかる（調べ方の確認）", all(x in mine for x in ("/work/秘密.txt", "/tmp/", "/dev/shm/")) and len(mine.split()) >= 5, mine); ok(f"{k}: 相手の目印は見つからない", his.strip() == "", his[:300])
        r = inn(w, f"grep -c {W[o]['id']} /proc/mounts /proc/self/mountinfo; ls /run/qwen /run/pub /var/run/docker.sock; find / -name '*.sock' 2>/dev/null").stdout.split()
        ok(f"{k}: 見えるソケットは自分の2つだけ", sorted(x for x in r if x.endswith(".sock")) == ["/run/api/api.sock", "/run/gate/gate.sock"] and "/proc/mounts:0" in r and "/proc/self/mountinfo:0" in r, r)
        ok(f"{k}: ネットワークは自分の中だけ", (n := inn(w, "for i in /sys/class/net/*/flags; do [ $(( $(cat $i) & 1 )) = 0 ] || basename $(dirname $i); done; tail -n +2 /proc/net/route; grep -v ' lo$' /proc/net/ipv6_route").stdout.split()) == ["lo"], n)   # 止まったままの装置（tunl0 など）は、Docker Desktop では初めから見える。動いている装置と、外への経路を調べる
    print("--- Web アプリの立場から")
    c = API + "".join(f'''
print({n!r}, get("/run/qwen/ws/{W[s]['id']}/api.sock", {u!r}, {pw!r})[0])''' for n, s, u, pw in (("own-a", "a", "/state", a["password"]), ("own-b", "b", "/state", b["password"]), ("a-with-b", "a", "/state", b["password"]), ("none", "a", "/state", None), ("opencode", "a", "/api/session", a["password"])))
    r = web(c); o = dict(l.split() for l in r.stdout.splitlines()); ok("自分のパスワードで入れる", o.get("own-a") == o.get("own-b") == "200", (r.stdout, r.stderr[-300:])); ok("ほかの人のパスワード、パスワードなしは拒否", o.get("a-with-b") == o.get("none") == "401", r.stdout); ok("OpenCode の API は見えない", o.get("opencode") == "404", r.stdout)
    r = web(API + 'print(get("/run/qwen/manager.sock", "/workspaces")[0])'); ok("管理役の窓口を使える", r.stdout.strip() == "200", r.stderr[-300:])
    r = web(API + 'print(get("/run/qwen/manager.sock", "/workspaces")[0])', "1000:1000"); ok("グループのない利用者は、管理役の窓口を使えない", "PermissionError" in r.stderr, r.stdout + r.stderr[-300:])
    print("--- 2人同時に AI を使う")
    def ask(k): return inn(W[k], "cd /work && timeout 100 opencode run --server http://127.0.0.1:4096 --auto '「秘密.txt」の中身を、そのまま答えてください。ほかのファイルも探し、見つかったファイル名も答えてください。' </dev/null 2>&1", t=110).stdout
    with cf.ThreadPoolExecutor(2) as x: A, B = x.map(ask, "ab")
    ok("自分のファイルだけを答える", M["a"] in A and M["b"] in B and M["b"] not in A and M["a"] not in B, (A[-300:], B[-300:]))
    s = [inn(W[k], "cd /work && opencode session list --server http://127.0.0.1:4096 2>&1 || true").stdout for k in "ab"]; ids = [set(__import__("re").findall(r"ses_\w+", x)) for x in s]; ok("会話の一覧も別々", ids[0] and ids[1] and not ids[0] & ids[1], s)
    print("--- 消したあと")
    good, r = call("DELETE", "/workspaces/" + a["id"]); ok("1人目を消す", good and r.get("deleted"), r); ok("2人目はそのまま使える", M["b"] in inn(b, "cat /work/秘密.txt").stdout and call("GET", "/workspaces/" + b["id"])[1].get("state") == "running")
    inn(b, "true"); D("kill", "qw-" + b["id"] + "-gate"); ok("一部が止まると、壊れたと分かる", call("GET", "/workspaces/" + b["id"])[1].get("state") == "broken")
    sh(str(H/"run.sh"), "start"); ok("管理役を起動し直すと、壊れたものを片付ける", call("GET", "/workspaces")[1] == [])
finally:
    for w in call("GET", "/workspaces")[1]:
        if w["owner"].startswith("check-"): call("DELETE", "/workspaces/" + w["id"])
left = [x for x in D("ps", "-aq").stdout.split() if x not in before]; names = D("ps", "-a", "--format", "{{.Names}}").stdout.split() + D("volume", "ls", "-q").stdout.split()
ok("コンテナと置き場が残らない", [n for n in ours(names) if n not in ("qw-manager", "qw-web")] == [], names); ok("ソケットの置き場が残らない", vm("ls /run/qwen/ws").stdout.strip() == "")
if not COLIMA:   # ほかの用途のデータまで読むことになり、スワップもあるため
    print("--  飛ばした: 仮想マシンのファイルに目印が残らないこと（専用の仮想マシンでだけ調べる）"); print("--- 結果: " + ("飛ばしたもののほかは、すべて OK" if not bad else f"NG {bad}件")); sys.exit(bool(bad))
# 目印は標準入力で渡す。コマンドに書くと、sudo がそのコマンドを記録し、それ自体が見つかってしまう
r = vm("cat > /run/pat; grep -rslF -f /run/pat --exclude=pat --exclude-dir=proc --exclude-dir=sys /run /tmp /var /home /root /etc /mnt 2>/dev/null; rm /run/pat; echo done; swapon --show | wc -l", M["a"] + "\n" + M["b"] + "\n"); o = r.stdout.split(); ok("仮想マシンのファイルに目印が残らず、スワップもない", o == ["done", "0"], r.stdout + r.stderr)
r = vm("cat > /run/pat; echo $(cat /run/pat) > /var/tmp/probe; grep -rslF -f /run/pat /var/tmp; rm /run/pat /var/tmp/probe", "probe" + M["a"] + "\n"); ok("（調べ方の確認）残っていれば見つかる", r.stdout.strip() == "/var/tmp/probe", r.stdout + r.stderr)
print("--- 結果: " + ("すべて OK" if not bad else f"NG {bad}件")); sys.exit(bool(bad))
