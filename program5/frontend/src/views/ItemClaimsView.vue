<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { CLAIM_STATUS_LABEL, claimApi, type ItemClaimCard } from '@/api/claim'
import { itemApi, type ItemDetail } from '@/api/item'
import { formatTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const itemId = computed(() => Number(route.params.id))
const item = ref<ItemDetail | null>(null)
const claims = ref<ItemClaimCard[]>([])
const loading = ref(true)
const errorMessage = ref('')
const message = ref('')
const busyId = ref<number | null>(null)

const rejectId = ref<number | null>(null)
const rejectReason = ref('')
const deliverId = ref<number | null>(null)
const deliverPlace = ref('')
const deliverTime = ref('')

async function load(): Promise<void> {
  errorMessage.value = ''
  try {
    const [detail, list] = await Promise.all([
      itemApi.detail(itemId.value),
      claimApi.forItem(itemId.value, { page_size: 50 }),
    ])
    item.value = detail
    claims.value = list.items
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function approve(claim: ItemClaimCard): Promise<void> {
  if (!window.confirm('通过后其余申请将被驳回，双方可看到联系方式，确认通过？')) return
  busyId.value = claim.id
  message.value = ''
  try {
    await claimApi.approve(claim.id)
    await load()
    message.value = '已通过，请与对方约定地点并点击「我已交付」'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}

function openReject(claim: ItemClaimCard): void {
  rejectId.value = claim.id
  rejectReason.value = ''
}

async function submitReject(claim: ItemClaimCard): Promise<void> {
  const reason = rejectReason.value.trim()
  if (!reason) {
    message.value = '请填写驳回理由'
    return
  }
  busyId.value = claim.id
  message.value = ''
  try {
    await claimApi.reject(claim.id, reason)
    rejectId.value = null
    await load()
    message.value = '已驳回该申请，信息恢复公示'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}

function openDeliver(claim: ItemClaimCard): void {
  deliverId.value = claim.id
  deliverPlace.value = claim.handover.place ?? ''
  deliverTime.value = claim.handover.at ? claim.handover.at.slice(0, 16) : ''
}

async function submitDeliver(claim: ItemClaimCard): Promise<void> {
  if (!deliverPlace.value.trim()) {
    message.value = '请填写交接地点'
    return
  }
  if (!deliverTime.value) {
    message.value = '请填写交接时间'
    return
  }
  busyId.value = claim.id
  message.value = ''
  try {
    await claimApi.handover(claim.id, {
      action: 'DELIVER',
      place: deliverPlace.value.trim(),
      time: new Date(deliverTime.value).toISOString(),
    })
    deliverId.value = null
    await load()
    message.value = '已确认交付，等待对方确认收到'
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  } finally {
    busyId.value = null
  }
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>认领申请</h1>
      <button class="detail" type="button" @click="router.push(`/items/${itemId}`)">信息详情</button>
    </header>

    <p v-if="loading" class="tip">加载中…</p>
    <p v-else-if="errorMessage" class="error">{{ errorMessage }}</p>

    <template v-else>
      <p v-if="item" class="summary">
        {{ item.title }} · {{ item.claim_count }} 人申请
      </p>
      <p v-if="message" class="banner">{{ message }}</p>
      <p v-if="!claims.length" class="empty">还没有收到认领申请。</p>

      <ul class="list">
        <li v-for="claim in claims" :key="claim.id" class="card">
          <div class="row">
            <strong>{{ claim.applicant?.nickname ?? '申请人' }}</strong>
            <span class="status" :class="claim.status.toLowerCase()">{{ CLAIM_STATUS_LABEL[claim.status] }}</span>
          </div>
          <p class="meta">
            {{ claim.applicant?.college }} · 违规 {{ claim.applicant?.violation_count ?? 0 }} 次 ·
            {{ claim.applicant?.phone ?? claim.applicant?.phone_masked }}
          </p>
          <p class="meta">提交时间 {{ formatTime(claim.created_at) }}</p>

          <p class="label">认领说明</p>
          <p class="text">{{ claim.description }}</p>
          <p class="label">物品特征</p>
          <p class="text">{{ claim.features }}</p>
          <p v-if="claim.answer_correct === false" class="reason">验证问题回答不正确</p>
          <p v-else-if="claim.answer_correct === true" class="ok">验证问题回答正确</p>

          <div v-if="claim.evidence_images.length" class="evidence">
            <img v-for="url in claim.evidence_images" :key="url" :src="url" alt="认领凭证" />
          </div>

          <p v-if="claim.reject_reason" class="reason">驳回理由：{{ claim.reject_reason }}</p>
          <p v-if="claim.handover.place" class="meta">
            约定交接：{{ claim.handover.place }} · {{ formatTime(claim.handover.at) }}
          </p>
          <p v-if="claim.handover.receive_confirmed_at" class="meta">
            对方已确认收到 {{ formatTime(claim.handover.receive_confirmed_at) }}
          </p>
          <p v-if="claim.handover.deliver_confirmed_at" class="meta">
            你已确认交付 {{ formatTime(claim.handover.deliver_confirmed_at) }}
          </p>

          <form v-if="rejectId === claim.id" class="inline-form" @submit.prevent="submitReject(claim)">
            <label>
              <span>驳回理由</span>
              <input v-model="rejectReason" type="text" maxlength="200" placeholder="如：特征描述与实物不符" />
            </label>
            <div class="actions">
              <button type="button" class="ghost" @click="rejectId = null">取消</button>
              <button type="submit" class="primary" :disabled="busyId === claim.id">确认驳回</button>
            </div>
          </form>

          <form v-if="deliverId === claim.id" class="inline-form" @submit.prevent="submitDeliver(claim)">
            <label>
              <span>交接地点</span>
              <input v-model="deliverPlace" type="text" maxlength="100" placeholder="如：图书馆一楼大厅" />
            </label>
            <label>
              <span>交接时间</span>
              <input v-model="deliverTime" type="datetime-local" />
            </label>
            <div class="actions">
              <button type="button" class="ghost" @click="deliverId = null">取消</button>
              <button type="submit" class="primary" :disabled="busyId === claim.id">确认交付</button>
            </div>
          </form>

          <div class="actions">
            <button
              v-if="claim.capabilities.includes('approve')"
              type="button"
              class="primary"
              :disabled="busyId === claim.id"
              @click="approve(claim)"
            >
              通过
            </button>
            <button
              v-if="claim.capabilities.includes('reject')"
              type="button"
              class="ghost danger-text"
              :disabled="busyId === claim.id"
              @click="openReject(claim)"
            >
              驳回
            </button>
            <button
              v-if="claim.capabilities.includes('deliver') && deliverId !== claim.id"
              type="button"
              class="primary"
              @click="openDeliver(claim)"
            >
              我已交付
            </button>
          </div>
        </li>
      </ul>
    </template>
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

.detail {
  border: none;
  background: transparent;
  color: var(--color-primary);
  font-size: 13px;
  padding: 0;
}

.summary {
  margin: 0 0 var(--space-sm);
  font-size: 13px;
  color: var(--color-text-secondary);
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

.row strong {
  flex: 1;
  font-size: 14px;
}

.status {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-bg);
  color: var(--color-text-secondary);
  font-size: 11px;
}

.status.wait {
  background: rgba(227, 115, 24, 0.14);
  color: var(--color-warning);
}

.status.approved {
  background: rgba(43, 164, 113, 0.14);
  color: var(--color-success);
}

.status.rejected,
.status.canceled {
  background: rgba(213, 73, 65, 0.12);
  color: var(--color-danger);
}

.meta {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.label {
  margin: var(--space-sm) 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.text {
  margin: var(--space-xs) 0 0;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.reason {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-danger);
}

.ok {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-success);
}

.evidence {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
}

.evidence img {
  width: 72px;
  height: 72px;
  object-fit: cover;
  border-radius: var(--radius-md);
}

.inline-form {
  margin-top: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.inline-form label {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.inline-form input {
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

.danger-text {
  color: var(--color-danger);
}

.tip {
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
