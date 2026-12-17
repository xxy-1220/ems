<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { fileApi } from '@/api/file'
import {
  ITEM_CONDITION_LABEL,
  itemApi,
  type ItemCondition,
  type ItemPayload,
  type ItemType,
} from '@/api/item'
import { metaApi, type CategoryItem, type DictionaryItem } from '@/api/meta'
import { useAuthStore } from '@/stores/auth'
import { toLocalInput } from '@/utils/format'

interface FormState {
  type: ItemType
  title: string
  categoryId: number | null
  campusId: number | null
  locationText: string
  happenedAt: string
  description: string
  price: string
  originalPrice: string
  condition: ItemCondition | ''
  negotiable: boolean
  verifyQuestion: string
  verifyAnswer: string
}

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const itemId = computed(() => (route.params.id ? Number(route.params.id) : null))
const isEdit = computed(() => itemId.value !== null)

const typeOptions: { value: ItemType; label: string }[] = [
  { value: 'LOST', label: '我丢了' },
  { value: 'FOUND', label: '我捡到' },
  { value: 'SALE', label: '卖闲置' },
]

const conditionOptions = (Object.keys(ITEM_CONDITION_LABEL) as ItemCondition[]).map((value) => ({
  value,
  label: ITEM_CONDITION_LABEL[value],
}))

const initialType = (route.query.type as ItemType | undefined) ?? 'LOST'

const form = reactive<FormState>({
  type: ['LOST', 'FOUND', 'SALE'].includes(initialType) ? initialType : 'LOST',
  title: '',
  categoryId: null,
  campusId: null,
  locationText: '',
  happenedAt: '',
  description: '',
  price: '',
  originalPrice: '',
  condition: '',
  negotiable: false,
  verifyQuestion: '',
  verifyAnswer: '',
})

const campuses = ref<DictionaryItem[]>([])
const categories = ref<CategoryItem[]>([])
const images = ref<{ url: string; width: number | null; height: number | null }[]>([])
const uploading = ref(false)
const submitting = ref(false)
const loading = ref(true)
const errorMessage = ref('')
const noticeMessage = ref('')
const highPriceConfirm = ref(false)

const availableCategories = computed(() =>
  categories.value.filter(
    (category) => category.scope === 'both' || category.scope === (form.type === 'SALE' ? 'trade' : 'lost'),
  ),
)

watch(
  () => form.type,
  () => {
    if (!availableCategories.value.some((category) => category.id === form.categoryId)) {
      form.categoryId = null
    }
    if (form.type === 'SALE') form.happenedAt = ''
    if (form.type !== 'FOUND') {
      form.verifyQuestion = ''
      form.verifyAnswer = ''
    }
  },
)

onMounted(async () => {
  if (!auth.isLoggedIn) {
    await router.replace({ path: '/login', query: { redirect: route.fullPath } })
    loading.value = false
    return
  }
  try {
    const dictionaries = await metaApi.dictionaries()
    campuses.value = dictionaries.campuses
    categories.value = dictionaries.categories
    if (isEdit.value && itemId.value) {
      const detail = await itemApi.detail(itemId.value)
      if (!detail.capabilities.includes('edit')) {
        errorMessage.value = '当前状态不可编辑，请先撤回或等待审核结果'
      }
      Object.assign(form, {
        type: detail.type,
        title: detail.title,
        categoryId: detail.category.id,
        campusId: detail.campus.id,
        locationText: detail.location_text,
        happenedAt: toLocalInput(detail.happened_at),
        description: detail.description,
        price: detail.price ?? '',
        originalPrice: detail.original_price ?? '',
        condition: detail.item_condition ?? '',
        negotiable: detail.negotiable,
        verifyQuestion: detail.verify_question ?? '',
        verifyAnswer: '',
      })
      images.value = detail.images.map((image) => ({ url: image.url, width: image.width, height: image.height }))
    } else {
      form.campusId = auth.profile?.campus_id ?? null
    }
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '页面加载失败'
  } finally {
    loading.value = false
  }
})

async function onFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length) return
  if (images.value.length + files.length > 9) {
    errorMessage.value = '最多上传 9 张图片'
    return
  }
  uploading.value = true
  errorMessage.value = ''
  for (const file of files) {
    try {
      const uploaded = await fileApi.uploadImage(file, 'item')
      images.value.push({ url: uploaded.url, width: uploaded.width, height: uploaded.height })
    } catch (error) {
      errorMessage.value = error instanceof ApiError ? error.message : '图片上传失败'
      break
    }
  }
  uploading.value = false
}

function setCover(index: number): void {
  const [image] = images.value.splice(index, 1)
  if (image) images.value.unshift(image)
}

function buildPayload(submit: boolean): ItemPayload {
  const payload: ItemPayload = {
    type: form.type,
    title: form.title.trim(),
    category_id: form.categoryId ?? 0,
    campus_id: form.campusId ?? 0,
    location_text: form.locationText.trim(),
    description: form.description.trim(),
    images: images.value.map((image) => ({ url: image.url, width: image.width, height: image.height })),
    submit,
  }
  if (form.type === 'SALE') {
    payload.price = form.price.trim()
    if (form.originalPrice.trim()) payload.original_price = form.originalPrice.trim()
    if (form.condition) payload.item_condition = form.condition
    payload.negotiable = form.negotiable
    payload.confirm_high_price = highPriceConfirm.value
  } else {
    if (form.happenedAt) payload.happened_at = new Date(form.happenedAt).toISOString()
    if (form.type === 'FOUND') {
      if (form.verifyQuestion.trim()) payload.verify_question = form.verifyQuestion.trim()
      if (form.verifyAnswer.trim()) payload.verify_answer = form.verifyAnswer.trim()
    }
  }
  return payload
}

function validate(submit: boolean): string {
  if (!form.categoryId) return '请选择分类'
  if (!form.campusId) return '请选择校区'
  const title = form.title.trim()
  if (title.length < 4 || title.length > 40) return '标题需 4—40 字'
  if (!form.locationText.trim()) return '请填写地点'
  if (form.locationText.trim().length > 50) return '地点不能超过 50 字'
  const description = form.description.trim()
  if (description.length < 10) return '描述至少 10 字'
  if (form.type !== 'SALE' && !form.happenedAt) return '请选择丢失或拾得时间'
  if (form.type === 'SALE') {
    if (!form.price.trim()) return '请填写标价'
    if (!form.condition) return '请选择成色'
  }
  if (submit && images.value.length > 9) return '最多上传 9 张图片'
  return ''
}

async function save(submit: boolean): Promise<void> {
  errorMessage.value = ''
  noticeMessage.value = ''
  const invalid = validate(submit)
  if (invalid) {
    errorMessage.value = invalid
    return
  }
  submitting.value = true
  try {
    const payload = buildPayload(submit)
    if (isEdit.value && itemId.value) {
      const result = await itemApi.update(itemId.value, payload)
      await router.replace({ path: '/my/items', query: { tip: result.duplicate_hint ? 'duplicate' : submit ? 'submitted' : 'draft' } })
    } else {
      const result = await itemApi.create(payload)
      await router.replace({ path: '/my/items', query: { tip: result.duplicate_hint ? 'duplicate' : submit ? 'submitted' : 'draft' } })
    }
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '保存失败，请稍后再试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>{{ isEdit ? '编辑信息' : '发布信息' }}</h1>
    </header>

    <p v-if="loading" class="tip">加载中…</p>

    <form v-else class="card" @submit.prevent="save(true)">
      <div class="segmented">
        <button
          v-for="option in typeOptions"
          :key="option.value"
          type="button"
          :class="{ active: form.type === option.value }"
          :disabled="isEdit"
          @click="form.type = option.value"
        >
          {{ option.label }}
        </button>
      </div>

      <div class="images">
        <div v-for="(image, index) in images" :key="image.url" class="image-item">
          <img :src="image.url" :alt="`图片 ${index + 1}`" />
          <button type="button" class="image-remove" @click="images.splice(index, 1)">×</button>
          <button v-if="index > 0" type="button" class="image-cover" @click="setCover(index)">设为封面</button>
        </div>
        <label v-if="images.length < 9" class="image-add">
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple @change="onFiles" />
          <span>{{ uploading ? '上传中…' : '+ 图片' }}</span>
        </label>
      </div>
      <p class="hint">最多 9 张，jpg/png/webp，单张 ≤5MB，上传后自动压缩到长边 1600px。</p>

      <label class="field">
        <span>标题</span>
        <input v-model="form.title" type="text" maxlength="40" placeholder="4—40 字，如「丢失一张校园卡」" />
      </label>

      <label class="field">
        <span>分类</span>
        <select v-model.number="form.categoryId">
          <option :value="null" disabled>请选择分类</option>
          <option v-for="category in availableCategories" :key="category.id" :value="category.id">
            {{ category.name }}
          </option>
        </select>
      </label>

      <label class="field">
        <span>校区</span>
        <select v-model.number="form.campusId">
          <option :value="null" disabled>请选择校区</option>
          <option v-for="campus in campuses" :key="campus.id" :value="campus.id">{{ campus.name }}</option>
        </select>
      </label>

      <label v-if="form.type !== 'SALE'" class="field">
        <span>{{ form.type === 'LOST' ? '丢失时间' : '拾得时间' }}</span>
        <input v-model="form.happenedAt" type="datetime-local" />
      </label>

      <label class="field">
        <span>{{ form.type === 'LOST' ? '最后出现地点' : '地点' }}</span>
        <input v-model="form.locationText" type="text" maxlength="50" placeholder="如「一食堂二楼」" />
      </label>

      <label class="field">
        <span>描述（{{ form.description.length }}/1000）</span>
        <textarea v-model="form.description" rows="5" maxlength="1000" placeholder="10—1000 字，写清外观特征与交接方式" />
      </label>

      <template v-if="form.type === 'SALE'">
        <label class="field">
          <span>标价（元）</span>
          <input v-model="form.price" inputmode="decimal" placeholder="0.01—99999" />
        </label>
        <label class="field">
          <span>原价（选填）</span>
          <input v-model="form.originalPrice" inputmode="decimal" placeholder="不填写则视为无参考原价" />
        </label>
        <label class="field">
          <span>成色</span>
          <select v-model="form.condition">
            <option value="" disabled>请选择成色</option>
            <option v-for="option in conditionOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </label>
        <label class="checkbox"><input v-model="form.negotiable" type="checkbox" /> 可议价</label>
        <label class="checkbox">
          <input v-model="highPriceConfirm" type="checkbox" /> 标价高于原价 3 倍，我已确认
        </label>
      </template>

      <template v-if="form.type === 'FOUND'">
        <label class="field">
          <span>认领验证问题（选填）</span>
          <input v-model="form.verifyQuestion" type="text" maxlength="30" placeholder="如「学号后四位是？」" />
        </label>
        <label v-if="form.verifyQuestion.trim()" class="field">
          <span>验证答案</span>
          <input v-model="form.verifyAnswer" type="text" maxlength="50" placeholder="仅保存哈希，不对外回显" />
        </label>
      </template>

      <p v-if="errorMessage" class="error">{{ errorMessage }}</p>
      <p v-if="noticeMessage" class="success">{{ noticeMessage }}</p>

      <div class="actions">
        <button type="button" class="ghost" :disabled="submitting" @click="save(false)">保存草稿</button>
        <button type="submit" class="primary" :disabled="submitting || uploading">
          {{ submitting ? '提交中…' : isEdit ? '保存并重新提交' : '提交审核' }}
        </button>
      </div>
    </form>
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

.card {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.segmented {
  display: flex;
  padding: 2px;
  background: var(--color-bg);
  border-radius: var(--radius-md);
}

.segmented button {
  flex: 1;
  height: 36px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 13px;
}

.segmented button.active {
  background: var(--color-surface);
  color: var(--color-primary);
  font-weight: 600;
  box-shadow: var(--shadow-card);
}

.segmented button:disabled {
  cursor: not-allowed;
  opacity: 0.75;
}

.images {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--space-sm);
}

.image-item {
  position: relative;
  aspect-ratio: 1;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-bg);
}

.image-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.image-remove {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  font-size: 13px;
  line-height: 1;
}

.image-cover {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  border: none;
  padding: 2px 0;
  background: rgba(31, 56, 100, 0.72);
  color: #fff;
  font-size: 11px;
}

.image-add {
  aspect-ratio: 1;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  font-size: 12px;
  background: var(--color-bg);
}

.image-add input {
  display: none;
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.field input,
.field select,
.field textarea {
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 15px;
  color: var(--color-text);
  background: var(--color-bg);
  font-family: inherit;
}

.field input,
.field select {
  height: 44px;
}

.field textarea {
  resize: vertical;
}

.field input:focus,
.field select:focus,
.field textarea:focus {
  outline: none;
  border-color: var(--color-primary-light);
  background: var(--color-surface);
}

.checkbox {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.hint {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.7;
}

.error {
  margin: 0;
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.success {
  margin: 0;
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(43, 164, 113, 0.12);
  color: var(--color-success);
  font-size: 13px;
}

.actions {
  display: flex;
  gap: var(--space-sm);
}

.actions button {
  flex: 1;
  height: 46px;
  border-radius: var(--radius-md);
  font-size: 15px;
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

.tip {
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
