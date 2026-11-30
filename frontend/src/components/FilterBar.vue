<template>
  <div class="filter-bar" :class="{ 'filter-bar--compact': compact }">
    <div class="filter-bar__row">
      <el-select
        class="filter-bar__select"
        :model-value="modelValue.domain ?? ''"
        placeholder="业务领域"
        aria-label="业务领域"
        clearable
        :disabled="loading"
        @update:model-value="onDomain"
      >
        <el-option
          v-for="option in dict?.domain ?? []"
          :key="option.value"
          :label="`${option.label}（${option.count}）`"
          :value="option.value"
        />
      </el-select>

      <el-select
        class="filter-bar__select"
        :model-value="modelValue.status ?? ''"
        placeholder="效力状态"
        aria-label="效力状态"
        clearable
        :disabled="loading"
        @update:model-value="onStatus"
      >
        <el-option
          v-for="option in dict?.status ?? []"
          :key="option.value"
          :label="`${option.label}（${option.count}）`"
          :value="option.value"
        />
      </el-select>

      <el-select
        class="filter-bar__select filter-bar__select--wide"
        :model-value="modelValue.org ?? ''"
        placeholder="发文机关"
        aria-label="发文机关"
        clearable
        filterable
        :disabled="loading"
        @update:model-value="onOrg"
      >
        <el-option
          v-for="option in dict?.org ?? []"
          :key="option.value"
          :label="`${option.label}（${option.count}）`"
          :value="option.value"
        />
      </el-select>

      <el-button v-if="activeCount > 0" text type="primary" @click="reset">清除筛选</el-button>
    </div>

    <div v-if="activeCount > 0" class="filter-bar__active">
      <span class="filter-bar__active-label">已选条件</span>
      <button
        v-for="item in selectedFilters"
        :key="item.key"
        type="button"
        class="filter-bar__active-chip"
        :aria-label="`移除${item.label}筛选`"
        @click="removeFilter(item.key)"
      >
        {{ item.label }}
        <span aria-hidden="true">×</span>
      </button>
    </div>

    <details v-if="!compact" class="filter-bar__more">
      <summary>查看库内文件分布</summary>
      <div class="filter-bar__dict">
        <div class="filter-bar__dict-row">
          <span class="filter-bar__dict-label">文件类型</span>
          <el-tag
            v-for="option in dict?.doc_type ?? []"
            :key="option.value"
            size="small"
            effect="plain"
            round
            class="filter-bar__chip"
          >
            {{ option.label }} {{ option.count }}
          </el-tag>
        </div>

        <div class="filter-bar__dict-row">
          <span class="filter-bar__dict-label">主题标签</span>
          <el-tag
            v-for="option in dict?.topic_tags ?? []"
            :key="option.value"
            size="small"
            effect="plain"
            round
            class="filter-bar__chip"
          >
            {{ option.label }} {{ option.count }}
          </el-tag>
        </div>

        <p class="filter-bar__hint">文件类型和主题标签用于了解库内分布，暂不参与检索筛选。</p>
        <p v-if="dict" class="filter-bar__range">
          库内施行日期范围：{{ formatDateRange(dict.date_range) }}
        </p>
      </div>
    </details>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { FilterDict, Filters } from '@/api/types'
import { formatDateRange } from '@/utils/format'

type FilterKey = 'domain' | 'status' | 'org'

const props = withDefaults(
  defineProps<{
    modelValue: Filters
    dict: FilterDict | null
    loading?: boolean
    compact?: boolean
  }>(),
  { loading: false, compact: false },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: Filters): void
}>()

const activeCount = computed(
  () =>
    [props.modelValue.domain, props.modelValue.status, props.modelValue.org].filter(
      (value) => typeof value === 'string' && value.length > 0,
    ).length,
)

const selectedFilters = computed(() => {
  const keys: FilterKey[] = ['domain', 'status', 'org']
  return keys.flatMap((key) => {
    const value = props.modelValue[key]
    if (!value) return []
    const option = props.dict?.[key]?.find((item) => item.value === value)
    return [{ key, label: option?.label ?? value }]
  })
})

function update(key: FilterKey, value: string): void {
  emit('update:modelValue', {
    ...props.modelValue,
    [key]: value ? value : null,
  })
}

function removeFilter(key: FilterKey): void {
  update(key, '')
}

function onDomain(value: string): void {
  update('domain', value)
}
function onStatus(value: string): void {
  update('status', value)
}
function onOrg(value: string): void {
  update('org', value)
}
function reset(): void {
  emit('update:modelValue', { domain: null, status: null, org: null })
}
</script>

<style scoped>
.filter-bar {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.filter-bar__row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.filter-bar__select {
  width: 156px;
}
.filter-bar__select--wide {
  width: 224px;
}
.filter-bar__active {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}
.filter-bar__active-label {
  color: var(--rag-text-3);
  font-size: 12px;
}
.filter-bar__active-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 26px;
  padding: 2px 9px;
  border: 1px solid var(--rag-primary-100);
  border-radius: 999px;
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
  font-size: 12px;
  cursor: pointer;
}
.filter-bar__active-chip span {
  color: var(--rag-primary);
  font-size: 15px;
  line-height: 1;
}
.filter-bar__active-chip:hover {
  border-color: var(--rag-primary);
  background: var(--rag-primary-100);
}
.filter-bar__more {
  color: var(--rag-text-3);
  font-size: 12px;
}
.filter-bar__more summary {
  width: fit-content;
  cursor: pointer;
  user-select: none;
}
.filter-bar__more summary:hover {
  color: var(--rag-primary);
}
.filter-bar__dict {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
  padding: 12px 14px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: var(--rag-surface-soft);
}
.filter-bar__dict-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.filter-bar__dict-label {
  flex: none;
  width: 64px;
  color: var(--rag-text-3);
}
.filter-bar__chip {
  font-variant-numeric: tabular-nums;
}
.filter-bar__hint {
  margin: 2px 0 0;
  line-height: 1.7;
}
.filter-bar__range {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.filter-bar--compact .filter-bar__select {
  width: 138px;
}
.filter-bar--compact .filter-bar__select--wide {
  width: 184px;
}
@media (max-width: 768px) {
  .filter-bar__select,
  .filter-bar__select--wide {
    width: 100%;
  }
}
</style>
