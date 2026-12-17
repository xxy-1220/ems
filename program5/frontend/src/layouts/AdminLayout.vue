<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const auth = useAuthStore()

const navItems = computed(() => {
  const rows = [
    { path: '/admin/stats', label: '数据看板' },
    { path: '/admin/items/pending', label: '待审工作台' },
    { path: '/admin/reports', label: '举报工单' },
  ]
  if (auth.isSuperAdmin) {
    rows.push(
      { path: '/admin/users', label: '用户管理' },
      { path: '/admin/dict', label: '字典管理' },
      { path: '/admin/audit', label: '审计日志' },
    )
  }
  return rows
})

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}
</script>

<template>
  <div class="admin-shell">
    <aside class="admin-sider">
      <div class="admin-brand">校园平台 · 管理后台</div>
      <router-link
        v-for="item in navItems"
        :key="item.path"
        :to="item.path"
        class="admin-nav-item"
        :class="{ 'is-active': isActive(item.path) }"
      >
        {{ item.label }}
      </router-link>
      <router-link to="/home" class="admin-nav-item back">返回用户端</router-link>
    </aside>
    <main class="admin-main">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.admin-shell {
  display: flex;
  min-height: 100%;
  background: var(--color-bg);
}

.admin-sider {
  width: 220px;
  flex-shrink: 0;
  padding: var(--space-md) var(--space-sm);
  background: var(--color-primary);
  color: #fff;
  display: flex;
  flex-direction: column;
}

.admin-brand {
  padding: var(--space-sm) var(--space-sm) var(--space-lg);
  font-size: 14px;
  font-weight: 600;
}

.admin-nav-item {
  display: block;
  padding: 10px var(--space-sm);
  border-radius: var(--radius-sm);
  color: rgba(255, 255, 255, 0.82);
  font-size: 13px;
}

.admin-nav-item.is-active {
  background: rgba(255, 255, 255, 0.14);
  color: #fff;
}

.admin-nav-item.back {
  margin-top: auto;
  color: rgba(255, 255, 255, 0.66);
}

.admin-main {
  flex: 1;
  min-width: 0;
  padding: var(--space-lg);
}
</style>
