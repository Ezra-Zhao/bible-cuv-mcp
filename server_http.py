#!/usr/bin/env python3
"""bible-cuv-mcp — 托管版 HTTP 传输层（与 server.py 的 stdio 版共用工具实现）

在 server.py 的 JSON-RPC 分发（dispatch）外面包一层 HTTP：

- POST /mcp   MCP Streamable-HTTP 风格的 JSON-RPC 端点，需 API key。
- GET  /health 存活探针，免鉴权，回 {"status": "ok"}。
- 鉴权：Authorization: Bearer <key>；key 配置在同目录 keys.json，
  每 key 有 tier（free/paid）与 daily_limit（每日 tools/call 上限，
  null = 不限）。用量按日记到同目录 usage.json。
- 纯 Python 标准库，Python ≥ 3.9；默认只绑 127.0.0.1（前面放反向代理
  做 TLS 与公网暴露），端口 PORT（默认 8377）、绑定地址 HOST 环境变量。

日志只打 key 的末 4 位掩码，绝不输出完整 key。
"""

import json
import os
import sys
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import server as core  # noqa: E402  复用 stdio 版的工具与 dispatch

KEYS_PATH = os.path.join(HERE, "keys.json")
USAGE_PATH = os.path.join(HERE, "usage.json")
MAX_BODY = 1 << 20  # 1 MiB 请求体上限

_lock = threading.Lock()
_keys = {}    # key -> {"tier": str, "daily_limit": int|None}
_usage = {}   # "YYYY-MM-DD" -> {key: count}


def log(*args):
    print(*args, file=sys.stderr, flush=True)


def mask(key):
    return "***" + key[-4:] if len(key) >= 4 else "***"


# ---------------------------------------------------------------- 配置/用量

def load_keys():
    global _keys
    if not os.path.exists(KEYS_PATH):
        raise SystemExit(
            f"找不到 {KEYS_PATH}：请先 cp keys.json.example keys.json 并填入真实 key。"
        )
    with open(KEYS_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    keys = cfg.get("keys")
    if not isinstance(keys, dict) or not keys:
        raise SystemExit("keys.json 格式不对：需要非空的 {\"keys\": {...}}。")
    for k, v in keys.items():
        if not isinstance(v, dict) or v.get("tier") not in ("free", "paid"):
            raise SystemExit(f"keys.json 中 key {mask(k)} 的 tier 必须是 free 或 paid。")
        limit = v.get("daily_limit")
        if limit is not None and (not isinstance(limit, int)
                                  or isinstance(limit, bool) or limit < 0):
            raise SystemExit(f"keys.json 中 key {mask(k)} 的 daily_limit 必须是非负整数或 null。")
    _keys = keys


def load_usage():
    global _usage
    if os.path.exists(USAGE_PATH):
        try:
            with open(USAGE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                _usage = data
        except (json.JSONDecodeError, OSError) as e:
            log(f"警告：usage.json 读取失败（{e}），从零计数。")
            _usage = {}


def _save_usage_locked():
    tmp = USAGE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_usage, f, ensure_ascii=False)
    os.replace(tmp, USAGE_PATH)


def try_consume(key, n):
    """尝试为 key 预扣 n 次今日额度。返回 True=放行，False=超限。

    在锁内完成「检查+计数+落盘」，并发下不会超发。
    daily_limit 为 None 表示不限量（仍计数，便于运营统计）。
    """
    if n <= 0:
        return True
    limit = _keys[key].get("daily_limit")
    today = date.today().isoformat()
    with _lock:
        day = _usage.setdefault(today, {})
        used = day.get(key, 0)
        if limit is not None and used + n > limit:
            return False
        day[key] = used + n
        # 只保留最近 7 天，避免 usage.json 无限增长（按日期差删，不靠字典序）
        cutoff = (date.today() - timedelta(days=7)).isoformat()
        for old in [d for d in _usage if d < cutoff]:
            del _usage[old]
        _save_usage_locked()
        return True


# ---------------------------------------------------------------- HTTP 层

def rpc_error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def count_tool_calls(payload):
    items = payload if isinstance(payload, list) else [payload]
    return sum(1 for it in items
               if isinstance(it, dict) and it.get("method") == "tools/call")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "bible-cuv-mcp-http/1.0"
    timeout = 30  # 连接读写超时，防慢速连接长期占线程（Slowloris）

    # -- 基础设施 ------------------------------------------------------
    def log_message(self, fmt, *args):  # 走我们自己的 stderr 日志
        log(f"{self.client_address[0]} {fmt % args}")

    def _send_json(self, status, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_empty(self, status):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _authed_key(self):
        """校验 Authorization: Bearer <key>，返回 key 或 None。"""
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return None
        key = auth[len("Bearer "):].strip()
        return key if key in _keys else None

    # -- 路由 ----------------------------------------------------------
    def do_GET(self):
        if urlsplit(self.path).path == "/health":
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(404, rpc_error(None, -32601, "Not found"))

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if urlsplit(self.path).path != "/mcp":
            # 不读请求体，直接断开，避免残余字节污染 keep-alive 流
            if length > 0:
                self.close_connection = True
            self._send_json(404, rpc_error(None, -32601, "Not found"))
            return
        if length > MAX_BODY:
            # 不读超大请求体，且必须断开连接，否则残余字节会污染 keep-alive 流
            self.close_connection = True
            self._send_json(413, rpc_error(None, -32600, "Request too large"))
            return
        # 先鉴权再读体：未授权直接拒绝并断开，不给慢速大请求体占线程的机会
        key = self._authed_key()
        if key is None:
            if length > 0:
                self.close_connection = True
            log("401 未授权请求（key 缺失或无效）")
            self._send_json(401, rpc_error(
                None, -32001, "Unauthorized: missing or invalid API key"))
            return
        if length <= 0:
            self._send_json(400, rpc_error(None, -32700, "Parse error: empty body"))
            return
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, rpc_error(None, -32700, "Parse error"))
            return
        if not isinstance(payload, (dict, list)):
            self._send_json(400, rpc_error(None, -32600, "Invalid request"))
            return
        if isinstance(payload, list) and not payload:
            # JSON-RPC 2.0 §6：空批处理必须回 -32600，不是 202
            self._send_json(400, rpc_error(
                None, -32600, "Invalid request: empty batch"))
            return

        n_calls = count_tool_calls(payload)
        if n_calls and not try_consume(key, n_calls):
            limit = _keys[key].get("daily_limit")
            log(f"429 key {mask(key)} 超出每日上限 {limit}")
            self._send_json(429, rpc_error(
                None, -32002,
                f"Daily limit exceeded: {limit} tools/call per day for this key"))
            return
        if n_calls:
            log(f"{self.command} key {mask(key)} tools/call x{n_calls}")

        items = payload if isinstance(payload, list) else [payload]
        responses = []
        for item in items:
            if not isinstance(item, dict):
                responses.append(rpc_error(None, -32600, "Invalid request"))
                continue
            try:
                resp = core.dispatch(item)
            except Exception as e:  # dispatch 内部异常也不许打死 handler
                log(f"内部调度异常：{type(e).__name__}: {e}")
                resp = rpc_error(item.get("id"), -32603, "Internal error")
            if resp is not None:
                responses.append(resp)
        if not responses:  # 纯通知，按 Streamable HTTP 约定回 202 无体
            self._send_empty(202)
        elif isinstance(payload, list):
            self._send_json(200, responses)
        else:
            self._send_json(200, responses[0])


def main():
    load_keys()
    load_usage()
    core.load_index()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8377"))
    httpd = ThreadingHTTPServer((host, port), Handler)
    log(f"{core.SERVER_NAME} http transport ready on http://{host}:{port}/mcp "
        f"({len(_keys)} keys loaded)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
