<template>
  <div class="graph-page">
    <header class="page-head">
      <div class="page-head__title">
        <span class="page-head__icon"><el-icon><Connection /></el-icon></span>
        <div>
          <h1>法规知识图谱</h1>
          <p>从一条规定出发，查看它所属的法规、章节、引用关系与主题标签。</p>
        </div>
      </div>
      <div v-if="stats" class="graph-total">
        <strong>{{ stats.total_nodes.toLocaleString() }}</strong>
        <span>个节点</span>
        <i />
        <strong>{{ stats.total_edges.toLocaleString() }}</strong>
        <span>条关系</span>
      </div>
    </header>

    <section class="query-card" aria-label="图谱查询">
      <div class="query-card__main">
        <label class="query-card__label" for="graph-clause">中心条文</label>
        <div class="query-card__controls">
          <el-input
            id="graph-clause"
            v-model="focusInput"
            placeholder="输入条文 ID，如 NFRA-016-A26"
            clearable
            @keyup.enter="load"
          />
          <el-select v-model="hops" aria-label="扩展跳数" @change="load">
            <el-option :value="1" label="1 跳关系" />
            <el-option :value="2" label="2 跳关系" />
          </el-select>
          <el-button type="primary" :loading="loading" @click="load">加载图谱</el-button>
        </div>
      </div>
      <div class="query-card__examples">
        <span>试试</span>
        <button v-for="item in examples" :key="item.id" type="button" @click="loadExample(item.id)">
          {{ item.label }}
        </button>
      </div>
    </section>

    <ErrorBanner v-if="error" :message="error" :code="errorCode" title="图谱加载失败" />

    <LoadingSkeleton v-if="loading" :rows="7" variant="card" />

    <template v-else-if="graph">
      <div class="graph-meta">
        <div class="graph-meta__focus">
          <span class="graph-meta__dot" />
          当前中心：<strong>{{ focusLabel }}</strong>
        </div>
        <span class="graph-meta__count">显示 {{ visibleNodes.length }} 个节点 · {{ visibleEdges.length }} 条关系</span>
        <el-tag v-if="graph.truncated" size="small" type="warning" effect="plain">
          已达节点上限，仅展示部分
        </el-tag>
        <el-tag v-if="stats && !stats.has_embeddings" size="small" type="info" effect="plain">
          结构图谱
        </el-tag>
      </div>

      <div class="graph-layout">
        <section class="canvas-card" aria-label="图谱画布">
          <div class="edge-toolbar">
            <div class="edge-toolbar__label">
              <el-icon><Filter /></el-icon>
              关系筛选
            </div>
            <div class="edge-toolbar__chips">
              <button
                v-for="type in edgeTypes"
                :key="type"
                type="button"
                class="edge-chip"
                :class="{ 'is-on': !hiddenTypes.has(type) }"
                :aria-pressed="!hiddenTypes.has(type)"
                @click="toggleType(type)"
              >
                <i :style="{ background: edgeColor(type) }" />
                {{ edgeLabel(type) }}
                <small>{{ edgeTypeCount(type) }}</small>
              </button>
              <span v-if="edgeTypes.length === 0" class="edge-toolbar__empty">当前子图没有可筛选的关系</span>
            </div>
            <div v-if="edgeTypes.length" class="edge-toolbar__actions">
              <el-button text size="small" :disabled="hiddenTypes.size === 0" @click="showAllEdges">
                全部显示
              </el-button>
              <el-button text size="small" :disabled="hiddenTypes.size === edgeTypes.length" @click="hideAllEdges">
                隐藏全部
              </el-button>
            </div>
          </div>

          <div class="graph-viewport">
            <svg
              :viewBox="`0 0 ${W} ${H}`"
              class="graph-svg"
              role="img"
              aria-label="可交互的法规知识图谱，节点支持鼠标点击和键盘选择"
              @wheel="onWheel"
            >
              <g :transform="`translate(${W / 2} ${H / 2}) scale(${zoom}) translate(${-W / 2} ${-H / 2})`">
                <g class="graph-edges">
                  <line
                    v-for="(edge, index) in visibleEdges"
                    :key="`${edge.src}-${edge.type}-${edge.dst}-${index}`"
                    :x1="pos(edge.src).x"
                    :y1="pos(edge.src).y"
                    :x2="pos(edge.dst).x"
                    :y2="pos(edge.dst).y"
                    :stroke="edgeColor(edge.type)"
                    :stroke-width="isEdgeActive(edge) ? 2 : 1"
                    :stroke-dasharray="dashed(edge.type) ? '5 4' : undefined"
                    :stroke-opacity="isEdgeActive(edge) ? 0.68 : 0.12"
                  />
                </g>
                <g class="graph-nodes">
                  <g
                    v-for="node in visibleNodes"
                    :key="node.id"
                    :transform="`translate(${pos(node.id).x},${pos(node.id).y})`"
                    class="graph-node"
                    :class="{
                      'is-clause': node.type === 'Clause',
                      'is-selected': selectedId === node.id,
                      'is-focus': graph.focus === node.id,
                    }"
                    :opacity="isNodeActive(node) ? 1 : 0.38"
                    tabindex="0"
                    role="button"
                    :aria-label="`${node.label}，${nodeLabel(node.type)}${node.id === graph.focus ? '，当前中心' : ''}`"
                    @click="selectNode(node)"
                    @keydown.enter.prevent="selectNode(node)"
                    @keydown.space.prevent="selectNode(node)"
                  >
                    <title>{{ node.label }}（{{ nodeLabel(node.type) }}）</title>
                    <circle
                      :r="radius(node.type) + (selectedId === node.id ? 2 : 0)"
                      :fill="color(node.type)"
                      :stroke="selectedId === node.id ? '#ffffff' : node.id === graph.focus ? '#172033' : '#ffffff'"
                      :stroke-width="selectedId === node.id ? 3 : node.id === graph.focus ? 2.5 : 1.5"
                    />
                    <circle
                      v-if="selectedId === node.id"
                      :r="radius(node.type) + 6"
                      fill="none"
                      :stroke="color(node.type)"
                      stroke-width="2"
                      stroke-opacity="0.3"
                    />
                    <text
                      v-if="showLabel(node)"
                      :y="radius(node.type) + 16"
                      text-anchor="middle"
                      class="graph-label"
                      :class="{ 'is-selected': selectedId === node.id }"
                    >
                      {{ short(node.label) }}
                    </text>
                  </g>
                </g>
              </g>
            </svg>

            <div class="zoom-controls" aria-label="缩放控制">
              <button type="button" aria-label="缩小图谱" :disabled="zoom <= 0.7" @click="setZoom(zoom - 0.15)">
                <el-icon><Minus /></el-icon>
              </button>
              <span>{{ zoomPercent }}%</span>
              <button type="button" aria-label="放大图谱" :disabled="zoom >= 1.8" @click="setZoom(zoom + 0.15)">
                <el-icon><Plus /></el-icon>
              </button>
              <button type="button" aria-label="重置图谱缩放" @click="setZoom(1)">
                <el-icon><Aim /></el-icon>
              </button>
            </div>

            <div class="canvas-tip">
              <el-icon><Pointer /></el-icon>
              点击节点查看详情，Ctrl + 滚轮缩放
            </div>
          </div>

          <div class="graph-legend" aria-label="节点类型图例">
            <span v-for="type in NODE_TYPES" :key="type" class="legend-item">
              <i :style="{ background: color(type) }" />{{ nodeLabel(type) }}
            </span>
          </div>
        </section>

        <aside class="node-panel" aria-label="节点详情">
          <template v-if="selectedNode">
            <header class="node-panel__head">
              <div>
                <span class="node-panel__eyebrow">节点详情</span>
                <div class="node-panel__title">
                  <i :style="{ background: color(selectedNode.type) }" />
                  <h2>{{ selectedNode.label }}</h2>
                </div>
              </div>
              <span class="node-type">{{ nodeLabel(selectedNode.type) }}</span>
            </header>

            <div class="node-id">
              <code>{{ selectedNode.id }}</code>
              <CopyButton :text="selectedNode.id" label="复制 ID" />
            </div>

            <p class="node-panel__description">{{ nodeDescription(selectedNode) }}</p>

            <dl v-if="selectedProps.length" class="node-properties">
              <div v-for="item in selectedProps" :key="item.key">
                <dt>{{ propertyLabel(item.key) }}</dt>
                <dd>{{ formatValue(item.value) }}</dd>
              </div>
            </dl>
            <p v-else class="node-panel__empty">该节点暂无可展示的属性。</p>

            <section v-if="connections.length" class="node-connections">
              <header>
                <h3>直接关系</h3>
                <span>{{ connections.length }}</span>
              </header>
              <button
                v-for="connection in connections"
                :key="connection.key"
                type="button"
                class="connection-item"
                @click="selectConnection(connection.node)"
              >
                <i :style="{ background: edgeColor(connection.edge.type) }" />
                <span class="connection-item__main">
                  <strong>{{ connection.node?.label ?? connection.otherId }}</strong>
                  <small>{{ nodeLabel(connection.node?.type ?? '') }}</small>
                </span>
                <span class="connection-item__type">{{ edgeLabel(connection.edge.type) }}</span>
                <el-icon><ArrowRight /></el-icon>
              </button>
            </section>

            <el-button
              v-if="selectedNode.type === 'Clause'"
              type="primary"
              class="node-panel__action"
              @click="openClause(selectedNode)"
            >
              查看条文详情
              <el-icon><ArrowRight /></el-icon>
            </el-button>
          </template>

          <div v-else class="node-panel__placeholder">
            <el-icon :size="30"><Pointer /></el-icon>
            <h2>选择一个节点</h2>
            <p>点击画布中的节点，查看属性、直接关系和条文入口。</p>
          </div>
        </aside>
      </div>

      <p class="graph-hint">
        当前展示中心条文 {{ graph.hops }} 跳内的子图；全库共
        {{ stats?.total_nodes.toLocaleString() ?? '—' }} 个节点，不会一次性全部渲染。
      </p>
    </template>

    <EmptyState
      v-else-if="!loading && !error"
      title="从一个条文开始探索"
      description="输入条文 ID，或选择下面的示例查看法规之间的关联。"
      icon="search"
    >
      <template #action>
        <div class="empty-examples">
          <el-button v-for="item in examples" :key="item.id" type="primary" plain @click="loadExample(item.id)">
            {{ item.label }}
          </el-button>
        </div>
      </template>
    </EmptyState>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Aim,
  ArrowRight,
  Connection,
  Filter,
  Minus,
  Plus,
  Pointer,
} from '@element-plus/icons-vue'

import { api } from '@/api'
import type { GraphEdge, GraphNode, GraphStats, GraphSubgraph } from '@/api/types'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import LoadingSkeleton from '@/components/LoadingSkeleton.vue'
import { errorCode as toCode, errorMessage } from '@/utils/error'

const W = 960
const H = 640
const DEFAULT_CLAUSE = 'NFRA-016-A26'
const examples = [
  { id: 'NFRA-016-A26', label: '资本充足率规定' },
  { id: 'NPC-006-A39', label: '公司法相关规定' },
]

const NODE_COLORS: Record<string, string> = {
  Clause: '#2563eb',
  Chapter: '#7c3aed',
  Doc: '#0ea5e9',
  Agency: '#f59e0b',
  TopicTag: '#16a34a',
  ExternalLaw: '#94a3b8',
}
const NODE_LABELS: Record<string, string> = {
  Clause: '条文',
  Chapter: '章节',
  Doc: '法规',
  Agency: '机关',
  TopicTag: '主题标签',
  ExternalLaw: '库外法规',
}
const EDGE_COLORS: Record<string, string> = {
  NEXT: '#60a5fa',
  IN_CHAPTER: '#a78bfa',
  IN_DOC: '#38bdf8',
  CITES: '#ef4444',
  MENTIONS_DOC: '#14b8a6',
  MENTIONS_EXT: '#cbd5e1',
  CITES_DOC: '#0d9488',
  ISSUED_BY: '#f59e0b',
  HAS_TAG: '#22c55e',
}
const EDGE_LABELS: Record<string, string> = {
  NEXT: '相邻条文',
  IN_CHAPTER: '所属章节',
  IN_DOC: '所属法规',
  CITES: '引用条文',
  MENTIONS_DOC: '提及法规',
  MENTIONS_EXT: '提及库外法规',
  CITES_DOC: '法规引用',
  ISSUED_BY: '发文机关',
  HAS_TAG: '主题标签',
}
const PROPERTY_LABELS: Record<string, string> = {
  doc_id: '文档 ID',
  doc_title: '法规名称',
  clause_no: '条文号',
  clause_index: '条文序号',
  chapter: '所属章节',
  status: '效力状态',
  doc_type: '文件类型',
  domain: '业务领域',
  org: '发文机关',
  doc_number: '文号',
  publish_date: '发布日期',
  effective_date: '施行日期',
  expire_date: '失效日期',
  source_url: '来源地址',
}
const NODE_DESCRIPTIONS: Record<string, string> = {
  Clause: '知识库中的最小检索与引用单元，可继续查看原文和相关条文。',
  Chapter: '法规内部的章节节点，用于组织同一主题下的条文。',
  Doc: '一部法规或规范性文件，包含发布机关、文号和业务领域等元数据。',
  Agency: '参与发布或引用法规的机关。',
  TopicTag: '用于理解文件主题的标签，当前不参与检索筛选。',
  ExternalLaw: '条文中提及的库外法规，未收录完整正文。',
}
const NODE_TYPES = Object.keys(NODE_LABELS)
const DASHED = new Set(['MENTIONS_EXT', 'CITES_DOC'])

const route = useRoute()
const router = useRouter()

const focusInput = ref(String(route.query.clause_id || DEFAULT_CLAUSE))
const hops = ref(2)
const loading = ref(false)
const error = ref<string | null>(null)
const errorCode = ref<number | null>(null)
const stats = ref<GraphStats | null>(null)
const graph = ref<GraphSubgraph | null>(null)
const hiddenTypes = ref(new Set<string>())
const selectedId = ref<string | null>(null)
const zoom = ref(1)
let requestSequence = 0

const edgeTypes = computed(() => {
  const set = new Set<string>()
  for (const edge of graph.value?.edges ?? []) set.add(edge.type)
  return [...set].sort((a, b) => (EDGE_LABELS[a] ?? a).localeCompare(EDGE_LABELS[b] ?? b, 'zh-CN'))
})

const visibleEdges = computed(() =>
  (graph.value?.edges ?? []).filter((edge) => !hiddenTypes.value.has(edge.type)),
)

const visibleNodes = computed(() => {
  if (!graph.value) return []
  const visibleIds = new Set<string>([graph.value.focus])
  for (const edge of visibleEdges.value) {
    visibleIds.add(edge.src)
    visibleIds.add(edge.dst)
  }
  return graph.value.nodes.filter((node) => visibleIds.has(node.id))
})

const nodeById = computed(() => new Map((graph.value?.nodes ?? []).map((node) => [node.id, node])))

const selectedNode = computed(() =>
  selectedId.value ? nodeById.value.get(selectedId.value) ?? null : null,
)

const selectedProps = computed(() =>
  Object.entries(selectedNode.value?.props ?? {})
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => ({ key, value })),
)

const connections = computed(() => {
  if (!selectedNode.value) return []
  return visibleEdges.value
    .filter((edge) => edge.src === selectedId.value || edge.dst === selectedId.value)
    .map((edge, index) => {
      const otherId = edge.src === selectedId.value ? edge.dst : edge.src
      return {
        key: `${edge.type}-${otherId}-${index}`,
        edge,
        otherId,
        node: nodeById.value.get(otherId) ?? null,
      }
    })
})

const connectedNodeIds = computed(() => {
  const ids = new Set<string>()
  if (selectedId.value) ids.add(selectedId.value)
  for (const edge of visibleEdges.value) {
    if (edge.src === selectedId.value) ids.add(edge.dst)
    if (edge.dst === selectedId.value) ids.add(edge.src)
  }
  return ids
})

const focusLabel = computed(() => {
  const focus = graph.value?.focus
  const node = focus ? nodeById.value.get(focus) : null
  return node?.label ?? focus ?? '—'
})

const maxDepth = computed(() =>
  Math.max(1, ...(graph.value?.nodes ?? []).map((node) => node.depth ?? 0)),
)

const zoomPercent = computed(() => Math.round(zoom.value * 100))

const layout = computed(() => {
  const map = new Map<string, { x: number; y: number }>()
  const nodes = graph.value?.nodes ?? []
  if (nodes.length === 0) return map

  const byDepth = new Map<number, GraphNode[]>()
  for (const node of nodes) {
    const depth = node.depth ?? 0
    const list = byDepth.get(depth)
    if (list) list.push(node)
    else byDepth.set(depth, [node])
  }

  const cx = W / 2
  const cy = H / 2
  const maxRadius = Math.min(W, H) / 2 - 72
  for (const [depth, list] of [...byDepth.entries()].sort((a, b) => a[0] - b[0])) {
    if (depth === 0) {
      for (const node of list) map.set(node.id, { x: cx, y: cy })
      continue
    }
    const sorted = [...list].sort(
      (a, b) =>
        NODE_TYPES.indexOf(a.type) - NODE_TYPES.indexOf(b.type) ||
        a.label.localeCompare(b.label, 'zh-CN'),
    )
    const ringRadius = (maxRadius * depth) / maxDepth.value
    sorted.forEach((node, index) => {
      const angle = -Math.PI / 2 + (2 * Math.PI * index) / sorted.length
      map.set(node.id, {
        x: cx + ringRadius * Math.cos(angle),
        y: cy + ringRadius * Math.sin(angle),
      })
    })
  }
  return map
})

function pos(id: string): { x: number; y: number } {
  return layout.value.get(id) ?? { x: W / 2, y: H / 2 }
}

function color(type: string): string {
  return NODE_COLORS[type] ?? '#64748b'
}

function nodeLabel(type: string): string {
  return NODE_LABELS[type] ?? type
}

function edgeColor(type: string): string {
  return EDGE_COLORS[type] ?? '#94a3b8'
}

function edgeLabel(type: string): string {
  return EDGE_LABELS[type] ?? type
}

function dashed(type: string): boolean {
  return DASHED.has(type)
}

function radius(type: string): number {
  if (type === 'Doc') return 11
  if (type === 'Agency') return 10
  if (type === 'Chapter') return 9
  if (type === 'TopicTag') return 8
  if (type === 'ExternalLaw') return 5
  return 7
}

function showLabel(node: GraphNode): boolean {
  return (
    node.id === graph.value?.focus ||
    selectedId.value === node.id ||
    (node.type !== 'Clause' && node.type !== 'ExternalLaw')
  )
}

function short(label: string): string {
  return label.length > 16 ? `${label.slice(0, 16)}…` : label
}

function edgeTypeCount(type: string): number {
  return (graph.value?.edges ?? []).filter((edge) => edge.type === type).length
}

function isEdgeActive(edge: GraphEdge): boolean {
  return !selectedId.value || edge.src === selectedId.value || edge.dst === selectedId.value
}

function isNodeActive(node: GraphNode): boolean {
  return !selectedId.value || connectedNodeIds.value.has(node.id)
}

function propertyLabel(key: string): string {
  return PROPERTY_LABELS[key] ?? key
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '未收录'
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value)
  }
  return JSON.stringify(value)
}

function nodeDescription(node: GraphNode): string {
  return NODE_DESCRIPTIONS[node.type] ?? '知识图谱节点。'
}

function selectNode(node: GraphNode): void {
  selectedId.value = node.id
}

function selectConnection(node: GraphNode | null): void {
  if (node) selectedId.value = node.id
}

function openClause(node: GraphNode): void {
  const clauseId = node.id.startsWith('C:') ? node.id.slice(2) : node.id
  void router.push(`/clause/${encodeURIComponent(clauseId)}`)
}

function toggleType(type: string): void {
  const next = new Set(hiddenTypes.value)
  if (next.has(type)) next.delete(type)
  else next.add(type)
  hiddenTypes.value = next
}

function showAllEdges(): void {
  hiddenTypes.value = new Set()
}

function hideAllEdges(): void {
  hiddenTypes.value = new Set(edgeTypes.value)
}

function setZoom(value: number): void {
  zoom.value = Math.min(1.8, Math.max(0.7, Math.round(value * 100) / 100))
}

function onWheel(event: WheelEvent): void {
  if (!event.ctrlKey) return
  event.preventDefault()
  setZoom(zoom.value + (event.deltaY < 0 ? 0.1 : -0.1))
}

function loadExample(clauseId: string): void {
  focusInput.value = clauseId
  void load()
}

async function load(): Promise<void> {
  const clauseId = focusInput.value.trim()
  if (!clauseId) {
    error.value = '请输入条文 ID'
    errorCode.value = null
    return
  }

  const sequence = ++requestSequence
  loading.value = true
  error.value = null
  errorCode.value = null
  try {
    const [nextStats, subgraph] = await Promise.all([
      api.graphStats().catch(() => null),
      api.graphSubgraph(clauseId, hops.value, undefined, 200),
    ])
    if (sequence !== requestSequence) return
    stats.value = nextStats
    graph.value = subgraph
    hiddenTypes.value = new Set()
    selectedId.value = subgraph.focus
    zoom.value = 1
    if (String(route.query.clause_id || '') !== clauseId) {
      void router.replace({ path: '/graph', query: { ...route.query, clause_id: clauseId } })
    }
  } catch (e: unknown) {
    if (sequence !== requestSequence) return
    graph.value = null
    selectedId.value = null
    error.value = errorMessage(e, '图谱加载失败')
    errorCode.value = toCode(e)
  } finally {
    if (sequence === requestSequence) loading.value = false
  }
}

onMounted(load)

watch(
  () => route.query.clause_id,
  (value) => {
    const clauseId = String(value || '')
    if (clauseId && clauseId !== focusInput.value) {
      focusInput.value = clauseId
      void load()
    }
  },
)
</script>

<style scoped>
.graph-page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.page-head__title {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.page-head__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: var(--rag-primary-50);
  color: var(--rag-primary);
  font-size: 21px;
}
.page-head h1 {
  margin: 0;
  font-size: 21px;
  line-height: 1.35;
  color: var(--rag-text);
}
.page-head p {
  margin: 5px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--rag-text-3);
}
.graph-total {
  display: flex;
  align-items: baseline;
  gap: 5px;
  flex: none;
  padding: 10px 13px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: var(--rag-surface);
  color: var(--rag-text-3);
  font-size: 12px;
}
.graph-total strong {
  color: var(--rag-text);
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}
.graph-total i {
  width: 1px;
  height: 14px;
  margin: 0 5px;
  background: var(--rag-border);
}
.query-card {
  padding: 15px 16px 12px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius-lg);
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.query-card__main {
  display: flex;
  align-items: center;
  gap: 14px;
}
.query-card__label {
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--rag-text);
}
.query-card__controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}
.query-card__controls .el-input {
  flex: 1;
  min-width: 220px;
}
.query-card__controls .el-select {
  width: 130px;
  flex: none;
}
.query-card__examples {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 10px 0 0 64px;
  font-size: 12px;
  color: var(--rag-text-3);
}
.query-card__examples button {
  padding: 2px 8px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: var(--rag-fill);
  color: var(--rag-text-2);
  font-size: 12px;
  cursor: pointer;
}
.query-card__examples button:hover {
  border-color: var(--rag-primary-100);
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.graph-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  min-height: 24px;
  font-size: 12px;
  color: var(--rag-text-3);
}
.graph-meta__focus {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--rag-text-2);
}
.graph-meta__focus strong {
  max-width: 360px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--rag-text);
}
.graph-meta__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--rag-primary);
  box-shadow: 0 0 0 3px var(--rag-primary-50);
}
.graph-meta__count {
  padding-left: 12px;
  border-left: 1px solid var(--rag-border);
}
.graph-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 292px;
  align-items: start;
  gap: 14px;
}
.canvas-card,
.node-panel {
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius-lg);
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.canvas-card {
  min-width: 0;
  overflow: hidden;
}
.edge-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 13px;
  border-bottom: 1px solid var(--rag-border);
  background: var(--rag-surface-soft);
}
.edge-toolbar__label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex: none;
  font-size: 12px;
  font-weight: 600;
  color: var(--rag-text-2);
}
.edge-toolbar__chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  flex-wrap: wrap;
  min-width: 0;
}
.edge-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 8px;
  border: 1px solid var(--rag-border);
  border-radius: 999px;
  background: var(--rag-surface);
  color: var(--rag-text-3);
  font-size: 11px;
  cursor: pointer;
}
.edge-chip i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  opacity: 0.45;
}
.edge-chip small {
  font-size: 10px;
  opacity: 0.7;
}
.edge-chip.is-on {
  border-color: var(--rag-primary-100);
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.edge-chip.is-on i {
  opacity: 1;
}
.edge-chip:hover {
  border-color: var(--rag-primary-100);
}
.edge-toolbar__actions {
  display: flex;
  align-items: center;
  flex: none;
}
.edge-toolbar__empty {
  font-size: 12px;
  color: var(--rag-text-3);
}
.graph-viewport {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(circle at 1px 1px, #dbe3ee 1px, transparent 0) 0 0 / 22px 22px,
    #fbfcfe;
}
.graph-svg {
  display: block;
  width: 100%;
  height: auto;
  min-height: 420px;
}
.graph-node {
  outline: none;
  cursor: pointer;
}
.graph-node circle {
  transition: stroke-width 150ms ease, r 150ms ease;
}
.graph-node:hover circle:first-of-type,
.graph-node:focus-visible circle:first-of-type {
  stroke: var(--rag-primary);
  stroke-width: 3.5;
}
.graph-node:focus-visible circle:nth-of-type(2) {
  stroke-width: 4;
}
.graph-label {
  fill: var(--rag-text-2);
  font-size: 10px;
  font-weight: 500;
  paint-order: stroke;
  stroke: #fbfcfe;
  stroke-width: 4px;
  stroke-linejoin: round;
  pointer-events: none;
}
.graph-label.is-selected {
  fill: var(--rag-text);
  font-size: 11px;
  font-weight: 700;
}
.zoom-controls {
  position: absolute;
  top: 12px;
  right: 12px;
  display: flex;
  align-items: center;
  padding: 3px;
  border: 1px solid var(--rag-border);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.94);
  box-shadow: var(--rag-shadow-sm);
}
.zoom-controls button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--rag-text-2);
  cursor: pointer;
}
.zoom-controls button:hover:not(:disabled) {
  background: var(--rag-fill);
  color: var(--rag-primary);
}
.zoom-controls button:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.zoom-controls span {
  min-width: 44px;
  text-align: center;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  color: var(--rag-text-3);
}
.canvas-tip {
  position: absolute;
  left: 12px;
  bottom: 12px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border: 1px solid var(--rag-border);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.9);
  color: var(--rag-text-3);
  font-size: 11px;
  pointer-events: none;
}
.graph-legend {
  display: flex;
  align-items: center;
  gap: 13px;
  flex-wrap: wrap;
  padding: 10px 14px;
  border-top: 1px solid var(--rag-border);
  font-size: 11px;
  color: var(--rag-text-3);
}
.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.legend-item i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.node-panel {
  position: sticky;
  top: calc(var(--rag-topbar-h) + 18px);
  min-height: 420px;
  padding: 16px;
}
.node-panel__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.node-panel__eyebrow {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--rag-text-3);
}
.node-panel__title {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 7px;
}
.node-panel__title i {
  flex: none;
  width: 9px;
  height: 9px;
  margin-top: 6px;
  border-radius: 50%;
}
.node-panel__title h2 {
  margin: 0;
  font-size: 16px;
  line-height: 1.55;
  color: var(--rag-text);
  word-break: break-word;
}
.node-type {
  flex: none;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--rag-fill);
  color: var(--rag-text-2);
  font-size: 11px;
}
.node-id {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-top: 12px;
  padding: 7px 8px 7px 10px;
  border-radius: var(--rag-radius-sm);
  background: var(--rag-surface-soft);
}
.node-id code {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--rag-text-3);
  font-size: 11px;
}
.node-panel__description {
  margin: 12px 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--rag-text-3);
}
.node-properties {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin: 0;
  padding: 12px 0;
  border-top: 1px solid var(--rag-border);
  border-bottom: 1px solid var(--rag-border);
}
.node-properties div {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  gap: 8px;
  font-size: 12px;
  line-height: 1.55;
}
.node-properties dt {
  color: var(--rag-text-3);
}
.node-properties dd {
  margin: 0;
  color: var(--rag-text);
  word-break: break-word;
}
.node-panel__empty {
  margin: 0;
  padding: 14px 0;
  border-top: 1px solid var(--rag-border);
  border-bottom: 1px solid var(--rag-border);
  font-size: 12px;
  color: var(--rag-text-3);
}
.node-connections {
  margin-top: 14px;
}
.node-connections > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 7px;
}
.node-connections h3 {
  margin: 0;
  font-size: 12px;
  color: var(--rag-text-2);
}
.node-connections > header span {
  min-width: 20px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--rag-fill);
  color: var(--rag-text-3);
  font-size: 10px;
  text-align: center;
}
.connection-item {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 8px 4px;
  border: none;
  border-bottom: 1px dashed var(--rag-border);
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.connection-item:hover {
  background: var(--rag-surface-soft);
}
.connection-item > i {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
.connection-item__main {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}
.connection-item__main strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 500;
  color: var(--rag-text);
}
.connection-item__main small {
  margin-top: 1px;
  font-size: 10px;
  color: var(--rag-text-3);
}
.connection-item__type {
  flex: none;
  max-width: 70px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 10px;
  color: var(--rag-text-3);
}
.connection-item .el-icon {
  flex: none;
  color: var(--rag-text-3);
}
.node-panel__action {
  width: 100%;
  margin-top: 16px;
}
.node-panel__action .el-icon {
  margin-left: 5px;
}
.node-panel__placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 380px;
  text-align: center;
  color: var(--rag-text-3);
}
.node-panel__placeholder h2 {
  margin: 12px 0 5px;
  font-size: 15px;
  color: var(--rag-text-2);
}
.node-panel__placeholder p {
  max-width: 220px;
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
}
.graph-hint {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--rag-text-3);
}
.empty-examples {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: center;
}
@media (max-width: 1180px) {
  .graph-layout {
    grid-template-columns: minmax(0, 1fr) 260px;
  }
  .edge-toolbar {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .edge-toolbar__actions {
    margin-left: auto;
  }
}
@media (max-width: 960px) {
  .graph-layout {
    grid-template-columns: 1fr;
  }
  .node-panel {
    position: static;
    min-height: 0;
  }
  .node-panel__placeholder {
    min-height: 180px;
  }
  .node-properties {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: 24px;
  }
}
@media (max-width: 767px) {
  .page-head {
    flex-direction: column;
  }
  .page-head h1 {
    font-size: 19px;
  }
  .graph-total {
    align-self: stretch;
    justify-content: center;
  }
  .query-card__main {
    align-items: stretch;
    flex-direction: column;
    gap: 8px;
  }
  .query-card__controls {
    align-items: stretch;
    flex-direction: column;
    gap: 8px;
  }
  .query-card__controls .el-input,
  .query-card__controls .el-select {
    width: 100%;
    min-width: 0;
  }
  .query-card__examples {
    margin-left: 0;
  }
  .graph-meta__count {
    width: 100%;
    padding-left: 0;
    border-left: none;
  }
  .edge-toolbar {
    gap: 7px;
  }
  .edge-toolbar__label {
    width: 100%;
  }
  .edge-toolbar__actions {
    margin-left: 0;
  }
  .graph-svg {
    min-height: 360px;
  }
  .zoom-controls {
    top: 8px;
    right: 8px;
  }
  .canvas-tip {
    right: 8px;
    left: 8px;
    justify-content: center;
    font-size: 10px;
  }
  .node-properties {
    display: flex;
  }
}
@media (prefers-reduced-motion: reduce) {
  .graph-node circle {
    transition: none;
  }
}
</style>
