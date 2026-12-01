"""问答响应时间自测：逐题打一次，输出首响/完整耗时，并给出达标判定。

    python 脚本/_timing_probe.py                # 跑内置 20 题（验收题目）
    python 脚本/_timing_probe.py --limit 5      # 只跑前 5 题
    BASE_URL=http://localhost:8080 python 脚本/_timing_probe.py

判读规则（重要）：
- 只认**第一次**问某题的数据；同一题再问一次会命中语义缓存（done.cache_hit=true），
  耗时掉到 100 ms 左右，那是缓存效果，不能当作“响应时间达标”的证据。
- 服务刚启动后的第 1 题会包含模型加载，偏慢，属于冷启动，单独标注。

用法建议：先 `docker compose restart backend` 清空缓存，再跑本脚本。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
API = "/api/v1"

QUESTIONS = [
    ("Q01", "事实-单条", "商业银行资本充足率的最低监管要求是多少？"),
    ("Q02", "事实-单条", "核心一级资本充足率不得低于多少？"),
    ("Q03", "事实-单条", "存款保险基金管理机构在什么情况下可以接管投保机构？"),
    ("Q04", "事实-单条", "存款人可以在哪些情形下要求偿付被保险存款？"),
    ("Q05", "事实-单条", "设立经营个人征信业务的征信机构需要满足哪些条件？"),
    ("Q06", "事实-单条", "经营企业征信业务的机构应当在什么期限内办理备案？"),
    ("Q07", "事实-跨条", "证券公司客户交易结算资金应当如何存管？"),
    ("Q08", "事实-跨条", "上市公司重大资产重组应当履行哪些信息披露义务？"),
    ("Q09", "事实-单条", "保险公司资本保证金应当存放在什么样的银行？"),
    ("Q10", "事实-跨条", "绿色债券募集资金应当用于哪些项目？"),
    ("Q11", "事实-跨条", "反洗钱客户身份识别的基本要求是什么？"),
    ("Q12", "数值-比例", "商业银行流动性覆盖率不得低于多少？"),
    ("Q13", "数值-比例", "大额风险暴露的监管上限是多少？"),
    ("Q14", "数值-比例", "融资融券业务的担保物比例要求是什么？"),
    ("Q15", "归纳-多源", "商业银行表外业务风险管理有哪些基本要求？"),
    ("Q16", "归纳-多源", "支付机构客户备付金应当如何存管？"),
    ("Q17", "归纳-多源", "商业银行理财子公司的净资本管理有哪些要求？"),
    ("Q18", "筛选-银行", "银行领域的资本管理办法对信息披露提出了什么要求？"),
    ("Q19", "语料外-应拒答", "国债期货的保证金比例和持仓限额是怎么规定的？"),
    ("Q20", "语料外-应拒答", "私人银行客户的门槛和监管要求是什么？"),
]


def ask(question: str, sid: str, timeout: int = 120) -> dict:
    body = json.dumps({"question": question, "session_id": sid},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        BASE + API + "/chat", data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8",
                 "Accept": "text/event-stream"})
    t0 = time.perf_counter()
    first = None
    done: dict = {}
    sources: list = []
    name = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("event:"):
                    name = line.split(":", 1)[1].strip()
                    if name == "delta" and first is None:
                        first = (time.perf_counter() - t0) * 1000
                elif line.startswith("data:"):
                    try:
                        payload = json.loads(line.split(":", 1)[1].strip())
                    except json.JSONDecodeError:
                        continue
                    if name == "done":
                        done = payload
                    elif name == "sources":
                        sources = payload.get("sources") or []
        total = (time.perf_counter() - t0) * 1000
        return {"first_ms": first, "total_ms": total, "done": done,
                "sources": sources, "ok": True}
    except Exception as exc:  # noqa: BLE001
        return {"first_ms": None, "total_ms": (time.perf_counter() - t0) * 1000,
                "done": {}, "sources": [], "ok": False,
                "err": f"{type(exc).__name__}: {exc}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 题")
    ap.add_argument("--sid", default="", help="会话 id（默认自动生成）")
    args = ap.parse_args()

    qs = QUESTIONS[: args.limit] if args.limit else QUESTIONS
    sid = args.sid or f"timing-{int(time.time())}"

    print(f"BASE = {BASE}   会话 = {sid}")
    print("规则：每题只认第一次；出现 cache_hit=True 记为缓存命中，不计入达标统计。\n")
    header = (f"{'题号':<5}{'类别':<14}{'首响(ms)':>9}{'完整(ms)':>10}{'缓存':>6}"
              f"{'检索':>7}{'生成':>7}  模式/首条出处")
    print(header)
    print("-" * 118)

    cold_first: list[float] = []
    cached = 0
    rows = []
    for qid, kind, q in qs:
        r = ask(q, sid)
        hit = bool(r["done"].get("cache_hit"))
        if hit:
            cached += 1
        elif r["first_ms"]:
            cold_first.append(r["first_ms"])
        top = (r["sources"][0].get("doc_title") if r["sources"] else "—")
        first = f"{r['first_ms']:.0f}" if r["first_ms"] else "—"
        stages = {s.get("name"): s.get("ms") for s in
                  ((r["done"].get("trace") or {}).get("stages") or [])}
        ret_ms = stages.get("retrieval")
        gen_ms = stages.get("generation")
        gen_ms = stages.get("pot") if gen_ms is None else gen_ms
        mode = r["done"].get("mode") or "?"
        ret_s = f"{ret_ms:.0f}" if ret_ms is not None else "—"
        gen_s = f"{gen_ms:.0f}" if gen_ms is not None else "—"
        print(f"{qid:<5}{kind:<14}{first:>9}{r['total_ms']:>10.0f}{('是' if hit else '否'):>6}"
              f"{ret_s:>7}{gen_s:>7}  {mode}/{top[:30]}")
        rows.append({"qid": qid, "kind": kind, "question": q,
                     "first_ms": r["first_ms"], "total_ms": r["total_ms"],
                     "cache_hit": hit, "mode": mode,
                     "retrieval_ms": ret_ms, "generation_ms": gen_ms,
                     "sources": [s.get("doc_title") for s in r["sources"][:3]]})

    print("-" * 100)
    if cold_first:
        cold_first.sort()
        p95 = cold_first[min(len(cold_first) - 1, int(round(0.95 * (len(cold_first) - 1))))]
        avg = sum(cold_first) / len(cold_first)
        print(f"非缓存样本 {len(cold_first)} 题：平均 {avg:.0f} ms，P95 {p95:.0f} ms，"
              f"最大 {max(cold_first):.0f} ms")
        print(f"判定（首响 ≤ 2000 ms）：{'达标' if p95 <= 2000 else '未达标'}")

        cold_rows = [x for x in rows if not x["cache_hit"] and x["first_ms"]]
        modes = {x["mode"] for x in cold_rows}
        rets = [x["retrieval_ms"] for x in cold_rows if x.get("retrieval_ms") is not None]
        gens = [x["generation_ms"] for x in cold_rows if x.get("generation_ms") is not None]
        print(f"模式：{' / '.join(sorted(modes))}"
              + ("   ← extractive 表示未调用大模型，耗时不包含生成" if "extractive" in modes else
                 "   ← llm 表示已调用大模型" if "llm" in modes else ""))
        if rets:
            print(f"检索段平均 {sum(rets)/len(rets):.0f} ms", end="")
        if gens:
            print(f"；生成段平均 {sum(gens)/len(gens):.0f} ms")
        else:
            print()
    if cached:
        print(f"另有 {cached} 题为缓存命中（首响不计入统计）：这些题之前问过，"
              f"重启 backend 可清空缓存后重测。")

    out = os.path.join(ROOT, "产出", "评估集", "timing_probe.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n明细：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())