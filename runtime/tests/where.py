"""試験で使う Docker の場所を決める。決め方は run.sh と同じ"""
import os, pathlib, subprocess
P = os.environ.get("FILEDESK_PROFILE", "filedesk"); VM = pathlib.Path.home() / ".colima" / P
RUNTIME = os.environ.get("FILEDESK_RUNTIME") or ("colima" if VM.is_dir() else "desktop"); COLIMA = RUNTIME == "colima"
if RUNTIME not in ("colima", "desktop"): raise SystemExit("FILEDESK_RUNTIME は colima か desktop にしてください")
os.environ["DOCKER_HOST"] = f"unix://{VM if COLIMA else pathlib.Path.home() / '.docker/run'}/docker.sock"
def vm(c, i="", t=300):
    """仮想マシンの中で動かす。Docker Desktop では、/run/qwen だけが見えるコンテナで代わりにする"""
    a = ["colima", "ssh", "-p", P, "--", "sudo", "sh", "-c", c] if COLIMA else ["docker", "run", "--rm", "-i", "--network", "none", "-v", "/run/qwen:/run/qwen:ro", "--entrypoint", "sh", "qwen-manager:dev", "-c", c]
    return subprocess.run(a, input=i, capture_output=True, text=True, timeout=t, cwd="/")
def ours(names): return [n for n in names if COLIMA or n.startswith("qw-")]   # Docker Desktop には、ほかの用途のものもある
