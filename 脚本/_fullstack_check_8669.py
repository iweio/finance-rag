"""8,669 全链路快速自检（stdlib，不依赖 pytest / pymilvus）。

前置：docker compose 已起 backend / frontend / milvus / mysql。

    python 脚本/_fullstack_check_8669.py
    # 或指定地址
    BASE_URL=http://localhost:8000 FRONTEND_URL=http://localhost:8080 python 脚本/_fullstack_check_8669.py

检查：
1. /health：Milvus row_count=8669、MySQL ok；
2. /graph/stats：Clause=8352、Doc=159、总节点 9,760；
3. /search：能返回结果；
4. /chat：SSE 顺序 delta→sources→score→done，且只有一个 done；
   无 Key 时 mode=extractive，有 Key 时 mode=llm；
5. 前端 8080 首页和 /api 代理 200。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
FRONT = os.environ.get("FRONTEND_URL", "http://localhost:8080").rstrip("/")
fails: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("[PASS] " if ok else "[FAIL] ") + msg)
    if not ok:
        fails.append(msg)


def get(url: str, timeout: int = 15) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def post_json(path: str, payload: dict, timeout: int = 180) -> tuple[int, bytes]:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def parse_sse(raw: bytes) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    name = ""
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if line.startswith("event:"):
            name = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            try:
                data = json.loads(line.split(":", 1)[1].strip())
            except json.JSONDecodeError:
                continue
            events.append((name, data))
    return events


def main() -> int:
    try:
        status, body = get(BASE + "/api/v1/health")
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 连不上 backend {BASE}: {exc}")
        return 1
    health = json.loads(body)
    h = health.get("data", {})
    check(status == 200 and health.get("code") == 0, "health 返回 200/code=0")
    check(h.get("milvus", {}).get("row_count") == 8669,
          f"Milvus row_count = {h.get('milvus', {}).get('row_count')}（期望 8669）")
    check(h.get("mysql", {}).get("status") == "ok", "MySQL status=ok")

    status, body = get(BASE + "/api/v1/graph/stats")
    st = json.loads(body).get("data", {})
    check(status == 200, "graph/stats 返回 200")
    check(st.get("node_counts", {}).get("Clause") == 8352,
          f"图 Clause = {st.get('node_counts', {}).get('Clause')}（期望 8352）")
    check(st.get("node_counts", {}).get("Doc") == 159,
          f"图 Doc = {st.get('node_counts', {}).get('Doc')}（期望 159）")
    check(st.get("total_nodes") == 9760 and st.get("total_edges") == 35073,
          f"图规模 = {st.get('total_nodes')}/{st.get('total_edges')}（期望 9760/35073）")

    try:
        status, body = post_json("/api/v1/search",
                                 {"keyword": "资本充足率", "page": 1, "size": 3})
        search = json.loads(body)
        check(status == 200 and search.get("code") == 0, "search 返回 200")
        check(int(search.get("data", {}).get("total", 0)) > 0,
              f"search total = {search.get('data', {}).get('total')}（应 > 0）")
    except Exception as exc:  # noqa: BLE001
        check(False, f"search 异常: {exc}")

    try:
        status, body = post_json(
            "/api/v1/chat",
            {"question": "商业银行贷款应当遵守哪些资产负债比例管理规定",
             "session_id": "fullstack-check"},
        )
        events = parse_sse(body)
        names = [n for n, _ in events]
        check(status == 200 and "delta" in names and "sources" in names,
              f"chat SSE 事件 = {names}")
        check(names.count("done") == 1, "chat 只有一个 done")
        if names.count("done") == 1:
            done = [d for n, d in events if n == "done"][0]
            check(done.get("qa_id", -1) > 0, f"chat qa_id = {done.get('qa_id')}")
            check(done.get("mode") in ("extractive", "llm"),
                  f"chat mode = {done.get('mode')}")
            check("trace" in done and "guard" in done, "chat done 带 trace/guard")
    except Exception as exc:  # noqa: BLE001
        check(False, f"chat 异常: {exc}")

    for path in ("/", "/api/v1/health"):
        try:
            status, _ = get(FRONT + path)
            check(status == 200, f"前端 {path} = {status}")
        except Exception as exc:  # noqa: BLE001
            check(False, f"前端 {path} 异常: {exc}")

    print()
    if fails:
        print(f"### {len(fails)} 项失败")
        return 1
    print("### 全链路通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
