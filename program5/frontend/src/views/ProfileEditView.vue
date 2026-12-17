<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { metaApi, type DictionaryItem } from '@/api/meta'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const nickname = ref('')
const college = ref('')
const grade = ref('')
const campusId = ref<number | null>(null)
const phone = ref('')
const password = ref('')
const campuses = ref<DictionaryItem[]>([])

const errorMessage = ref('')
const successMessage = ref('')
const submitting = ref(false)
const loading = ref(true)

const phoneChanged = computed(() => phone.value.trim().length > 0)
const currentPhone = computed(() => auth.profile?.phone_masked ?? '')

onMounted(async () => {
  try {
    const [me, dictionaries] = await Promise.all([auth.refreshProfile(), metaApi.dictionaries()])
    campuses.value = dictionaries.campuses
    if (me) {
      nickname.value = me.nickname
      college.value = me.college
      grade.value = me.grade
      campusId.value = me.campus_id
    }
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '资料加载失败'
  } finally {
    loading.value = false
  }
})

async function submit(): Promise<void> {
  errorMessage.value = ''
  successMessage.value = ''
  if (phoneChanged.value && !password.value) {
    errorMessage.value = '修改手机号需输入当前密码'
    return
  }
  submitting.value = true
  try {
    await auth.updateProfile({
      nickname: nickname.value.trim(),
      college: college.value.trim(),
      grade: grade.value.trim(),
      campus_id: campusId.value ?? undefined,
      phone: phoneChanged.value ? phone.value.trim() : undefined,
      password: phoneChanged.value ? password.value : undefined,
    })
    successMessage.value = '资料已保存'
    phone.value = ''
    password.value = ''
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
      <h1>编辑资料</h1>
    </header>

    <p v-if="loading" class="tip">加载中…</p>

    <form v-else class="card" @submit.prevent="submit">
      <label class="field">
        <span>昵称</span>
        <input v-model="nickname" type="text" maxlength="16" placeholder="2—16 字，中英文与数字" />
      </label>

      <label class="field">
        <span>学院</span>
        <input v-model="college" type="text" maxlength="50" placeholder="请输入学院" />
      </label>

      <label class="field">
        <span>年级</span>
        <input v-model="grade" type="text" maxlength="20" placeholder="如 2023" />
      </label>

      <label class="field">
        <span>常驻校区</span>
        <select v-model.number="campusId">
          <option v-for="campus in campuses" :key="campus.id" :value="campus.id">{{ campus.name }}</option>
        </select>
      </label>

      <label class="field">
        <span>手机号（当前 {{ currentPhone }}）</span>
        <input v-model="phone" type="tel" maxlength="11" :placeholder="`不修改请留空，当前 ${currentPhone}`" />
      </label>

      <label v-if="phoneChanged" class="field">
        <span>当前密码（修改手机号需验证）</span>
        <input v-model="password" type="password" autocomplete="current-password" placeholder="请输入当前密码" />
      </label>

      <p class="hint">头像上传将随文件模块接入（API-FILE-01）；学院字典待管理端维护后改为下拉选择。</p>

      <p v-if="errorMessage" class="error">{{ errorMessage }}</p>
      <p v-if="successMessage" class="success">{{ successMessage }}</p>

      <button type="submit" class="submit" :disabled="submitting">
        {{ submitting ? '保存中…' : '保存' }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.page {
  min-height: 100%;
  padding: var(--space-md);
  max-width: var(--content-max-width);
  margin: 0 auto;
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

.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.field input,
.field select {
  height: 44px;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 15px;
  color: var(--color-text);
  background: var(--color-bg);
}

.field input:focus,
.field select:focus {
  outline: none;
  border-color: var(--color-primary-light);
  background: var(--color-surface);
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

.submit {
  height: 46px;
  border: none;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: #fff;
  font-size: 15px;
  font-weight: 600;
}

.submit:disabled {
  opacity: 0.7;
}

.tip {
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
