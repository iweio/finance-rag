"""生成离线静态预览 `文档/预览/index.html`。

**它不是真正的前端**：没有 Vue、没有后端、没有真实 SSE，只用原生 HTML/CSS/JS
把 `frontend/src/api/mock/fixtures.json` 里的**真实数据**渲染成三个页面，
用来在没网络 / 没 node_modules / 没 Docker 的机器上"先看一眼长什么样"。

真前端在 `frontend/`（Vue3 + Element Plus），跑起来需要 `pnpm install`。

用法：
    python 文档/预览/build_preview.py
    python -m http.server 8080 --directory 文档/预览      # http://127.0.0.1:8080
"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = os.path.join(ROOT, "frontend", "src", "api", "mock", "fixtures.json")
OUT = os.path.join(ROOT, "文档", "预览", "index.html")

TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>金融制度知识库 · 静态预览</title>
<style>
:root{
  --primary:#2563eb;--primary-600:#1d4ed8;--primary-50:#eff6ff;--primary-200:#bfdbfe;
  --bg:#f5f7fa;--surface:#fff;--fill:#f0f2f5;--border:#e4e7ed;
  --text:#1f2937;--text-2:#4b5563;--text-3:#9ca3af;
  --success:#16a34a;--warning:#d97706;--danger:#dc2626;--highlight:#fff7cc;
  --radius:10px;--radius-sm:6px;
  --shadow:0 1px 3px rgba(15,23,42,.08),0 8px 24px rgba(15,23,42,.06);
  --sidebar-w:232px;--topbar-h:56px;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
a{color:var(--primary);text-decoration:none}
.shell{display:flex;min-height:100vh}
.sidebar{position:fixed;inset:0 auto 0 0;width:var(--sidebar-w);background:var(--surface);border-right:1px solid var(--border);padding:18px 14px;display:flex;flex-direction:column;gap:18px}
.brand{display:flex;align-items:center;gap:10px}
.logo{width:38px;height:38px;border-radius:10px;background:linear-gradient(135deg,var(--primary),#7c3aed);color:#fff;font-weight:700;display:grid;place-items:center;font-size:13px}
.brand strong{display:block;font-size:14px}
.brand span{font-size:12px;color:var(--text-3)}
.nav{display:flex;flex-direction:column;gap:4px}
.nav a{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:var(--radius-sm);color:var(--text-2);font-size:14px}
.nav a.on{background:var(--primary-50);color:var(--primary-600);font-weight:600}
.nav a .dot{width:6px;height:6px;border-radius:50%;background:currentColor;opacity:.55}
.sidebar-foot{margin-top:auto;display:flex;align-items:center;justify-content:space-between;font-size:12px;color:var(--text-3)}
.tag{display:inline-flex;align-items:center;gap:4px;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--border);background:var(--fill);color:var(--text-2)}
.tag.ok{color:#15803d;background:#f0fdf4;border-color:#bbf7d0}
.tag.warn{color:#b45309;background:#fffbeb;border-color:#fde68a}
.tag.bad{color:#b91c1c;background:#fef2f2;border-color:#fecaca}
.tag.blue{color:#1d4ed8;background:#eff6ff;border-color:#bfdbfe}
.main{margin-left:var(--sidebar-w);flex:1;min-width:0}
.topbar{height:var(--topbar-h);background:var(--surface);border-bottom:1px solid var(--border);display:flex;align-items:center;gap:12px;padding:0 22px;position:sticky;top:0;z-index:5}
.topbar h1{font-size:16px;margin:0;font-weight:600}
.spacer{flex:1}
.health{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--text-2);background:var(--fill);border:1px solid var(--border);border-radius:999px;padding:4px 10px}
.health i{width:7px;height:7px;border-radius:50%;background:var(--success);display:block}
.avatar{width:28px;height:28px;border-radius:50%;background:var(--primary-50);color:var(--primary-600);display:grid;place-items:center;font-size:12px;font-weight:600;border:1px solid var(--primary-200)}
.content{padding:22px;max-width:1120px}
.banner{display:flex;gap:10px;align-items:flex-start;background:#fffbeb;border:1px solid #fde68a;color:#92400e;border-radius:var(--radius);padding:10px 14px;font-size:13px;margin-bottom:18px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);box-shadow:var(--shadow);padding:16px}
.card+.card{margin-top:14px}
.muted{color:var(--text-3);font-size:12px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.grow{flex:1;min-width:0}
/* chat */
.msg{display:flex;gap:12px;margin-bottom:16px}
.msg .who{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;font-size:12px;flex:0 0 32px}
.msg.user .who{background:var(--primary-50);color:var(--primary-600);border:1px solid var(--primary-200)}
.msg.bot .who{background:#f5f3ff;color:#6d28d9;border:1px solid #ddd6fe}
.bubble{border-radius:var(--radius);padding:12px 14px;max-width:880px}
.msg.user .bubble{background:var(--primary-50);border:1px solid var(--primary-200)}
.msg.bot .bubble{background:var(--surface);border:1px solid var(--border);box-shadow:var(--shadow)}
.answer{white-space:pre-wrap;word-break:break-word}
.sources{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px;margin-top:12px}
.src{border:1px solid var(--border);border-radius:var(--radius-sm);padding:10px 12px;background:#fcfdff;cursor:pointer}
.src:hover{border-color:var(--primary-200);background:var(--primary-50)}
.src h4{margin:0 0 4px;font-size:13px;color:var(--primary-600)}
.src p{margin:0;font-size:12px;color:var(--text-2);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.composer{position:sticky;bottom:0;background:linear-gradient(180deg,transparent,var(--bg) 30%);padding:14px 0 4px;margin-top:10px}
.composer .box{display:flex;gap:10px;background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:10px;box-shadow:var(--shadow)}
.composer input{flex:1;border:0;outline:0;font-size:14px;background:transparent}
.btn{border:1px solid var(--primary);background:var(--primary);color:#fff;border-radius:8px;padding:7px 14px;font-size:13px;cursor:pointer}
.btn.ghost{background:var(--surface);color:var(--text-2);border-color:var(--border)}
.btn:disabled{opacity:.55;cursor:default}
/* search */
.searchbar{display:flex;gap:10px;margin-bottom:14px}
.searchbar input{flex:1;border:1px solid var(--border);border-radius:8px;padding:10px 12px;font-size:14px;background:var(--surface)}
.filters{display:flex;flex-direction:column;gap:10px;margin-bottom:16px}
.filter-line{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12px}
.filter-line b{color:var(--text-3);font-weight:500;min-width:52px}
.chip{border:1px solid var(--border);background:var(--surface);border-radius:999px;padding:3px 10px;font-size:12px;cursor:pointer;color:var(--text-2)}
.chip.on{background:var(--primary);border-color:var(--primary);color:#fff}
.chip small{opacity:.75;margin-left:4px}
.result{border-bottom:1px solid var(--border);padding:14px 0}
.result:last-child{border-bottom:0}
.result h3{margin:0 0 4px;font-size:15px}
.result h3 span{font-weight:500;color:var(--text-2);font-size:13px;margin-left:6px}
.result p{margin:0;color:var(--text-2);font-size:13px}
.result em{background:var(--highlight);color:#92400e;font-style:normal;padding:0 2px;border-radius:3px}
.result .meta{margin-top:6px}
.pager{display:flex;gap:6px;justify-content:center;margin-top:16px}
.pager button{min-width:32px;height:32px;border-radius:8px;border:1px solid var(--border);background:var(--surface);cursor:pointer}
.pager button.on{background:var(--primary);border-color:var(--primary);color:#fff}
/* clause */
.crumb{font-size:12px;color:var(--text-3);margin-bottom:10px}
.crumb a{color:var(--text-3)}
.title{font-size:20px;margin:0 0 6px}
.meta-table{width:100%;border-collapse:collapse;font-size:13px}
.meta-table th,.meta-table td{border-bottom:1px solid var(--border);padding:7px 10px;text-align:left;vertical-align:top}
.meta-table th{width:120px;color:var(--text-3);font-weight:500;background:#fafbfc}
.text-block{white-space:pre-wrap;line-height:1.9;font-size:14px}
.group{margin-top:14px}
.group h3{font-size:14px;margin:0 0 8px}
.group h3 .count{color:var(--text-3);font-weight:400;font-size:12px;margin-left:6px}
.empty{color:var(--text-3);font-size:13px;padding:10px 0}
@media(max-width:900px){.sidebar{display:none}.main{margin-left:0}}
</style>
</head>
<body>
<div class="shell">
  <aside class="sidebar">
    <div class="brand">
      <div class="logo">RAG</div>
      <div><strong>金融制度知识库</strong><span>条文级检索问答</span></div>
    </div>
    <nav class="nav" id="nav"></nav>
    <div class="sidebar-foot">
      <span>v0.1.0</span>
      <span class="tag warn">静态预览</span>
    </div>
  </aside>
  <div class="main">
    <header class="topbar">
      <h1 id="page-title">问答</h1>
      <div class="spacer"></div>
      <span class="health"><i></i>知识库 <span id="row-count">—</span> 条</span>
      <span class="avatar">预</span>
    </header>
    <main class="content" id="app"></main>
  </div>
</div>
<script>
const DATA = __DATA__;
const params = new URLSearchParams(location.search);
const PAGE = params.get('page') || 'chat';
const STATIC = params.get('static') === '1';

const ESC = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtDate = v => {
  if (v == null) return '—';
  const s = String(v);
  return s.length === 8 ? `${s.slice(0,4)}-${s.slice(4,6)}-${s.slice(6,8)}` : s;
};
const fmtCount = n => n == null ? '—' : Number(n).toLocaleString('en-US');

function briefFromDetail(d){
  const snippet = d.text.length > 200 ? d.text.slice(0,200) + '…' : d.text;
  return {clause_id:d.clause_id, doc_id:d.doc_id, doc_title:d.doc_title, clause_no:d.clause_no,
          clause_index:d.clause_index, chapter:d.chapter, snippet, score:0.91,
          status:d.status, effective_date:d.effective_date, source_url:d.source_url};
}

const NAV = [
  {page:'chat', label:'问答'},
  {page:'search', label:'检索'},
  {page:'clause', label:'条文详情', id:DATA.details[0].clause_id},
  {page:'history', label:'历史（未实现）', disabled:true},
  {page:'favorites', label:'收藏（未实现）', disabled:true},
];

function renderNav(){
  document.getElementById('nav').innerHTML = NAV.map(n => {
    const href = n.disabled ? 'javascript:void 0' : `?page=${n.page}${n.id ? '&id=' + encodeURIComponent(n.id) : ''}`;
    const on = PAGE === n.page && !n.disabled;
    return `<a class="${on?'on':''}" href="${href}" ${n.disabled?'onclick="return false"':''}><span class="dot"></span>${ESC(n.label)}</a>`;
  }).join('');
  const titles = {chat:'问答', search:'条文检索', clause:'条文详情', history:'问答历史', favorites:'我的收藏'};
  document.getElementById('page-title').textContent = titles[PAGE] || '问答';
  document.getElementById('row-count').textContent = fmtCount(DATA.health.milvus.row_count);
}

const BANNER = `<div class="banner"><b>静态预览</b>
<span>这不是真实前端：没有 Vue、没有后端、没有 SSE。数据来自 <code>frontend/src/api/mock/fixtures.json</code>（真实语料切片），交互由脚本模拟。真前端在 <code>frontend/</code>，需要 <code>pnpm install</code>。</span></div>`;

/* ---------------- 问答 ---------------- */
function renderChat(){
  const d = DATA.details[0];
  const answer = `依据《${d.doc_title}》${d.clause_no}：` + d.text;
  document.getElementById('app').innerHTML = BANNER + `
    <div class="msg user"><div class="who">你</div><div class="bubble">商业银行各级资本充足率不得低于多少？</div></div>
    <div class="msg bot">
      <div class="who">AI</div>
      <div class="bubble grow">
        <div class="row" style="margin-bottom:8px">
          <span class="tag ok" id="score-tag">可信度 91% · 高</span>
          <span class="muted" id="done-tag">生成中…</span>
        </div>
        <div class="answer" id="answer"></div>
        <div class="sources" id="sources"></div>
      </div>
    </div>
    <div class="composer"><div class="box">
      <input placeholder="继续提问，例如：流动性比例要求是多少？" />
      <button class="btn" onclick="alert('静态预览：真实入口在 frontend/')">发送</button>
    </div></div>`;

  const srcEl = document.getElementById('sources');
  const srcs = DATA.details.slice(0,3).map(briefFromDetail);
  srcEl.innerHTML = srcs.map(s => `
    <div class="src" onclick="location.href='?page=clause&id=${encodeURIComponent(s.clause_id)}'">
      <h4>《${ESC(s.doc_title)}》${ESC(s.clause_no)}</h4>
      <p>${ESC(s.snippet)}</p>
      <div class="row" style="margin-top:6px">
        <span class="tag blue">${ESC(s.status)}</span>
        ${s.source_url ? '<span class="muted">查看原文 ↗</span>' : '<span class="muted">来源页未收录</span>'}
      </div>
    </div>`).join('');

  const el = document.getElementById('answer');
  if (STATIC) {
    el.textContent = answer;
    document.getElementById('done-tag').textContent = 'qa_id 10241 · 1360ms';
  } else {
    let i = 0;
    const step = Math.max(1, Math.ceil(answer.length / 18));
    const timer = setInterval(() => {
      el.textContent += answer.slice(i, i + step);
      i += step;
      if (i >= answer.length) {
        clearInterval(timer);
        el.textContent = answer;
        document.getElementById('done-tag').textContent = 'qa_id 10241 · 1360ms';
      }
    }, 55);
  }
}

/* ---------------- 检索 ---------------- */
const F = {domain:'', status:'', org:'', doc_type:'', tag:''};
function filtered(){
  return DATA.search_items.filter(it => {
    const m = DATA.doc_meta[it.doc_id] || {};
    if (F.domain && m.domain !== F.domain) return false;
    if (F.status && m.status !== F.status) return false;
    if (F.org && (m.org || '').indexOf(F.org) < 0) return false;
    if (F.doc_type && m.doc_type !== F.doc_type) return false;
    if (F.tag) { /* 标签不参与检索过滤（裁决 #1），这里只做展示 */ }
    return true;
  });
}
function chips(name, list, key){
  return list.slice(0, name === 'topic_tags' ? 10 : 6).map(o =>
    `<button class="chip ${F[key]===o.value?'on':''}" onclick="setFilter('${key}','${ESC(o.value)}')">${ESC(o.label)}<small>${o.count}</small></button>`
  ).join('');
}
function setFilter(k,v){ F[k] = F[k]===v ? '' : v; renderSearch(); }
function renderSearch(){
  const f = DATA.filters;
  const items = filtered();
  document.getElementById('app').innerHTML = BANNER + `
    <div class="searchbar">
      <input id="kw" value="资本" />
      <button class="btn" onclick="alert('静态预览：真实检索走后端混合检索')">检索</button>
    </div>
    <div class="filters">
      <div class="filter-line"><b>领域</b>${chips('domain',f.domain,'domain')}</div>
      <div class="filter-line"><b>状态</b>${chips('status',f.status,'status')}</div>
      <div class="filter-line"><b>文种</b>${chips('doc_type',f.doc_type,'doc_type')}</div>
      <div class="filter-line"><b>标签</b>${f.topic_tags.slice(0,10).map(o=>`<span class="tag">${ESC(o.label)}<small style="opacity:.7;margin-left:4px">${o.count}</small></span>`).join('')}</div>
    </div>
    <div class="card">
      <div class="row" style="margin-bottom:6px">
        <b>共 ${items.length} 条</b>
        <span class="muted">候选上限 200；日期范围 ${fmtDate(f.date_range.min)} ~ ${fmtDate(f.date_range.max)}</span>
      </div>
      ${items.length ? items.slice(0,10).map(it => `
        <div class="result">
          <h3><a href="?page=clause&id=${encodeURIComponent(it.clause_id)}">《${ESC(it.doc_title)}》</a><span>${ESC(it.clause_no)}</span></h3>
          <p>${it.highlight}</p>
          <div class="meta row">
            <span class="tag blue">${ESC(it.status)}</span>
            <span class="muted">${ESC(it.clause_id)}</span>
            <span class="muted">相似度 ${(it.score*100).toFixed(1)}%</span>
            ${it.source_url ? `<a href="${ESC(it.source_url)}" target="_blank" rel="noopener noreferrer">原文 ↗</a>` : '<span class="muted">来源页未收录</span>'}
          </div>
        </div>`).join('') : `<div class="empty">当前筛选条件下没有命中。<button class="btn ghost" onclick="clearFilters()">清除筛选</button></div>`}
      <div class="pager">
        <button class="on">1</button><button>2</button><button>3</button><button>4</button>
      </div>
    </div>`;
}
function clearFilters(){ F.domain=F.status=F.org=F.doc_type=F.tag=''; renderSearch(); }

/* ---------------- 条文详情 ---------------- */
function renderClause(){
  const id = params.get('id') || DATA.details[0].clause_id;
  const d = DATA.details.find(x => x.clause_id === id) || DATA.details[0];
  const rel = DATA.related;
  const groups = ['同条','同章','引用','相似'].map(t => ({t, list: rel.filter(r => r.relation_type === t)}));
  const rows = [
    ['条文 ID', d.clause_id], ['文档 ID', d.doc_id], ['发文机关', d.org], ['文号', d.doc_number || '—'],
    ['文种', d.doc_type], ['领域', d.domain], ['公布日期', fmtDate(d.publish_date)], ['施行日期', fmtDate(d.effective_date)],
    ['失效日期', fmtDate(d.expire_date)], ['效力状态', d.status], ['章节', d.chapter || '—'],
    ['来源', d.source_url || '来源页未收录'], ['采集日期', fmtDate(d.fetched_at)],
  ];
  document.getElementById('app').innerHTML = BANNER + `
    <div class="crumb"><a href="?page=search">检索</a> / 《${ESC(d.doc_title)}》 / ${ESC(d.clause_no)}</div>
    <div class="card">
      <h2 class="title">${ESC(d.clause_no)}</h2>
      <div class="row" style="margin-bottom:12px">
        <span class="tag ok">${ESC(d.status)}</span>
        <span class="tag">${ESC(d.doc_type)}</span>
        <span class="tag">${ESC(d.domain)}</span>
        <span class="muted">${ESC(d.doc_title)}</span>
      </div>
      <div class="text-block">${ESC(d.text)}</div>
    </div>
    <div class="card">
      <h3 style="margin:0 0 10px;font-size:14px">元数据</h3>
      <table class="meta-table">${rows.map(([k,v]) => `<tr><th>${ESC(k)}</th><td>${ESC(v)}</td></tr>`).join('')}</table>
    </div>
    <div class="card">
      <h3 style="margin:0 0 4px;font-size:14px">关联条文</h3>
      ${groups.map(g => `
        <div class="group">
          <h3>${ESC(g.t)}<span class="count">${g.list.length} 条</span></h3>
          ${g.list.length ? g.list.map(r => `
            <div class="src" style="margin-bottom:8px" onclick="location.href='?page=clause&id=${encodeURIComponent(r.clause_id)}'">
              <h4>《${ESC(r.doc_title)}》${ESC(r.clause_no)}</h4>
              <p>${ESC(r.snippet)}</p>
            </div>`).join('') : '<div class="empty">（该关系类型暂无数据）</div>'}
        </div>`).join('')}
    </div>`;
}

/* ---------------- 启动 ---------------- */
renderNav();
if (PAGE === 'search') renderSearch();
else if (PAGE === 'clause') renderClause();
else renderChat();
</script>
</body>
</html>
"""


def main() -> int:
    with open(FIXTURES, encoding="utf-8") as f:
        data = json.load(f)
    # 只保留预览要用的键，避免把 130KB 全塞进去
    slim = {
        "filters": data["filters"],
        "details": data["details"],
        "search_items": data["search_items"],
        "related": data["related"],
        "doc_meta": data["doc_meta"],
        "health": data["health"],
    }
    payload = json.dumps(slim, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", payload)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"已生成 {os.path.relpath(OUT, ROOT)}  ({os.path.getsize(OUT)/1024:.1f} KB)")
    print("打开方式：python -m http.server 8080 --directory 文档/预览  → http://127.0.0.1:8080")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
