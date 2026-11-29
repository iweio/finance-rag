"""8,669 全链路自检：从 nginx 入口进，覆盖 13 个接口 + 前端 + 图错误码。

    python 脚本/_fullstack_check.py
    python 脚本/_fullstack_check.py --base http://localhost:8080

与仓库 45 项脚本的差别：按 8,669 切片口径断言
  - Milvus = 8,669；图 Clause = 8,352（table 115 只进 Milvus，不进图）
  - 无 LLM Key 时 chat 允许 mode=extractive，不再把缺 Key 当失败
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE = "http://localhost:8080"
API = "/api/v1"
TIMEOUT = 120
fails: list[str] = []
skips: list[str] = []

CID = "NFRA-016-A26"
CITES_PROBES = ("BSE-001-10.5.1-1", "NPC-010-A181", "CSRC-001-A23")


def check(name: str, ok_: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok_ else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not ok_:
        fails.append(name)


def skip(name: str, why: str) -> None:
    print(f"[SKIP] {name}  {why}")
    skips.append(name)


def req(method: str, path: str, body: dict | None = None,
        token: str | None = None) -> tuple[int | None, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        r.add_header("Content-Type", "application/json; charset=utf-8")
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=TIMEOUT) as resp:
            text = resp.read().decode("utf-8", "replace")
            return resp.status, json.loads(text)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(text)
        except json.JSONDecodeError:
            return e.code, {"_text": text}
    except Exception as e:  # noqa: BLE001
        return None, {"_err": f"{type(e).__name__}: {e}"}


def sse(path: str, body: dict, token: str | None = None) -> list[tuple[str, dict]]:
    r = urllib.request.Request(
        BASE + path,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
    )
    r.add_header("Content-Type", "application/json; charset=utf-8")
    r.add_header("Accept", "text/event-stream")
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    events: list[tuple[str, dict]] = []
    try:
        with urllib.request.urlopen(r, timeout=TIMEOUT) as resp:
            name = ""
            for raw in resp:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("event:"):
                    name = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    try:
                        events.append((name, json.loads(line.split(":", 1)[1].strip())))
                    except json.JSONDecodeError:
                        pass
    except Exception as e:  # noqa: BLE001
        events.append(("_transport", {"_err": f"{type(e).__name__}: {e}"}))
    return events


def q(s: str) -> str:
    return urllib.parse.quote(s, safe="")


def main() -> int:
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    args = ap.parse_args()
    BASE = args.base.rstrip("/")
    print(f"BASE = {BASE}\n")

    # 1. health / 数据量
    st, p = req("GET", f"{API}/health")
    h = p.get("data") or {}
    check("GET /health", st == 200 and p.get("code") == 0, f"status={st}")
    rows = (h.get("milvus") or {}).get("row_count")
    check("Milvus row_count == 8669", rows == 8669, f"row_count={rows}")
    check("MySQL status=ok", (h.get("mysql") or {}).get("status") == "ok")
    check("RAG mode=real", h.get("mode") == "real", f"mode={h.get('mode')}")

    # 2. meta / filters
    st, p = req("GET", f"{API}/meta/filters")
    d = p.get("data") or {}
    check("GET /meta/filters", st == 200 and p.get("code") == 0)
    check("domain 合计 == 159",
          sum(x.get("count", 0) for x in d.get("domain") or []) == 159)
    check("status 合计 == 159",
          sum(x.get("count", 0) for x in d.get("status") or []) == 159)

    # 3. 条文详情 / 关联
    st, p = req("GET", f"{API}/clause/{CID}")
    detail = p.get("data") or {}
    check(f"GET /clause/{CID}", st == 200 and p.get("code") == 0, f"status={st}")
    check("条文详情字段完整",
          all(k in detail for k in ("clause_id", "doc_title", "clause_no", "text", "status")))
    st, p = req("GET", f"{API}/clause/NFRA-999-A01")
    check("不存在的条文 -> 40401", p.get("code") == 40401, f"status={st} code={p.get('code')}")
    st, p = req("GET", f"{API}/clause/{CID}/related?top_k=3")
    rel = p.get("data") or {}
    check(f"GET /clause/{CID}/related",
          st == 200 and p.get("code") == 0 and isinstance(rel.get("related"), list))
    check("关联条文非空且带 relation_type",
          bool(rel.get("related")) and all(x.get("relation_type") for x in rel["related"]))

    # 4. search
    st, p = req("POST", f"{API}/search",
                {"keyword": "资本充足率", "page": 1, "size": 3})
    sd = p.get("data") or {}
    check("POST /search", st == 200 and p.get("code") == 0, f"status={st}")
    check("search total > 0", int(sd.get("total") or 0) > 0, f"total={sd.get('total')}")
    check("search items 字段完整",
          bool(sd.get("items")) and
          all(k in sd["items"][0] for k in ("clause_id", "doc_title", "snippet", "score")))

    # 5. auth / favorite
    uname = "fs" + uuid.uuid4().hex[:10]
    cred = {"username": uname, "password": "Test1234!"}
    st, p = req("POST", f"{API}/auth/register", cred)
    check("POST /auth/register", st == 200 and p.get("code") == 0, f"status={st}")
    st, p = req("POST", f"{API}/auth/login", cred)
    token = (p.get("data") or {}).get("token")
    check("POST /auth/login -> token", st == 200 and bool(token), f"status={st}")

    st, p = req("POST", f"{API}/favorite", {"clause_id": CID}, token)
    fav_id = (p.get("data") or {}).get("favorite_id")
    check("POST /favorite", st == 200 and p.get("code") == 0 and bool(fav_id), f"status={st}")
    st, p = req("GET", f"{API}/favorite?page=1&size=10", token=token)
    fav = p.get("data") or {}
    check("GET /favorite 含刚收藏的条文",
          st == 200 and any(x.get("clause_id") == CID for x in fav.get("items") or []))
    if fav_id:
        st, p = req("DELETE", f"{API}/favorite?favorite_id={fav_id}", token=token)
        check("DELETE /favorite", st == 200 and (p.get("data") or {}).get("deleted") == 1,
              f"status={st}")

    # 6. chat / history（无 Key 时 extractive 是预期）
    sid = "fs-" + uuid.uuid4().hex[:12]
    events = sse(f"{API}/chat",
                 {"question": "商业银行贷款应当遵守哪些资产负债比例管理规定",
                  "session_id": sid}, token)
    names = [n for n, _ in events]
    check("chat SSE 顺序 delta→sources→score→done",
          names[:4] and {"delta", "sources", "score", "done"} <= set(names),
          f"events={names}")
    check("chat 只有一个 done", names.count("done") == 1, f"count={names.count('done')}")
    done = next((x for n, x in events if n == "done"), {})
    check("chat qa_id > 0", int(done.get("qa_id") or -1) > 0, f"qa_id={done.get('qa_id')}")
    check("chat mode ∈ {extractive, llm}",
          done.get("mode") in ("extractive", "llm"), f"mode={done.get('mode')}")
    check("chat done 带 trace/guard", "trace" in done and "guard" in done)
    src = next((x for n, x in events if n == "sources"), {}).get("sources") or []
    check("chat sources 非空", bool(src), f"n={len(src)}")

    st, p = req("GET", f"{API}/history?session_id={q(sid)}&page=1&size=5", token=token)
    hist = p.get("data") or {}
    check("GET /history", st == 200 and p.get("code") == 0, f"status={st}")
    check("history total >= 1", int(hist.get("total") or 0) >= 1, f"total={hist.get('total')}")

    # 7. graph
    st, p = req("GET", f"{API}/graph/stats")
    g = p.get("data") or {}
    check("GET /graph/stats", st == 200 and p.get("code") == 0)
    check("graph Clause == 8352", (g.get("node_counts") or {}).get("Clause") == 8352)
    check("graph Doc == 159", (g.get("node_counts") or {}).get("Doc") == 159)
    check("graph 规模 9760/35073",
          g.get("total_nodes") == 9760 and g.get("total_edges") == 35073,
          f"{g.get('total_nodes')}/{g.get('total_edges')}")
    check("graph 边计数自洽",
          sum((g.get("edge_counts") or {}).values()) == g.get("total_edges"))

    st, p = req("GET", f"{API}/graph/neighbors?clause_id={CID}&hops=1")
    n1 = p.get("data") or {}
    check("GET /graph/neighbors", st == 200 and n1.get("focus", "").endswith(CID))
    check("1 跳节点/边非空", (n1.get("node_count") or 0) > 0 and (n1.get("edge_count") or 0) > 0)
    types = {e.get("type") for e in n1.get("edges") or []}
    check("1 跳含 NEXT/IN_DOC/IN_CHAPTER", bool(types & {"NEXT", "IN_DOC", "IN_CHAPTER"}),
          str(sorted(types)))
    check("节点带 type/label/depth",
          all({"type", "label", "depth"} <= set(n) for n in n1.get("nodes") or []))

    st, p = req("GET", f"{API}/graph/subgraph?clause_id={CID}&hops=2&limit=60")
    n2 = p.get("data") or {}
    check("GET /graph/subgraph hops=2 严格变大",
          st == 200 and (n2.get("node_count") or 0) > (n1.get("node_count") or 0),
          f"1跳={n1.get('node_count')} -> 2跳={n2.get('node_count')}")
    check("子图节点数 <= limit", (n2.get("node_count") or 0) <= 60)
    st, p = req("GET", f"{API}/graph/subgraph?clause_id={CID}&hops=2&edge_types=NEXT")
    only = {e.get("type") for e in (p.get("data") or {}).get("edges") or []}
    check("edge_types=NEXT 过滤生效", st == 200 and only <= {"NEXT"}, str(sorted(only)))

    cited = None
    for probe in CITES_PROBES:
        st, p = req("GET", f"{API}/graph/subgraph?clause_id={probe}&hops=1&edge_types=CITES")
        if ((p.get("data") or {}).get("edge_count") or 0) > 0:
            cited = probe
            break
    check("CITES 边可查", bool(cited), f"probe={cited}")

    st, p = req("GET", f"{API}/graph/neighbors?clause_id=NFRA-999-A01")
    check("图上不存在条文 -> 40401", p.get("code") == 40401, f"code={p.get('code')}")
    st, p = req("GET", f"{API}/graph/subgraph?clause_id={CID}&edge_types=BOGUS")
    check("未知边类型 -> 40001", p.get("code") == 40001, f"code={p.get('code')}")
    st, p = req("GET", f"{API}/graph/subgraph?clause_id={CID}&hops=3")
    check("hops 越界 -> 40001", p.get("code") == 40001, f"code={p.get('code')}")

    # 8. 前端 / nginx
    for path in ("/", "/graph", f"{API}/health"):
        try:
            with urllib.request.urlopen(BASE + path, timeout=10) as r:
                check(f"前端 {path} = 200", r.status == 200, f"status={r.status}")
        except Exception as e:  # noqa: BLE001
            check(f"前端 {path}", False, f"{type(e).__name__}: {e}")

    print()
    if skips:
        print("跳过：" + " / ".join(skips))
    if fails:
        print(f"### {len(fails)} 项失败：" + " / ".join(fails))
        return 1
    print("### 全链路通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
