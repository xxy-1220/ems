<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { BID_STATUS_LABEL, ORDER_STATUS_LABEL, bidApi, type MyBidCard } from '@/api/bid'
import { ApiError } from '@/api/client'
import { ITEM_STATUS_LABEL } from '@/api/item'
import { formatPrice, formatTime } from '@/utils/format'

const router = useRouter()

const tabs = [
  { key: 'active', label: '进行中' },
  { key: 'done', label: '已完成' },
  { key: 'closed', label: '已取消' },
] as const

const activeTab = ref<'active' | 'done' | 'closed'>('active')
const bids = ref<MyBidCard[]>([])
const page = ref(1)
const pageSize = 20
const total = ref(0)
const loading = ref(false)
const errorMessage = ref('')

const visibleBids = computed(() => {
  if (activeTab.value === 'active') {
    return bids.value.filter((bid) => bid.status === 'ACTIVE' || bid.order?.status === 'RESERVED')
  }
  if (activeTab.value === 'done') {
    return bids.value.filter(
      (bid) => bid.order?.status === 'COMPLETED' || (bid.status === 'ACCEPTED' && bid.item.status === 'SOLD'),
    )
  }
  return bids.value.filter((bid) => ['REJECTED', 'CANCELED', 'EXPIRED'].includes(bid.status))
})

const hasMore = computed(() => bids.value.length < total.value)

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    bids.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await bidApi.mine({ page: page.value, page_size: pageSize })
    bids.value = reset ? result.items : [...bids.value, ...result.items]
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

function loadMore(): void {
  page.value += 1
  void load(false)
}

function statusTone(bid: MyBidCard): string {
  if (bid.status === 'ACCEPTED') return 'done'
  if (bid.status === 'ACTIVE') return bid.is_highest ? 'active' : 'pending'
  return 'default'
}

function displayStatus(bid: MyBidCard): string {
  if (bid.status === 'ACCEPTED' && bid.order) return ORDER_STATUS_LABEL[bid.order.status] ?? '已成交'
  return BID_STATUS_LABEL[bid.status]
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>我的出价与订单</h1>
    </header>

    <div class="tabs">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        type="button"
        class="tab"
        :class="{ active: activeTab === tab.key }"
        @click="activeTab = tab.key"
      >
        {{ tab.label }}
      </button>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <p v-if="!loading && !visibleBids.length" class="empty">
      <template v-if="activeTab === 'active'">暂无进行中的出价，去二手区看看有没有心仪的物品。</template>
      <template v-else-if="activeTab === 'done'">还没有完成的交易。</template>
      <template v-else>没有已取消或未成交的出价。</template>
    </p>

    <ul class="list">
      <li v-for="bid in visibleBids" :key="bid.id" class="card">
        <div class="row">
          <button class="title" type="button" @click="router.push(`/items/${bid.item.id}`)">
            {{ bid.item.title }}
          </button>
          <span class="status" :class="statusTone(bid)">{{ displayStatus(bid) }}</span>
        </div>
        <p class="meta">
          出价 {{ formatPrice(bid.bid_price) }} · {{ bid.status === 'ACTIVE' ? (bid.is_highest ? '当前领先' : '尚未领先') : BID_STATUS_LABEL[bid.status] }}
        </p>
        <p class="meta">
          {{ bid.item.category.name ?? '未分类' }} · {{ bid.item.campus.name ?? '校区未知' }} · 标价
          {{ formatPrice(bid.item.price) }}
        </p>
        <p class="meta">出价时间 {{ formatTime(bid.created_at) }} · 商品状态 {{ ITEM_STATUS_LABEL[bid.item.status] }}</p>

        <div v-if="bid.order" class="order">
          <span>订单 {{ bid.order.order_no }} · 成交价 {{ formatPrice(bid.order.deal_price) }}</span>
          <span>{{ ORDER_STATUS_LABEL[bid.order.status] ?? bid.order.status }} · {{ bid.order.trade_place }}</span>
          <span>约定时间 {{ formatTime(bid.order.trade_at) }}</span>
          <router-link class="order-link" to="/my/orders">去「我的订单」确认交付</router-link>
        </div>

        <div class="actions">
          <button type="button" class="ghost" @click="router.push(`/items/${bid.item.id}`)">查看商品</button>
        </div>
      </li>
    </ul>

    <button v-if="hasMore" type="button" class="more" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
    <p v-if="loading && !bids.length" class="tip">加载中…</p>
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
  line-height: 1.7;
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
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.title {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  padding: 0;
  text-align: left;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text);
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

.status.done {
  background: var(--color-primary-soft);
  color: var(--color-primary);
}

.meta {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.order {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: var(--space-sm);
  padding: var(--space-sm);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 12px;
}

.order-link {
  color: var(--color-primary);
  font-weight: 600;
  text-decoration: underline;
}

.actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
}.actions button {
  flex: 1;
  height: 38px;
  border-radius: var(--radius-md);
  font-size: 13px;
  font-weight: 600;
}

.ghost {
  border: 1px solid var(--color-border);
  background: var(--color-surface);
  color: var(--color-text);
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
  margin: var(--space-md) 0;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
}
</style>
