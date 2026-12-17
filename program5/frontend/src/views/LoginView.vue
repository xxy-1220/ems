<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const studentNo = ref('')
const password = ref('')
const errorMessage = ref('')
const submitting = ref(false)

async function submit(): Promise<void> {
  errorMessage.value = ''
  const account = studentNo.value.trim()
  if (!account || !password.value) {
    errorMessage.value = '请输入学号与密码'
    return
  }
  submitting.value = true
  try {
    const user = await auth.login(account, password.value)
    if (user.must_change_pwd) {
      await router.replace('/change-password')
      return
    }
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/home'
    await router.replace(redirect)
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '登录失败，请稍后再试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <header class="login-hero">
      <h1>校园失物招领与二手交易</h1>
      <p>使用学号登录，首次登录需修改初始密码</p>
    </header>

    <form class="login-card" @submit.prevent="submit">
      <label class="field">
        <span>学号</span>
        <input v-model="studentNo" type="text" inputmode="numeric" placeholder="请输入学号" autocomplete="username" />
      </label>

      <label class="field">
        <span>密码</span>
        <input
          v-model="password"
          type="password"
          placeholder="请输入密码"
          autocomplete="current-password"
        />
      </label>

      <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

      <button type="submit" class="submit" :disabled="submitting">
        {{ submitting ? '登录中…' : '登录' }}
      </button>

      <p class="tip">初始密码为学号后 6 位；忘记密码请联系管理员重置。</p>
    </form>

    <router-link class="back-home" to="/home">先逛逛，暂不登录</router-link>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100%;
  padding: var(--space-xl) var(--space-md) var(--space-lg);
  background: var(--color-bg);
  max-width: var(--content-max-width);
  margin: 0 auto;
}

.login-hero {
  padding: var(--space-lg) var(--space-md);
  border-radius: var(--radius-lg);
  background: var(--color-primary);
  color: #fff;
}

.login-hero h1 {
  margin: 0 0 var(--space-xs);
  font-size: 18px;
}

.login-hero p {
  margin: 0;
  font-size: 12px;
  opacity: 0.86;
}

.login-card {
  margin-top: var(--space-md);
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

.tip {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

.back-home {
  display: block;
  margin-top: var(--space-md);
  text-align: center;
  font-size: 13px;
  color: var(--color-text-secondary);
}
</style>
