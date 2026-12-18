import hashlib
import io
import json
import re
import shutil
import sys
import threading
import zipfile

import db
import pypdfium2 as pdf
from db import HOME, Path
from encoder import encode
from PIL import Image, ImageOps
from pptx import Presentation

FILES = HOME / "files"
gate = threading.Lock()


def picture(im, folder, n, k):
    im = ImageOps.exif_transpose(im).convert("RGB")
    if im.width < 170 or im.height < 72:
        return
    name = f"{n}-{k}.jpg"
    im.thumbnail((2100, 1800))
    im.save(folder / name, quality=91)
    im.thumbnail((520, 330))
    im.save(folder / ("s" + name), quality=81)
    return name


def clean(s):
    return re.sub(r"[ \t]+", " ", s.replace("\r", "").replace("\x0b", "\n")).strip()


def entry(title, n, section=""):
    return dict(title=title, first=n, last=n, section=section, images=[], text="")


def parse_pdf(path, folder):
    d = pdf.PdfDocument(path)
    rows = []
    cur = None
    heading = re.compile(
        r"(?m)^(\d+(?:\.\d+){1,5}) *(?=[A-Za-z\u4e00-\u9fff])(.{1,42})$"
    )
    for n in range(1, len(d) + 1):
        a = d[n - 1]
        b = a.get_textpage()
        s = clean(b.get_text_bounded())
        heads = list(heading.finditer(s))
        regions = []
        if (not cur and (not heads or s[: heads[0].start()].strip())) or (
            cur and not heads and not cur["section"]
        ):
            cur = entry((s.split("\n")[0][:55] if s else f"扫描页 {n}"), n)
            rows.append(cur)
        pos = 0
        if cur:
            regions.append((float("inf"), cur))
        for m in heads:
            if cur and s[pos : m.start()].strip():
                cur["text"] += s[pos : m.start()].strip() + "\n"
                cur["last"] = n
            cur = entry(m[2].strip(), n, m[1])
            rows.append(cur)
            found = b.search(m[1]).get_next()
            y = b.get_charbox(found[0])[3] if found else a.get_height()
            regions.append((y, cur))
            pos = m.end()
        if cur and s[pos:].strip():
            cur["text"] += s[pos:].strip() + "\n"
            cur["last"] = n
        for k, obj in enumerate(a.get_objects(filter=[3])):
            x0, y0, x1, y1 = obj.get_bounds()
            if x1 - x0 < 95 or y1 - y0 < 35:
                continue
            row = next((r for y, r in reversed(regions) if (y0 + y1) / 2 < y), None)
            if not row:
                continue
            try:
                crop = (
                    max(0, x0),
                    max(0, y0),
                    max(0, a.get_width() - x1),
                    max(0, a.get_height() - y1),
                )
                im = a.render(scale=min(3.5, 2000 / (x1 - x0)), crop=crop).to_pil()
                img = picture(im, folder, n, k)
                if img:
                    row["images"].append(img)
                    row["last"] = n
            except Exception as err:
                print("图像跳过", n, err, file=sys.stderr)
        b.close()
        a.close()
    pages = len(d)
    d.close()
    for row in rows:
        if not row["text"] and row["images"]:
            row["text"] = recognize(folder / row["images"][0])
    return pages, [r for r in rows if r["text"].strip() or r["images"]]


def flatten(shapes):
    for s in shapes:
        if hasattr(s, "shapes"):
            yield from flatten(s.shapes)
        else:
            yield s


def parse_ppt(path, folder):
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 400 * 1024**2:
            raise ValueError("解压后文件过大")
    slides = Presentation(path).slides
    rows = []
    for n, sl in enumerate(slides, 1):
        shapes = list(flatten(sl.shapes))
        strings = [clean(s.text) for s in shapes if s.has_text_frame and clean(s.text)]
        strings.extend(
            " ".join(cell.text for cell in r.cells)
            for sh in shapes
            if sh.has_table
            for r in sh.table.rows
        )
        strings = [x for x in strings if not re.match(r"^R[:：] *\d+", x)]
        text = "\n".join(strings)
        (folder / f"{n}.txt").write_text(text, encoding="utf8")
        strings = [x for x in strings if x.strip()]
        title = (
            strings[0].split("，")[0].split("\n")[0][:55]
            if strings
            else "图示 " + str(n)
        )
        row = entry(title, n)
        row["text"] = "\n".join(strings)
        for k, shape in enumerate(shapes):
            if shape.shape_type == 13:
                try:
                    name = picture(
                        Image.open(io.BytesIO(shape.image.blob)), folder, n, k
                    )
                    if name:
                        row["images"].append(name)
                except Exception as err:
                    print("图像跳过", n, err, file=sys.stderr)
        if not row["text"] and row["images"]:
            row["text"] = recognize(folder / row["images"][0])
        if row["text"]:
            rows.append(row)
    return len(slides), rows


def format_row(r):
    s = clean(r.pop("text")).replace("", "•")
    m = re.search(r"【[^】\n]+】(?:\s*[-—→]\s*【[^】]{1,45}】)+", s)
    r["menu"] = re.findall("【([^】]+)】", m[0].replace("\n", "")) if m else []
    if m and not r["section"]:
        r["title"] = r["menu"][-1]
    if m:
        s = s[m.end() :].strip()
    blocks = re.split(r"(?:4、)?操作说明[：:]?", s, 1)
    intro = blocks[0] if len(blocks) == 2 else ""
    r["intro"] = re.sub(r"2、功能介绍|3、界面图示|\n", "", intro).strip()
    body = blocks[-1].strip()
    if body.startswith(r["title"]) and "\n" in body:
        body = body.split("\n", 1)[1]
    if r["section"]:
        body = re.sub(r"(?<![；。！？：])\n(?!\d+[.、]|[•（]|注[：:])", "", body)
    body = re.sub(r"(?<=[。；]) *(?=\d+[.、](?!\d))", "\n", body)
    r["steps"] = [
        re.sub(r"^\s*(?:\d+[.、](?!\d)|•)\s*", "", x.strip())
        for x in body.splitlines()
        if x.strip()
    ]
    r["warnings"] = [
        x
        for x in r["steps"]
        if re.search("不建议|注意[：:]|不得|禁止|不允许|无法继续|不可撤", x)
    ]
    return r


_ocr = None


def recognize(p):
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr = RapidOCR(
            intra_op_num_threads=3,
            inter_op_num_threads=1,
            det_limit_side_len=480,
            det_limit_type="max",
            use_cls=False,
        )
    result, _ = _ocr(str(p))
    return " ".join(x[1] for x in result or [] if x[2] > 0.72)


def ocr(doc):
    folder = FILES / doc
    for p in sorted(folder.glob("[0-9]*.jpg")):
        dst = p.with_suffix(".ocr")
        if not dst.exists():
            try:
                dst.write_text(recognize(p), encoding="utf8")
            except Exception as err:
                print(str(err), file=sys.stderr)


def ingest(path, category, version, name=None):
    name = name or path.name
    ext = Path(name).suffix.lower()
    if ext not in (".pdf", ".pptx"):
        raise ValueError("只支持 PDF 和 PPTX")
    with gate:
        doc = hashlib.sha256(path.read_bytes()).hexdigest()
        if db.read("SELECT id FROM kb_document WHERE id=%s", (doc,)):
            return doc, "该文件已在资料库中，请检查启用状态"
        folder = FILES / doc
        folder.mkdir(exist_ok=True, parents=True)
        source = folder / ("source" + ext)
        shutil.copyfile(path, source)
        pages, rows = (parse_pdf if ext == ".pdf" else parse_ppt)(source, folder)
        rows = [format_row(r) for r in rows]
        if not rows:
            raise ValueError("没有可检索的内容")
        vectors = encode(
            [
                r["title"] + " " + r["intro"][:72] + " " + " ".join(r["steps"])[:55]
                for r in rows
            ]
        )
        with db.connect("importer") as c, c.cursor() as q:
            q.execute(
                "INSERT INTO kb_document(id,name,version,category,pages) VALUES(%s,%s,%s,%s,%s)",
                (doc, name, version, category, pages),
            )
            q.executemany(
                "INSERT INTO kb_operation VALUES(%s,%s,%s,%s,%s)",
                [
                    (
                        doc + "-" + str(i),
                        doc,
                        r["title"],
                        json.dumps(r, ensure_ascii=False),
                        v.tobytes(),
                    )
                    for i, (r, v) in enumerate(zip(rows, vectors))
                ],
            )
            c.commit()
        return doc, f"已添加 {len(rows)} 个可检索条目"
