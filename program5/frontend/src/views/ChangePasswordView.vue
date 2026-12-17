<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const errorMessage = ref('')
const submitting = ref(false)

const isFirstTime = computed(() => auth.mustChangePassword)

async function submit(): Promise<void> {
  errorMessage.value = ''
  if (!oldPassword.value || !newPassword.value) {
    errorMessage.value = '请填写原密码与新密码'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    errorMessage.value = '两次输入的新密码不一致'
    return
  }
  submitting.value = true
  try {
    await auth.changePassword(oldPassword.value, newPassword.value)
    // 改密后旧令牌立即失效，当前设备用新密码重新登录，避免被踢下线
    const account = auth.profile?.student_no
    if (account) {
      auth.signOut()
      await auth.login(account, newPassword.value)
    }
    await router.replace('/home')
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '修改失败，请稍后再试'
  } finally {
    submitting.value = false
  }
}

function signOut(): void {
  auth.signOut()
  void router.replace('/login')
}
</script>

<template>
  <div class="page">
    <h1>{{ isFirstTime ? '首次登录，请修改密码' : '修改密码' }}</h1>
    <p class="hint">
      新密码 8—20 位，需同时包含字母和数字，且不能与学号或原密码相同。修改后其他设备的登录状态会失效。
    </p>

    <form class="card" @submit.prevent="submit">
      <label class="field">
        <span>{{ isFirstTime ? '初始密码' : '原密码' }}</span>
        <input v-model="oldPassword" type="password" placeholder="请输入当前密码" autocomplete="current-password" />
      </label>
      <label class="field">
        <span>新密码</span>
        <input v-model="newPassword" type="password" placeholder="8—20 位，含字母与数字" autocomplete="new-password" />
      </label>
      <label class="field">
        <span>确认新密码</span>
        <input v-model="confirmPassword" type="password" placeholder="请再次输入新密码" autocomplete="new-password" />
      </label>

      <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

      <button type="submit" class="submit" :disabled="submitting">
        {{ submitting ? '提交中…' : '确认修改' }}
      </button>
    </form>

    <button v-if="!isFirstTime" class="signout" type="button" @click="signOut">退出登录</button>
  </div>
</template>

<style scoped>
.page {
  min-height: 100%;
  padding: var(--space-lg) var(--space-md);
  max-width: var(--content-max-width);
  margin: 0 auto;
  background: var(--color-bg);
}

h1 {
  margin: 0 0 var(--space-xs);
  font-size: 18px;
}

.hint {
  margin: 0 0 var(--space-md);
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.7;
}

.card {
  padding: var(--space-lg) var(--space-md);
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

.field input {
  height: 44px;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: 15px;
  color: var(--color-text);
  background: var(--color-bg);
}

.field input:focus {
  outline: none;
  border-color: var(--color-primary-light);
  background: var(--color-surface);
}

.error {
  margin: 0;
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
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

.signout {
  margin-top: var(--space-md);
  width: 100%;
  height: 42px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-danger);
  font-size: 14px;
}
</style>
