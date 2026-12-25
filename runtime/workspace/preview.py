"""受け取る前に中身を確かめるための、簡単な表示を作る。中身は標準入力、種類（拡張子）は引数で受け取り、文字と色だけの JSON を返す。
  表: {"kind": "table", "sheets": [{"name", "rows": [[セル]], "more"}], "pictures": グラフや図があるか}   セルは {"t": 文字, "n": 数値, "b": 太字, "c": 背景色, "f": 数式}（あるものだけ）
  文章: {"kind": "text", "text", "more"}
2つ目の引数に pictures を付けると、Excel はグラフ、図形、画像を、Word・PowerPoint・PDF は各ページを描き、{"pictures": [{"sheet", "png": base64}], "more"} を返す"""
import base64, csv, datetime, decimal, html, io, itertools, json, os, re, subprocess, sys, tempfile, time, urllib.parse, zipfile
ROWS, COLS, SHEETS, CHARS, TEXT, PICTURES = 200, 40, 30, 300, 60_000, 20
BYTES = 8 << 20   # 絵の大きさの合計の上限
def general(v): return str(int(v)) if isinstance(v, int) or (v == v and abs(v) < 1e15 and v == int(v)) else f"{v:.10g}"
def clean(s): return re.sub(r'"([^"]*)"|\\(.)|_.|\*.|\[[^\]]*\]', lambda m: m[1] or m[2] or "", s)
def number(v, nf):
    """よく使う表示形式だけをまねる。分からない形式は、値をそのまま出す"""
    p = nf.split(";"); neg = v < 0 and len(p) > 1 and p[1].strip() != ""; s = p[1] if neg else p[0]; m = re.search(r"[#0?][#0?,]*(?:\.([#0?]+))?", re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', lambda x: "\0" * len(x[0]), s))
    if nf in ("General", "@", "") or not m or re.search(r"E[+-]|/", clean(s)): return general(v)
    core, dec = m[0], m[1] or ""; d = decimal.Decimal(repr(v)); a, b = clean(s[:m.start()]), clean(s[m.end():])
    if "%" in s: d *= 100
    d /= 1000 ** (len(core) - len(core.rstrip(",")))
    if neg: d = abs(d)
    d = d.quantize(decimal.Decimal(1).scaleb(-len(dec)), decimal.ROUND_HALF_UP); t = f"{abs(d):{',' if ',' in core.rstrip(',') else ''}f}"
    if dec: i, x = t.split("."); k = dec.rfind("0") + 1; x = x[:k] + x[k:].rstrip("0"); t = i + ("." + x if x else "")
    return ("-" if d < 0 else "") + a + t + b
LOCAL = {"mm-dd-yy": "yyyy/m/d", "m/d/yy": "yyyy/m/d", "m/d/yy h:mm": "yyyy/m/d h:mm"}   # Excel の標準の日付。ファイルには米国式で書かれるが、日本語の Excel ではこう出る
def date(v, nf):
    nf = LOCAL.get(nf, nf)
    if isinstance(v, datetime.timedelta): s = int(v.total_seconds()); return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"
    if isinstance(v, datetime.time): return v.strftime("%H:%M:%S" if "s" in nf.lower() else "%H:%M")
    s = re.sub(r"\[[^\]]*\]", "", nf.split(";")[0]); T = re.findall(r'"[^"]*"|\\.|y+|m+|d+|h+|s+|a{3,}|AM/PM|.', s, re.I); o = ""; hour = False; week = "月火水木金土日"[v.weekday()]
    if not re.search(r"[ymdhs]", re.sub(r'"[^"]*"', "", s), re.I) or re.search(r"[ge]", re.sub(r'"[^"]*"', "", s), re.I): return v.strftime("%Y/%m/%d") if (v.hour, v.minute, v.second) == (0, 0, 0) else v.strftime("%Y/%m/%d %H:%M")
    for i, t in enumerate(T):
        k = t.lower(); c = k[0]
        if t[0] == '"': o += t[1:-1]
        elif t[0] == "\\": o += t[1:]
        elif c == "y": o += f"{v.year:04}" if len(k) > 2 else f"{v.year % 100:02}"
        elif c == "m":
            after = next((x.lower()[0] for x in T[i + 1:] if x[0].isalpha()), "")
            if hour or after == "s": o += f"{v.minute:0{min(len(k), 2)}}"
            else: o += f"{v.month:0{min(len(k), 2)}}" if len(k) < 3 else v.strftime("%b" if len(k) == 3 else "%B")
        elif k == "am/pm": o += "午前" if v.hour < 12 else "午後"
        elif c == "a" and len(k) > 2: o += week + ("曜日" if len(k) > 3 else "")
        elif c == "d": o += f"{v.day:0{len(k)}}" if len(k) < 3 else v.strftime("%a" if len(k) == 3 else "%A")
        elif c == "h": o += f"{(v.hour % 12 or 12) if 'am/pm' in s.lower() else v.hour:0{min(len(k), 2)}}"
        elif c == "s": o += f"{v.second:0{min(len(k), 2)}}"
        elif t not in "@;_*": o += t
        if t[0].isalpha(): hour = c == "h"
    return o
def text(v, nf="General"):
    if v is None: return ""
    if isinstance(v, bool): return "TRUE" if v else "FALSE"
    if isinstance(v, (datetime.datetime, datetime.time, datetime.timedelta)): return date(v, nf)
    if isinstance(v, datetime.date): return v.strftime("%Y/%m/%d")
    try: return number(v, nf) if isinstance(v, (int, float)) else str(v)
    except (ValueError, ArithmeticError): return str(v)
def cell(t, **k): return {"t": t[:CHARS] + ("…" if len(t) > CHARS else ""), **{a: b for a, b in k.items() if b}}
def sheet(name, rows):
    """空の行と列を後ろから削る。rows は、上限より1行、1列だけ多く読んだもの"""
    full = lambda c: c["t"] or c.get("c") or c.get("f"); w = max((i for r in rows for i, c in enumerate(r, 1) if full(c)), default=0); h = max((i for i, r in enumerate(rows, 1) if any(map(full, r))), default=0)
    return {"name": str(name)[:100], "rows": [r[:min(w, COLS)] for r in rows[:min(h, ROWS)]], "more": h > ROWS or w > COLS}
def color(c):
    from openpyxl.styles.colors import COLOR_INDEX
    if c is None: return None
    x = c.rgb if c.type == "rgb" else COLOR_INDEX[c.indexed] if c.type == "indexed" and c.indexed < len(COLOR_INDEX) else None
    return "#" + x[-6:].lower() if isinstance(x, str) and re.fullmatch(r"[0-9A-Fa-f]{6,8}", x) else None
def excel(b):
    from openpyxl import load_workbook
    v, f = (load_workbook(io.BytesIO(b), read_only=True, data_only=d) for d in (True, False)); out = []
    names = [w.title for w in v.worksheets if w.sheet_state == "visible"]
    for n in names[:SHEETS]:
        rows = []; x, y = v[n], f[n]; x.reset_dimensions(); y.reset_dimensions()
        for p, q in itertools.islice(zip(x.iter_rows(max_col=COLS + 1), y.iter_rows(max_col=COLS + 1)), ROWS + 1):
            r = []
            for a, c in zip(p, q):
                if a.value is None and c.value is None and not getattr(a, "has_style", False): r.append({"t": ""}); continue
                k = getattr(c.value, "text", c.value) if c.data_type == "f" else None; s = getattr(a, "fill", None)
                r.append(cell("（未計算）" if k and a.value is None else text(a.value, a.number_format or "General"), n=isinstance(a.value, (int, float)) and not isinstance(a.value, bool), b=bool(getattr(a, "font", None) and a.font.b), c=color(s.fgColor) if s is not None and s.fill_type == "solid" else None, f=str(k)[:CHARS] if k else None))
            rows.append(r)
        out.append(sheet(n, rows))
    with zipfile.ZipFile(io.BytesIO(b)) as z: g = any(re.fullmatch(r"xl/drawings/drawing\d+\.xml", n) for n in z.namelist())
    return {"kind": "table", "sheets": out, "pictures": g, "moreSheets": len(names) > SHEETS}
def old(b):
    import xlrd
    w = xlrd.open_workbook(file_contents=b, formatting_info=True); out = []
    def one(c):
        x = w.xf_list[c.xf_index]; nf = w.format_map[x.format_key].format_str
        if c.ctype == xlrd.XL_CELL_DATE:
            try: return cell(date(xlrd.xldate_as_datetime(c.value, w.datemode), nf))
            except Exception: pass
        if c.ctype == xlrd.XL_CELL_ERROR: return cell(xlrd.error_text_from_code.get(c.value, "エラー"))
        if c.ctype == xlrd.XL_CELL_BOOLEAN: return cell(text(bool(c.value)))
        return cell(text(c.value, nf), n=c.ctype == xlrd.XL_CELL_NUMBER, b=bool(w.font_list[x.font_index].bold))
    S = [s for s in w.sheets() if s.visibility == 0]
    for s in S[:SHEETS]: out.append(sheet(s.name, [[one(c) for c in s.row(i)[:COLS + 1]] for i in range(min(s.nrows, ROWS + 1))]))
    return {"kind": "table", "sheets": out, "pictures": True, "moreSheets": len(S) > SHEETS}   # 図の有無は簡単に分からないので、描いてみる
def decode(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"): return b.decode("utf-16", "replace")
    try: return b.decode("utf-8-sig")
    except UnicodeDecodeError: return b.decode("cp932", "replace")
def words(t): t = t.replace("\r\n", "\n").replace("\f", "\n").strip("\n"); return {"kind": "text", "text": t[:TEXT], "more": len(t) > TEXT}
def docx(b):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = Document(io.BytesIO(b)); o = []
    for e in d.element.body.iterchildren():
        if e.tag.endswith("}p"): o.append(Paragraph(e, d).text)
        elif e.tag.endswith("}tbl"): o += [" | ".join(c.text.replace("\n", " ") for c in r.cells) for r in Table(e, d).rows] + [""]
    return "\n".join(o)
def pptx(b):
    from lxml import etree
    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"; o = []; P = etree.XMLParser(resolve_entities=False, no_network=True)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for i, n in enumerate(sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0])), 1):
            o += [f"── {i}枚目 ──"] + [t for p in etree.fromstring(z.read(n), P).iter(A + "p") if (t := "".join(x.text or "" for x in p.iter(A + "t")))] + [""]
    return "\n".join(o)
def doc(b):
    with tempfile.TemporaryDirectory() as t:
        open(t + "/a.doc", "wb").write(b); subprocess.run(["soffice", f"-env:UserInstallation=file://{t}/p", "--headless", "--convert-to", "txt:Text (encoded):UTF8", "--outdir", t, t + "/a.doc"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=50); return decode(open(t + "/a.txt", "rb").read())
def office(t, x, fmt, limit): subprocess.run(["soffice", f"-env:UserInstallation=file://{t}/p", "--headless", "--convert-to", fmt, "--outdir", t + "/o", f"{t}/a.{x}"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=limit)
def pages(x, b):
    """Word と PowerPoint は PDF に変えてから、1ページずつ描く"""
    out = []; size = 0
    with tempfile.TemporaryDirectory() as t:
        os.mkdir(t + "/o"); open(f"{t}/a.{x}", "wb").write(b); p = f"{t}/a.pdf"
        if x != "pdf": office(t, x, "pdf", 40); p = t + "/o/a.pdf"
        n = int(re.search(r"^Pages:\s+(\d+)", subprocess.run(["pdfinfo", p], capture_output=True, check=True, timeout=10).stdout.decode(errors="replace"), re.M)[1]); end = time.monotonic() + 15
        for i in range(1, min(n, PICTURES) + 1):
            left = end - time.monotonic()
            try: d = subprocess.run(["pdftoppm", "-png", "-scale-to", "1400", "-f", str(i), "-l", str(i), p], capture_output=True, check=True, timeout=max(left, .1)).stdout
            except subprocess.TimeoutExpired: break   # 時間のかかるページがあれば、そこまでを見せる
            if (size := size + len(d)) > BYTES: break
            out.append({"sheet": "", "png": base64.b64encode(d).decode()})
    if not out: raise ValueError("描けない")
    return {"pictures": out, "more": len(out) < n}
def pictures(x, b):
    """HTML に変換すると、グラフや図形がシートごとに PNG で出る。HTML は、どの画像がどのシートのものかを知るためだけに使い、画面には渡さない"""
    if x in ("docx", "doc", "pptx", "pdf"): return pages(x, b)
    if x not in ("xlsx", "xlsm", "xls"): raise ValueError(x)
    out = []; size = 0; more = False
    with tempfile.TemporaryDirectory() as t:
        open(f"{t}/a.{x}", "wb").write(b); os.mkdir(t + "/o"); office(t, x, "html", 50)
        h = open(t + "/o/a.html", encoding="utf-8", errors="replace").read(); at = ""   # シートが1つだけのときは、名前が出ない
        for m in re.finditer(r'<A NAME="table\d+"><h1>[^<]*<em>(.*?)</em>|<img src="([^"/]+\.png)"', h, re.I | re.S):
            if m[1] is not None: at = html.unescape(m[1]); continue
            p = os.path.join(t, "o", os.path.basename(urllib.parse.unquote(m[2])))
            if not os.path.isfile(p): continue
            if len(out) >= PICTURES or (size := size + os.path.getsize(p)) > BYTES: more = True; break
            out.append({"sheet": at or "", "png": base64.b64encode(open(p, "rb").read()).decode()})
    return {"pictures": out, "more": more}
def make(x, b):
    if x in ("xlsx", "xlsm"): return excel(b)
    if x == "xls": return old(b)
    if x in ("csv", "tsv"): return {"kind": "table", "sheets": [sheet("", [[cell(v, n=bool(re.fullmatch(r"-?[\d,]+(\.\d+)?", v))) for v in r[:COLS + 1]] for r in itertools.islice(csv.reader(io.StringIO(decode(b)), delimiter="\t" if x == "tsv" else ","), ROWS + 1)])], "pictures": False, "moreSheets": False}
    if x in ("txt", "md"): return words(decode(b))
    if x == "pdf": return words(subprocess.run(["pdftotext", "-layout", "-l", "30", "-", "-"], input=b, capture_output=True, check=True, timeout=50).stdout.decode(errors="replace"))
    return words({"docx": docx, "pptx": pptx, "doc": doc}[x](b))
if __name__ == "__main__":
    import warnings; warnings.filterwarnings("ignore")
    json.dump((pictures if sys.argv[2:] == ["pictures"] else make)(sys.argv[1], sys.stdin.buffer.read()), sys.stdout, ensure_ascii=False)
