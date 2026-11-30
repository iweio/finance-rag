<template>
  <div class="search-page">
    <header class="page-head">
      <div class="page-head__icon"><el-icon :size="22"><Search /></el-icon></div>
      <div class="page-head__text">
        <div class="page-head__eyebrow">关键词 · 语义 · 重排</div>
        <h1>条文检索</h1>
        <p>按条文查找制度原文，结果来自向量、BM25 与重排后的混合检索。</p>
      </div>
    </header>

    <section class="search-panel" aria-label="条文搜索">
      <el-input
        ref="inputRef"
        v-model="keyword"
        size="large"
        clearable
        :prefix-icon="Search"
        placeholder="输入关键词，如：资本充足率、北京证券交易所"
        @keyup.enter="submit"
      />
      <el-button type="primary" size="large" :loading="loading" :disabled="!keyword.trim()" @click="submit">
        检索
      </el-button>
    </section>

    <div v-if="!searched" class="search-examples">
      <span>试试：</span>
      <button
        v-for="item in exampleKeywords"
        :key="item"
        type="button"
        class="search-examples__tag"
        @click="useExample(item)"
      >
        {{ item }}
        <el-icon :size="11"><ArrowRight /></el-icon>
      </button>
    </div>

    <FilterBar v-model="filters" :dict="meta.dict" :loading="meta.loading" />

    <div v-if="searched" class="search-summary">
      <div class="search-summary__main">
        <span class="search-summary__query">“{{ submittedKeyword }}”</span>
        <span>
          找到 <strong>{{ totalLabel }}</strong> 条候选
          <template v-if="total >= 200">（已达上限，只展示前 200 条）</template>
        </span>
      </div>
      <div class="search-summary__side">
        <span v-if="activeCount > 0" class="search-summary__filters">{{ activeCount }} 个筛选</span>
        <span v-if="items.length" class="muted">第 {{ page }} / {{ pages }} 页</span>
        <span v-if="loading" class="search-summary__loading">更新中…</span>
      </div>
    </div>

    <LoadingSkeleton v-if="loading && items.length === 0" :rows="6" variant="card" />

    <ErrorBanner v-else-if="error" :message="error" :code="errorCode" title="检索失败">
      <template #action>
        <el-button size="small" @click="run(page)">重试</el-button>
      </template>
    </ErrorBanner>

    <EmptyState
      v-else-if="searched && items.length === 0"
      title="当前条件下没有命中"
      description="换个关键词，或清除关键词与筛选条件再试。"
      icon="search"
    >
      <template #action>
        <el-button @click="resetAll">清空关键词与筛选</el-button>
      </template>
    </EmptyState>

    <ol v-else-if="items.length" class="hit-list">
      <li v-for="(item, index) in items" :key="`${item.clause_id}-${index}`" class="hit">
        <span class="hit__rank">{{ (page - 1) * size + index + 1 }}</span>
        <div class="hit__body">
          <div class="hit__head">
            <router-link class="hit__doc" :to="`/clause/${encodeURIComponent(item.clause_id)}`">
              {{ item.doc_title }}
            </router-link>
            <el-tag size="small" type="info" effect="plain">{{ item.clause_no }}</el-tag>
            <span class="hit__score" title="检索相关度">相关度 {{ formatScore(item.score) }}</span>
          </div>

          <p class="hit__snippet" v-html="sanitizeHighlight(item.highlight || item.snippet)" />

          <div class="hit__foot">
            <el-tag size="small" :type="statusType(item.status)">{{ item.status || '状态未收录' }}</el-tag>
            <a
              v-if="item.source_url"
              :href="item.source_url"
              target="_blank"
              rel="noopener noreferrer"
              class="link"
            >
              查看原文
            </a>
            <span v-else class="muted">来源页未收录</span>
            <router-link class="hit__detail link" :to="`/clause/${encodeURIComponent(item.clause_id)}`">
              条文详情
              <el-icon :size="12"><ArrowRight /></el-icon>
            </router-link>
          </div>
        </div>
      </li>
    </ol>

    <div v-if="pages > 1" class="search-pager">
      <el-pagination
        small
        background
        layout="prev, pager, next"
        :page-size="size"
        :current-page="page"
        :total="cappedTotal"
        @current-change="go"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import 'element-plus/es/components/message/style/css'
import { ArrowRight, Search } from '@element-plus/icons-vue'

import { api } from '@/api'
import type { Filters, SearchItem } from '@/api/types'
import { useFiltersStore } from '@/stores/filters'
import { useMetaStore } from '@/stores/meta'
import { errorCode as toCode, errorMessage } from '@/utils/error'
import { formatScore, formatTotal } from '@/utils/format'
import { sanitizeHighlight } from '@/utils/markdown'

import EmptyState from '@/components/EmptyState.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import FilterBar from '@/components/FilterBar.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'

const meta = useMetaStore()
const filtersStore = useFiltersStore()

const filters = computed<Filters>({
  get: () => filtersStore.filters,
  set: (value: Filters) => filtersStore.setFilters(value),
})

const keyword = ref(filtersStore.keyword)
const submittedKeyword = ref(filtersStore.keyword)
const inputRef = ref<{ focus: () => void } | null>(null)
const items = ref<SearchItem[]>([])
const total = ref(0)
const page = ref(1)
const size = 10
const loading = ref(false)
const error = ref<string | null>(null)
const errorCode = ref<number | null>(null)
const searched = ref(false)
let requestSequence = 0

const exampleKeywords = ['资本充足率', '北京证券交易所', '企业债券']

const cappedTotal = computed(() => Math.min(total.value, 200))
const totalLabel = computed(() => formatTotal(total.value))
const pages = computed(() => Math.max(1, Math.ceil(cappedTotal.value / size)))
const activeCount = computed(() => filtersStore.activeCount)

function statusType(status: string): 'success' | 'warning' | 'info' | 'danger' {
  if (status === '有效') return 'success'
  if (status === '尚未生效') return 'warning'
  if (status === '已废止') return 'danger'
  return 'info'
}

async function run(targetPage: number): Promise<void> {
  const text = submittedKeyword.value || keyword.value.trim()
  if (!text) {
    ElMessage.warning('请输入关键词')
    return
  }
  const sequence = ++requestSequence
  loading.value = true
  error.value = null
  errorCode.value = null
  try {
    const result = await api.search({
      keyword: text,
      page: targetPage,
      size,
      filters: filtersStore.filters,
    })
    if (sequence !== requestSequence) return
    items.value = result.items
    total.value = result.total
    page.value = result.page || targetPage
    searched.value = true
  } catch (e: unknown) {
    if (sequence !== requestSequence) return
    items.value = []
    total.value = 0
    error.value = errorMessage(e)
    errorCode.value = toCode(e)
    searched.value = true
  } finally {
    if (sequence === requestSequence) loading.value = false
  }
}

function submit(): void {
  const text = keyword.value.trim()
  if (!text) {
    ElMessage.warning('请输入关键词')
    return
  }
  submittedKeyword.value = text
  filtersStore.keyword = text
  page.value = 1
  void run(1)
}

function go(targetPage: number): void {
  if (targetPage < 1 || targetPage > pages.value) return
  page.value = targetPage
  void run(targetPage)
}

function resetAll(): void {
  requestSequence += 1
  keyword.value = ''
  submittedKeyword.value = ''
  filtersStore.keyword = ''
  filtersStore.reset()
  items.value = []
  total.value = 0
  page.value = 1
  searched.value = false
  loading.value = false
  error.value = null
  errorCode.value = null
  void nextTick(() => inputRef.value?.focus())
}

function useExample(word: string): void {
  keyword.value = word
  submit()
}

function focusInput(): void {
  void nextTick(() => inputRef.value?.focus())
}

watch(
  () => filtersStore.filters,
  () => {
    if (searched.value && submittedKeyword.value) {
      page.value = 1
      void run(1)
    }
  },
  { deep: true },
)

onMounted(() => {
  void meta.load()
  window.addEventListener('rag:focus-search', focusInput)
  if (filtersStore.keyword) {
    keyword.value = filtersStore.keyword
    submittedKeyword.value = filtersStore.keyword
    void run(1)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('rag:focus-search', focusInput)
})
</script>

<style scoped>
.search-page {
  max-width: 1080px;
  margin: 0 auto;
}
.page-head {
  display: flex;
  align-items: center;
  gap: 13px;
  margin-bottom: 20px;
}
.page-head__icon {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 46px;
  height: 46px;
  border: 1px solid var(--rag-primary-100);
  border-radius: 14px;
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.page-head__eyebrow {
  margin-bottom: 2px;
  color: var(--rag-primary);
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.8px;
}
.page-head h1 {
  margin: 0;
  color: var(--rag-text);
  font-size: 23px;
  line-height: 1.35;
}
.page-head p {
  margin: 4px 0 0;
  color: var(--rag-text-3);
  font-size: 12px;
}
.search-panel {
  display: flex;
  gap: 10px;
  padding: 10px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius-lg);
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.search-panel :deep(.el-input) {
  flex: 1;
}
.search-panel :deep(.el-input__wrapper) {
  min-height: 46px;
  padding: 0 14px;
  border-radius: 10px;
  background: var(--rag-surface-soft);
  box-shadow: 0 0 0 1px var(--rag-border) inset;
}
.search-panel :deep(.el-input__wrapper.is-focus) {
  background: var(--rag-surface);
  box-shadow: 0 0 0 1px var(--rag-primary) inset;
}
.search-panel .el-button {
  min-width: 92px;
  border-radius: 10px;
}
.search-examples {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin: 12px 2px 16px;
  color: var(--rag-text-3);
  font-size: 12px;
}
.search-examples__tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 3px 10px;
  border: 1px solid var(--rag-border);
  border-radius: 999px;
  background: var(--rag-surface);
  color: var(--rag-text-2);
  font-size: 12px;
  cursor: pointer;
}
.search-examples__tag:hover {
  border-color: var(--rag-primary-100);
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.search-page :deep(.filter-bar) {
  margin: 16px 0;
}
.search-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 18px 0 12px;
  color: var(--rag-text-2);
  font-size: 12px;
}
.search-summary__main,
.search-summary__side {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.search-summary__query {
  max-width: 320px;
  overflow: hidden;
  padding: 3px 9px;
  border-radius: 6px;
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
  font-weight: 550;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.search-summary strong {
  color: var(--rag-text);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
.search-summary__filters {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--rag-fill);
  color: var(--rag-text-2);
}
.search-summary__loading {
  color: var(--rag-primary);
}
.hit-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.hit {
  display: flex;
  align-items: flex-start;
  gap: 13px;
  padding: 16px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: var(--rag-surface);
  transition: border-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease;
}
.hit:hover {
  border-color: var(--rag-primary-100);
  box-shadow: var(--rag-shadow-sm);
  transform: translateY(-1px);
}
.hit__rank {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: var(--rag-surface-soft);
  color: var(--rag-text-3);
  font-size: 12px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}
.hit:nth-child(-n + 3) .hit__rank {
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.hit__body {
  flex: 1;
  min-width: 0;
}
.hit__head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.hit__doc {
  color: var(--rag-text);
  font-size: 14px;
  font-weight: 650;
  line-height: 1.55;
}
.hit__doc:hover {
  color: var(--rag-primary);
}
.hit__score {
  margin-left: auto;
  color: var(--rag-text-3);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.hit__snippet {
  margin: 10px 0 12px;
  color: var(--rag-text-2);
  font-size: 13px;
  line-height: 1.85;
  white-space: pre-line;
  word-break: break-word;
}
.hit__snippet :deep(em) {
  padding: 1px 3px;
  border-radius: 3px;
  background: var(--rag-highlight);
  color: var(--rag-text);
  font-style: normal;
  font-weight: 650;
}
.hit__foot {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding-top: 10px;
  border-top: 1px solid var(--rag-border);
  color: var(--rag-text-3);
  font-size: 11px;
}
.hit__detail {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: auto;
  font-weight: 550;
}
.link {
  color: var(--rag-primary);
}
.link:hover {
  color: var(--rag-primary-700);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.muted {
  color: var(--rag-text-3);
}
.search-pager {
  display: flex;
  justify-content: center;
  margin-top: 22px;
}
@media (max-width: 700px) {
  .page-head {
    align-items: flex-start;
  }
  .page-head__icon {
    width: 40px;
    height: 40px;
    border-radius: 12px;
  }
  .page-head h1 {
    font-size: 20px;
  }
  .search-panel {
    flex-direction: column;
    padding: 8px;
  }
  .search-panel .el-button {
    width: 100%;
  }
  .search-summary {
    align-items: flex-start;
    flex-direction: column;
  }
  .search-summary__query {
    max-width: 100%;
  }
  .hit {
    gap: 9px;
    padding: 13px;
  }
  .hit__rank {
    width: 24px;
    height: 24px;
    border-radius: 7px;
    font-size: 11px;
  }
  .hit__score {
    width: 100%;
    margin-left: 0;
  }
  .hit__detail {
    margin-left: 0;
  }
}
</style>
