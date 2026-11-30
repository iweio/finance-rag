<template>
  <div class="clause-page">
    <nav class="clause-breadcrumb" aria-label="面包屑">
      <router-link to="/search">条文检索</router-link>
      <span aria-hidden="true">/</span>
      <span>{{ detail?.doc_title || '条文详情' }}</span>
    </nav>

    <div class="clause-actions">
      <el-button text @click="goBack">
        <el-icon class="el-icon--left"><ArrowLeft /></el-icon>
        返回
      </el-button>
      <div class="clause-actions__right">
        <CopyButton :text="detail?.text ?? ''" label="复制条文" :disabled="!detail" />
        <el-button :disabled="!detail" @click="openGraph">
          <el-icon class="el-icon--left"><Connection /></el-icon>
          图谱关系
        </el-button>
        <a
          v-if="detail?.source_url"
          :href="detail.source_url"
          target="_blank"
          rel="noopener noreferrer"
          class="clause-actions__source"
        >
          <el-button text>
            查看原文
            <el-icon class="el-icon--right"><TopRight /></el-icon>
          </el-button>
        </a>
        <el-button
          :type="isFavorite ? 'warning' : 'primary'"
          :plain="isFavorite"
          :loading="favoriteLoading"
          @click="toggleFavorite"
        >
          <el-icon class="el-icon--left">
            <StarFilled v-if="isFavorite" />
            <Star v-else />
          </el-icon>
          {{ isFavorite ? '已收藏' : '收藏' }}
        </el-button>
      </div>
    </div>

    <LoadingSkeleton v-if="loading" :rows="8" variant="card" />

    <ErrorBanner v-else-if="error" :message="error" :code="errorCode" title="条文加载失败">
      <template #action>
        <el-button size="small" @click="load">重试</el-button>
        <el-button size="small" text @click="goSearch">去检索</el-button>
      </template>
    </ErrorBanner>

    <template v-else-if="detail">
      <header class="clause-head">
        <div class="clause-head__title-row">
          <h1 class="clause-head__title">{{ detail.doc_title }}</h1>
          <el-tag size="large" effect="light">{{ detail.clause_no }}</el-tag>
        </div>
        <div class="clause-head__meta">
          <el-tag type="info" effect="plain">{{ detail.doc_type || '文件类型未知' }}</el-tag>
          <el-tag :type="statusType" effect="light">{{ detail.status || '状态未收录' }}</el-tag>
          <span class="muted">{{ effectiveDateLabel }}</span>
          <span class="clause-head__id">条文 ID：{{ detail.clause_id }}</span>
        </div>
      </header>

      <section class="panel panel--primary">
        <div class="panel__head">
          <h2 class="panel__title">
            <el-icon :size="16"><Document /></el-icon>
            条文全文
          </h2>
          <span class="panel__note">以原文为准</span>
        </div>
        <p class="clause-text">{{ detail.text }}</p>
      </section>

      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">
            <el-icon :size="16"><Files /></el-icon>
            元数据
          </h2>
        </div>
        <ClauseMetaTable :detail="detail" />
      </section>

      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">
            <el-icon :size="16"><Connection /></el-icon>
            关联条文
            <span v-if="related.length" class="panel__count">{{ related.length }}</span>
          </h2>
          <span class="panel__note">同条 / 同章 / 引用 / 相似</span>
        </div>
        <RelatedGroup :items="related" :loading="relatedLoading" />
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Connection, Document, Files, Star, StarFilled, TopRight } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import 'element-plus/es/components/message/style/css'

import { api } from '@/api'
import type { ClauseDetail, RelatedClause } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useFavoriteStore } from '@/stores/favorite'
import { errorCode as toCode, errorMessage } from '@/utils/error'
import { formatDate } from '@/utils/format'

import ClauseMetaTable from '@/components/ClauseMetaTable.vue'
import CopyButton from '@/components/CopyButton.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import RelatedGroup from '@/components/RelatedGroup.vue'

const props = defineProps<{ clauseId: string }>()

const router = useRouter()
const auth = useAuthStore()
const favorite = useFavoriteStore()

const detail = ref<ClauseDetail | null>(null)
const related = ref<RelatedClause[]>([])
const loading = ref(false)
const relatedLoading = ref(false)
const error = ref<string | null>(null)
const errorCode = ref<number | null>(null)
const favoriteLoading = ref(false)
let loadSequence = 0
let relatedSequence = 0

const isFavorite = computed(() => favorite.isFavorite(props.clauseId))

const statusType = computed<'success' | 'warning' | 'info' | 'danger'>(() => {
  if (detail.value?.status === '有效') return 'success'
  if (detail.value?.status === '尚未生效') return 'warning'
  if (detail.value?.status === '已废止') return 'danger'
  return 'info'
})

const effectiveDateLabel = computed(() => {
  const value = formatDate(detail.value?.effective_date)
  return value === '—' ? '施行日期未收录' : `施行 ${value}`
})

async function load(): Promise<void> {
  const sequence = ++loadSequence
  const relationRequest = ++relatedSequence
  loading.value = true
  error.value = null
  errorCode.value = null
  detail.value = null
  related.value = []

  try {
    const result = await api.getClause(props.clauseId)
    if (sequence !== loadSequence) return
    detail.value = result
  } catch (e: unknown) {
    if (sequence !== loadSequence) return
    error.value = errorMessage(e, '条文加载失败')
    errorCode.value = toCode(e)
    loading.value = false
    return
  }
  loading.value = false

  relatedLoading.value = true
  try {
    const result = await api.getRelated(props.clauseId, 8)
    if (relationRequest !== relatedSequence) return
    related.value = result.related
  } catch {
    if (relationRequest === relatedSequence) related.value = []
  } finally {
    if (relationRequest === relatedSequence) relatedLoading.value = false
  }
}

function goBack(): void {
  if (window.history.length > 1) router.back()
  else void router.push('/search')
}

function goSearch(): void {
  void router.push('/search')
}

function openGraph(): void {
  void router.push({ path: '/graph', query: { clause_id: props.clauseId } })
}

async function toggleFavorite(): Promise<void> {
  if (!auth.isLoggedIn) {
    ElMessage.warning('登录后可收藏条文')
    void router.push({ path: '/login', query: { redirect: `/clause/${props.clauseId}` } })
    return
  }
  if (favoriteLoading.value) return
  favoriteLoading.value = true
  try {
    const existing = favorite.items.find((item) => item.clause_id === props.clauseId)
    if (existing) {
      await favorite.remove(existing.favorite_id)
      ElMessage.success('已取消收藏')
    } else {
      await favorite.add(props.clauseId)
      ElMessage.success('已收藏')
    }
  } catch (e: unknown) {
    ElMessage.error(errorMessage(e, '收藏操作失败'))
  } finally {
    favoriteLoading.value = false
  }
}

watch(() => props.clauseId, load, { immediate: true })

onMounted(() => {
  if (auth.isLoggedIn) void favorite.load()
})
</script>

<style scoped>
.clause-page {
  max-width: 1040px;
  margin: 0 auto;
}
.clause-breadcrumb {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  margin-bottom: 10px;
  color: var(--rag-text-3);
  font-size: 11px;
}
.clause-breadcrumb span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.clause-actions {
  position: sticky;
  top: calc(var(--rag-topbar-h) + 10px);
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 18px;
  padding: 7px 9px;
  border: 1px solid var(--rag-border);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.92);
  box-shadow: var(--rag-shadow-sm);
  backdrop-filter: blur(10px);
}
.clause-actions__right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.clause-actions__source {
  display: inline-flex;
}
.clause-head {
  margin-bottom: 18px;
}
.clause-head__title-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}
.clause-head__title {
  flex: 1;
  min-width: 240px;
  margin: 0;
  color: var(--rag-text);
  font-size: clamp(21px, 2.6vw, 28px);
  line-height: 1.45;
  letter-spacing: -0.3px;
}
.clause-head__meta {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
  margin-top: 10px;
  color: var(--rag-text-3);
  font-size: 12px;
}
.clause-head__id {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
}
.panel {
  margin-bottom: 14px;
  padding: 18px 20px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius-lg);
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.panel--primary {
  border-top: 3px solid var(--rag-primary);
}
.panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.panel__title {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0;
  color: var(--rag-text);
  font-size: 14px;
  font-weight: 650;
}
.panel__title .el-icon {
  color: var(--rag-primary);
}
.panel__note {
  color: var(--rag-text-3);
  font-size: 11px;
}
.panel__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  background: var(--rag-fill);
  color: var(--rag-text-3);
  font-size: 11px;
  font-weight: 400;
}
.clause-text {
  margin: 0;
  color: var(--rag-text);
  font-size: 15px;
  line-height: 2.05;
  white-space: pre-wrap;
  word-break: break-word;
}
.muted {
  color: var(--rag-text-3);
}
@media (max-width: 760px) {
  .clause-actions {
    align-items: flex-start;
  }
  .clause-actions__right {
    justify-content: flex-end;
  }
  .clause-actions__right .el-button,
  .clause-actions__right .copy-button {
    font-size: 12px;
  }
  .clause-actions__source {
    display: none;
  }
  .clause-head__id {
    width: 100%;
    margin-left: 0;
  }
  .panel {
    padding: 15px;
  }
  .clause-text {
    font-size: 14px;
  }
}
@media (max-width: 520px) {
  .clause-actions {
    position: static;
    align-items: flex-start;
    flex-direction: column;
  }
  .clause-actions__right {
    width: 100%;
    justify-content: flex-start;
  }
  .clause-actions__right .copy-button :deep(.copy-button__label) {
    display: none;
  }
  .panel__note {
    display: none;
  }
}
</style>
