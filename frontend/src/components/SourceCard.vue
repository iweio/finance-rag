<template>
  <article class="source-card" :class="{ 'source-card--expanded': expanded }">
    <header class="source-card__head">
      <span v-if="rank" class="source-card__rank" :aria-label="`第 ${rank} 条引用`">{{ rank }}</span>
      <div class="source-card__title">
        <router-link class="source-card__doc" :to="detailLink">{{ source.doc_title }}</router-link>
        <el-tag size="small" type="info" effect="plain">{{ source.clause_no }}</el-tag>
      </div>
      <ConfidenceBadge :score="source.score" :show-value="false" />
    </header>

    <p v-if="source.chapter" class="source-card__chapter" :title="source.chapter">
      {{ source.chapter }}
    </p>

    <p class="source-card__snippet" :class="{ 'is-clamped': isLong && !expanded }">
      {{ source.snippet }}
    </p>
    <button v-if="isLong" type="button" class="source-card__toggle" @click="expanded = !expanded">
      {{ expanded ? '收起' : '展开全文' }}
      <el-icon :size="12">
        <ArrowDown v-if="!expanded" />
        <ArrowUp v-else />
      </el-icon>
    </button>

    <footer class="source-card__foot">
      <el-tag size="small" :type="statusType">{{ source.status || '状态未收录' }}</el-tag>
      <span v-if="dateText" class="source-card__date">施行 {{ dateText }}</span>
      <span class="source-card__spacer" />
      <a
        v-if="source.source_url"
        :href="source.source_url"
        target="_blank"
        rel="noopener noreferrer"
        class="source-card__link"
      >
        原文
        <el-icon :size="12"><TopRight /></el-icon>
      </a>
      <router-link class="source-card__detail" :to="detailLink">
        查看条文
        <el-icon :size="13"><ArrowRight /></el-icon>
      </router-link>
    </footer>
  </article>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowRight, ArrowUp, TopRight } from '@element-plus/icons-vue'

import type { ClauseBrief } from '@/api/types'
import { formatDate } from '@/utils/format'

import ConfidenceBadge from './ConfidenceBadge.vue'

const props = withDefaults(
  defineProps<{
    source: ClauseBrief
    rank?: number
  }>(),
  { rank: 0 },
)

const expanded = ref(false)
const isLong = computed(() => props.source.snippet.length > 120)
const detailLink = computed(() => `/clause/${encodeURIComponent(props.source.clause_id)}`)
const dateText = computed(() => {
  const value = formatDate(props.source.effective_date)
  return value === '—' ? '' : value
})

const statusType = computed<'success' | 'warning' | 'info' | 'danger'>(() => {
  if (props.source.status === '有效') return 'success'
  if (props.source.status === '尚未生效') return 'warning'
  if (props.source.status === '已废止') return 'danger'
  return 'info'
})
</script>

<style scoped>
.source-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: var(--rag-surface);
  transition: border-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease;
}
.source-card:hover {
  border-color: var(--rag-primary-100);
  box-shadow: var(--rag-shadow-sm);
  transform: translateY(-1px);
}
.source-card__head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.source-card__rank {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  margin-top: 1px;
  border-radius: 7px;
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
  font-size: 12px;
  font-weight: 700;
}
.source-card__title {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}
.source-card__doc {
  color: var(--rag-text);
  font-size: 13px;
  font-weight: 650;
  line-height: 1.55;
}
.source-card__doc:hover {
  color: var(--rag-primary);
}
.source-card__chapter {
  overflow: hidden;
  margin: 0;
  color: var(--rag-text-3);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.source-card__snippet {
  margin: 0;
  color: var(--rag-text-2);
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}
.source-card__snippet.is-clamped {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-clamp: 3;
}
.source-card__toggle {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: 3px;
  padding: 0;
  border: none;
  background: none;
  color: var(--rag-primary);
  font-size: 12px;
  cursor: pointer;
}
.source-card__toggle:hover {
  color: var(--rag-primary-700);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.source-card__foot {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
  padding-top: 10px;
  border-top: 1px solid var(--rag-border);
  color: var(--rag-text-3);
  font-size: 11px;
}
.source-card__date {
  font-variant-numeric: tabular-nums;
}
.source-card__spacer {
  flex: 1;
}
.source-card__link,
.source-card__detail {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--rag-primary);
  font-weight: 500;
}
.source-card__link:hover,
.source-card__detail:hover {
  color: var(--rag-primary-700);
  text-decoration: underline;
  text-underline-offset: 3px;
}
@media (max-width: 520px) {
  .source-card__head {
    flex-wrap: wrap;
  }
  .source-card__head :deep(.confidence) {
    margin-left: 30px;
  }
  .source-card__spacer {
    display: none;
  }
  .source-card__detail {
    margin-left: auto;
  }
}
</style>
