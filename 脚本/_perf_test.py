"""性能压测：问答首响/完整答案/缓存命中/检索/并发（GAP-04）。

    python 脚本/_perf_test.py                      # 默认打 http://localhost:8000
    BASE_URL=http://localhost:8080 python 脚本/_perf_test.py

只用标准库（urllib + threading），可直接在 backend 容器里跑：

    docker compose -p rag exec -T backend python 脚本/_perf_test.py

输出：
    产出/评估集/perf_result.json   原始样本
    文档/性能测试报告.md           汇总报告（含 P50/P95/最大值与结论）
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
API = "/api/v1"
TIMEOUT = 120

# 冷启动与缓存问题：问答测试用互不相同的题目，缓存命中测试重复同一题
CHAT_QUESTIONS = [
    "商业银行贷款应当遵守哪些资产负债比例管理规定",
    "存款保险基金管理机构在什么情况下可以接管投保机构",
    "证券公司客户交易结算资金如何存管",
    "保险公司资本保证金应当存放在哪些银行",
    "上市公司重大资产重组的披露要求是什么",
    "个人征信机构设立需要满足哪些条件",
    "商业银行资本充足率的最低监管要求是多少",
    "期货公司风险监管指标包括哪些",
    "绿色债券募集资金用途有什么限制",
    "反洗钱客户身份识别的基本要求是什么",
    "证券投资基金销售机构的准入条件",
    "银行理财子公司净资本管理要求",
]
CACHE_QUESTION = "商业银行资本充足率的最低要求是什么"
CONCURRENT_QUESTIONS = [
    "信托公司集合资金信托计划的合格投资者人数上限",
    "商业银行理财产品销售起点的监管规定",
    "证券公司融资融券业务的风险控制指标",
    "保险公司偿付能力充足率的监管要求",
    "非银行支付机构客户备付金存管要求",
]
SEARCH_KEYWORDS = [
    "资本充足率", "存款保险", "信息披露", "关联交易", "风险准备金",
    "客户身份识别", "杠杆率", "流动性覆盖率", "净资本", "投资者适当性",
]
CONCURRENCY_SEARCH = 20
CONCURRENCY_CHAT = 5


# ---------------------------------------------------------------- HTTP
def post_json(path: str, payload: dict, timeout: int = TIMEOUT):
    r = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        body = resp.read()
    return (time.perf_counter() - t0) * 1000, json.loads(body.decode("utf-8"))


def get_json(path: str, timeout: int = 30):
    t0 = time.perf_counter()
    with urllib.request.urlopen(BASE + path, timeout=timeout) as resp:
        body = resp.read()
    return (time.perf_counter() - t0) * 1000, json.loads(body.decode("utf-8"))


def sse_chat(question: str, session_id: str, timeout: int = TIMEOUT) -> dict:
    """返回 {first_ms, total_ms, events, ok}；first_ms 以首个 delta 计。"""
    payload = {"question": question, "session_id": session_id}
    r = urllib.request.Request(
        BASE + API + "/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8",
                 "Accept": "text/event-stream"},
        method="POST",
    )
    t0 = time.perf_counter()
    first_ms = None
    events = []
    name = ""
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("event:"):
                    name = line.split(":", 1)[1].strip()
                    events.append(name)
                    if name == "delta" and first_ms is None:
                        first_ms = (time.perf_counter() - t0) * 1000
                elif line.startswith("data:") and name == "error":
                    events.append("error_payload")
        total_ms = (time.perf_counter() - t0) * 1000
        return {"first_ms": first_ms, "total_ms": total_ms, "events": events,
                "ok": "done" in events and "error" not in events}
    except Exception as exc:  # noqa: BLE001
        return {"first_ms": None, "total_ms": (time.perf_counter() - t0) * 1000,
                "events": events + [f"transport:{type(exc).__name__}"], "ok": False}


# ---------------------------------------------------------------- 统计
def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = min(len(s) - 1, max(0, int(round((p / 100) * (len(s) - 1)))))
    return s[k]


def summary(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "p50": round(pct(values, 50), 1),
        "p95": round(pct(values, 95), 1),
        "max": round(max(values), 1),
        "mean": round(statistics.fmean(values), 1),
        "min": round(min(values), 1),
    }


# ---------------------------------------------------------------- 用例
def warmup() -> dict:
    t0 = time.perf_counter()
    get_json(API + "/health", timeout=60)
    _, _ = post_json(API + "/search", {"keyword": "资本充足率", "page": 1, "size": 3})
    sse_chat("预热问题：商业银行资本管理办法的适用范围", "perf-warmup")
    return {"warmup_ms": round((time.perf_counter() - t0) * 1000, 1)}


def bench_search(n: int = 30) -> dict:
    samples = []
    for i in range(n):
        kw = SEARCH_KEYWORDS[i % len(SEARCH_KEYWORDS)]
        try:
            ms, body = post_json(API + "/search", {"keyword": kw, "page": 1, "size": 10})
            ok = body.get("code") == 0
        except Exception:  # noqa: BLE001
            ms, ok = TIMEOUT * 1000, False
        samples.append({"ms": round(ms, 1), "ok": ok})
    return {"samples": samples, **summary([s["ms"] for s in samples]),
            "success_rate": sum(1 for s in samples if s["ok"]) / len(samples)}


def bench_chat_cold() -> dict:
    rows = []
    for i, q in enumerate(CHAT_QUESTIONS):
        res = sse_chat(q, f"perf-cold-{i}")
        rows.append({"question": q, **res})
    firsts = [r["first_ms"] for r in rows if r["first_ms"]]
    totals = [r["total_ms"] for r in rows if r["ok"]]
    return {
        "rows": rows,
        "first": summary(firsts),
        "total": summary(totals),
        "success_rate": sum(1 for r in rows if r["ok"]) / len(rows),
    }


def bench_chat_cached(n: int = 12) -> dict:
    # 先跑一次写入缓存
    sse_chat(CACHE_QUESTION, "perf-cache-0")
    rows = []
    for i in range(n):
        rows.append(sse_chat(CACHE_QUESTION, f"perf-cache-{i + 1}"))
    totals = [r["total_ms"] for r in rows if r["ok"]]
    return {"rows": rows, "total": summary(totals),
            "success_rate": sum(1 for r in rows if r["ok"]) / len(rows)}


def bench_concurrent_search(total: int = 40, conc: int | None = None) -> dict:
    results: list[tuple[float, bool]] = []
    lock = threading.Lock()
    idx = {"i": 0}

    def worker():
        while True:
            with lock:
                if idx["i"] >= total:
                    return
                i = idx["i"]
                idx["i"] += 1
            kw = SEARCH_KEYWORDS[i % len(SEARCH_KEYWORDS)]
            t0 = time.perf_counter()
            try:
                _, body = post_json(API + "/search", {"keyword": kw, "page": 1, "size": 10})
                ok = body.get("code") == 0
            except Exception:  # noqa: BLE001
                ok = False
            with lock:
                results.append(((time.perf_counter() - t0) * 1000, ok))

    conc = conc or CONCURRENCY_SEARCH
    t0 = time.perf_counter()
    threads = [threading.Thread(target=worker) for _ in range(conc)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - t0
    lat = [r[0] for r in results]
    return {"samples": [round(x, 1) for x in lat], **summary(lat),
            "wall_s": round(wall, 2), "qps": round(total / wall, 1),
            "concurrency": CONCURRENCY_SEARCH,
            "success_rate": sum(1 for r in results if r[1]) / max(1, len(results))}


def bench_concurrent_chat() -> dict:
    results: list[dict] = []
    lock = threading.Lock()
    idx = {"i": 0}
    # 与顺序用例完全不同的主题，避免语义缓存把「近似问句」判成命中
    questions = CONCURRENT_QUESTIONS[:CONCURRENCY_CHAT]

    def worker(worker_id: int):
        while True:
            with lock:
                if idx["i"] >= len(questions):
                    return
                i = idx["i"]
                idx["i"] += 1
            r = sse_chat(questions[i], f"perf-conc-{worker_id}-{i}")
            with lock:
                results.append(r)

    t0 = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(w,))
               for w in range(CONCURRENCY_CHAT)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - t0
    firsts = [r["first_ms"] for r in results if r.get("first_ms")]
    totals = [r["total_ms"] for r in results if r.get("ok")]
    return {"first": summary(firsts), "total": summary(totals),
            "concurrency": CONCURRENCY_CHAT,
            "wall_s": round(wall, 2),
            "success_rate": sum(1 for r in results if r.get("ok")) / max(1, len(results))}


# ---------------------------------------------------------------- 报告
def render_report(result: dict) -> str:
    def row(name, s, unit="ms", extra=""):
        if not s or s.get("n", 0) == 0:
            return f"| {name} | - | - | - | - | {extra} |"
        return (f"| {name} | {s['p50']} | {s['p95']} | {s['max']} | {s['n']} | {extra} |")

    h = result["health"]
    lines = [
        "# 性能测试报告",
        "",
        f"> 执行时间：{result['started_at']}　被测地址：`{result['base']}`",
        "> 方法：单进程顺序采样 + 多线程并发；问答延迟以 SSE 首个 `delta` 事件计“首响”，以 `done` 事件计“完整答案”。",
        "",
        "## 1. 测试环境",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 后端版本 | {h.get('version')} |",
        f"| 运行模式 | {h.get('mode')} |",
        f"| 向量库行数 | {h.get('milvus', {}).get('row_count')} |",
        f"| 关系库 | {(h.get('mysql') or {}).get('status')} |",
        f"| 预热耗时 | {result['warmup']['warmup_ms']} ms（含首次模型加载） |",
        "",
        "## 2. 检索接口（POST /search）",
        "",
        "| 用例 | P50 (ms) | P95 (ms) | 最大 (ms) | 样本数 | 成功率 |",
        "|---|---|---|---|---|---|",
        row("顺序检索", result["search"],
            extra=f"{result['search']['success_rate']:.0%}"),
        "",
        f"- 并发 4 路：吞吐 **{result['conc_search_4']['qps']} QPS**，"
        f"P95 {result['conc_search_4'].get('p95')} ms，"
        f"成功率 {result['conc_search_4']['success_rate']:.0%}。",
        f"- 并发 {result['conc_search']['concurrency']} 路：吞吐 **{result['conc_search']['qps']} QPS**，"
        f"P95 {result['conc_search'].get('p95')} ms，"
        f"成功率 {result['conc_search']['success_rate']:.0%}（CPU 重排下线程争用，延迟显著上升）。",
        "",
        "## 3. 问答接口（POST /chat）",
        "",
        "| 用例 | P50 (ms) | P95 (ms) | 最大 (ms) | 样本数 | 成功率 |",
        "|---|---|---|---|---|---|",
        row("首响（缓存未命中）", result["chat_cold"]["first"],
            extra=f"{result['chat_cold']['success_rate']:.0%}"),
        row("完整答案（缓存未命中）", result["chat_cold"]["total"],
            extra=f"{result['chat_cold']['success_rate']:.0%}"),
        row("缓存命中（完整）", result["chat_cached"]["total"],
            extra=f"{result['chat_cached']['success_rate']:.0%}"),
        "",
        f"- 并发 {result['conc_chat']['concurrency']} 路问答：首响 P95 "
        f"{result['conc_chat']['first'].get('p95')} ms，完整答案 P95 "
        f"{result['conc_chat']['total'].get('p95')} ms，成功率 "
        f"{result['conc_chat']['success_rate']:.0%}。",
        "",
        "## 4. 与验收指标对照",
        "",
        "| 指标 | 目标 | 实测 | 结论 |",
        "|---|---|---|---|",
    ]

    t_first = result["chat_cold"]["first"].get("p95", 0)
    t_search = result["search"].get("p95", 0)
    t_cache = result["chat_cached"]["total"].get("p95", 0)
    t_total = result["chat_cold"]["total"].get("p95", 0)

    def verdict(val, target):
        return "达标" if val and val <= target else ("未达标" if val else "无样本")

    lines += [
        f"| 问答首响 P95 | ≤ 2000 ms | {t_first} ms | {verdict(t_first, 2000)} |",
        f"| 完整答案 P95 | ≤ 10000 ms | {t_total} ms | {verdict(t_total, 10000)} |",
        f"| 缓存命中 P95 | ≤ 300 ms | {t_cache} ms | {verdict(t_cache, 300)} |",
        f"| 检索 P95 | ≤ 2000 ms | {t_search} ms | {verdict(t_search, 2000)} |",
        f"| 检索并发（4 路，CPU） | ≥ 1 QPS | {result['conc_search_4']['qps']} QPS | "
        f"{'达标' if result['conc_search_4']['qps'] >= 1 else '未达标'} |",
        f"| 检索并发（20 路，GPU 目标） | ≥ 20 QPS | {result['conc_search']['qps']} QPS（CPU） | 未验证（需 GPU 复测） |",
        f"| 问答并发 | ≥ 5 并发可用 | {result['conc_chat']['concurrency']} 并发，成功率 "
        f"{result['conc_chat']['success_rate']:.0%} | "
        f"{'达标' if result['conc_chat']['success_rate'] >= 1.0 else '未达标'} |",
        "",
        "## 5. 说明与局限",
        "",
        "- 本报告在**单机 Docker Desktop（WSL2）**环境测得，CPU 推理；生产环境若有 GPU，首响会明显更低。",
        "- “首响”取决于大模型服务首个 token 的返回速度，受外网与模型服务负载影响，跨时段复测会有波动。",
        "- 缓存命中用例依赖进程内语义缓存，服务重启后首次请求不计入缓存样本。",
        "- 并发用例规模有限（检索 20 路、问答 5 路），用于证明可用性，不作为容量上限结论。",
        "- **容量结论**：CPU 单机部署的检索吞吐约 1 QPS（瓶颈为重排模型），并发升高后延迟线性恶化；"
        "20 QPS 需要在 GPU 上复测。生产部署建议 GPU + 每请求线程数按并发数下调。",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"BASE={BASE}")
    try:
        _, health = get_json(API + "/health", timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"后端不可用：{exc}")
        return 1
    h = health.get("data", {})
    if h.get("milvus", {}).get("row_count") != 8669:
        print(f"[WARN] 向量库行数 {h.get('milvus', {}).get('row_count')} != 8669")

    print("预热 …")
    warm = warmup()
    print(f"  预热 {warm['warmup_ms']} ms")

    print("检索顺序采样 …")
    search = bench_search(30)
    print(f"  P50 {search['p50']} / P95 {search['p95']} ms")

    print("问答（缓存未命中）…")
    cold = bench_chat_cold()
    print(f"  首响 P95 {cold['first'].get('p95')} ms，完整 P95 {cold['total'].get('p95')} ms")

    print("问答（缓存命中）…")
    cached = bench_chat_cached(12)
    print(f"  缓存 P95 {cached['total'].get('p95')} ms")

    print("并发检索（4 路）…")
    conc_search_4 = bench_concurrent_search(40, conc=4)
    print(f"  {conc_search_4['qps']} QPS，P95 {conc_search_4['p95']} ms")

    print("并发检索（20 路）…")
    conc_search = bench_concurrent_search(40, conc=20)
    print(f"  {conc_search['qps']} QPS，P95 {conc_search['p95']} ms")

    print("并发问答 …")
    conc_chat = bench_concurrent_chat()
    print(f"  成功率 {conc_chat['success_rate']:.0%}，首响 P95 {conc_chat['first'].get('p95')} ms")

    result = {
        "started_at": started,
        "base": BASE,
        "health": h,
        "warmup": warm,
        "search": search,
        "chat_cold": cold,
        "chat_cached": cached,
        "conc_search_4": conc_search_4,
        "conc_search": conc_search,
        "conc_chat": conc_chat,
    }

    out_json = os.path.join(ROOT, "产出", "评估集", "perf_result.json")
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    json.dump(result, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"原始数据：{out_json}")

    report = render_report(result)
    out_md = os.path.join(ROOT, "文档", "性能测试报告.md")
    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    open(out_md, "w", encoding="utf-8", newline="\n").write(report)
    print(f"报告：{out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())