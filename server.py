import json
import os
import re
import sys
import tempfile
import threading
import traceback
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import db
import ingest
import search
from db import APP, HOME, Path

PORT = int(os.getenv("SMARTGUIDE_PORT", "18761"))
URL = f"http://127.0.0.1:{PORT}"
worker = ThreadPoolExecutor(max_workers=1)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, obj, typ="application/json; charset=utf-8", code=200, download=None):
        if not isinstance(obj, bytes):
            obj = json.dumps(obj, ensure_ascii=False, default=str).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(obj)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header(
                "Content-Disposition", "attachment; filename*=UTF-8''" + quote(download)
            )
        self.end_headers()
        self.wfile.write(obj)

    def do_GET(self):
        self.process(False)

    def do_POST(self):
        self.process(True)

    def process(self, post):
        if (
            self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
            or self.headers.get("Sec-Fetch-Site", "none") not in ["same-origin", "none"]
            or (post and self.headers.get("X-Guide") != "1")
        ):
            return self.send({}, code=403)
        route = urlsplit(self.path)
        args = {k: v[0] for k, v in parse_qs(route.query).items()}
        p = route.path
        try:
            if post:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 100 * 1024**2:
                    raise ValueError("单个文件大小限制为 100 MB")
                raw = self.rfile.read(length)
                if p == "/import":
                    name = Path(args["name"]).name[:250]
                    with tempfile.TemporaryDirectory(dir=HOME) as temp:
                        file = Path(temp) / "upload"
                        file.write_bytes(raw)
                        doc, msg = ingest.ingest(
                            file,
                            args.get("cat", "未分类")[:120],
                            args.get("ver", "版本待核")[:150],
                            name,
                        )
                    worker.submit(ingest.ocr, doc)
                    return self.send(dict(msg=msg))
                a = json.loads(raw)
                if p == "/search":
                    return self.send(search.search(a["q"], a.get("scope", "")))
                if p == "/toggle":
                    with db.connect("importer") as c, c.cursor() as cur:
                        cur.execute(
                            "UPDATE kb_document SET active=%s WHERE id=%s",
                            (bool(a["active"]), a["id"]),
                        )
                        c.commit()
                    return self.send({})
            elif p == "/":
                return self.send(
                    (APP / "index.html").read_bytes(), "text/html; charset=utf-8"
                )
            elif p == "/status":
                docs = search.documents()
                for d in docs:
                    folder = ingest.FILES / d["id"]
                    d.update(
                        ocr=len(list(folder.glob("*.ocr"))),
                        pics=len(list(folder.glob("[0-9]*.jpg"))),
                    )
                return self.send(dict(app="SmartGuide", docs=docs))
            elif p == "/catalog":
                return self.send(
                    [
                        search.brief(r)
                        for r in sorted(
                            search.load(args.get("scope", "")), key=lambda r: r["first"]
                        )
                    ]
                )
            elif p == "/item":
                result = search.get(args["id"])
                return self.send(
                    result or {"error": "资料已停用或不存在"},
                    code=200 if result else 404,
                )
            elif re.fullmatch(
                r"/file/[a-f0-9]{64}/(s?\d+-\d+\.jpg|source\.pdf|source\.pptx|\d+\.txt)",
                p,
            ):
                _, _, doc, name = p.split("/")
                docrow = db.read(
                    "SELECT name FROM kb_document WHERE id=%s AND active=TRUE", (doc,)
                )
                if docrow:
                    file = ingest.FILES / doc / name
                    typ = {
                        ".jpg": "image/jpeg",
                        ".pdf": "application/pdf",
                        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                        ".txt": "text/plain; charset=utf-8",
                    }[file.suffix]
                    if file.is_file():
                        return self.send(
                            file.read_bytes(),
                            typ,
                            download=docrow[0]["name"]
                            if file.suffix == ".pptx"
                            else None,
                        )
            return self.send({}, code=404)
        except (ConnectionResetError, BrokenPipeError):
            return
        except Exception as e:
            traceback.print_exc()
            self.send(
                {
                    "error": str(e)
                    if isinstance(e, ValueError)
                    else "处理失败，请检查文件或查看控制台日志。"
                },
                code=400,
            )


def main():
    db.ensure()
    try:
        http = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            URL + "/status", timeout=3
        ) as res:
            if json.load(res).get("app") != "SmartGuide":
                raise
        webbrowser.open(URL)
        return
    for d in search.documents():
        if d["active"]:
            worker.submit(ingest.ocr, d["id"])
    if "--quiet" not in sys.argv:
        threading.Timer(0.45, lambda: webbrowser.open(URL)).start()
    print(URL, flush=True)
    http.serve_forever()


if __name__ == "__main__":
    main()
