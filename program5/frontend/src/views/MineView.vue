<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { notificationApi } from '@/api/notification'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const unread = ref(0)

onMounted(async () => {
  if (!auth.isLoggedIn) return
  try {
    await auth.refreshProfile()
    unread.value = (await notificationApi.unread()).unread
  } catch {
    // 角标失败不影响「我的」页展示
  }
})

function signOut(): void {
  auth.signOut()
  void router.replace('/login')
}
</script>

<template>
  <section class="page">
    <template v-if="auth.isLoggedIn && auth.profile">
      <div class="profile-card">
        <div class="avatar">{{ auth.profile.nickname.slice(0, 1) }}</div>
        <div class="profile-info">
          <strong>{{ auth.profile.nickname }}</strong>
          <span>{{ auth.profile.student_no }} · {{ auth.profile.college }}</span>
          <span>手机号 {{ auth.profile.phone_masked }}</span>
        </div>
      </div>

      <ul class="menu">
        <li>
          <router-link to="/notifications" class="menu-row">
            <span>消息中心</span>
            <span v-if="unread" class="badge">{{ unread > 99 ? '99+' : unread }}</span>
          </router-link>
        </li>
        <li><router-link to="/my/items">我的发布</router-link></li>
        <li><router-link to="/my/claims">我的认领</router-link></li>
        <li><router-link to="/my/bids">我的出价</router-link></li>
        <li><router-link to="/my/orders">我的订单</router-link></li>
        <li><router-link to="/my/favorites">我的收藏</router-link></li>
        <li><router-link to="/publish">发布信息</router-link></li>
        <li><router-link to="/profile/edit">编辑资料</router-link></li>
        <li><router-link to="/change-password">修改密码</router-link></li>
        <li v-if="auth.isAdmin"><router-link to="/admin">进入管理后台</router-link></li>
      </ul>

      <p class="hint">违规记录与信用情况由管理端维护，如有异议可通过举报入口反馈。</p>
      <button class="signout" type="button" @click="signOut">退出登录</button>
    </template>

    <template v-else>
      <h1>我的</h1>
      <p class="hint">登录后可发布信息、查看认领与交易记录。</p>
      <router-link class="primary" to="/login">去登录</router-link>
    </template>
  </section>
</template>

<style scoped>
.page {
  padding: var(--space-md);
}

.profile-card {
  display: flex;
  gap: var(--space-md);
  align-items: center;
  padding: var(--space-md);
  background: var(--color-primary);
  color: #fff;
  border-radius: var(--radius-lg);
}

.avatar {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.18);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  font-weight: 600;
}

.profile-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 12px;
  opacity: 0.92;
}

.profile-info strong {
  font-size: 16px;
  opacity: 1;
}

.menu {
  list-style: none;
  margin: var(--space-md) 0 0;
  padding: 0;
  background: var(--color-surface);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
  overflow: hidden;
}

.menu li + li {
  border-top: 1px solid var(--color-border);
}

.menu a {
  display: block;
  padding: 14px var(--space-md);
  color: var(--color-text);
  font-size: 14px;
}

.menu-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.badge {
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: var(--color-danger);
  color: #fff;
  font-size: 11px;
  line-height: 20px;
  text-align: center;
}

.hint {
  margin: var(--space-md) 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.7;
}

.signout {
  width: 100%;
  height: 44px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-danger);
  font-size: 14px;
}

h1 {
  margin: 0 0 var(--space-sm);
  font-size: 18px;
}

.primary {
  display: inline-block;
  margin-top: var(--space-sm);
  padding: 10px 20px;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: #fff;
  font-size: 14px;
}
</style>
