# SmartGuide · 智查助手

把 PDF 操作手册和 PPTX 培训材料变成可在本机搜索的图文教程。输入「我想订个会议室」，从匹配的章节里查看菜单路径、步骤、图示和页码。多个入口容易混淆时，可以先选场景，再看说明。

**Local-first Chinese manual search.** Import PDF and PPTX files, search with local embeddings and OCR, inspect the original pages, or connect an MCP client. No hosted LLM or API key is required.

## 快速开始

建议使用 Python 3.12 及 64 位 Windows。以下命令适用于 PowerShell。

```powershell
git clone https://github.com/PacOcean-Dongze/SmartGuide.git
cd SmartGuide
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe download_model.py
.\.venv\Scripts\python.exe demo.py
.\.venv\Scripts\python.exe server.py
```

首次安装依赖和下载模型需要联网。下载脚本校验两个文件的 SHA-256。之后可断网运行。访问 [本机查询页](http://127.0.0.1:18761/)，选择「导入手册」，导入刚生成的 `demo.pptx`，所属系统填「办公服务」，再搜索「会议室预约」或「投影仪借用」。示例完全虚构。按 Ctrl+C 停止网页服务。

若默认地址已被其他实例占用，请在启动前设置 `$env:SMARTGUIDE_PORT="18762"`。其他系统可使用虚拟环境的 `bin/python`，目前主要在 Windows 上验证。

## 工作方式

1. 按编号标题或页面提取 PDF 内容，按幻灯片整理 PPTX。记录文档指纹、版本、页码、原始图示和文本。
2. 使用量化 BGE 中文向量、相邻字匹配、字符串相似度、OCR 文字和自定义别名综合排序。
3. 匹配后展示原文提取的步骤与注意事项。遇到近似选项会请求确认，证据较弱时提示未找到。支持查看 PDF 原页、幻灯片文字、原始图片和其他版本的关联条目。

应用适合个人、小规模手册库。查询时在内存中对比向量。结果受文档结构、OCR 和相似度阈值影响。扫描页、复杂表格及跨页图示请核对原件。系统不会自动判断版本是否生效，也不执行手册里的操作。

## 本地数据和别名

默认数据目录为当前用户目录下的 `.smartguide`，可通过 `SMARTGUIDE_HOME` 改到仓库外的其他位置。下载模型、网页服务和 MCP 应使用相同配置。原件、图片、OCR 文本、模型和默认 SQLite 库均存放在这里。可在此目录创建 UTF-8 编码的 `aliases.json`，键须与实际条目名称一致。

```json
{
  "会议室预约": ["订个会议室", "订会议室", "会议操作"],
  "取消预约": ["取消预订", "会议操作"]
}
```

现在输入「会议操作」会列出两种选择。更新资料时先核对新版本，再在「文档管理」停用旧版。停用保留本地文件。浏览器本地保存收藏和最近查询。

### 可选 MySQL

公开版默认使用 SQLite。需要 MySQL 时，请先在本机建立独立的 utf8mb4 数据库，为应用分配该库的建表、读取、插入和更新权限。由运行环境提供下列变量，首次启动网页服务时自动建表。

| 环境变量 | 用途 |
| --- | --- |
| SMARTGUIDE_DB | 设为 `mysql` |
| SMARTGUIDE_MYSQL_DATABASE | 默认 `smart_guide` |
| SMARTGUIDE_MYSQL_PORT | 默认 `3306`，仅连接 127.0.0.1 |
| SMARTGUIDE_MYSQL_USER / SMARTGUIDE_MYSQL_PASSWORD | 导入和维护账号 |
| SMARTGUIDE_READER_USER / SMARTGUIDE_READER_PASSWORD | 可选的独立只读账号，建议 MCP 单独使用 |

切换数据库不会迁移已有条目。原始文件与模型仍需保存在本机。请勿将数据库凭据加入代码仓库。

### 接入 AI 助手

先启动网页并完成导入。用同一虚拟环境的 Python 启动 `mcp_server.py` 即可接入支持 stdio 的客户端。也可运行 `python setup_mcp.py`（使用已安装依赖的虚拟环境），按提示选择 WorkBuddy 或 Codex。脚本会备份已有配置并添加 `smart_guide`，遇到同名配置会跳过。自定义环境变量须由客户端传入。

| 工具 | 功能 |
| --- | --- |
| `list_manuals` | 列出已启用的手册 |
| `search_knowledge` | 返回匹配结果、澄清选项或无依据状态 |
| `get_operation` | 根据条目 ID 读取完整步骤与来源 |
| `get_operation_image` | 根据条目 ID 和图名提取图片 |

**隐私边界**　网页仅监听本机，无账号登录，文件未额外加密。限在可信个人设备上使用，仅导入可信文件。请勿把服务直接暴露到公网。云端 AI 客户端可能将工具返回的文本和截图发送给模型提供方，启用前请核对数据使用权限。不要在公开 Issue 中附带真实业务资料。

## 验证

下载模型后运行 `python test_smoke.py`。测试使用临时 SQLite 数据库和自动生成的幻灯片，覆盖导入去重、检索、歧义澄清、无匹配、MCP 调用和文档停用。

## 致谢与许可

混合检索、关联上下文和出处定位的设计参考了 [腾讯 WeKnora](https://github.com/Tencent/WeKnora)。使用 [BGE-small-zh-v1.5 的 ONNX 量化版](https://huggingface.co/Xenova/bge-small-zh-v1.5)、[RapidOCR](https://github.com/RapidAI/RapidOCR)、PDFium 和 python-pptx。

项目源码采用 [MIT 许可证](LICENSE)。模型、依赖和自行导入的手册各自遵循其许可。本仓库不包含业务文档、预构建的知识库或模型权重。
