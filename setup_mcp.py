"""Opt-in local connector registration for the two existing Windows clients."""

import datetime
import json
import os
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

home = Path.home()
app = Path(__file__).resolve().parent
entry = dict(command=sys.executable, args=["-B", str(app / "mcp_server.py")])


def update(path, client):
    if not path.is_file():
        print(client, "未找到现有配置，跳过。")
        return
    old = path.read_bytes()
    text = old.decode("utf-8-sig")
    if client == "WorkBuddy":
        conf = json.loads(text)
        servers = conf.setdefault("mcpServers", {})
    else:
        servers = tomllib.loads(text).get("mcp_servers", {})
    if "smart_guide" in servers:
        print(client, "已有同名配置，跳过。")
        return
    if client == "WorkBuddy":
        servers["smart_guide"] = entry
        new = json.dumps(conf, indent=2, ensure_ascii=False) + "\n"
        assert json.loads(new)["mcpServers"]["smart_guide"] == entry
    else:
        new = (
            text.rstrip()
            + "\n\n[mcp_servers.smart_guide]\n"
            + "".join(
                k + " = " + json.dumps(v, ensure_ascii=False) + "\n"
                for k, v in entry.items()
            )
        )
        assert tomllib.loads(new)["mcp_servers"]["smart_guide"] == entry
    if path.read_bytes() != old:
        raise ValueError("配置已发生变化，请重新打开")
    backup = path.with_name(
        path.name
        + ".smartguide-"
        + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        + ".bak"
    )
    shutil.copy2(path, backup)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(new.encode("utf8"))
    os.replace(f.name, path)
    print(client, "已注册。备份位于", backup)


if __name__ == "__main__":
    print(
        "只读工具会允许所选客户端查询已启用的手册，包括提取原始图片。云端模型可能收到工具返回的资料。"
    )
    ans = input(
        "输入 1 注册 WorkBuddy，2 注册 Codex，3 注册两者，其他键退出 > "
    ).strip()
    if ans in ("1", "3"):
        update(home / ".workbuddy/mcp.json", "WorkBuddy")
    if ans in ("2", "3"):
        update(home / ".codex/config.toml", "Codex")
    if ans in ("1", "2", "3"):
        print("请重新打开所选客户端，按客户端提示授权。")
