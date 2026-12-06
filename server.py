#!/usr/bin/env python3
"""bible-cuv-mcp — 和合本圣经 MCP 服务器（本地运行，离线可用）

把 bible-cuv-dataset（1919 年和合本译文·圣经公会电子本字形，
66 卷 / 1,189 章 / 31,103 节）包成 Model Context Protocol 服务器。

- 纯 Python 标准库实现，无外部依赖，Python ≥ 3.9。
- 传输：stdio，newline-delimited JSON-RPC 2.0（MCP stdio 约定）。
- 数据随仓自带（data/ 目录），运行时不联网。

工具：
  get_passage      按书卷/章/节取经文（支持节范围、简繁）
  search_verses    关键词检索经文（简繁双字段）
  verse_of_the_day 每日一节（按日期确定性选取，算法见函数注）

数据许可 CC BY 4.0（署名 bible-cuv-dataset）；代码 MIT © 2026 Guangyi Zhao。
"""

import hashlib
import json
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
SERVER_NAME = "bible-cuv-mcp"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSION = "2024-11-05"
BASE_TEXT_LABEL = "1919 年和合本译文（圣经公会电子本字形）"

_index = None          # books.json 内容（list[dict]）
_book_by_key = {}      # 归一化键 -> book 条目
_book_cache = {}       # book_code -> list[verse dict]
_all_verses = None     # 全经有序列表（检索/每日一节用，懒加载）


class ToolError(Exception):
    """工具级错误：回 isError 结果，不中断服务器。"""


def log(*args):
    print(*args, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- 数据层

def load_index():
    global _index
    if _index is None:
        with open(os.path.join(DATA_DIR, "books.json"), encoding="utf-8") as f:
            _index = json.load(f)
        for b in _index:
            _book_by_key[b["book_code"].upper()] = b
            _book_by_key[b["book"]] = b
            _book_by_key[b["book_en"].lower()] = b
    return _index


def resolve_book(name):
    """书卷名解析：接受三字母码（JHN）、中文名（约翰福音）、英文名（John）。"""
    load_index()
    if not isinstance(name, str) or not name.strip():
        raise ToolError("参数 book 不能为空，请给出书卷名、三字母码或英文名。")
    key = name.strip()
    for cand in (key.upper(), key, key.lower()):
        if cand in _book_by_key:
            return _book_by_key[cand]
    raise ToolError(
        f"找不到书卷「{name}」。可用三字母码（如 GEN、PSA、JHN）、"
        "中文名（如 创世记、诗篇、约翰福音）或英文名（如 Genesis、John）。"
    )


def load_book(code):
    if code not in _book_cache:
        path = os.path.join(DATA_DIR, "books", f"{code}.jsonl")
        verses = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    verses.append(json.loads(line))
        _book_cache[code] = verses
    return _book_cache[code]


def all_verses():
    global _all_verses
    if _all_verses is None:
        _all_verses = []
        for b in load_index():
            _all_verses.extend(load_book(b["book_code"]))
    return _all_verses


def verse_text(v, script):
    return v["text_trad"] if script == "traditional" else v["text"]


def ref_of(v):
    return f"{v['book']} {v['chapter']}:{v['verse']}"


# ---------------------------------------------------------------- 工具

def tool_get_passage(args):
    book = resolve_book(args.get("book"))
    chapter = args.get("chapter")
    if not isinstance(chapter, int) or isinstance(chapter, bool):
        raise ToolError("参数 chapter 必须是整数（章号）。")
    if chapter < 1 or chapter > book["chapters"]:
        raise ToolError(
            f"{book['book']}共 {book['chapters']} 章，没有第 {chapter} 章。"
        )
    script = args.get("script", "simplified")
    if script not in ("simplified", "traditional"):
        raise ToolError("参数 script 只能是 simplified 或 traditional。")
    verses = [v for v in load_book(book["book_code"]) if v["chapter"] == chapter]
    if not verses:
        raise ToolError(f"{book['book']}第 {chapter} 章没有数据。")
    max_verse = max(v["verse"] for v in verses)
    start = args.get("verse_start", 1)
    end = args.get("verse_end", max_verse)
    for label, val in (("verse_start", start), ("verse_end", end)):
        if not isinstance(val, int) or isinstance(val, bool):
            raise ToolError(f"参数 {label} 必须是整数（节号）。")
    if start < 1 or end > max_verse or start > end:
        raise ToolError(
            f"{book['book']}第 {chapter} 章共 {max_verse} 节，"
            f"节范围 {start}-{end} 不合法。"
        )
    picked = [v for v in verses if start <= v["verse"] <= end]
    lines = [f"{ref_of(picked[0]).rsplit(':', 1)[0]}:{start}"
             + (f"-{end}" if end != start else "")]
    for v in picked:
        lines.append(f"{v['verse']} {verse_text(v, script)}")
    lines.append(f"—— {BASE_TEXT_LABEL}")
    return "\n".join(lines)


def tool_search_verses(args):
    keyword = args.get("keyword")
    if not isinstance(keyword, str) or not keyword.strip():
        raise ToolError("参数 keyword 不能为空。")
    keyword = keyword.strip()
    limit = args.get("limit", 20)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ToolError("参数 limit 必须是正整数。")
    limit = min(limit, 100)
    testament = args.get("testament")
    if testament is not None and testament not in ("OT", "NT"):
        raise ToolError("参数 testament 只能是 OT、NT 或不填。")
    hits = []
    for v in all_verses():
        if testament and v["testament"] != testament:
            continue
        if keyword in v["text"] or keyword in v["text_trad"]:
            hits.append(v)
    lines = [f"关键词「{keyword}」共命中 {len(hits)} 节"
             + (f"，以下列出前 {limit} 节：" if len(hits) > limit else "：")]
    for v in hits[:limit]:
        lines.append(f"{ref_of(v)} {v['text']}")
    lines.append(f"—— {BASE_TEXT_LABEL}")
    return "\n".join(lines)


def tool_verse_of_the_day(args):
    """每日一节：idx = SHA-256(日期字符串) mod 全经节数。

    同一日期在任何机器上永远选到同一节；不依赖随机数与本地状态。
    """
    day = args.get("date")
    if day is None:
        day = date.today().isoformat()
    if not isinstance(day, str):
        raise ToolError("参数 date 必须是 YYYY-MM-DD 字符串。")
    try:
        date.fromisoformat(day)
    except ValueError:
        raise ToolError(f"日期「{day}」格式不对，请用 YYYY-MM-DD。")
    verses = all_verses()
    idx = int(hashlib.sha256(day.encode("utf-8")).hexdigest(), 16) % len(verses)
    v = verses[idx]
    return (f"{day} 每日一节\n{ref_of(v)} {v['text']}\n"
            f"—— {BASE_TEXT_LABEL}")


TOOLS = [
    {
        "name": "get_passage",
        "description": "按书卷、章、节取和合本经文（可给节范围；支持简体/繁体）。"
                       "Get Bible verses by book/chapter/verse range (CUV).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "book": {"type": "string",
                         "description": "书卷：三字母码（JHN）、中文名（约翰福音）或英文名（John）"},
                "chapter": {"type": "integer", "description": "章号"},
                "verse_start": {"type": "integer", "description": "起始节（默认 1）"},
                "verse_end": {"type": "integer", "description": "结束节（默认本章末节）"},
                "script": {"type": "string", "enum": ["simplified", "traditional"],
                           "description": "简体 simplified（默认）或繁体 traditional"},
            },
            "required": ["book", "chapter"],
        },
        "handler": tool_get_passage,
    },
    {
        "name": "search_verses",
        "description": "按关键词检索和合本经文（简繁双字段都查），返回命中总数与前若干节。"
                       "Search CUV verses by keyword.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "关键词"},
                "limit": {"type": "integer", "description": "最多返回几节（默认 20，上限 100）"},
                "testament": {"type": "string", "enum": ["OT", "NT"],
                              "description": "只查旧约 OT 或新约 NT（可选）"},
            },
            "required": ["keyword"],
        },
        "handler": tool_search_verses,
    },
    {
        "name": "verse_of_the_day",
        "description": "每日一节：按日期确定性选取一节经文（同一日期永远同一节）。"
                       "Deterministic verse of the day for a date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {"type": "string",
                         "description": "日期 YYYY-MM-DD（默认今天）"},
            },
        },
        "handler": tool_verse_of_the_day,
    },
]

_TOOL_MAP = {t["name"]: t for t in TOOLS}


# ---------------------------------------------------------------- MCP 层

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def result(req_id, payload):
    send({"jsonrpc": "2.0", "id": req_id, "result": payload})


def error(req_id, code, message):
    send({"jsonrpc": "2.0", "id": req_id,
          "error": {"code": code, "message": message}})


def _result_obj(req_id, payload):
    return {"jsonrpc": "2.0", "id": req_id, "result": payload}


def _error_obj(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def dispatch(req):
    """处理一条 JSON-RPC 请求，返回响应 dict；通知返回 None。

    stdio 传输（handle）与 HTTP 传输（server_http.py）共用此入口，
    保证两种传输行为一致。
    """
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "initialize":
        return _result_obj(req_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        })
    elif method == "ping":
        if req_id is not None:
            return _result_obj(req_id, {})
    elif method == "tools/list":
        return _result_obj(req_id, {"tools": [
            {k: t[k] for k in ("name", "description", "inputSchema")}
            for t in TOOLS
        ]})
    elif method == "tools/call":
        name = params.get("name")
        tool = _TOOL_MAP.get(name)
        if tool is None:
            return _result_obj(req_id, {
                "content": [{"type": "text",
                             "text": f"未知工具：{name}"}],
                "isError": True,
            })
        try:
            text = tool["handler"](params.get("arguments") or {})
            return _result_obj(req_id,
                               {"content": [{"type": "text", "text": text}]})
        except ToolError as e:
            return _result_obj(req_id, {
                "content": [{"type": "text", "text": str(e)}],
                "isError": True,
            })
        except Exception as e:  # 兜底：任何异常都不许打死服务器
            return _result_obj(req_id, {
                "content": [{"type": "text",
                             "text": f"服务器内部错误：{type(e).__name__}: {e}"}],
                "isError": True,
            })
    elif req_id is not None:
        if isinstance(method, str) and method.startswith("notifications/"):
            return None
        return _error_obj(req_id, -32601, f"Method not found: {method}")
    # 无 id 的通知（notifications/*）不回响应
    return None


def handle(req):
    resp = dispatch(req)
    if resp is not None:
        send(resp)


def main():
    load_index()
    log(f"{SERVER_NAME} {SERVER_VERSION} ready "
        f"({len(_index)} books, data: {DATA_DIR})")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            error(None, -32700, "Parse error")
            continue
        if isinstance(req, list):  # 批量请求逐条处理
            for item in req:
                handle(item)
        else:
            handle(req)


if __name__ == "__main__":
    main()
