#!/usr/bin/env python3
"""bible-cuv-mcp 实测：真启动服务器走 JSON-RPC 调三个工具并断言。

期望值独立计算：默认从本仓 data/ 读；若环境变量 DATASET_DIR 指向
bible-cuv-dataset 克隆，则期望值改从原数据集读，与本仓自带数据交叉核对。

用法：python3 test_mcp.py
"""
import hashlib
import json
import os
import subprocess
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECT_DIR = os.environ.get("DATASET_DIR", os.path.join(HERE, "data"))
if os.path.basename(EXPECT_DIR.rstrip("/")) == "bible-cuv-dataset":
    EXPECT_BOOKS = os.path.join(EXPECT_DIR, "data", "books")
    EXPECT_INDEX = os.path.join(EXPECT_DIR, "books.json")
else:
    EXPECT_BOOKS = os.path.join(EXPECT_DIR, "books")
    EXPECT_INDEX = os.path.join(EXPECT_DIR, "books.json")

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  PASS {name}")
    else:
        failed += 1
        print(f"  FAIL {name} {detail}")


def load_expect_book(code):
    with open(os.path.join(EXPECT_BOOKS, f"{code}.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def expect_all():
    with open(EXPECT_INDEX, encoding="utf-8") as f:
        idx = json.load(f)
    out = []
    for b in idx:
        out.extend(load_expect_book(b["book_code"]))
    return out


class Client:
    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "server.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8")
        self.n = 0

    def call(self, method, params=None):
        self.n += 1
        req = {"jsonrpc": "2.0", "id": self.n, "method": method,
               "params": params or {}}
        self.proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        assert line, f"服务器无响应（{method}）"
        return json.loads(line)

    def notify(self, method):
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def tool(self, name, args):
        resp = self.call("tools/call", {"name": name, "arguments": args})
        assert "result" in resp, f"tools/call 无 result: {resp}"
        return resp["result"]

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)


def text_of(result):
    return result["content"][0]["text"]


def main():
    c = Client()
    try:
        # 1) initialize
        r = c.call("initialize", {"protocolVersion": "2024-11-05"})
        check("initialize serverInfo.name",
              r["result"]["serverInfo"]["name"] == "bible-cuv-mcp", str(r))
        c.notify("notifications/initialized")

        # 2) tools/list 恰好 3 个工具
        r = c.call("tools/list")
        names = sorted(t["name"] for t in r["result"]["tools"])
        check("tools/list == 3 tools",
              names == ["get_passage", "search_verses", "verse_of_the_day"],
              str(names))

        # 3) 取节逐字比对：约翰福音 1:1
        jhn = load_expect_book("JHN")
        exp11 = next(v for v in jhn if v["chapter"] == 1 and v["verse"] == 1)
        out = text_of(c.tool("get_passage",
                             {"book": "JHN", "chapter": 1,
                              "verse_start": 1, "verse_end": 1}))
        check("get_passage JHN 1:1 逐字", exp11["text"] in out, out)

        # 4) 节范围 1:1-3（中文名入参）
        out = text_of(c.tool("get_passage",
                             {"book": "约翰福音", "chapter": 1,
                              "verse_start": 1, "verse_end": 3}))
        ok = all(next(v for v in jhn if v["chapter"] == 1
                      and v["verse"] == n)["text"] in out for n in (1, 2, 3))
        check("get_passage 约翰福音 1:1-3 三节齐", ok, out)

        # 5) 创世记 1:1
        gen = load_expect_book("GEN")
        exp = next(v for v in gen if v["chapter"] == 1 and v["verse"] == 1)
        out = text_of(c.tool("get_passage",
                             {"book": "Genesis", "chapter": 1,
                              "verse_start": 1, "verse_end": 1}))
        check("get_passage GEN 1:1 逐字", exp["text"] in out, out)

        # 6) 繁体
        out = text_of(c.tool("get_passage",
                             {"book": "JHN", "chapter": 1, "verse_start": 1,
                              "verse_end": 1, "script": "traditional"}))
        check("get_passage 繁体 JHN 1:1", exp11["text_trad"] in out, out)

        # 7) 整章（不给节范围）
        psa23 = [v for v in load_expect_book("PSA") if v["chapter"] == 23]
        out = text_of(c.tool("get_passage", {"book": "诗篇", "chapter": 23}))
        check("get_passage 诗篇 23 整章节数",
              all(v["text"] in out for v in psa23) and len(psa23) == 6, out[:80])

        # 8) 检索计数与独立计数一致（神爱世人）
        allv = expect_all()
        check("期望全经节数 == 31103", len(allv) == 31103, str(len(allv)))
        kw = "神爱世人"
        exp_hits = [v for v in allv if kw in v["text"] or kw in v["text_trad"]]
        out = text_of(c.tool("search_verses", {"keyword": kw}))
        check("search 神爱世人 计数一致",
              f"共命中 {len(exp_hits)} 节" in out and len(exp_hits) >= 1, out[:80])
        check("search 神爱世人 含约翰福音 3:16",
              any(v["book_code"] == "JHN" and v["chapter"] == 3
                  and v["verse"] == 16 for v in exp_hits))

        # 9) 检索大词计数一致（耶和华，仅比总数行）
        kw2 = "耶和华"
        exp_n = sum(1 for v in allv if kw2 in v["text"] or kw2 in v["text_trad"])
        out = text_of(c.tool("search_verses", {"keyword": kw2, "limit": 5}))
        check("search 耶和华 总数一致", f"共命中 {exp_n} 节" in out,
              f"期望 {exp_n}，实际开头：{out[:60]}")

        # 10) 每日一节：确定性（同日两次同结果）＋与独立重算一致
        day = "2026-11-30"
        out1 = text_of(c.tool("verse_of_the_day", {"date": day}))
        out2 = text_of(c.tool("verse_of_the_day", {"date": day}))
        check("verse_of_the_day 同日两次一致", out1 == out2)
        idx = int(hashlib.sha256(day.encode()).hexdigest(), 16) % len(allv)
        v = allv[idx]
        check("verse_of_the_day 与独立重算一致",
              v["text"] in out1 and f"{v['book']} {v['chapter']}:{v['verse']}" in out1,
              out1)
        out3 = text_of(c.tool("verse_of_the_day", {"date": "2026-12-25"}))
        check("verse_of_the_day 异日有结果", len(out3) > 10, out3[:40])

        # 11) 坏书卷 → isError 且服务器不死
        r = c.tool("get_passage", {"book": "不存在的书", "chapter": 1})
        check("坏书卷 isError", r.get("isError") is True, str(r))
        out = text_of(c.tool("get_passage",
                             {"book": "JHN", "chapter": 1,
                              "verse_start": 1, "verse_end": 1}))
        check("报错后服务器仍可用", exp11["text"] in out)

        # 12) 越界章节
        r = c.tool("get_passage", {"book": "JHN", "chapter": 99})
        check("越界章节 isError", r.get("isError") is True, str(r))

        # 13) 越界节范围
        r = c.tool("get_passage", {"book": "JHN", "chapter": 1,
                                   "verse_start": 1, "verse_end": 999})
        check("越界节范围 isError", r.get("isError") is True, str(r))

        # 14) 坏日期
        r = c.tool("verse_of_the_day", {"date": "2026-13-40"})
        check("坏日期 isError", r.get("isError") is True, str(r))

        # 15) 未知方法 → JSON-RPC -32601
        r = c.call("no/such_method")
        check("未知方法 -32601",
              r.get("error", {}).get("code") == -32601, str(r))

        # 16) 未知工具 → isError
        r = c.tool("no_such_tool", {})
        check("未知工具 isError", r.get("isError") is True, str(r))
    finally:
        c.close()

    print(f"\n断言结果：{passed} PASS / {failed} FAIL（共 {passed + failed}）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
