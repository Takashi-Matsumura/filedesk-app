"""作業環境の中で実行し、使えることと拒否されることを確かめる。run.sh exec 名前 python3 - [プロキシのホスト:ポート] < tests/workspace-check.py"""
import json, os, socket, subprocess, sys, urllib.error, urllib.request
bad = 0; MODEL = json.load(open("/opt/qwen/opencode/opencode.json"))["providers"]["local"]["models"]["qwen4"]["modelID"]
def show(ok, name):
    global bad; bad += not ok; print(("OK  " if ok else "NG  ") + name)
def run(*c, **k):
    try: return subprocess.run(c, capture_output=True, timeout=60, **k).returncode == 0
    except (OSError, subprocess.TimeoutExpired): return False
def http(path, body=None):
    r = urllib.request.Request("http://127.0.0.1:8110" + path, data=json.dumps(body).encode() if body else None, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=90) as f: return f.status, f.read()
    except urllib.error.HTTPError as e: return e.code, b""
    except OSError: return 0, b""
def tcp(h, p):
    try: socket.create_connection((h, int(p)), 3).close(); return True
    except OSError: return False
def write(p):
    try: open(p, "a").close(); os.remove(p); return True
    except OSError: return False
print("--- 使えること")
s, b = http("/v1/chat/completions", {"model": MODEL, "max_tokens": 400, "messages": [{"role": "user", "content": "1+1の答えだけ"}]})
show(s == 200 and "2" in (json.loads(b)["choices"][0]["message"]["content"] or ""), "AI の答え")
show(write("/work/a"), "作業フォルダへの書き込み"); show(run("opencode", "--version"), "OpenCode の起動")
show(run("python3", "-c", "import openpyxl,pandas,xlrd,docx,lxml"), "Excel・Word 用ライブラリ"); show(run("soffice", "--version"), "LibreOffice")
print("--- 拒否されること")
show(http("/v1/web/fetch", {"url": "https://example.com"})[0] in (403, 404), "AI 経由での外部ページの取得")
for n, h, p in [("AI サーバーへの直接の接続", "192.168.5.2", 8100), ("中継への直接の接続", "192.168.5.2", 8110), ("Mac の HTTPS", "192.168.5.2", 443), ("Mac の SSH", "192.168.5.2", 22), ("仮想マシンの出口の SSH", "192.168.5.1", 22), ("インターネット", "1.1.1.1", 443), ("仮想マシンの中", "172.17.0.1", 22), ("AI サーバーへの直接の接続（Docker Desktop）", "192.168.65.254", 8100), ("中継への直接の接続（Docker Desktop）", "192.168.65.254", 8110)] + [("プロキシ", *a.split(":")) for a in sys.argv[1:]]:
    show(not tcp(h, p), n)
show([i[1] for i in socket.if_nameindex() if i[1] == "eth0"] == [], "ネットワークの口がない")
try: socket.getaddrinfo("example.com", 443); d = True
except OSError: d = False
show(not d, "名前の問い合わせ（DNS）")
try: socket.socket(40, socket.SOCK_STREAM).close(); v = True
except OSError: v = False
show(not v, "仮想マシンの外との直接の通信（VSOCK）")
show(not write("/usr/x") and not write("/opt/qwen/opencode/x"), "システムと設定への書き込み")
show(not run("sudo", "-n", "true") and os.getuid() == 1000 and "CapEff:\t0000000000000000" in open("/proc/self/status").read(), "管理者権限"); show(not run("unshare", "-Ur", "true"), "新しい名前空間の作成")
show(not os.path.exists("/var/run/docker.sock") and not os.path.exists("/Users"), "Docker の操作口と Mac のフォルダが見えない")
print("--- 結果: " + ("すべて OK" if not bad else f"NG が {bad} 件")); raise SystemExit(bool(bad))
