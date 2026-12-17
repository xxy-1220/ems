<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { fileApi } from '@/api/file'
import { REPORT_REASON_LABEL, reportApi, type ReportReasonType } from '@/api/report'

const route = useRoute()
const router = useRouter()

const targetType = computed(() => (route.query.target_type === 'USER' ? 'USER' : 'ITEM'))
const targetId = computed(() => Number(route.query.target_id ?? 0))
const targetTitle = computed(() => (route.query.title as string | undefined) ?? '')

const reasons = Object.entries(REPORT_REASON_LABEL) as [ReportReasonType, string][]
const reasonType = ref<ReportReasonType>('FAKE')
const description = ref('')
const evidence = ref<string[]>([])
const busy = ref(false)
const message = ref('')
const submitted = ref<{ report_no: string; status: string } | null>(null)

async function uploadEvidence(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  for (const file of files) {
    if (evidence.value.length >= 3) {
      message.value = '证据图片最多 3 张'
      break
    }
    try {
      const uploaded = await fileApi.uploadImage(file, 'evidence')
      evidence.value.push(uploaded.url)
    } catch (error) {
      message.value = error instanceof ApiError ? error.message : '证据上传失败'
    }
  }
}

async function submit(): Promise<void> {
  message.value = ''
  const text = description.value.trim()
  if (text.length < 10) {
    message.value = '举报说明至少 10 字，请补充具体情况'
    return
  }
  if (!targetId.value) {
    message.value = '举报对象缺失，请返回详情页重新进入'
    return
  }
  busy.value = true
  try {
    submitted.value = await reportApi.create({
      target_type: targetType.value,
      target_id: targetId.value,
      reason_type: reasonType.value,
      description: text,
      evidence: evidence.value,
    })
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : '提交失败，请稍后再试'
  } finally {
    busy.value = false
  }
}

function backToTarget(): void {
  if (targetType.value === 'ITEM' && targetId.value) void router.replace(`/items/${targetId.value}`)
  else void router.back()
}
</script>

<template>
  <section class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>提交举报</h1>
    </header>

    <template v-if="submitted">
      <div class="done">
        <strong>已受理，24 小时内处理</strong>
        <p>工单号 {{ submitted.report_no }} · 状态 {{ submitted.status === 'PENDING' ? '待受理' : submitted.status }}</p>
        <p class="tip">处置结果会通过站内信通知你，恶意举报将计入违规。</p>
        <button class="primary" type="button" @click="backToTarget">返回原页面</button>
      </div>
    </template>

    <template v-else>
      <div class="target">
        <span>举报对象</span>
        <strong>{{ targetType === 'ITEM' ? '信息' : '用户' }} #{{ targetId }}</strong>
        <span v-if="targetTitle" class="tip">{{ targetTitle }}</span>
      </div>

      <div class="reason-grid">
        <button
          v-for="[value, label] in reasons"
          :key="value"
          type="button"
          class="reason-card"
          :class="{ active: reasonType === value }"
          @click="reasonType = value"
        >
          {{ label }}
        </button>
      </div>

      <label class="field">
        <span>举报说明（10—500 字）</span>
        <textarea
          v-model="description"
          rows="5"
          maxlength="500"
          placeholder="说明问题所在，例如虚假信息、诈骗经过、违禁物品等"
        ></textarea>
        <span class="counter">{{ description.trim().length }}/500</span>
      </label>

      <div class="evidence">
        <div v-for="url in evidence" :key="url" class="evidence-item">
          <img :src="url" alt="举报证据" />
          <button type="button" @click="evidence = evidence.filter((value) => value !== url)">×</button>
        </div>
        <label v-if="evidence.length < 3" class="evidence-add">
          + 证据
          <input type="file" accept="image/*" multiple hidden @change="uploadEvidence" />
        </label>
      </div>

      <p v-if="message" class="error">{{ message }}</p>

      <button class="primary submit" type="button" :disabled="busy || description.trim().length < 10" @click="submit">
        {{ busy ? '提交中…' : '提交举报' }}
      </button>
      <p class="tip foot">提交后 24 小时内处理；同一对象 24 小时内限举报一次。</p>
    </template>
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

.target {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-bottom: var(--space-md);
}

.target strong {
  color: var(--color-text);
}

.reason-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--space-sm);
  margin-bottom: var(--space-md);
}

.reason-card {
  height: 44px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 13px;
}

.reason-card.active {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-weight: 600;
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.field textarea {
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 14px;
  font-family: inherit;
  background: var(--color-surface);
  resize: vertical;
}

.counter {
  align-self: flex-end;
  font-size: 11px;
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
  background: var(--color-surface);
}

.primary {
  border: none;
  background: var(--color-primary);
  color: #fff;
  border-radius: var(--radius-md);
}

.submit {
  width: 100%;
  height: 46px;
  margin-top: var(--space-md);
  font-size: 15px;
  font-weight: 600;
}

.submit:disabled {
  opacity: 0.6;
}

.error {
  margin: var(--space-sm) 0 0;
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.tip {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.foot {
  margin-top: var(--space-sm);
  text-align: center;
}

.done {
  padding: var(--space-lg);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  text-align: center;
}

.done strong {
  display: block;
  font-size: 16px;
  color: var(--color-success);
  margin-bottom: var(--space-sm);
}

.done p {
  margin: 0 0 var(--space-sm);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.done .primary {
  height: 40px;
  padding: 0 var(--space-lg);
  font-size: 14px;
}
</style>
