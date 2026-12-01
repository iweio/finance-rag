<template>
  <div class="chat-page">
    <header class="chat-toolbar">
      <div class="chat-toolbar__info">
        <div class="chat-toolbar__eyebrow">
          <span class="chat-toolbar__eyebrow-dot" />
          智能条文问答
        </div>
        <h1>制度问答</h1>
        <p>答案只依据库内条文生成；检索不到依据时会明确拒答。</p>
      </div>
      <div class="chat-toolbar__actions">
        <el-tag v-if="IS_MOCK" size="small" type="warning" effect="plain">Mock 数据</el-tag>
        <el-button v-if="turns.length" text @click="clearAll">
          <el-icon class="el-icon--left"><RefreshLeft /></el-icon>
          清空对话
        </el-button>
      </div>
    </header>

    <div ref="scrollRef" class="chat-thread" @scroll="onThreadScroll">
      <section v-if="turns.length === 0" class="chat-hero">
        <div class="chat-hero__badge">
          <span class="chat-hero__badge-dot" />
          159 份制度文件 · 条文级依据
        </div>
        <div class="chat-hero__logo">RAG</div>
        <h2>把制度问题，问到条文上</h2>
        <p class="chat-hero__desc">
          用自然语言查询金融监管要求，系统会给出答案、对应条文和可信度；没有依据就不编。
        </p>

        <div class="chat-hero__features">
          <div class="chat-hero__feature">
            <span class="chat-hero__feature-icon"><el-icon :size="18"><Search /></el-icon></span>
            <div><strong>混合检索</strong><span>向量 + 关键词联合找依据</span></div>
          </div>
          <div class="chat-hero__feature">
            <span class="chat-hero__feature-icon"><el-icon :size="18"><Document /></el-icon></span>
            <div><strong>条文溯源</strong><span>每条结论都能回到原文</span></div>
          </div>
          <div class="chat-hero__feature">
            <span class="chat-hero__feature-icon"><el-icon :size="18"><Connection /></el-icon></span>
            <div><strong>关联知识</strong><span>同章、引用关系一并查看</span></div>
          </div>
        </div>

        <div class="chat-hero__examples">
          <p class="chat-hero__examples-label">试试这样问</p>
          <div class="chat-hero__examples-grid">
            <button
              v-for="example in examples"
              :key="example.text"
              type="button"
              class="chat-hero__example"
              @click="useExample(example.text)"
            >
              <span class="chat-hero__example-tag">{{ example.tag }}</span>
              <span class="chat-hero__example-text">{{ example.text }}</span>
              <el-icon :size="15"><ArrowRight /></el-icon>
            </button>
          </div>
        </div>
      </section>

      <article v-for="turn in turns" :key="turn.id" class="turn">
        <div class="turn__question">
          <span class="turn__avatar turn__avatar--user">你</span>
          <p>{{ turn.question }}</p>
        </div>

        <div class="turn__answer-row">
          <span class="turn__avatar turn__avatar--assistant">R</span>
          <div class="turn__answer">
            <div class="turn__answer-head">
              <span class="turn__assistant-name">知识库助手</span>
              <ConfidenceBadge v-if="turn.score !== null" :score="turn.score" />
              <span v-if="turn.elapsed_ms !== null" class="turn__elapsed">
                {{ (turn.elapsed_ms / 1000).toFixed(1) }}s
              </span>
              <CopyButton :text="turn.answer" label="复制答案" class="turn__copy" />
            </div>

            <MarkdownView
              v-if="turn.answer"
              :content="turn.answer"
              :streaming="turn.status === 'streaming'"
            />
            <p v-else-if="turn.status === 'streaming'" class="turn__thinking" aria-live="polite">
              <span class="turn__thinking-dots"><i /><i /><i /></span>
              正在检索条文并生成答案
            </p>

            <ErrorBanner
              v-if="turn.error"
              :message="turn.error"
              :code="turn.error_code"
              title="生成中断"
            >
              <template #action>
                <el-button size="small" @click="retry(turn)">重新生成</el-button>
              </template>
            </ErrorBanner>

            <p v-if="turn.status === 'aborted'" class="turn__aborted">已停止生成，以上内容可能不完整。</p>

            <el-alert
              v-if="turn.status === 'done' && turn.sources.length === 0"
              type="warning"
              :closable="false"
              show-icon
              title="知识库中未找到直接依据"
              description="系统按「无依据拒答」策略处理，不给出推测性答案。可以换一种问法，或到检索页用关键词查找。"
              class="turn__refusal"
            />

            <div v-if="turn.sources.length" class="turn__sources">
              <div class="turn__sources-title">
                <div>
                  <el-icon :size="15"><Document /></el-icon>
                  <h3>溯源条文 <span>{{ turn.sources.length }}</span></h3>
                </div>
                <p>以下为本次回答引用的条文，点击可查看完整原文。</p>
              </div>
              <div class="turn__sources-grid">
                <SourceCard
                  v-for="(source, index) in turn.sources"
                  :key="`${source.clause_id}-${index}`"
                  :source="source"
                  :rank="index + 1"
                />
              </div>
            </div>

            <div v-if="showMeta(turn)" class="turn__meta">
              <span v-if="turn.cache_hit" class="turn__meta-cache">语义缓存命中</span>
              <span v-if="turn.trace" class="turn__meta-item">tokens {{ totalTokens(turn) }}</span>
              <span v-if="turn.trace?.total_ms != null" class="turn__meta-item">
                全链路 {{ (turn.trace.total_ms / 1000).toFixed(2) }}s
              </span>
              <span v-if="turn.trace?.cost" class="turn__meta-item">¥{{ turn.trace.cost.toFixed(4) }}</span>
            </div>
          </div>
        </div>
      </article>
    </div>

    <button
      v-show="showJump"
      type="button"
      class="chat-jump"
      aria-label="回到最新消息"
      @click="scrollToBottom(true)"
    >
      <el-icon :size="14"><ArrowDown /></el-icon>
      回到最新
    </button>

    <footer class="chat-composer">
      <div class="chat-composer__filters">
        <div class="chat-composer__filters-label">
          <el-icon :size="14"><Filter /></el-icon>
          <span>检索范围</span>
          <span v-if="activeFilterCount" class="chat-composer__filters-count">{{ activeFilterCount }}</span>
        </div>
        <FilterBar
          v-model="filters"
          :dict="meta.dict"
          :loading="meta.loading"
          compact
        />
      </div>

      <div class="chat-composer__box">
        <el-input
          ref="inputRef"
          v-model="question"
          type="textarea"
          :rows="3"
          maxlength="500"
          show-word-limit
          resize="none"
          placeholder="问一个金融制度问题，例如：商业银行核心一级资本充足率不得低于多少？"
          @keydown.enter.exact.prevent="send"
        />
        <div class="chat-composer__actions">
          <span class="chat-composer__keyboard">Enter 发送 · Shift+Enter 换行</span>
          <el-button v-if="streaming" type="danger" plain @click="stop">
            <el-icon class="el-icon--left"><CircleClose /></el-icon>
            停止
          </el-button>
          <el-button v-else type="primary" :disabled="!question.trim()" @click="send">
            发送
            <el-icon class="el-icon--right"><ArrowUp /></el-icon>
          </el-button>
        </div>
      </div>
      <p class="chat-composer__hint">
        <el-icon :size="13"><CircleCheck /></el-icon>
        答案由检索到的条文生成，请以条文原文为准；筛选项只作用于本次检索。
      </p>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  CircleCheck,
  CircleClose,
  Connection,
  Document,
  Filter,
  RefreshLeft,
  Search,
} from '@element-plus/icons-vue'

import { api, IS_MOCK } from '@/api'
import type { ChatRequest, Filters } from '@/api/types'
import { useChatStream, type ChatStreamState } from '@/composables/useSSE'
import { useChatStore, type ChatTurn } from '@/stores/chat'
import { useFiltersStore } from '@/stores/filters'
import { useMetaStore } from '@/stores/meta'
import { useSessionStore } from '@/stores/session'

import ConfidenceBadge from '@/components/ConfidenceBadge.vue'
import CopyButton from '@/components/CopyButton.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import FilterBar from '@/components/FilterBar.vue'
import MarkdownView from '@/components/MarkdownView.vue'
import SourceCard from '@/components/SourceCard.vue'

const chat = useChatStore()
const session = useSessionStore()
const meta = useMetaStore()
const filtersStore = useFiltersStore()

const filters = computed<Filters>({
  get: () => filtersStore.filters,
  set: (value: Filters) => filtersStore.setFilters(value),
})

const turns = computed<ChatTurn[]>(() => chat.turns)
const question = ref('')
const scrollRef = ref<HTMLElement | null>(null)
const inputRef = ref<{ focus: () => void } | null>(null)
const activeTurnId = ref<string | null>(null)
const showJump = ref(false)

const stream = useChatStream()
const streaming = computed(() => stream.state.status === 'streaming')
const activeFilterCount = computed(() => filtersStore.activeCount)

const examples = [
  { tag: '资本监管', text: '商业银行核心一级资本充足率不得低于多少' },
  { tag: '信贷管理', text: '商业银行贷款应当遵守哪些资产负债比例管理规定' },
  { tag: '征信合规', text: '征信业务中采集个人信息有什么限制' },
]

function syncTurn(turnId: string, state: ChatStreamState): void {
  chat.patchTurn(turnId, {
    answer: state.answer,
    sources: state.sources,
    score: state.score,
    qa_id: state.qaId,
    elapsed_ms: state.elapsedMs,
    trace: state.trace,
    cache_hit: state.cacheHit,
    status: state.status === 'idle' ? 'streaming' : state.status,
    error: state.error,
    error_code: state.errorCode,
  })
}

function totalTokens(turn: ChatTurn): number {
  return (turn.trace?.prompt_tokens ?? 0) + (turn.trace?.completion_tokens ?? 0)
}

function showMeta(turn: ChatTurn): boolean {
  return turn.status === 'done' && (turn.cache_hit || !!turn.trace)
}

watch(
  stream.state,
  () => {
    if (activeTurnId.value) syncTurn(activeTurnId.value, stream.state)
  },
  { deep: true },
)

function scrollToBottom(force = false): void {
  const element = scrollRef.value
  if (!element) return
  const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 180
  if (!force && !nearBottom) return
  showJump.value = false
  void nextTick(() => {
    element.scrollTop = element.scrollHeight
  })
}

function onThreadScroll(): void {
  const element = scrollRef.value
  if (!element) return
  showJump.value = element.scrollHeight - element.scrollTop - element.clientHeight > 260
}

watch(
  () => turns.value[turns.value.length - 1]?.answer.length ?? 0,
  () => scrollToBottom(),
)

watch(
  () => turns.value.length,
  () => scrollToBottom(true),
)

async function runTurn(text: string, turnId: string): Promise<void> {
  activeTurnId.value = turnId
  const req: ChatRequest = {
    question: text,
    session_id: session.sessionId,
    filters: {
      domain: filtersStore.filters.domain ?? null,
      status: filtersStore.filters.status ?? null,
      org: filtersStore.filters.org ?? null,
    },
  }
  try {
    await stream.start((signal) => api.chatStream(req, signal))
  } finally {
    syncTurn(turnId, stream.state)
    activeTurnId.value = null
    scrollToBottom(true)
  }
}

function send(): void {
  const text = question.value.trim()
  if (!text || streaming.value) return
  question.value = ''
  const turnId = chat.createTurn(text)
  scrollToBottom(true)
  void runTurn(text, turnId)
}

function useExample(text: string): void {
  if (streaming.value) return
  question.value = text
  send()
}

function stop(): void {
  stream.stop()
}

function retry(turn: ChatTurn): void {
  if (streaming.value) return
  chat.patchTurn(turn.id, {
    answer: '',
    sources: [],
    score: null,
    qa_id: null,
    elapsed_ms: null,
    trace: null,
    cache_hit: false,
    status: 'streaming',
    error: null,
    error_code: null,
  })
  void runTurn(turn.question, turn.id)
}

async function clearAll(): Promise<void> {
  try {
    await ElMessageBox.confirm('清空后当前页面中的问答内容将不再显示，确定继续吗？', '清空对话', {
      confirmButtonText: '清空',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  if (streaming.value) stream.stop()
  chat.clear()
  showJump.value = false
  ElMessage.success('已清空当前对话')
}

onMounted(() => {
  void meta.load()
  if (window.innerWidth > 900) inputRef.value?.focus()
})
</script>

<style scoped>
.chat-page {
  position: relative;
  display: flex;
  flex-direction: column;
  height: calc(100dvh - var(--rag-topbar-h) - 48px);
  min-height: 520px;
}
.chat-toolbar {
  display: flex;
  flex: none;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 14px;
}
.chat-toolbar__eyebrow {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 3px;
  color: var(--rag-primary);
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.8px;
}
.chat-toolbar__eyebrow-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--rag-primary);
  box-shadow: 0 0 0 3px var(--rag-primary-50);
}
.chat-toolbar__info h1 {
  margin: 0;
  color: var(--rag-text);
  font-size: 22px;
  line-height: 1.35;
}
.chat-toolbar__info p {
  margin: 4px 0 0;
  color: var(--rag-text-3);
  font-size: 12px;
}
.chat-toolbar__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.chat-thread {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 4px 6px 20px;
  scroll-behavior: smooth;
}
.chat-hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  max-width: 940px;
  margin: 0 auto;
  padding: clamp(24px, 5vh, 56px) 16px 24px;
  text-align: center;
}
.chat-hero__badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 18px;
  padding: 5px 11px;
  border: 1px solid var(--rag-primary-100);
  border-radius: 999px;
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
  font-size: 11px;
  font-weight: 550;
}
.chat-hero__badge-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--rag-primary);
}
.chat-hero__logo {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 52px;
  height: 52px;
  margin-bottom: 14px;
  border-radius: 15px;
  background: linear-gradient(135deg, #60a5fa, var(--rag-primary-700));
  box-shadow: 0 10px 24px rgba(37, 99, 235, 0.2);
  color: #fff;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.8px;
}
.chat-hero h2 {
  margin: 0;
  color: var(--rag-text);
  font-size: clamp(24px, 3vw, 32px);
  font-weight: 700;
  letter-spacing: -0.6px;
}
.chat-hero__desc {
  max-width: 620px;
  margin: 10px 0 0;
  color: var(--rag-text-2);
  font-size: 14px;
  line-height: 1.8;
}
.chat-hero__features {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
  max-width: 760px;
  margin-top: 24px;
}
.chat-hero__feature {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 13px 14px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: rgba(255, 255, 255, 0.72);
  text-align: left;
}
.chat-hero__feature-icon {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.chat-hero__feature strong,
.chat-hero__feature span {
  display: block;
}
.chat-hero__feature strong {
  color: var(--rag-text);
  font-size: 13px;
}
.chat-hero__feature div span {
  margin-top: 2px;
  color: var(--rag-text-3);
  font-size: 11px;
  line-height: 1.5;
}
.chat-hero__examples {
  width: 100%;
  max-width: 820px;
  margin-top: 28px;
}
.chat-hero__examples-label {
  margin: 0 0 9px;
  color: var(--rag-text-3);
  font-size: 11px;
  text-align: left;
}
.chat-hero__examples-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.chat-hero__example {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 7px;
  min-height: 92px;
  padding: 13px 14px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius);
  background: var(--rag-surface);
  color: var(--rag-text-2);
  text-align: left;
  cursor: pointer;
}
.chat-hero__example:hover {
  border-color: var(--rag-primary-100);
  box-shadow: var(--rag-shadow-sm);
  color: var(--rag-primary);
  transform: translateY(-2px);
}
.chat-hero__example-tag {
  grid-column: 1 / -1;
  color: var(--rag-primary);
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.5px;
}
.chat-hero__example-text {
  font-size: 12px;
  line-height: 1.65;
}
.turn {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1080px;
  margin: 0 auto;
  padding: 20px 0;
  border-top: 1px solid var(--rag-border);
}
.turn:first-of-type {
  border-top: none;
}
.turn__question,
.turn__answer-row {
  display: flex;
  align-items: flex-start;
  gap: 11px;
}
.turn__avatar {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 700;
}
.turn__avatar--user {
  background: var(--rag-fill);
  color: var(--rag-text-2);
}
.turn__avatar--assistant {
  background: linear-gradient(135deg, #3b82f6, var(--rag-primary-700));
  color: #fff;
}
.turn__question p {
  margin: 3px 0 0;
  color: var(--rag-text);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.65;
}
.turn__answer-row {
  align-items: stretch;
}
.turn__answer {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 11px;
  min-width: 0;
  padding: 15px 17px;
  border: 1px solid var(--rag-border);
  border-radius: 4px 14px 14px;
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
}
.turn__answer-head {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.turn__assistant-name {
  color: var(--rag-text);
  font-size: 12px;
  font-weight: 650;
}
.turn__elapsed {
  color: var(--rag-text-3);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.turn__copy {
  margin-left: auto;
}
.turn__thinking {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 4px 0;
  color: var(--rag-text-3);
  font-size: 13px;
}
.turn__thinking-dots {
  display: inline-flex;
  gap: 3px;
}
.turn__thinking-dots i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--rag-primary);
  animation: rag-thinking 1.1s infinite ease-in-out;
}
.turn__thinking-dots i:nth-child(2) {
  animation-delay: 0.15s;
}
.turn__thinking-dots i:nth-child(3) {
  animation-delay: 0.3s;
}
@keyframes rag-thinking {
  0%, 70%, 100% { opacity: 0.3; transform: translateY(0); }
  35% { opacity: 1; transform: translateY(-3px); }
}
.turn__aborted {
  margin: 0;
  color: var(--rag-warning);
  font-size: 12px;
}
.turn__refusal {
  max-width: 760px;
}
.turn__sources {
  margin-top: 4px;
  padding-top: 13px;
  border-top: 1px solid var(--rag-border);
}
.turn__sources-title {
  margin-bottom: 10px;
}
.turn__sources-title > div {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--rag-text-2);
}
.turn__sources-title h3 {
  margin: 0;
  color: var(--rag-text);
  font-size: 13px;
}
.turn__sources-title h3 span {
  margin-left: 3px;
  color: var(--rag-text-3);
  font-weight: 400;
}
.turn__sources-title p {
  margin: 3px 0 0 21px;
  color: var(--rag-text-3);
  font-size: 11px;
}
.turn__sources-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.turn__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  padding-top: 10px;
  border-top: 1px dashed var(--rag-border);
  color: var(--rag-text-3);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.turn__meta-cache {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
  font-weight: 600;
}
.turn__meta-cache::before {
  content: '';
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--rag-primary);
}
.chat-jump {
  position: absolute;
  right: 22px;
  bottom: 196px;
  z-index: 5;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 32px;
  padding: 0 11px;
  border: 1px solid var(--rag-border);
  border-radius: 999px;
  background: var(--rag-surface);
  box-shadow: var(--rag-shadow-sm);
  color: var(--rag-text-2);
  font-size: 11px;
  cursor: pointer;
}
.chat-jump:hover {
  border-color: var(--rag-primary-100);
  color: var(--rag-primary);
}
.chat-composer {
  flex: none;
  padding: 12px 14px 10px;
  border: 1px solid var(--rag-border);
  border-radius: var(--rag-radius-lg);
  background: var(--rag-surface);
  box-shadow: 0 -6px 24px rgba(23, 32, 51, 0.04);
}
.chat-composer__filters {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--rag-border);
}
.chat-composer__filters-label {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 5px;
  color: var(--rag-text-3);
  font-size: 11px;
}
.chat-composer__filters-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 17px;
  height: 17px;
  border-radius: 999px;
  background: var(--rag-primary-50);
  color: var(--rag-primary);
  font-size: 10px;
}
.chat-composer__filters :deep(.filter-bar) {
  flex: 1;
  min-width: 0;
}
.chat-composer__box :deep(.el-textarea__inner) {
  min-height: 82px;
  padding: 12px 14px;
  border: none;
  border-radius: 10px;
  background: var(--rag-surface-soft);
  box-shadow: none;
  color: var(--rag-text);
  font-size: 14px;
  line-height: 1.7;
}
.chat-composer__box :deep(.el-textarea__inner:focus) {
  background: var(--rag-surface);
  box-shadow: 0 0 0 1px var(--rag-primary-100);
}
.chat-composer__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 8px;
}
.chat-composer__keyboard {
  color: var(--rag-text-3);
  font-size: 11px;
}
.chat-composer__actions .el-button {
  min-width: 86px;
  min-height: 36px;
  border-radius: 9px;
}
.chat-composer__hint {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  margin: 8px 0 0;
  color: var(--rag-text-3);
  font-size: 10px;
}
@media (max-width: 1100px) {
  .chat-hero__features {
    max-width: 680px;
  }
  .chat-hero__feature {
    padding: 11px;
  }
  .chat-composer__filters {
    align-items: flex-start;
    flex-direction: column;
    gap: 7px;
  }
  .chat-jump {
    bottom: 238px;
  }
}
@media (max-width: 820px) {
  .chat-page {
    height: calc(100dvh - var(--rag-topbar-h) - 24px);
    min-height: 480px;
  }
  .chat-hero {
    padding: 24px 4px;
  }
  .chat-hero__features {
    grid-template-columns: 1fr;
    max-width: 460px;
  }
  .chat-hero__feature {
    padding: 10px 12px;
  }
  .chat-hero__examples-grid {
    grid-template-columns: 1fr;
  }
  .chat-hero__example {
    min-height: 70px;
  }
  .turn__sources-grid {
    grid-template-columns: 1fr;
  }
  .chat-jump {
    right: 12px;
    bottom: 252px;
  }
}
@media (max-width: 620px) {
  .chat-toolbar__info h1 {
    font-size: 19px;
  }
  .chat-toolbar__info p {
    max-width: 250px;
    line-height: 1.6;
  }
  .chat-toolbar__actions .el-button {
    padding: 4px;
  }
  .chat-hero h2 {
    font-size: 23px;
  }
  .chat-hero__desc {
    font-size: 13px;
  }
  .turn {
    gap: 12px;
    padding: 16px 0;
  }
  .turn__answer {
    padding: 12px;
  }
  .turn__copy {
    margin-left: 0;
  }
  .chat-composer {
    padding: 10px;
  }
  .chat-composer__keyboard {
    display: none;
  }
  .chat-composer__actions {
    justify-content: flex-end;
  }
  .chat-composer__hint {
    align-items: flex-start;
    text-align: left;
  }
  .chat-composer__hint .el-icon {
    flex: none;
    margin-top: 2px;
  }
}
</style>
