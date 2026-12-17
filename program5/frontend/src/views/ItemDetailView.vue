<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { BID_STATUS_LABEL, bidApi, type BidCard } from '@/api/bid'
import { CLAIM_STATUS_LABEL, claimApi } from '@/api/claim'
import { fileApi } from '@/api/file'
import { favoriteApi } from '@/api/favorite'
import { ITEM_CONDITION_LABEL, ITEM_STATUS_LABEL, ITEM_TYPE_LABEL, itemApi, type ItemDetail } from '@/api/item'
import { useAuthStore } from '@/stores/auth'
import { formatPrice, formatTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const item = ref<ItemDetail | null>(null)
const loading = ref(true)
const errorMessage = ref('')
const actionMessage = ref('')
const reasonPanel = ref<'offline' | 'close' | null>(null)
const reason = ref('')
const busy = ref(false)

const claimPanel = ref(false)
const claimForm = ref({ description: '', features: '', answer: '' })
const evidence = ref<string[]>([])
const claimBusy = ref(false)
const claimMessage = ref('')

const itemId = computed(() => Number(route.params.id))

const bids = ref<BidCard[]>([])
const bidSummary = ref<{ bid_count: number; highest_price: string | null }>({ bid_count: 0, highest_price: null })
const bidPanel = ref(false)
const bidForm = ref({ price: '', message: '', place: '', at: '' })
const bidFormMessage = ref('')
const bidMessage = ref('')
const bidBusy = ref(false)
const acceptReason = ref<Record<number, string>>({})

const statusTone = computed(() => {
  const status = item.value?.status
  if (!status) return 'default'
  if (['PUBLISHED', 'ON_SALE', 'CLAIMING', 'TO_HANDOVER', 'RESERVED'].includes(status)) return 'active'
  if (['DRAFT', 'PENDING'].includes(status)) return 'pending'
  if (['REJECTED', 'REMOVED'].includes(status)) return 'danger'
  return 'default'
})

async function load(): Promise<void> {
  errorMessage.value = ''
  try {
    item.value = await itemApi.detail(itemId.value)
    if (item.value.type === 'SALE') await loadBids()
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '详情加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function loadBids(): Promise<void> {
  try {
    const result = await bidApi.list(itemId.value, { page: 1, page_size: 50 })
    bids.value = result.items
    bidSummary.value = { bid_count: result.bid_count, highest_price: result.highest_price }
  } catch (error) {
    bidMessage.value = error instanceof ApiError ? error.message : '出价列表加载失败'
  }
}

function bidTone(bid: BidCard): string {
  if (bid.status === 'ACCEPTED') return 'active'
  if (bid.status === 'ACTIVE' && bid.is_highest) return 'pending'
  return 'default'
}

function bidStatusLabel(status: string): string {
  return BID_STATUS_LABEL[status as keyof typeof BID_STATUS_LABEL] ?? status
}

function openBid(): void {
  if (!auth.isLoggedIn) {
    void router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  bidFormMessage.value = ''
  bidMessage.value = ''
  bidForm.value = {
    price: item.value?.my_bid?.bid_price ?? item.value?.price ?? '',
    message: '',
    place: item.value?.location_text ?? '',
    at: '',
  }
  bidPanel.value = true
}

async function submitBid(): Promise<void> {
  if (!item.value) return
  bidFormMessage.value = ''
  const amount = Number(bidForm.value.price.trim())
  if (!bidForm.value.price.trim() || Number.isNaN(amount) || amount <= 0) {
    bidFormMessage.value = '请填写有效的出价金额'
    return
  }
  if (!item.value.negotiable && item.value.price && amount < Number(item.value.price)) {
    bidFormMessage.value = `该商品不可议价，出价不得低于标价 ${formatPrice(item.value.price)}`
    return
  }
  const message = bidForm.value.message.trim()
  if (message.length < 5) {
    bidFormMessage.value = '留言至少 5 字，说明你的交易意向'
    return
  }
  if (!bidForm.value.place.trim()) {
    bidFormMessage.value = '请填写期望交易地点'
    return
  }
  if (!bidForm.value.at) {
    bidFormMessage.value = '请填写期望交易时间'
    return
  }
  bidBusy.value = true
  try {
    await bidApi.submit(item.value.id, {
      bid_price: amount.toFixed(2),
      message,
      trade_place: bidForm.value.place.trim(),
      trade_at: new Date(bidForm.value.at).toISOString(),
    })
    bidPanel.value = false
    await load()
    bidMessage.value = '出价已提交，可在「我的出价与订单」查看是否领先'
  } catch (error) {
    bidFormMessage.value = error instanceof ApiError ? error.message : '出价失败，请稍后再试'
  } finally {
    bidBusy.value = false
  }
}

async function acceptBid(bid: BidCard): Promise<void> {
  const reason = (acceptReason.value[bid.id] ?? '').trim()
  if (!bid.is_highest && !reason) {
    bidMessage.value = '选择非最高价成交须填写理由'
    return
  }
  const buyerName = bid.buyer?.nickname ?? '该买家'
  if (!window.confirm(`确认以 ${formatPrice(bid.bid_price)} 与「${buyerName}」成交？确认后商品转为已预订。`)) return
  bidBusy.value = true
  bidMessage.value = ''
  try {
    const result = await bidApi.accept(bid.id, reason || undefined)
    await load()
    bidMessage.value = `已确认成交，商品转为已预订；订单号 ${result.order_no}，成交价 ${formatPrice(result.deal_price)}`
  } catch (error) {
    bidMessage.value = error instanceof ApiError ? error.message : '确认成交失败，请稍后再试'
  } finally {
    bidBusy.value = false
  }
}

function can(action: string): boolean {
  return item.value?.capabilities.includes(action) ?? false
}

async function toggleFavorite(): Promise<void> {
  if (!auth.isLoggedIn) {
    void router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  if (!item.value) return
  try {
    const result = await favoriteApi.toggle(item.value.id)
    item.value.favorited = result.favorited
    item.value.favorite_count = result.favorite_count
    actionMessage.value = result.favorited ? '已加入收藏，可在「我的收藏」查看' : '已取消收藏'
  } catch (error) {
    actionMessage.value = error instanceof ApiError ? error.message : '收藏操作失败'
  }
}

function openReport(): void {
  if (!auth.isLoggedIn) {
    void router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  if (!item.value) return
  void router.push({
    path: '/reports/new',
    query: { target_type: 'ITEM', target_id: String(item.value.id), title: item.value.title },
  })
}

function claimStatusLabel(status: string): string {
  return CLAIM_STATUS_LABEL[status as keyof typeof CLAIM_STATUS_LABEL] ?? status
}

function openClaim(): void {
  if (!auth.isLoggedIn) {
    void router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  claimMessage.value = ''
  claimPanel.value = true
}

async function uploadEvidence(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  for (const file of files) {
    if (evidence.value.length >= 3) {
      claimMessage.value = '最多上传 3 张凭证'
      break
    }
    try {
      const uploaded = await fileApi.uploadImage(file, 'evidence')
      evidence.value.push(uploaded.url)
    } catch (error) {
      claimMessage.value = error instanceof ApiError ? error.message : '凭证上传失败'
    }
  }
}

async function submitClaim(): Promise<void> {
  if (!item.value) return
  claimMessage.value = ''
  const description = claimForm.value.description.trim()
  if (description.length < 20) {
    claimMessage.value = '认领说明至少 20 字'
    return
  }
  if (!claimForm.value.features.trim()) {
    claimMessage.value = '请填写物品特征'
    return
  }
  if (item.value.verify_question && !claimForm.value.answer.trim()) {
    claimMessage.value = '请回答发布者的验证问题'
    return
  }
  claimBusy.value = true
  try {
    await claimApi.apply(item.value.id, {
      description,
      features: claimForm.value.features.trim(),
      evidence_images: evidence.value,
      answer: claimForm.value.answer.trim() || undefined,
    })
    claimPanel.value = false
    claimForm.value = { description: '', features: '', answer: '' }
    evidence.value = []
    await load()
    actionMessage.value = '认领申请已提交，等待发布者审批，可在「我的认领」查看进度'
  } catch (error) {
    claimMessage.value = error instanceof ApiError ? error.message : '提交失败，请稍后再试'
  } finally {
    claimBusy.value = false
  }
}

async function runAction(action: 'withdraw' | 'repost' | 'delete'): Promise<void> {
  if (!item.value) return
  actionMessage.value = ''
  if (action === 'delete' && !window.confirm('删除后不可恢复，确认删除这条信息？')) return
  busy.value = true
  try {
    if (action === 'delete') {
      await itemApi.remove(item.value.id)
      await router.replace('/my/items')
      return
    }
    if (action === 'repost') {
      const result = await itemApi.repost(item.value.id)
      await router.replace(`/items/${result.id}`)
      return
    }
    await itemApi.withdraw(item.value.id)
    await load()
    actionMessage.value = '已撤回为草稿，可在「我的发布」继续编辑'
  } catch (error) {
    actionMessage.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  } finally {
    busy.value = false
  }
}

async function submitReason(): Promise<void> {
  if (!item.value || !reasonPanel.value) return
  const value = reason.value.trim()
  if (!value) {
    actionMessage.value = '请填写原因'
    return
  }
  busy.value = true
  try {
    if (reasonPanel.value === 'offline') await itemApi.offline(item.value.id, value)
    else await itemApi.close(item.value.id, value)
    reasonPanel.value = null
    reason.value = ''
    await load()
  } catch (error) {
    actionMessage.value = error instanceof ApiError ? error.message : '操作失败，请稍后再试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>信息详情</h1>
    </header>

    <p v-if="loading" class="tip">加载中…</p>
    <p v-else-if="errorMessage" class="error">{{ errorMessage }}</p>

    <template v-else-if="item">
      <div v-if="item.images.length" class="gallery">
        <img v-for="image in item.images" :key="image.url" :src="image.url" alt="物品图片" />
      </div>
      <div v-else class="gallery-empty">暂无图片</div>

      <section class="card">
        <div class="title-row">
          <span class="badge" :class="statusTone">{{ ITEM_STATUS_LABEL[item.status] }}</span>
          <span class="type">{{ ITEM_TYPE_LABEL[item.type] }}</span>
        </div>
        <h2>{{ item.title }}</h2>
        <p v-if="item.price" class="price">
          {{ formatPrice(item.price) }}
          <span v-if="item.original_price" class="original">原价 {{ formatPrice(item.original_price) }}</span>
          <span v-if="item.negotiable" class="tag">可议价</span>
        </p>
        <dl class="meta">
          <div><dt>分类</dt><dd>{{ item.category.name ?? '—' }}</dd></div>
          <div><dt>{{ item.type === 'SALE' ? '发布时间' : '发生时间' }}</dt><dd>{{ formatTime(item.happened_at) }}</dd></div>
          <div><dt>地点</dt><dd>{{ item.location_text }}</dd></div>
          <div><dt>校区</dt><dd>{{ item.campus.name ?? '—' }}</dd></div>
          <div v-if="item.item_condition"><dt>成色</dt><dd>{{ ITEM_CONDITION_LABEL[item.item_condition] }}</dd></div>
          <div><dt>浏览</dt><dd>{{ item.view_count }}</dd></div>
          <div v-if="item.type !== 'SALE'"><dt>申请</dt><dd>{{ item.claim_count }} 人</dd></div>
          <div><dt>收藏</dt><dd>{{ item.favorite_count }} 人</dd></div>
          <div><dt>有效期至</dt><dd>{{ formatTime(item.expire_at) }}</dd></div>
        </dl>

        <p v-if="item.reject_reason" class="banner danger">审核驳回：{{ item.reject_reason }}</p>
        <p v-if="item.close_reason" class="banner">关闭原因：{{ item.close_reason }}</p>
        <p v-if="item.verify_question" class="banner">认领验证问题：{{ item.verify_question }}</p>
        <p v-if="item.my_claim" class="banner">
          你的认领申请：{{ claimStatusLabel(item.my_claim.status) }}
          <router-link to="/my/claims">查看我的认领</router-link>
        </p>
        <p v-if="item.my_bid" class="banner">
          你的出价：{{ formatPrice(item.my_bid.bid_price) }} · {{ bidStatusLabel(item.my_bid.status) }}
          <template v-if="item.my_bid.status === 'ACTIVE'">
            {{ item.my_bid.is_highest ? '当前最高价' : '尚未领先' }}
          </template>
          <router-link to="/my/bids">查看我的出价</router-link>
        </p>
        <p v-if="item.my_report" class="banner danger">
          你已举报该内容（工单 {{ item.my_report.report_no }}），平台将在 24 小时内处理
        </p>

        <article class="description">{{ item.description }}</article>
      </section>

      <section v-if="item.publisher" class="card publisher">
        <div class="avatar">{{ item.publisher.nickname.slice(0, 1) }}</div>
        <div class="publisher-info">
          <strong>{{ item.publisher.nickname }}</strong>
          <span>{{ item.publisher.college }} · 违规 {{ item.publisher.violation_count }} 次</span>
          <span class="hint">联系方式在认领通过或交易成交后可见</span>
        </div>
      </section>

      <p v-if="actionMessage" class="banner">{{ actionMessage }}</p>

      <section v-if="item.type === 'SALE'" class="card bid-section">
        <div class="bid-head">
          <div class="bid-summary">
            <strong>当前最高价 {{ formatPrice(bidSummary.highest_price) }}</strong>
            <span class="hint">{{ bidSummary.bid_count }} 人出价</span>
          </div>
          <button v-if="can('bid') && !bidPanel" type="button" class="primary small" @click="openBid">
            {{ item.my_bid ? '修改出价' : '我要出价' }}
          </button>
        </div>

        <form v-if="bidPanel" class="bid-form" @submit.prevent="submitBid">
          <p class="form-tip">同一商品仅保留你最新一次出价，历史出价留痕；可议价商品可低于标价。</p>
          <label class="field">
            <span>出价金额（元）</span>
            <input v-model="bidForm.price" inputmode="decimal" placeholder="如 120.00" />
          </label>
          <label class="field">
            <span>留言（≥5 字）</span>
            <textarea v-model="bidForm.message" rows="3" maxlength="300" placeholder="说明交易意向，请勿填写联系方式"></textarea>
          </label>
          <label class="field">
            <span>期望交易地点</span>
            <input v-model="bidForm.place" type="text" maxlength="100" placeholder="如：图书馆一楼大厅" />
          </label>
          <label class="field">
            <span>期望交易时间</span>
            <input v-model="bidForm.at" type="datetime-local" />
          </label>
          <p v-if="bidFormMessage" class="error-text">{{ bidFormMessage }}</p>
          <div class="bid-actions">
            <button type="button" class="ghost" @click="bidPanel = false">取消</button>
            <button type="submit" class="primary" :disabled="bidBusy">{{ bidBusy ? '提交中…' : '提交出价' }}</button>
          </div>
        </form>

        <p v-if="bidMessage" class="banner">{{ bidMessage }}</p>
        <p v-if="!bids.length" class="hint">暂无出价，成为第一个出价的人。</p>
        <ul class="bid-list">
          <li v-for="bid in bids" :key="bid.id" class="bid-item">
            <div class="bid-row">
              <span class="bid-price">{{ formatPrice(bid.bid_price) }}</span>
              <span class="badge" :class="bidTone(bid)">{{ bidStatusLabel(bid.status) }}</span>
              <span v-if="bid.is_highest && bid.status === 'ACTIVE'" class="highest">最高价</span>
            </div>
            <p class="bid-meta">
              {{ bid.buyer?.nickname ?? '匿名买家' }}
              <template v-if="bid.buyer?.college"> · {{ bid.buyer.college }}</template>
              · {{ formatTime(bid.created_at) }}
            </p>
            <p v-if="bid.message" class="bid-meta">留言：{{ bid.message }}</p>
            <p v-if="bid.trade_place" class="bid-meta">期望 {{ bid.trade_place }} · {{ formatTime(bid.trade_at) }}</p>
            <form v-if="bid.capabilities.includes('accept')" class="accept" @submit.prevent="acceptBid(bid)">
              <input
                v-if="!bid.is_highest"
                v-model="acceptReason[bid.id]"
                type="text"
                maxlength="200"
                placeholder="非最高价成交须填写理由"
              />
              <button type="submit" class="primary small" :disabled="bidBusy">确认成交</button>
            </form>
          </li>
        </ul>
      </section>

      <form v-if="claimPanel" class="claim-form" @submit.prevent="submitClaim">
        <p class="form-tip">认领说明至少 20 字，凭证最多 3 张；通过后双方可看到联系方式。</p>
        <label class="field">
          <span>认领说明</span>
          <textarea
            v-model="claimForm.description"
            rows="4"
            maxlength="500"
            placeholder="说明物品归属与丢失经过，至少 20 字"
          ></textarea>
        </label>
        <label class="field">
          <span>物品特征</span>
          <input v-model="claimForm.features" type="text" maxlength="300" placeholder="颜色、划痕、内含物等" />
        </label>
        <label v-if="item.verify_question" class="field">
          <span>验证问题：{{ item.verify_question }}</span>
          <input v-model="claimForm.answer" type="text" maxlength="50" placeholder="填写答案" />
        </label>
        <div class="evidence">
          <div v-for="url in evidence" :key="url" class="evidence-item">
            <img :src="url" alt="认领凭证" />
            <button type="button" @click="evidence = evidence.filter((value) => value !== url)">×</button>
          </div>
          <label v-if="evidence.length < 3" class="evidence-add">
            + 凭证
            <input type="file" accept="image/*" multiple hidden @change="uploadEvidence" />
          </label>
        </div>
        <p v-if="claimMessage" class="error-text">{{ claimMessage }}</p>
        <div class="reason-actions">
          <button type="button" class="ghost" @click="claimPanel = false">取消</button>
          <button type="submit" class="primary" :disabled="claimBusy">{{ claimBusy ? '提交中…' : '提交申请' }}</button>
        </div>
      </form>

      <form v-if="reasonPanel" class="reason" @submit.prevent="submitReason">
        <label class="field">
          <span>{{ reasonPanel === 'offline' ? '下架原因' : '关闭原因' }}</span>
          <input v-model="reason" type="text" maxlength="100" placeholder="如「已找回」「不再需要」" />
        </label>
        <div class="reason-actions">
          <button type="button" class="ghost" @click="reasonPanel = null">取消</button>
          <button type="submit" class="primary" :disabled="busy">确认</button>
        </div>
      </form>

      <div class="actions">
        <button v-if="can('edit')" type="button" class="primary" @click="router.push(`/publish/${item.id}/edit`)">
          编辑
        </button>
        <button v-if="can('withdraw')" type="button" class="ghost" :disabled="busy" @click="runAction('withdraw')">
          撤回
        </button>
        <button v-if="can('offline')" type="button" class="ghost" @click="reasonPanel = 'offline'">下架</button>
        <button v-if="can('close')" type="button" class="ghost" @click="reasonPanel = 'close'">关闭</button>
        <button v-if="can('repost')" type="button" class="primary" :disabled="busy" @click="runAction('repost')">
          重新发布
        </button>
        <button v-if="can('delete')" type="button" class="ghost danger-text" :disabled="busy" @click="runAction('delete')">
          删除
        </button>
        <button v-if="can('claims')" type="button" class="primary" @click="router.push(`/items/${item.id}/claims`)">
          查看认领申请
        </button>
        <button v-if="can('claim')" type="button" class="primary" @click="openClaim">申请认领</button>
        <button v-if="can('bid')" type="button" class="primary" @click="openBid">
          {{ item.my_bid ? '修改我的出价' : '提交出价' }}
        </button>
        <button v-if="auth.isLoggedIn" type="button" class="ghost" @click="toggleFavorite">
          {{ item.favorited ? '取消收藏' : '收藏' }}
        </button>
        <button v-if="can('report')" type="button" class="ghost" @click="openReport">举报</button>
        <button v-if="can('review')" type="button" class="primary" @click="router.push('/admin/items/pending')">
          去审核
        </button>
      </div>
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

.gallery {
  display: flex;
  gap: var(--space-sm);
  overflow-x: auto;
  margin-bottom: var(--space-md);
}

.gallery img {
  width: 260px;
  height: 195px;
  object-fit: cover;
  border-radius: var(--radius-md);
  flex: 0 0 auto;
}

.gallery-empty {
  height: 140px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  font-size: 13px;
  background: var(--color-surface);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-md);
}

.card {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  margin-bottom: var(--space-md);
}

.title-row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: 12px;
}

.badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-bg);
  color: var(--color-text-secondary);
}

.badge.active {
  background: rgba(43, 164, 113, 0.14);
  color: var(--color-success);
}

.badge.pending {
  background: rgba(227, 115, 24, 0.14);
  color: var(--color-warning);
}

.badge.danger {
  background: rgba(213, 73, 65, 0.12);
  color: var(--color-danger);
}

.type {
  color: var(--color-text-secondary);
}

.card h2 {
  margin: var(--space-sm) 0;
  font-size: 17px;
  line-height: 1.4;
}

.price {
  margin: 0 0 var(--space-sm);
  font-size: 20px;
  font-weight: 700;
  color: var(--color-danger);
}

.original {
  margin-left: var(--space-sm);
  font-size: 12px;
  font-weight: 400;
  color: var(--color-text-secondary);
}

.tag {
  margin-left: var(--space-sm);
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 400;
}

.meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-sm) var(--space-md);
  margin: 0 0 var(--space-md);
  font-size: 12px;
}

.meta div {
  display: flex;
  gap: var(--space-xs);
}

.meta dt {
  color: var(--color-text-secondary);
  flex: 0 0 auto;
}

.meta dd {
  margin: 0;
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

.banner.danger {
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
}

.description {
  margin: var(--space-sm) 0 0;
  font-size: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
  color: var(--color-text);
}

.publisher {
  display: flex;
  gap: var(--space-md);
  align-items: center;
}

.avatar {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: var(--color-primary-soft);
  color: var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  font-weight: 600;
}

.publisher-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.publisher-info strong {
  font-size: 14px;
  color: var(--color-text);
}

.hint {
  color: var(--color-text-secondary);
}

.reason {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  margin-bottom: var(--space-md);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.field input {
  height: 42px;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 14px;
  background: var(--color-bg);
}

.reason-actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
}

.reason-actions button {
  flex: 1;
  height: 40px;
  border-radius: var(--radius-md);
  font-size: 14px;
}

.claim-form {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  margin-bottom: var(--space-md);
}

.form-tip {
  margin: 0 0 var(--space-sm);
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

.claim-form .field + .field {
  margin-top: var(--space-sm);
}

.field textarea {
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 14px;
  font-family: inherit;
  background: var(--color-bg);
  resize: vertical;
}

.evidence {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
}

.evidence-item {
  position: relative;
  width: 72px;
  height: 72px;
  border-radius: var(--radius-md);
  overflow: hidden;
}

.evidence-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.evidence-item button {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  font-size: 12px;
  line-height: 1;
}

.evidence-add {
  width: 72px;
  height: 72px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: 12px;
  background: var(--color-bg);
}

.error-text {
  margin: var(--space-sm) 0 0;
  color: var(--color-danger);
  font-size: 12px;
}

.bid-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.bid-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
}

.bid-summary {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 14px;
}

.bid-summary strong {
  color: var(--color-danger);
}

.bid-summary .hint {
  font-size: 12px;
}

.bid-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

.bid-actions {
  display: flex;
  gap: var(--space-sm);
}

.bid-actions button {
  flex: 1;
  height: 40px;
  border-radius: var(--radius-md);
  font-size: 14px;
}

.bid-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.bid-item {
  padding: var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

.bid-row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.bid-price {
  font-size: 16px;
  font-weight: 700;
  color: var(--color-danger);
}

.highest {
  font-size: 11px;
  color: var(--color-success);
}

.bid-meta {
  margin: var(--space-xs) 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

.accept {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-sm);
}

.accept input {
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 13px;
  background: var(--color-bg);
}

.small {
  height: 34px;
  padding: 0 var(--space-md);
  border-radius: var(--radius-md);
  font-size: 13px;
  font-weight: 600;
  border: none;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  margin-bottom: var(--space-lg);
}

.actions button {
  flex: 1 1 45%;
  height: 44px;
  border-radius: var(--radius-md);
  font-size: 14px;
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

.actions button:disabled {
  opacity: 0.7;
}

.danger-text {
  color: var(--color-danger);
}

.error {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.tip {
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
