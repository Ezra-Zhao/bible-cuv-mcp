# 托管版（HTTP）运行说明

`server.py` 是本地 stdio 版；`server_http.py` 是同一套工具的托管版
HTTP 传输层（共用 `server.py` 的工具实现与 JSON-RPC 分发，行为一致）。
纯 Python 标准库，Python ≥ 3.9，无外部依赖。

## 启动

```bash
cp keys.json.example keys.json   # 填入真实 key 后再启动
python3 server_http.py           # 默认 127.0.0.1:8377
PORT=9000 HOST=0.0.0.0 python3 server_http.py   # 环境变量改端口/绑定
```

- 端点：`POST /mcp`（JSON-RPC 2.0，支持 initialize / tools/list /
  tools/call / ping，含批量请求；纯通知回 202）。
- 探针：`GET /health` → `{"status": "ok"}`，免鉴权，供 uptime 检查。
- 默认只绑 127.0.0.1：公网暴露请在前面放反向代理（如 Caddy / nginx）
  做 TLS，不要直接把明文 HTTP 端口开到公网。

## API key 与分层

key 配置在与 `server_http.py` 同目录的 `keys.json`（已 gitignore，
绝不提交真实 key）：

```json
{
  "keys": {
    "bcuv_free_xxxx": {"tier": "free", "daily_limit": 100},
    "bcuv_paid_xxxx": {"tier": "paid", "daily_limit": null}
  }
}
```

- 请求头：`Authorization: Bearer <key>`。缺 key 或 key 无效 → HTTP 401。
- `daily_limit` = 每 key 每日 `tools/call` 次数上限（initialize、
  tools/list、ping 不计）。`null` = 不限量。
- 免费层：100 次/日。付费层：按签约配置更高上限或不限量。
- 用量按日记在同目录 `usage.json`（日期 → key → 次数），进程重启
  不清零；超出上限 → HTTP 429。
- 日志只打 key 末 4 位掩码（如 `***x9f2`），绝不输出完整 key。

## 客户端配置示例

任何支持 Streamable HTTP 的 MCP 客户端，把远程 URL 与请求头填入即可：

```json
{
  "mcpServers": {
    "bible-cuv": {
      "url": "https://your-host.example.com/mcp",
      "headers": {
        "Authorization": "Bearer <your-api-key>"
      }
    }
  }
}
```

本地直连（无代理）时把 `url` 换成 `http://127.0.0.1:8377/mcp`。

## curl 冒烟

```bash
curl -s http://127.0.0.1:8377/health
curl -s -X POST http://127.0.0.1:8377/mcp \
  -H "Authorization: Bearer <your-api-key>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_passage","arguments":{"book":"约翰福音","chapter":3,"verse_start":16,"verse_end":16}}}'
```
