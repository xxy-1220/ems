<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import {
  ORDER_STATUS_LABEL,
  SETTLE_MODE_LABEL,
  orderApi,
  type ConfirmAction,
  type OrderCard,
} from '@/api/order'
import { formatPrice, formatTime } from '@/utils/format'
import { reviewApi } from '@/api/review'

const router = useRouter()

const tabs = [
  { key: 'active', label: '进行中' },
  { key: 'done', label: '已完成' },
  { key: 'closed', label: '已取消' },
] as const

const activeTab = ref<'active' | 'done' | 'closed'>('active')
const orders = ref<OrderCard[]>([])
const page = ref(1)
const pageSize = 20
const total = ref(0)
const loading = ref(false)
const errorMessage = ref('')
const message = ref('')
const busyId = ref<number | null>(null)

const cancelOrderId = ref<number | null>(null)
const cancelReason = ref('')

const reviewOrderId = ref<number | null>(null)
const reviewScore = ref(5)
const reviewContent = ref('')
const reviewBusy = ref(false)

const visibleOrders = computed(() => {
  if (activeTab.value === 'active') return orders.value.filter((order) => order.status === 'RESERVED')
  if (activeTab.value === 'done') return orders.value.filter((order) => order.status === 'COMPLETED')
  return orders.value.filter((order) => order.status === 'CANCELED' || order.status === 'EXPIRED')
})

const hasMore = computed(() => orders.value.length < total.value)

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    orders.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await orderApi.mine({ page: page.value, page_size: pageSize })
    orders.value = reset ? result.items : [...orders.value, ...result.items]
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

function statusTone(order: OrderCard): string {
  if (order.status === 'COMPLETED') return 'done'
  if (order.status === 'RESERVED') return 'active'
  return 'default'
}

/** 24 小时倒计时（BR-08）：仅已预订且有 expire_at 时展示。 */
function countdown(order: OrderCard): string {
  if (!order.expire_at) return ''
  const remain = new Date(order.expire_at).getTime() - Date.now()
  if (remain <= 0) return '已超时，等待系统处理'
  const hours = Math.floor(remain / 3600000)
  return hours >= 1 ? `剩余 ${hours} 小时自动取消` : `剩余不足 1 小时自动取消`
}

async function confirmOrder(order: OrderCard, action: ConfirmAction): Promise<void> {
  const label = action === 'RECEIVE' ? '确认收货' : '确认交付'
  if (!window.confirm(`${label}后不可撤销，确认已完成线下${action === 'RECEIVE' ? '收货' : '交付'}？`)) return
  busyId.value = order.id
  message.value = ''
  try {
    const result = await orderApi.confirm(order.id, action)
    await load(true)
    message.value =
      result.status === 'COMPLETED'
        ? `交易已完成，成交价 ${formatPrice(order.deal_price)}`
        : `已${label}，等待对方确认后完成交易`
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}

function openCancel(order: OrderCard): void {
  cancelOrderId.value = order.id
  cancelReason.value = ''
  message.value = ''
}

async function submitCancel(order: OrderCard): Promise<void> {
  const reason = cancelReason.value.trim()
  if (order.role === 'seller' && !reason) {
    message.value = '卖家取消须填写理由'
    return
  }
  if (!window.confirm('取消预订将计 1 次违约，商品会顺延给次高出价者，确认取消？')) return
  busyId.value = order.id
  message.value = ''
  try {
    const result = await orderApi.cancel(order.id, reason || undefined)
    cancelOrderId.value = null
    await load(true)
    message.value = result.next_order_no
      ? `已取消，商品顺延给次高出价者（订单号 ${result.next_order_no}）`
      : '已取消，商品回到在售；本次计 1 次违约'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '取消失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}

function openReview(order: OrderCard): void {
  reviewOrderId.value = order.id
  reviewScore.value = 5
  reviewContent.value = ''
  message.value = ''
}

async function submitReview(order: OrderCard): Promise<void> {
  reviewBusy.value = true
  message.value = ''
  try {
    await reviewApi.create(order.id, reviewScore.value, reviewContent.value)
    reviewOrderId.value = null
    await load(true)
    message.value = '评价已提交，感谢你的反馈'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '评价失败，请稍后再试'
  } finally {
    reviewBusy.value = false
  }
}

function stars(score: number): string {
  return '★'.repeat(score) + '☆'.repeat(5 - score)
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>我的订单</h1>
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

    <p v-if="message" class="banner">{{ message }}</p>
    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <p v-if="!loading && !visibleOrders.length" class="empty">
      <template v-if="activeTab === 'active'">暂无进行中的订单，出价被卖家确认后会出现在这里。</template>
      <template v-else-if="activeTab === 'done'">还没有完成的订单。</template>
      <template v-else>没有已取消的订单。</template>
    </p>

    <ul class="list">
      <li v-for="order in visibleOrders" :key="order.id" class="card">
        <div class="row">
          <button
            class="title"
            type="button"
            :disabled="!order.item"
            @click="order.item && router.push(`/items/${order.item.id}`)"
          >
            {{ order.item?.title ?? '商品已删除' }}
          </button>
          <span class="status" :class="statusTone(order)">{{ ORDER_STATUS_LABEL[order.status] }}</span>
        </div>
        <p class="meta">
          订单 {{ order.order_no }} · 我是{{ order.role === 'buyer' ? '买家' : '卖家' }} · 成交价
          {{ formatPrice(order.deal_price) }}
        </p>
        <p class="meta">交易地点 {{ order.trade_place }} · 约定时间 {{ formatTime(order.trade_at) }}</p>
        <p class="meta">
          买家确认 {{ order.buyer_confirmed_at ? formatTime(order.buyer_confirmed_at) : '待确认' }} · 卖家确认
          {{ order.seller_confirmed_at ? formatTime(order.seller_confirmed_at) : '待确认' }}
          <template v-if="order.settle_mode"> · {{ SETTLE_MODE_LABEL[order.settle_mode] }}</template>
        </p>
        <p v-if="order.status === 'RESERVED'" class="tip">{{ countdown(order) }}</p>
        <p v-if="order.extend_count" class="meta">该订单由顺延产生（第 {{ order.extend_count }} 次）</p>
        <p v-if="order.cancel_reason" class="reason">取消原因：{{ order.cancel_reason }}</p>

        <div v-if="order.counterpart" class="counterpart">
          <span>{{ order.role === 'buyer' ? '卖家' : '买家' }} {{ order.counterpart.nickname }}</span>
          <span>{{ order.counterpart.phone ?? order.counterpart.phone_masked }}</span>
        </div>

        <form v-if="cancelOrderId === order.id" class="cancel-form" @submit.prevent="submitCancel(order)">
          <label>
            <span>取消理由{{ order.role === 'seller' ? '（必填）' : '（选填）' }}</span>
            <input v-model="cancelReason" type="text" maxlength="200" placeholder="如：临时有事无法交易" />
          </label>
          <div class="actions">
            <button type="button" class="ghost" @click="cancelOrderId = null">返回</button>
            <button type="submit" class="primary" :disabled="busyId === order.id">确认取消</button>
          </div>
        </form>

        <form v-if="reviewOrderId === order.id" class="cancel-form" @submit.prevent="submitReview(order)">
          <label>
            <span>评分（1—5 星）</span>
            <select v-model.number="reviewScore" class="score-select">
              <option v-for="value in [5, 4, 3, 2, 1]" :key="value" :value="value">{{ stars(value) }}</option>
            </select>
          </label>
          <label>
            <span>评价内容（选填，至少 5 字）</span>
            <input v-model="reviewContent" type="text" maxlength="500" placeholder="描述本次交易的体验" />
          </label>
          <div class="actions">
            <button type="button" class="ghost" @click="reviewOrderId = null">返回</button>
            <button type="submit" class="primary" :disabled="reviewBusy">提交评价</button>
          </div>
        </form>

        <p v-if="order.my_review" class="reviewed">
          你的评价：{{ stars(order.my_review.score) }}
          <template v-if="order.my_review.content"> · {{ order.my_review.content }}</template>
        </p>

        <div class="actions">
          <button
            v-if="order.can_review"
            type="button"
            class="primary"
            @click="openReview(order)"
          >
            评价交易
          </button>
          <button
            v-if="order.capabilities.includes('receive')"
            type="button"
            class="primary"
            :disabled="busyId === order.id"
            @click="confirmOrder(order, 'RECEIVE')"
          >
            确认收货
          </button>
          <button
            v-if="order.capabilities.includes('deliver')"
            type="button"
            class="primary"
            :disabled="busyId === order.id"
            @click="confirmOrder(order, 'DELIVER')"
          >
            确认交付
          </button>
          <button
            v-if="order.capabilities.includes('cancel') && cancelOrderId !== order.id"
            type="button"
            class="ghost danger-text"
            @click="openCancel(order)"
          >
            取消预订
          </button>
        </div>
      </li>
    </ul>

    <button v-if="hasMore" type="button" class="more" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
    <p v-if="loading && !orders.length" class="tip">加载中…</p>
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

.status.done {
  background: var(--color-primary-soft);
  color: var(--color-primary);
}

.meta {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.tip {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-warning);
}

.reason {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-danger);
}

.counterpart {
  display: flex;
  justify-content: space-between;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
  padding: var(--space-sm);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 12px;
}

.cancel-form {
  margin-top: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.cancel-form label {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.cancel-form input {
  height: 38px;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 13px;
  background: var(--color-bg);
}

.score-select {
  height: 38px;
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 14px;
  background: var(--color-bg);
}

.reviewed {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-warning);
}

.actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
}

.actions button {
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

.primary {
  border: none;
  background: var(--color-primary);
  color: #fff;
}

.danger-text {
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
</style>
