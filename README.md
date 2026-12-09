# bible-cuv-mcp

**和合本圣经 MCP 服务器** — 给你的产品加上中文圣经能力：完整的和合本全文接口，
为做圣经应用、教会网站、AI 读经产品的开发者与机构内容团队而备。
两种用法：克隆到本地自托管（离线可用、零依赖），或直接连托管端点（免安装，填一条 URL 就能用）。

[English](README.en.md)

[![Ezra-Zhao/bible-cuv-mcp MCP server](https://glama.ai/mcp/servers/Ezra-Zhao/bible-cuv-mcp/badges/score.svg)](https://glama.ai/mcp/servers/Ezra-Zhao/bible-cuv-mcp)

[![GitHub stars](https://img.shields.io/github/stars/Ezra-Zhao/bible-cuv-mcp?style=social)](https://github.com/Ezra-Zhao/bible-cuv-mcp/stargazers) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) ![Python](https://img.shields.io/badge/python-%3E%3D3.9-blue)

> **底本口径（请先读）**
> 本服务器的经文来自 [bible-cuv-dataset](https://github.com/Ezra-Zhao/bible-cuv-dataset)，
> 底本为 **1919 年和合本译文（圣经公会电子本字形）**：译文是 1919 年官话和合本，
> 字形为圣经公会通行电子本的规范化字形——不是 1919 年印本逐字原貌，
> 也不是 1988 年新标点本。全部已知偏离在数据集仓的 DEVIATIONS.md 中逐项公开。

## 可以用它做什么

- **圣经应用内查经**：用户在应用里点开任意书卷章节，经文即时呈现；查一个词，
  全经命中一次列清——不用自己维护一份经文数据库，也不用担心底本来源说不清。
- **教会网站每日金句**：`verse_of_the_day` 按日期确定性选取，同一天任何机器上
  都是同一节，网站、公众号、群发消息三处口径天然一致，不用人工排期。
- **AI 读经产品取经文**：让 AI 助手回答读经问题时引用真实经文，而不是凭记忆
  生成——经文逐节从本地数据直取，可回源核对。

## 两种用法

| | 自托管（免费、开源） | 托管版（免安装） |
|---|---|---|
| 适合谁 | 能在本地跑 Python 的开发者 | 不想装环境、想接入即用的产品与团队 |
| 怎么用 | 克隆本仓，`python3 server.py`（见下方「快速开始」） | 任何 MCP 客户端填端点 `https://church-a.tailc50592.ts.net:8443/mcp`＋一把 key |
| 费用 | $0，数据与代码全开源 | 免费试用（每日 100 次）；个人档 $15/月，付款通道开通中，先邮件申请 key |

托管版的试用 key 与配置示例见文末「托管版（免安装）」一节与 [HOSTED.md](HOSTED.md)。

## 这是什么

一个 [Model Context Protocol](https://modelcontextprotocol.io)（MCP）服务器，
把 66 卷 / 1,189 章 / 31,103 节和合本全文放在本地，供 Claude Code、Codex、
Cursor 等 MCP 客户端直接调用：查经文、搜关键词、取每日一节；
本地运行时全程不联网、不调任何 API（托管版经网络接入，见上）。

- **纯 Python 标准库实现**，无外部依赖，Python ≥ 3.9 即可运行；
- **数据随仓自带**（`data/` 目录，约 11 MB），克隆下来就能用；
- stdio 传输，手写 JSON-RPC（initialize / tools/list / tools/call）。

## 三个工具

| 工具 | 做什么 | 主要参数 |
|---|---|---|
| `get_passage` | 按书卷/章/节取经文，支持节范围 | `book`（三字母码 `JHN`／中文名「约翰福音」／英文名 `John`）、`chapter`、`verse_start`、`verse_end`、`script`（`simplified` 默认／`traditional`） |
| `search_verses` | 关键词检索（简繁双字段都查），返回命中总数与前若干节 | `keyword`、`limit`（默认 20，上限 100）、`testament`（`OT`／`NT`，可选） |
| `verse_of_the_day` | 每日一节：`SHA-256(日期) mod 全经节数` 确定性选取，同一日期在任何机器上永远同一节 | `date`（`YYYY-MM-DD`，默认今天） |

调用示例（经文为数据集原文）：

- `get_passage {book: "约翰福音", chapter: 1, verse_start: 1, verse_end: 3}` →
  「太初有道，道与神同在，道就是神。……」
- `search_verses {keyword: "神爱世人"}` → 共命中 1 节：约翰福音 3:16
- `verse_of_the_day {date: "2026-11-30"}` → 历代志上 21:28

## 快速开始

```bash
git clone https://github.com/Ezra-Zhao/bible-cuv-mcp.git
cd bible-cuv-mcp
python3 server.py        # 启动后等待 MCP 客户端连接（stdio）
python3 test_mcp.py      # 自带实测：真调三个工具，21 项断言
```

## 接入配置

把下面片段里的路径换成你克隆到的实际路径。

**Claude Code**

```bash
claude mcp add bible-cuv -- python3 /path/to/bible-cuv-mcp/server.py
```

或写进 `.mcp.json` / `~/.claude.json`：

```json
{
  "mcpServers": {
    "bible-cuv": {
      "command": "python3",
      "args": ["/path/to/bible-cuv-mcp/server.py"]
    }
  }
}
```

**Codex**（`~/.codex/config.toml`）

```toml
[mcp_servers.bible-cuv]
command = "python3"
args = ["/path/to/bible-cuv-mcp/server.py"]
```

**Cursor**（`.cursor/mcp.json`，与上面的 JSON 片段同形）

```json
{
  "mcpServers": {
    "bible-cuv": {
      "command": "python3",
      "args": ["/path/to/bible-cuv-mcp/server.py"]
    }
  }
}
```

## 数据与许可

- **数据**：来自 [bible-cuv-dataset](https://github.com/Ezra-Zhao/bible-cuv-dataset)
  v1.0.0（66 卷 JSONL + 书卷索引，原样随仓附带），许可
  **CC BY 4.0**（署名数据集仓），见 [DATA-LICENSE.md](DATA-LICENSE.md)。
- **代码**：MIT © 2026 Guangyi Zhao，见 [LICENSE](LICENSE)。
- 经文本身为 1919 年译文，早已进入公有领域；本仓的标注口径见文首。

## 文件清单

```
server.py          MCP 服务器（标准库，手写 JSON-RPC）
test_mcp.py        实测脚本（21 项断言，期望值独立从数据重算）
data/books.json    书卷索引（66 卷）
data/books/*.jsonl 66 卷经文，一行一节（text 简体 / text_trad 繁体）
```

## 托管版（免安装）

不想在本地装 Python？直接用托管端点，任何 MCP 客户端填一条 URL 即可：

- 端点：`https://church-a.tailc50592.ts.net:8443/mcp`
- 鉴权：请求头 `Authorization: Bearer <key>`
- 免费试用 key（每日 100 次，全网共享额度）：`bk-free-e318ed2db74f16f78bab5543b4685026`
- 个人档 $15/月（额度放大＋优先支持）：付款通道开通中，先邮件 ezra777.zhao@gmail.com 申请 key。

客户端配置示例见 [HOSTED.md](HOSTED.md)。
