"""End-to-end local test with a temporary SQLite database and synthetic material."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def smoke():
    modeldir = (
        Path(os.getenv("SMARTGUIDE_HOME", Path.home() / ".smartguide"))
        .expanduser()
        .resolve()
        / "model"
    )
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(SMARTGUIDE_HOME=root, SMARTGUIDE_DB="sqlite")
        import db
        import ingest
        import search
        from demo import generate
        from download_model import FILES

        assert db.HOME == Path(root).resolve()
        (db.HOME / "model").mkdir()
        for _, filename, _ in FILES:
            shutil.copyfile(modeldir / filename, db.HOME / "model" / filename)
        db.ensure()
        doc = db.HOME / "test.pptx"
        generate(doc)
        doc_id, _ = ingest.ingest(doc, "Office", "1")
        assert len(search.load()) == 3
        assert ingest.ingest(doc, "Office", "1")[0] == doc_id
        assert len(search.documents()) == 1
        (db.HOME / "aliases.json").write_text(
            '{"会议室预约":["订个会议室","会议操作"],"取消预约":["会议操作"]}',
            encoding="utf8",
        )
        answer = search.search("想订个会议室")
        assert answer["item"]["title"] == "会议室预约"
        assert answer["item"]["first"] == 1 and len(answer["item"]["steps"]) == 3
        assert search.search("会议操作")["state"] == "clarify"
        assert search.search("今天天气怎么样")["state"] == "none"
        messages = [
            ("initialize", {}),
            ("tools/list", {}),
            (
                "tools/call",
                {"name": "search_knowledge", "arguments": {"query": "投影仪借用"}},
            ),
        ]
        data = "".join(
            json.dumps(dict(jsonrpc="2.0", id=i, method=m, params=p)) + "\n"
            for i, (m, p) in enumerate(messages)
        )
        result = subprocess.run(
            [sys.executable, str(db.APP / "mcp_server.py")],
            input=data,
            text=True,
            encoding="utf8",
            capture_output=True,
            check=True,
            timeout=60,
        )
        responses = [json.loads(s)["result"] for s in result.stdout.splitlines()]
        assert len(responses[1]["tools"]) == 4
        assert json.loads(responses[2]["content"][0]["text"])["item"]["first"] == 3
        with db.connect("importer") as c, c.cursor() as q:
            q.execute("UPDATE kb_document SET active=0 WHERE id=%s", (doc_id,))
            c.commit()
        assert not search.load()
        print(
            "Passed: import, deduplication, retrieval, clarification, fallback, MCP and deactivation"
        )


if __name__ == "__main__":
    smoke()
