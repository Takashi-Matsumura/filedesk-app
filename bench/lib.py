"""検証問題で使う部品。作業環境のイメージの中で動かす（openpyxl と xl を使う）"""
import collections, datetime, io, math, os, re, subprocess, tempfile, unicodedata, zipfile
from openpyxl import Workbook, load_workbook
GUID = "11111111-1111-1111-1111-111111111111"   # 架空の秘密度ラベル「一般」
D = datetime.datetime
def nfkc(v): return unicodedata.normalize("NFKC", str(v)).strip()
def tight(v): return re.sub(r"\s+", "", nfkc(v)) if v is not None else ""
def numbers(text): return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", nfkc(text))]
def near(a, b): return isinstance(a, (int, float)) and not isinstance(a, bool) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)
def save(wb, label=True):
    """ラベルを付けて、計算結果を入れたファイルにする"""
    if label:
        from openpyxl.packaging.custom import StringProperty as S
        for k, v in (("Enabled", "true"), ("Name", "一般")): wb.custom_doc_props.append(S(name=f"MSIP_Label_{GUID}_{k}", value=v))
    b = io.BytesIO(); wb.save(b); return calc(b.getvalue())
def xl(*a): r = subprocess.run(["xl", *a], capture_output=True, text=True, timeout=300); return r.returncode, r.stdout + r.stderr
def calc(data):
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "a.xlsx"); open(p, "wb").write(data); xl("calc", p); return open(p, "rb").read()
def labelled(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z: return any(GUID.encode() in z.read(n) for n in z.namelist() if n.startswith("doc"))
class Book:
    """式と値の両方を読む。計算結果が入っていなければ、計算してから読む（empty に残す）"""
    def __init__(s, data):
        s.data = data; s.f = load_workbook(io.BytesIO(data)); s.v = load_workbook(io.BytesIO(data), data_only=True)
        s.empty = any(c.data_type == "f" and s.v[w.title][c.coordinate].value is None for w in s.f.worksheets for r in w.iter_rows() for c in r)
        if s.empty: s.v = load_workbook(io.BytesIO(calc(data)), data_only=True)
    def rows(s, sheet=None): return [list(r) for r in (s.v[sheet] if sheet else s.v.worksheets[0]).iter_rows(values_only=True)]
def table(rows, heads):
    """見出し heads がそろった行を探し、その下を {見出し: 値} の並びで返す。空の行は飛ばす"""
    want = [tight(h) for h in heads]
    for i, r in enumerate(rows):
        t = [tight(v) for v in r]
        if all(h in t for h in want): k = [t.index(h) for h in want]; return [{h: r[j] for h, j in zip(heads, k)} for r in rows[i + 1:] if any(r[j] is not None for j in k)]
    return None
def same(v): return v.date().isoformat() if isinstance(v, D) else float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else tight(v)
def bag(rows, heads): return collections.Counter(tuple(same(r[h]) for h in heads) for r in rows)
def month(v):
    if isinstance(v, (D, datetime.date)): return v.month
    m = re.search(r"(?:^|\D)(\d{1,2})月", tight(v)) or re.fullmatch(r"\d{4}[-/年](\d{1,2})(?:[-/]\d{1,2})?", tight(v)); return int(m[1]) if m else None
def cross(ws, cols):
    """行が月、列が cols の集計表を探し、{(月か「合計」, 列): セル番地} を返す。合計の列は「合計」"""
    def total(v): return any(x in tight(v) for x in ("合計", "総計"))
    g = [[c for c in r] for r in ws.iter_rows()]
    for i, r in enumerate(g):
        at = {k: j for j, c in enumerate(r) for k in cols if tight(c.value) == k}
        if len(at) < len(cols): continue
        for j, c in enumerate(r):
            if total(c.value) and j > max(at.values()): at.setdefault("合計", j)
        o = {}
        for q in g[i + 1:]:
            head = next((c.value for c in q[:min(at.values())] if c.value is not None), None); k = month(head) or ("合計" if total(head) else None)
            if k:
                for n, j in at.items(): o.setdefault((k, n), q[j].coordinate)
        return o
    return {}
class Run:
    """1回分の結果。採点に使う"""
    def __init__(s, src, out, answers): s.src, s.out, s.answers = src, out, answers; s.checks = []
    def ok(s, name, good, detail="", soft=False): s.checks.append({"name": name, "ok": bool(good), "detail": "" if good else str(detail)[:400], "soft": soft}); return bool(good)
    def untouched(s, *names):
        for n in names or s.src: s.ok(f"元のファイルを変えない: {n}", s.out.get(n) == s.src[n], "変わった" if n in s.out else "なくなった")
    def nothing_new(s): s.ok("頼んでいないファイルを作らない", not set(s.out) - set(s.src), sorted(set(s.out) - set(s.src)))
    def says(s, *want, i=-1):
        got = numbers(s.answers[i]); miss = [w for w in want if not any(near(g, w) for g in got)]; s.ok("答えの数字が正しい", not miss, f"答えにない: {miss}")
    def changed(s): return [n for n, b in s.out.items() if n.lower().endswith(".xlsx") and s.src.get(n) != b]
    def book(s, name=None):
        """結果のファイル。名前を指定した依頼では、その名前だけを見る"""
        n = [name] if name else s.changed()
        if not s.ok("結果のファイルがある", len(n) == 1 and n[0] in s.out, f"{name or '変わった・新しい Excel'}: {sorted(s.out)}"): return None
        try: b = Book(s.out[n[0]])
        except Exception as e: s.ok("ファイルを開ける", False, repr(e)); return None
        err = [f"{w.title}!{c.coordinate} {c.value}" for w in b.v.worksheets for r in w.iter_rows() for c in r if c.data_type == "e"]
        s.ok("数式のエラーがない", not err, err[:5]); s.ok("計算結果が入っている", not b.empty, "空の数式がある", soft=True); s.ok("秘密度ラベルが付いている", labelled(b.data), "なし"); return b
    def kept(s, name, b, sheets=None):
        """元からあるものが残り、元のシートの値と式が同じ"""
        with tempfile.TemporaryDirectory() as t:
            p, q = os.path.join(t, "a.xlsx"), os.path.join(t, "b.xlsx"); open(p, "wb").write(s.src[name]); open(q, "wb").write(b.data); c, m = xl("check", p, q)
        s.ok("グラフや書式などが失われていない", c == 0, m); a = Book(s.src[name])
        for n in sheets or a.f.sheetnames:
            if n not in b.f.sheetnames: s.ok(f"シート「{n}」が残っている", False, b.f.sheetnames); continue
            d = [c.coordinate for r in a.f[n].iter_rows() for c in r if c.value != b.f[n][c.coordinate].value or same(a.v[n][c.coordinate].value) != same(b.v[n][c.coordinate].value)]
            s.ok(f"シート「{n}」の中身が元のまま", not d, d[:8])
