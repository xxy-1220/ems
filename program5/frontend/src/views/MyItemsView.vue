<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { ITEM_STATUS_LABEL, ITEM_TYPE_LABEL, itemApi, type ItemSummary } from '@/api/item'
import { formatPrice, formatTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const filters = [
  { label: '全部', value: '' },
  { label: '草稿', value: 'DRAFT' },
  { label: '待审核', value: 'PENDING' },
  { label: '公示/在售', value: 'PUBLISHED,ON_SALE' },
  { label: '驳回', value: 'REJECTED' },
  { label: '已结束', value: 'CLOSED,OFF_SHELF,EXPIRED,SOLD,RETURNED,REMOVED' },
]

const activeFilter = ref('')
const items = ref<ItemSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const errorMessage = ref('')

const tip = computed(() => {
  const value = route.query.tip
  if (value === 'submitted') return '已提交，等待审核'
  if (value === 'draft') return '草稿已保存，可在「草稿」中继续编辑'
  if (value === 'duplicate') return '24 小时内已发布过相同标题与地点的信息，请确认是否需要合并'
  return ''
})

const hasMore = computed(() => items.value.length < total.value)

function statusTone(status: string): string {
  if (['PUBLISHED', 'ON_SALE', 'CLAIMING', 'TO_HANDOVER', 'RESERVED'].includes(status)) return 'active'
  if (['DRAFT', 'PENDING'].includes(status)) return 'pending'
  if (['REJECTED', 'REMOVED'].includes(status)) return 'danger'
  return 'default'
}

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    items.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await itemApi.mine({
      status: activeFilter.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = reset ? result.items : [...items.value, ...result.items]
    total.value = result.total
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load(true)
})

function selectFilter(value: string): void {
  activeFilter.value = value
  void load(true)
}

function loadMore(): void {
  page.value += 1
  void load(false)
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>我的发布</h1>
      <button class="new" type="button" @click="router.push('/publish')">发布</button>
    </header>

    <div class="filters">
      <button
        v-for="filter in filters"
        :key="filter.value"
        type="button"
        class="chip"
        :class="{ active: activeFilter === filter.value }"
        @click="selectFilter(filter.value)"
      >
        {{ filter.label }}
      </button>
    </div>

    <p v-if="tip" class="banner">{{ tip }}</p>
    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <p v-if="!loading && !items.length" class="empty">
      还没有发布记录，点击右上角「发布」创建第一条信息。
    </p>

    <ul class="list">
      <li v-for="item in items" :key="item.id">
        <button class="item" type="button" @click="router.push(`/items/${item.id}`)">
          <div class="thumb">
            <img v-if="item.cover_url" :src="item.cover_url" :alt="item.title" />
            <span v-else>无图</span>
          </div>
          <div class="body">
            <div class="row">
              <strong>{{ item.title }}</strong>
              <span class="status" :class="statusTone(item.status)">{{ ITEM_STATUS_LABEL[item.status] }}</span>
            </div>
            <p class="meta">
              {{ ITEM_TYPE_LABEL[item.type] }} · {{ item.category.name ?? '未分类' }} · {{ item.location_text }}
            </p>
            <p class="meta">浏览 {{ item.view_count }} · 有效期至 {{ formatTime(item.expire_at) }}</p>
            <p v-if="item.price" class="price">{{ formatPrice(item.price) }}</p>
          </div>
        </button>
      </li>
    </ul>

    <button v-if="hasMore" class="more" type="button" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
    <p v-if="loading && !items.length" class="tip">加载中…</p>
    <p class="count">共 {{ total }} 条</p>
  </div>
</template>

<style scoped>
.page {
  min-height: 100%;
  padding: var(--space-md);
  background: var(--color-bg);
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

.back {
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 14px;
  padding: 0;
}

.new {
  border: none;
  padding: 6px 14px;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: #fff;
  font-size: 13px;
}

.filters {
  display: flex;
  gap: var(--space-sm);
  overflow-x: auto;
  padding-bottom: var(--space-sm);
  margin-bottom: var(--space-sm);
}

.chip {
  flex: 0 0 auto;
  padding: 6px 12px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
}

.chip.active {
  border-color: var(--color-primary);
  color: var(--color-primary);
  font-weight: 600;
}

.banner {
  margin: 0 0 var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 12px;
  line-height: 1.6;
}

.error {
  margin: 0 0 var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.empty {
  padding: var(--space-xl) var(--space-md);
  text-align: center;
  color: var(--color-text-secondary);
  font-size: 13px;
  background: var(--color-surface);
  border-radius: var(--radius-lg);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.item {
  display: flex;
  gap: var(--space-md);
  width: 100%;
  padding: var(--space-md);
  border: none;
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  text-align: left;
}

.thumb {
  width: 84px;
  height: 84px;
  flex: 0 0 auto;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-bg);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  font-size: 11px;
}

.thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.row strong {
  flex: 1;
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status {
  flex: 0 0 auto;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-bg);
  color: var(--color-text-secondary);
  font-size: 11px;
}

.status.active {
  background: rgba(43, 164, 113, 0.14);
  color: var(--color-success);
}

.status.pending {
  background: rgba(227, 115, 24, 0.14);
  color: var(--color-warning);
}

.status.danger {
  background: rgba(213, 73, 65, 0.12);
  color: var(--color-danger);
}

.meta {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.price {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-danger);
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

.count {
  margin: var(--space-md) 0 0;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.tip {
  margin: var(--space-md) 0;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
}
</style>
