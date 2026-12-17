<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { CLAIM_STATUS_LABEL, claimApi, type MyClaimCard } from '@/api/claim'
import { ITEM_STATUS_LABEL } from '@/api/item'
import { formatTime } from '@/utils/format'

const router = useRouter()

const tabs = [
  { key: 'active', label: '进行中' },
  { key: 'done', label: '已完成' },
  { key: 'closed', label: '已关闭' },
] as const

const activeTab = ref<'active' | 'done' | 'closed'>('active')
const claims = ref<MyClaimCard[]>([])
const page = ref(1)
const pageSize = 20
const total = ref(0)
const loading = ref(false)
const errorMessage = ref('')
const message = ref('')
const busyId = ref<number | null>(null)

const handoverClaimId = ref<number | null>(null)
const handoverPlace = ref('')
const handoverTime = ref('')

const visibleClaims = computed(() => {
  if (activeTab.value === 'done') {
    return claims.value.filter((claim) => claim.status === 'APPROVED' && claim.item.status === 'RETURNED')
  }
  if (activeTab.value === 'active') {
    return claims.value.filter((claim) => claim.status === 'WAIT' || claim.item.status === 'TO_HANDOVER')
  }
  return claims.value.filter((claim) => ['REJECTED', 'CANCELED', 'EXPIRED'].includes(claim.status))
})

const hasMore = computed(() => claims.value.length < total.value)

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    claims.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await claimApi.mine({ page: page.value, page_size: pageSize })
    claims.value = reset ? result.items : [...claims.value, ...result.items]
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

function statusTone(claim: MyClaimCard): string {
  if (claim.status === 'APPROVED') return claim.item.status === 'RETURNED' ? 'done' : 'active'
  if (claim.status === 'WAIT') return 'pending'
  return 'default'
}

function displayStatus(claim: MyClaimCard): string {
  if (claim.status === 'APPROVED' && claim.item.status === 'RETURNED') return '已归还'
  return CLAIM_STATUS_LABEL[claim.status]
}

async function withdraw(claim: MyClaimCard): Promise<void> {
  if (!window.confirm('撤回后 24 小时内不可再次申请该物品，确认撤回？')) return
  busyId.value = claim.id
  message.value = ''
  try {
    await claimApi.withdraw(claim.id)
    await load(true)
    message.value = '已撤回申请'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '撤回失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}

function openHandover(claim: MyClaimCard): void {
  handoverClaimId.value = claim.id
  handoverPlace.value = claim.handover.place ?? ''
  handoverTime.value = claim.handover.at ? claim.handover.at.slice(0, 16) : ''
}

async function submitReceive(claim: MyClaimCard): Promise<void> {
  if (!handoverPlace.value.trim()) {
    message.value = '请填写交接地点'
    return
  }
  if (!handoverTime.value) {
    message.value = '请填写交接时间'
    return
  }
  busyId.value = claim.id
  message.value = ''
  try {
    await claimApi.handover(claim.id, {
      action: 'RECEIVE',
      place: handoverPlace.value.trim(),
      time: new Date(handoverTime.value).toISOString(),
    })
    handoverClaimId.value = null
    await load(true)
    message.value = '已确认收到，等待发布者确认交付后完成归还'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '确认失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>我的认领</h1>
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

    <p v-if="!loading && !visibleClaims.length" class="empty">
      <template v-if="activeTab === 'active'">暂无进行中的认领，去检索页看看有没有你丢失的物品。</template>
      <template v-else-if="activeTab === 'done'">还没有完成的认领。</template>
      <template v-else>没有已关闭的认领。</template>
    </p>

    <ul class="list">
      <li v-for="claim in visibleClaims" :key="claim.id" class="card">
        <div class="row">
          <button class="title" type="button" @click="router.push(`/items/${claim.item.id}`)">
            {{ claim.item.title }}
          </button>
          <span class="status" :class="statusTone(claim)">{{ displayStatus(claim) }}</span>
        </div>
        <p class="meta">
          {{ claim.item.category_name ?? '未分类' }} · {{ claim.item.campus_name ?? '校区未知' }} ·
          {{ claim.item.location_text }}
        </p>
        <p class="meta">提交时间 {{ formatTime(claim.created_at) }} · 信息状态 {{ ITEM_STATUS_LABEL[claim.item.status] }}</p>
        <p v-if="claim.reject_reason" class="reason">驳回理由：{{ claim.reject_reason }}</p>

        <div v-if="claim.publisher" class="counterpart">
          <span>发布者 {{ claim.publisher.nickname }}（{{ claim.publisher.college }}）</span>
          <span>{{ claim.publisher.phone ?? claim.publisher.phone_masked }}</span>
        </div>
        <p v-if="claim.handover.place" class="meta">
          交接：{{ claim.handover.place }} · {{ formatTime(claim.handover.at) }}
        </p>
        <p v-if="claim.handover.deliver_confirmed_at" class="meta">
          发布者已确认交付 {{ formatTime(claim.handover.deliver_confirmed_at) }}
        </p>
        <p v-if="claim.handover.receive_confirmed_at" class="meta">
          你已确认收到 {{ formatTime(claim.handover.receive_confirmed_at) }}
        </p>

        <form v-if="handoverClaimId === claim.id" class="handover-form" @submit.prevent="submitReceive(claim)">
          <label>
            <span>交接地点</span>
            <input v-model="handoverPlace" type="text" maxlength="100" placeholder="如：图书馆一楼大厅" />
          </label>
          <label>
            <span>交接时间</span>
            <input v-model="handoverTime" type="datetime-local" />
          </label>
          <div class="actions">
            <button type="button" class="ghost" @click="handoverClaimId = null">取消</button>
            <button type="submit" class="primary" :disabled="busyId === claim.id">确认收到</button>
          </div>
        </form>

        <div class="actions">
          <button
            v-if="claim.capabilities.includes('withdraw')"
            type="button"
            class="ghost"
            :disabled="busyId === claim.id"
            @click="withdraw(claim)"
          >
            撤回申请
          </button>
          <button
            v-if="claim.capabilities.includes('receive') && handoverClaimId !== claim.id"
            type="button"
            class="primary"
            @click="openHandover(claim)"
          >
            我已收到
          </button>
          <button type="button" class="ghost" @click="router.push(`/items/${claim.item.id}`)">查看详情</button>
        </div>
      </li>
    </ul>

    <button v-if="hasMore" type="button" class="more" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
    <p v-if="loading && !claims.length" class="tip">加载中…</p>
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

.handover-form {
  margin-top: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.handover-form label {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.handover-form input {
  height: 38px;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 13px;
  background: var(--color-bg);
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
