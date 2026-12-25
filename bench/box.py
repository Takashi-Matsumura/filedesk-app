"""作業環境のイメージの中で動く側。run.py が呼ぶ。files: 渡すファイルを作る、grade: 採点する、selftest: 採点の試験をする"""
import json, pathlib, sys, traceback
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from lib import Run
from problems import ALL
HERE = pathlib.Path(__file__).parent; OUT = HERE / "back"; OUT.mkdir(exist_ok=True)
def grade(p, src, out, answers):
    r = Run(src, dict(out), answers)
    try: p["check"](r)
    except Exception: r.ok("採点できる", False, traceback.format_exc()[-400:])
    return r.checks
if __name__ == "__main__":
    c = sys.argv[1]
    if c == "files":
        (OUT / "list.json").write_text(json.dumps([{k: p[k] for k in ("id", "title", "asks", "final")} for p in ALL], ensure_ascii=False))
        for p in ALL:
            d = OUT / p["id"]; d.mkdir(); [(d / n).write_bytes(b) for n, b in p["files"]().items()]
    elif c == "grade":
        i = HERE / "in"; q = json.loads((i / "run.json").read_text()); read = lambda d: {f.name: f.read_bytes() for f in (i / d).iterdir()} if (i / d).is_dir() else {}
        (OUT / "checks.json").write_text(json.dumps(grade(next(p for p in ALL if p["id"] == q["id"]), read("src"), read("out"), q["answers"]), ensure_ascii=False))
    elif c == "selftest":
        import selftest; sys.exit(selftest.main(grade))
