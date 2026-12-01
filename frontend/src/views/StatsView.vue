<template>
  <div class="stats-page">
    <header class="page-head">
      <div class="page-head__title">
        <span class="page-head__icon"><el-icon><DataAnalysis /></el-icon></span>
        <div>
          <h1>运营统计</h1>
          <p>问答/检索调用、语义缓存命中与数据版本有效性的汇总审计视图。</p>
        </div>
      </div>
      <div class="page-head__actions">
        <el-select v-model="days" aria-label="统计窗口" style="width: 120px" @change="loadStats">
          <el-option :value="7" label="近 7 天" />
          <el-option :value="14" label="近 14 天" />
          <el-option :value="30" label="近 30 天" />
        </el-select>
        <el-button :loading="statsLoading" @click="loadStats">
          <el-icon class="el-icon--left"><Refresh /></el-icon>
          刷新
        </el-button>
      </div>
    </header>

    <ErrorBanner v-if="error" :message="error" title="统计加载失败" />

    <LoadingSkeleton v-if="statsLoading && !stats" :rows="6" variant="card" />

    <template v-else-if="stats">
      <section class="kpi-grid" aria-label="调用概览">
        <article v-for="card in kpis" :key="card.label" class="kpi">
          <span class="kpi__label">{{ card.label }}</span>
          <strong class="kpi__value">{{ card.value }}</strong>
          <span v-if="card.hint" class="kpi__hint">{{ card.hint }}</span>
        </article>
      </section>

      <div class="stats-columns">
        <section class="panel" aria-label="日调用趋势">
          <div class="panel__head">
            <h2>近 {{ stats.window_days }} 天调用量</h2>
            <span class="panel__sub">共 {{ formatCount(stats.audit.total) }} 次</span>
          </div>
          <div v-if="stats.daily.length" class="bars">
            <div
              v-for="point in stats.daily"
              :key="point.date"
              class="bars__item"
              :title="`${point.date} · ${point.count} 次`"
            >
              <div class="bars__track">
                <div class="bars__fill" :style="{ height: barHeight(point.count) }" />
              </div>
              <span class="bars__count">{{ point.count }}</span>
              <span class="bars__date">{{ shortDate(point.date) }}</span>
            </div>
          </div>
          <p v-else class="panel__empty">窗口内暂无调用记录。</p>
        </section>

        <section class="panel" aria-label="热门问题">
          <div class="panel__head">
            <h2>高频问题</h2>
            <span class="panel__sub">按出现次数排序</span>
          </div>
          <ol v-if="stats.top_questions.length" class="top-list">
            <li v-for="(item, index) in stats.top_questions" :key="item.question">
              <span class="top-list__rank">{{ index + 1 }}</span>
              <span class="top-list__text">{{ item.question }}</span>
              <span class="top-list__count">{{ item.count }}</span>
            </li>
          </ol>
          <p v-else class="panel__empty">暂无足够数据进行归集。</p>
        </section>
      </div>

      <div class="stats-columns">
        <section class="panel" aria-label="语义缓存">
          <div class="panel__head">
            <h2>语义缓存</h2>
            <el-tag v-if="stats.cache.enabled" size="small" type="success" effect="plain">
              {{ stats.cache.semantic ? '语义匹配' : '精确匹配' }}
            </el-tag>
            <el-tag v-else size="small" type="info" effect="plain">已关闭</el-tag>
          </div>
          <dl class="facts">
            <div><dt>命中率</dt><dd>{{ percent(stats.cache.hit_rate) }}</dd></div>
            <div><dt>会话内命中</dt><dd>{{ formatCount(stats.cache.hits) }} 次</dd></div>
            <div><dt>未命中</dt><dd>{{ formatCount(stats.cache.misses) }} 次</dd></div>
            <div><dt>当前缓存条目</dt><dd>{{ formatCount(stats.cache.size) }} / {{ formatCount(stats.cache.max_size) }}</dd></div>
            <div><dt>相似度阈值</dt><dd>{{ stats.cache.sim_threshold ?? '—' }}</dd></div>
            <div><dt>过期时间</dt><dd>{{ ttlLabel(stats.cache.ttl) }}</dd></div>
          </dl>
        </section>

        <section class="panel" aria-label="数据版本">
          <div class="panel__head">
            <h2>数据版本有效性</h2>
            <span class="panel__sub">共 {{ formatCount(stats.version.total) }} 份文档</span>
          </div>
          <div class="chips">
            <span
              v-for="[label, count] in validityEntries"
              :key="label"
              class="chip"
              :class="validityClass(label)"
            >
              {{ label }} <strong>{{ count }}</strong>
            </span>
          </div>
          <dl class="facts">
            <div><dt>生效日期范围</dt><dd>{{ formatDateRange(stats.version.effective_range) }}</dd></div>
            <div><dt>{{ stats.version.expiring_soon_days ?? 90 }} 天内到期</dt><dd>{{ formatCount(stats.version.expiring_soon) }} 份</dd></div>
          </dl>
        </section>
      </div>
    </template>

    <section class="panel version-panel" aria-label="文档版本审计">
      <div class="panel__head">
        <h2>文档版本审计</h2>
        <div class="version-toolbar">
          <el-select v-model="versionFilter.validity" clearable placeholder="有效性" style="width: 130px" @change="reloadVersions">
            <el-option v-for="opt in validityOptions" :key="opt" :value="opt" :label="opt" />
          </el-select>
          <el-input
            v-model="versionFilter.q"
            clearable
            placeholder="按文档编号 / 标题搜索"
            style="width: 240px"
            @keyup.enter="reloadVersions"
            @clear="reloadVersions"
          />
          <el-button :loading="versionLoading" @click="reloadVersions">查询</el-button>
        </div>
      </div>

      <div class="table-wrap">
        <table class="version-table">
          <thead>
            <tr>
              <th>文档编号</th>
              <th>标题</th>
              <th>状态</th>
              <th>有效性</th>
              <th>生效日期</th>
              <th>失效日期</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in versions?.items ?? []" :key="item.doc_id">
              <td class="mono">{{ item.doc_id }}</td>
              <td class="version-table__title">{{ item.doc_title }}</td>
              <td>{{ item.status || '—' }}</td>
              <td><span class="chip chip--sm" :class="validityClass(item.validity)">{{ item.validity }}</span></td>
              <td>{{ formatDate(item.effective_date) }}</td>
              <td>
                {{ formatDate(item.expire_date) }}
                <span v-if="item.days_to_expire !== null && item.days_to_expire <= (stats?.version.expiring_soon_days ?? 90) && item.days_to_expire >= 0" class="due">
                  {{ item.days_to_expire }} 天
                </span>
              </td>
            </tr>
            <tr v-if="!versions?.items?.length">
              <td colspan="6" class="version-table__empty">没有匹配的文档。</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="versions && versions.total > versions.size" class="version-pager">
        <el-pagination
          :current-page="versionFilter.page"
          :page-size="versionFilter.size"
          :total="versions.total"
          layout="prev, pager, next"
          background
          @current-change="onVersionPage"
        />
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { DataAnalysis, Refresh } from '@element-plus/icons-vue'

import { api } from '@/api'
import type { UsageStats, VersionPage } from '@/api/types'
import { errorMessage } from '@/utils/error'
import { formatCount, formatDate, formatDateRange } from '@/utils/format'

import ErrorBanner from '@/components/ErrorBanner.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'

const days = ref(14)
const stats = ref<UsageStats | null>(null)
const statsLoading = ref(false)
const error = ref<string | null>(null)

const versions = ref<VersionPage | null>(null)
const versionLoading = ref(false)
const versionFilter = reactive<{ validity: string; q: string; page: number; size: number }>({
  validity: '',
  q: '',
  page: 1,
  size: 20,
})

const validityOptions = ['现行有效', '已失效', '已过期', '未生效', '已修订']

function percent(value: number | undefined): string {
  return typeof value === 'number' ? `${(value * 100).toFixed(1)}%` : '—'
}

function ttlLabel(ttl: number | undefined): string {
  if (typeof ttl !== 'number') return '—'
  if (ttl >= 3600) return `${Math.round(ttl / 3600)} 小时`
  if (ttl >= 60) return `${Math.round(ttl / 60)} 分钟`
  return `${ttl} 秒`
}

function shortDate(value: string): string {
  return value.length >= 10 ? value.slice(5, 10) : value
}

function validityClass(label: string): string {
  if (label === '现行有效') return 'is-ok'
  if (label === '未生效') return 'is-pending'
  if (label === '已修订') return 'is-revised'
  return 'is-expired'
}

const kpis = computed(() => {
  const audit = stats.value?.audit
  if (!audit) return []
  return [
    { label: '问答调用', value: formatCount(audit.chat_total), hint: '窗口内 /chat 次数' },
    { label: '检索调用', value: formatCount(audit.search_total), hint: '窗口内 /search 次数' },
    { label: '缓存命中率', value: percent(audit.cache_hit_rate), hint: `${formatCount(audit.cache_hits)} 次命中` },
    { label: '平均延迟', value: `${Math.round(audit.avg_latency_ms)} ms`, hint: '问答 + 检索均值' },
    { label: '总 Token', value: formatCount(audit.total_tokens), hint: `错误 ${formatCount(audit.errors)} 次` },
    { label: '参考成本', value: `¥ ${audit.cost.toFixed(4)}`, hint: '按 token 估算' },
  ]
})

const maxDaily = computed(() => {
  const list = stats.value?.daily ?? []
  return list.reduce((max, point) => Math.max(max, point.count), 0)
})

function barHeight(count: number): string {
  const max = maxDaily.value
  if (max <= 0) return '2%'
  return `${Math.max(4, Math.round((count / max) * 100))}%`
}

const validityEntries = computed<[string, number][]>(() =>
  Object.entries(stats.value?.version.validity ?? {}).sort((a, b) => b[1] - a[1]),
)

async function loadStats(): Promise<void> {
  if (statsLoading.value) return
  statsLoading.value = true
  error.value = null
  try {
    stats.value = await api.getStats(days.value)
  } catch (err: unknown) {
    error.value = errorMessage(err, '统计加载失败')
  } finally {
    statsLoading.value = false
  }
}

async function loadVersions(): Promise<void> {
  versionLoading.value = true
  try {
    versions.value = await api.getVersions({
      validity: versionFilter.validity || undefined,
      q: versionFilter.q.trim() || undefined,
      page: versionFilter.page,
      size: versionFilter.size,
    })
  } catch (err: unknown) {
    error.value = errorMessage(err, '版本审计加载失败')
  } finally {
    versionLoading.value = false
  }
}

function reloadVersions(): void {
  versionFilter.page = 1
  void loadVersions()
}

function onVersionPage(page: number): void {
  versionFilter.page = page
  void loadVersions()
}

onMounted(() => {
  void loadStats()
  void loadVersions()
})
</script>

<style scoped>
.stats-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.page-head__title {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.page-head__icon {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: var(--rag-primary-50);
  color: var(--rag-primary);
  font-size: 20px;
}
.page-head__title h1 {
  margin: 0;
  color: var(--rag-text);
  font-size: 22px;
  line-height: 1.35;
}
.page-head__title p {
  margin: 4px 0 0;
  color: var(--rag-text-3);
  font-size: 12px;
  line-height: 1.6;
}
.page-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
}
.kpi {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.kpi__label {
  color: var(--rag-text-3);
  font-size: 11px;
}
.kpi__value {
  color: var(--rag-text);
  font-size: 20px;
  font-variant-numeric: tabular-nums;
  line-height: 1.3;
}
.kpi__hint {
  color: var(--rag-text-3);
  font-size: 10px;
}
.stats-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.panel {
  padding: 16px 18px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius-lg);
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.panel__head h2 {
  margin: 0;
  color: var(--rag-text);
  font-size: 14px;
}
.panel__sub {
  color: var(--rag-text-3);
  font-size: 11px;
}
.panel__empty {
  margin: 18px 0;
  color: var(--rag-text-3);
  font-size: 12px;
  text-align: center;
}
.bars {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 170px;
  padding-top: 8px;
}
.bars__item {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 3px;
  min-width: 0;
  height: 100%;
}
.bars__track {
  display: flex;
  align-items: flex-end;
  width: 100%;
  max-width: 34px;
  flex: 1;
}
.bars__fill {
  width: 100%;
  border-radius: 4px 4px 0 0;
  background: linear-gradient(180deg, #60a5fa, var(--rag-primary));
  min-height: 2px;
}
.bars__count {
  color: var(--rag-text-2);
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}
.bars__date {
  color: var(--rag-text-3);
  font-size: 9px;
  white-space: nowrap;
}
.top-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.top-list li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 4px;
  border-bottom: 1px solid var(--rag-border);
  font-size: 12px;
}
.top-list li:last-child {
  border-bottom: none;
}
.top-list__rank {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 6px;
  background: var(--rag-fill);
  color: var(--rag-text-2);
  font-size: 11px;
  font-weight: 600;
}
.top-list__text {
  flex: 1;
  overflow: hidden;
  color: var(--rag-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.top-list__count {
  color: var(--rag-primary);
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}
.facts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 16px;
  margin: 0;
}
.facts div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 6px;
  border-bottom: 1px dashed var(--rag-border);
}
.facts dt {
  color: var(--rag-text-3);
  font-size: 11px;
}
.facts dd {
  margin: 0;
  color: var(--rag-text);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--rag-fill);
  color: var(--rag-text-2);
  font-size: 11px;
}
.chip strong {
  font-variant-numeric: tabular-nums;
}
.chip--sm {
  padding: 1px 8px;
  font-size: 10px;
}
.chip.is-ok {
  background: var(--rag-success-soft);
  color: var(--rag-success);
}
.chip.is-pending {
  background: #fef3c7;
  color: var(--rag-warning);
}
.chip.is-revised {
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
}
.chip.is-expired {
  background: var(--rag-danger-200);
  color: var(--rag-danger);
}
.version-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.table-wrap {
  overflow-x: auto;
}
.version-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.version-table th,
.version-table td {
  padding: 9px 10px;
  border-bottom: 1px solid var(--rag-border);
  text-align: left;
}
.version-table th {
  color: var(--rag-text-3);
  font-weight: 600;
  white-space: nowrap;
}
.version-table td {
  color: var(--rag-text-2);
}
.version-table__title {
  max-width: 360px;
  color: var(--rag-text);
}
.version-table__empty {
  padding: 24px;
  color: var(--rag-text-3);
  text-align: center;
}
.version-table .mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
  color: var(--rag-text);
}
.due {
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 999px;
  background: #fef3c7;
  color: var(--rag-warning);
  font-size: 10px;
}
.version-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
@media (max-width: 1100px) {
  .kpi-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 820px) {
  .stats-columns {
    grid-template-columns: 1fr;
  }
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .page-head {
    flex-direction: column;
  }
}
</style>
