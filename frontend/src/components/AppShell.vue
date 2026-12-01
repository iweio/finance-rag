<template>
  <div class="app-shell">
    <a class="skip-link" href="#main-content">跳到主要内容</a>

    <aside class="app-sidebar" :class="{ 'is-open': drawerOpen }">
      <div class="app-sidebar__brand">
        <router-link to="/chat" class="app-sidebar__brand-link" @click="closeDrawer">
          <span class="app-sidebar__logo">RAG</span>
          <span class="app-sidebar__brand-text">
            <strong>金融制度知识库</strong>
            <span>条文级检索问答</span>
          </span>
        </router-link>
        <button
          type="button"
          class="app-sidebar__close"
          aria-label="关闭菜单"
          @click="closeDrawer"
        >
          <el-icon :size="18"><Close /></el-icon>
        </button>
      </div>

      <nav class="app-nav" aria-label="主导航">
        <div class="app-nav__group">
          <p class="app-nav__label">知识服务</p>
          <router-link
            v-for="item in primaryNav"
            :key="item.path"
            :to="item.path"
            class="app-nav__item"
            :class="{ 'is-active': isActive(item.path) }"
            @click="closeDrawer"
          >
            <el-icon :size="18"><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </router-link>
        </div>

        <div class="app-nav__group">
          <p class="app-nav__label">个人空间</p>
          <router-link
            v-for="item in personalNav"
            :key="item.path"
            :to="item.path"
            class="app-nav__item"
            :class="{ 'is-active': isActive(item.path) }"
            @click="closeDrawer"
          >
            <el-icon :size="18"><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
            <el-icon v-if="!auth.isLoggedIn" class="app-nav__lock" :size="13">
              <Lock />
            </el-icon>
          </router-link>
        </div>
      </nav>

      <div class="app-sidebar__foot">
        <div>
          <span class="app-sidebar__version">v{{ health?.version ?? '0.1.0' }}</span>
          <span class="app-sidebar__foot-note">金融法规 · 可信溯源</span>
        </div>
        <el-tag v-if="IS_MOCK" size="small" type="warning" effect="plain">Mock</el-tag>
      </div>
    </aside>

    <div v-if="drawerOpen" class="app-mask" @click="closeDrawer" />

    <div class="app-main">
      <header class="app-topbar">
        <button
          type="button"
          class="app-topbar__burger"
          aria-label="打开菜单"
          @click="drawerOpen = true"
        >
          <el-icon :size="20"><Expand /></el-icon>
        </button>

        <div class="app-topbar__title">{{ pageTitle }}</div>

        <div class="app-topbar__right">
          <button type="button" class="quick-search" @click="focusSearch">
            <el-icon :size="16"><Search /></el-icon>
            <span class="quick-search__text">快速检索</span>
            <kbd>Ctrl K</kbd>
          </button>

          <button
            type="button"
            class="health-chip"
            :class="{ 'is-ok': isHealthy, 'is-down': isDown, 'is-mock': isMock && !isDown }"
            :title="healthTitle"
            @click="loadHealth"
          >
            <span class="health-chip__dot" />
            <span class="health-chip__text">{{ healthText }}</span>
          </button>
          <UserMenu />
        </div>
      </header>

      <main id="main-content" class="app-content" tabindex="-1">
        <slot />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChatDotRound, Clock, Close, DataAnalysis, Expand, Lock, Search, Share, Star } from '@element-plus/icons-vue'

import { api, IS_MOCK } from '@/api'
import type { Health } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/utils/error'
import { formatCount } from '@/utils/format'

import UserMenu from './UserMenu.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const drawerOpen = ref(false)
const health = ref<Health | null>(null)
const healthLoading = ref(false)
const healthError = ref<string | null>(null)

const primaryNav = [
  { path: '/chat', label: '问答', icon: ChatDotRound },
  { path: '/search', label: '检索', icon: Search },
  { path: '/graph', label: '图谱', icon: Share },
  { path: '/stats', label: '统计', icon: DataAnalysis },
] as const

const personalNav = [
  { path: '/history', label: '历史', icon: Clock },
  { path: '/favorites', label: '收藏', icon: Star },
] as const

const pageTitle = computed(() => (route.meta.title as string | undefined) ?? '金融制度知识库')
const rowCountLabel = computed(() => formatCount(health.value?.milvus.row_count))

const isMock = computed(() => {
  const current = health.value
  return !!current && (current.mode === 'mock' || current.mysql.status === 'mock' || current.milvus.status === 'mock')
})

const isDown = computed(() => {
  const current = health.value
  if (!current) return false
  const mysqlOk = current.mysql.status === 'ok' || current.mysql.status === 'mock'
  const milvusOk = current.milvus.status === 'ok' || current.milvus.status === 'mock'
  return !mysqlOk || !milvusOk
})

const isHealthy = computed(() => !!health.value && !isDown.value && !healthError.value)

const healthText = computed(() => {
  if (healthLoading.value) return '检查中…'
  if (healthError.value || isDown.value) return '服务异常'
  if (isMock.value) return `Mock · ${rowCountLabel.value} 条`
  if (health.value) return `知识库 ${rowCountLabel.value} 条`
  return '健康检查'
})

const healthTitle = computed(() => {
  if (healthError.value) return `${healthError.value}（点击重试）`
  const current = health.value
  if (!current) return '点击检查后端 / Milvus / MySQL'
  return [
    `服务 ${current.service}`,
    `MySQL ${current.mysql.status}`,
    `Milvus ${current.milvus.status}（${current.milvus.collection}）`,
    current.mode ? `模式 ${current.mode}` : '',
  ]
    .filter(Boolean)
    .join(' · ')
})

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}

function closeDrawer(): void {
  drawerOpen.value = false
}

async function focusSearch(): Promise<void> {
  closeDrawer()
  if (route.path !== '/search') await router.push('/search')
  window.dispatchEvent(new Event('rag:focus-search'))
}

function onKeydown(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    void focusSearch()
  }
  if (event.key === 'Escape') closeDrawer()
}

async function loadHealth(): Promise<void> {
  if (healthLoading.value) return
  healthLoading.value = true
  healthError.value = null
  try {
    health.value = await api.getHealth()
  } catch (error: unknown) {
    health.value = null
    healthError.value = errorMessage(error, '健康检查失败')
  } finally {
    healthLoading.value = false
  }
}

watch(drawerOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})

watch(
  () => route.fullPath,
  () => closeDrawer(),
)

onMounted(() => {
  void loadHealth()
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
  background: var(--rag-bg);
}
.skip-link {
  position: fixed;
  top: 8px;
  left: 8px;
  z-index: 100;
  padding: 8px 12px;
  border-radius: var(--rag-radius-sm);
  background: var(--rag-text);
  color: #fff;
  transform: translateY(-150%);
}
.skip-link:focus {
  color: #fff;
  transform: translateY(0);
}
.app-sidebar {
  position: fixed;
  inset: 0 auto 0 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  width: var(--rag-sidebar-w);
  background: var(--rag-surface);
  border-right: 1px solid var(--rag-border);
}
.app-sidebar__brand {
  display: flex;
  align-items: center;
  height: var(--rag-topbar-h);
  padding: 0 16px;
  border-bottom: 1px solid var(--rag-border);
}
.app-sidebar__brand-link {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
  color: inherit;
}
.app-sidebar__brand-link:hover {
  color: inherit;
}
.app-sidebar__logo {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 11px;
  background: linear-gradient(135deg, #3b82f6, var(--rag-primary-700));
  box-shadow: 0 6px 14px rgba(37, 99, 235, 0.22);
  color: #fff;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.6px;
}
.app-sidebar__brand-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}
.app-sidebar__brand-text strong {
  color: var(--rag-text);
  font-size: 14px;
  white-space: nowrap;
}
.app-sidebar__brand-text span {
  margin-top: 2px;
  color: var(--rag-text-3);
  font-size: 11px;
  letter-spacing: 0.4px;
}
.app-sidebar__close {
  display: none;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  margin-left: auto;
  border: none;
  border-radius: var(--rag-radius-sm);
  background: transparent;
  color: var(--rag-text-2);
  cursor: pointer;
}
.app-sidebar__close:hover {
  background: var(--rag-fill);
}
.app-nav {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 22px;
  padding: 20px 12px;
}
.app-nav__group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.app-nav__label {
  margin: 0 10px 4px;
  color: var(--rag-text-3);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 1px;
}
.app-nav__item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  min-height: 42px;
  padding: 9px 12px;
  border-radius: 10px;
  color: var(--rag-text-2);
  font-size: 14px;
}
.app-nav__item:hover {
  background: var(--rag-fill);
  color: var(--rag-text);
}
.app-nav__item.is-active {
  background: var(--rag-primary-50);
  color: var(--rag-primary-700);
  font-weight: 600;
}
.app-nav__item.is-active::before {
  position: absolute;
  top: 11px;
  bottom: 11px;
  left: -12px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--rag-primary);
  content: '';
}
.app-nav__lock {
  margin-left: auto;
  color: var(--rag-text-3);
}
.app-sidebar__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 14px 16px;
  border-top: 1px solid var(--rag-border);
  color: var(--rag-text-3);
}
.app-sidebar__version {
  display: block;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.app-sidebar__foot-note {
  display: block;
  margin-top: 2px;
  font-size: 10px;
}
.app-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  margin-left: var(--rag-sidebar-w);
}
.app-topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: 12px;
  height: var(--rag-topbar-h);
  padding: 0 24px;
  border-bottom: 1px solid var(--rag-border);
  background: rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(12px);
}
.app-topbar__burger {
  display: none;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border: none;
  border-radius: var(--rag-radius-sm);
  background: transparent;
  color: var(--rag-text-2);
  cursor: pointer;
}
.app-topbar__burger:hover {
  background: var(--rag-fill);
}
.app-topbar__title {
  overflow: hidden;
  color: var(--rag-text);
  font-size: 15px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.app-topbar__right {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
.quick-search {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  width: 210px;
  height: 36px;
  padding: 0 10px;
  border: 1px solid var(--rag-border);
  border-radius: 10px;
  background: var(--rag-surface-soft);
  color: var(--rag-text-3);
  cursor: pointer;
}
.quick-search:hover {
  border-color: var(--rag-primary-100);
  background: var(--rag-primary-50);
  color: var(--rag-primary);
}
.quick-search__text {
  font-size: 12px;
}
.quick-search kbd {
  margin-left: auto;
  padding: 1px 5px;
  border: 1px solid var(--rag-border);
  border-radius: 4px;
  background: var(--rag-surface);
  color: var(--rag-text-3);
  font-family: inherit;
  font-size: 10px;
}
.health-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  padding: 0 11px;
  border: 1px solid var(--rag-border);
  border-radius: 999px;
  background: var(--rag-surface);
  color: var(--rag-text-2);
  font-size: 12px;
  cursor: pointer;
}
.health-chip__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--rag-text-3);
}
.health-chip.is-ok .health-chip__dot {
  background: var(--rag-success);
  box-shadow: 0 0 0 3px var(--rag-success-soft);
}
.health-chip.is-down {
  border-color: var(--rag-danger-200);
  color: var(--rag-danger);
}
.health-chip.is-down .health-chip__dot {
  background: var(--rag-danger);
}
.health-chip.is-mock {
  border-color: #fde68a;
  color: var(--rag-warning);
}
.health-chip.is-mock .health-chip__dot {
  background: var(--rag-warning);
}
.health-chip:hover {
  border-color: var(--rag-primary-100);
}
.app-content {
  width: 100%;
  max-width: 1480px;
  margin: 0 auto;
  padding: 24px;
}
.app-mask {
  position: fixed;
  inset: 0;
  z-index: 25;
  background: rgba(15, 23, 42, 0.42);
  backdrop-filter: blur(2px);
}
@media (max-width: 1100px) {
  .quick-search {
    width: 38px;
    justify-content: center;
    padding: 0;
  }
  .quick-search__text,
  .quick-search kbd {
    display: none;
  }
}
@media (max-width: 900px) {
  .app-sidebar {
    width: min(300px, 86vw);
    box-shadow: var(--rag-shadow);
    transform: translateX(-100%);
    transition: transform 0.2s ease;
  }
  .app-sidebar.is-open {
    transform: translateX(0);
  }
  .app-sidebar__close {
    display: inline-flex;
  }
  .app-main {
    margin-left: 0;
  }
  .app-topbar {
    padding: 0 16px;
  }
  .app-topbar__burger {
    display: inline-flex;
  }
  .app-content {
    padding: 16px;
  }
}
@media (max-width: 620px) {
  .app-topbar {
    gap: 8px;
    padding: 0 12px;
  }
  .app-topbar__title {
    font-size: 14px;
  }
  .app-topbar__right {
    gap: 6px;
  }
  .health-chip {
    width: 32px;
    height: 32px;
    justify-content: center;
    padding: 0;
  }
  .health-chip__text,
  .user-menu__name {
    display: none;
  }
  .app-content {
    padding: 12px;
  }
}
@media (min-width: 901px) {
  .app-mask {
    display: none;
  }
}
</style>
