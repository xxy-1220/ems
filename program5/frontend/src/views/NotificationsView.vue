<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import {
  NOTIFICATION_TYPE_LABEL,
  notificationApi,
  type NotificationCard,
  type NotificationType,
} from '@/api/notification'
import { formatTime } from '@/utils/format'

const router = useRouter()

const tabs: { key: '' | NotificationType; label: string }[] = [
  { key: '', label: '全部' },
  { key: 'BUSINESS', label: '业务' },
  { key: 'SYSTEM', label: '系统' },
]

const activeTab = ref<'' | NotificationType>('')
const items = ref<NotificationCard[]>([])
const unread = ref(0)
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const errorMessage = ref('')

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    items.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await notificationApi.list({
      type: activeTab.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = reset ? result.items : [...items.value, ...result.items]
    unread.value = result.unread
    total.value = result.total
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '通知加载失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load(true)
})

function switchTab(key: '' | NotificationType): void {
  activeTab.value = key
  void load(true)
}

async function open(row: NotificationCard): Promise<void> {
  if (!row.read) {
    try {
      const result = await notificationApi.read([row.id])
      unread.value = result.unread
      row.read = true
    } catch {
      // 标记失败不阻断阅读
    }
  }
  if (row.link) {
    void router.push(row.link)
  } else {
    errorMessage.value = '该通知没有可跳转的详情'
  }
}

async function readAll(): Promise<void> {
  try {
    const result = await notificationApi.readAll()
    unread.value = result.unread
    items.value = items.value.map((row) => ({ ...row, read: true }))
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  }
}

function loadMore(): void {
  page.value += 1
  void load(false)
}
</script>

<template>
  <section class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>消息中心</h1>
      <button class="link" type="button" :disabled="!unread" @click="readAll">全部已读</button>
    </header>

    <div class="tabs">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        type="button"
        class="tab"
        :class="{ active: activeTab === tab.key }"
        @click="switchTab(tab.key)"
      >
        {{ tab.label }}
      </button>
    </div>

    <p v-if="unread" class="unread-tip">未读 {{ unread }} 条，点击通知即可标记已读并跳转</p>
    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <p v-if="!loading && !items.length" class="empty">暂无消息，发布或认领后会有提醒。</p>

    <ul class="list">
      <li v-for="row in items" :key="row.id" class="card" :class="{ unread: !row.read }" @click="open(row)">
        <div class="row">
          <span class="dot" :class="{ show: !row.read }"></span>
          <strong>{{ row.title }}</strong>
          <span class="type">{{ NOTIFICATION_TYPE_LABEL[row.type] }}</span>
        </div>
        <p v-if="row.body" class="body">{{ row.body }}</p>
        <p class="meta">{{ formatTime(row.created_at) }}</p>
      </li>
    </ul>

    <button v-if="items.length < total" type="button" class="more" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
    <p v-if="loading && !items.length" class="tip">加载中…</p>
  </section>
</template>

<style scoped>
.page {
  padding: var(--space-md);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
}

.head h1 {
  flex: 1;
  margin: 0;
  font-size: 17px;
}

.back,
.link {
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 14px;
  padding: 0;
}

.link {
  color: var(--color-primary);
  font-size: 13px;
}

.link:disabled {
  color: var(--color-text-secondary);
  opacity: 0.6;
}

.tabs {
  display: flex;
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
}

.tab {
  flex: 1;
  height: 34px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font-size: 13px;
}

.tab.active {
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}

.unread-tip {
  margin: 0 0 var(--space-sm);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.card {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  cursor: pointer;
}

.card.unread {
  border-left: 3px solid var(--color-primary);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.row strong {
  flex: 1;
  font-size: 14px;
}

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: transparent;
}

.dot.show {
  background: var(--color-danger);
}

.type {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.body {
  margin: var(--space-xs) 0 0;
  font-size: 13px;
  color: var(--color-text);
  line-height: 1.7;
}

.meta {
  margin: var(--space-xs) 0 0;
  font-size: 11px;
  color: var(--color-text-secondary);
}

.empty {
  padding: var(--space-xl) var(--space-md);
  text-align: center;
  color: var(--color-text-secondary);
  font-size: 13px;
  background: var(--color-surface);
  border-radius: var(--radius-lg);
}

.error {
  margin: 0 0 var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.more {
  width: 100%;
  height: 42px;
  margin-top: var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 14px;
}

.tip {
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
