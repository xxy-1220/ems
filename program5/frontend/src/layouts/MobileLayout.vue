<script setup lang="ts">
import { useRoute } from 'vue-router'

const route = useRoute()

const tabs = [
  { path: '/home', label: '首页', icon: '⌂' },
  { path: '/lost', label: '失物招领', icon: '⌕' },
  { path: '/trade', label: '二手交易', icon: '⇄' },
  { path: '/mine', label: '我的', icon: '☺' },
]
</script>

<template>
  <div class="mobile-shell">
    <main class="mobile-content">
      <router-view />
    </main>
    <nav class="tabbar">
      <router-link
        v-for="tab in tabs"
        :key="tab.path"
        :to="tab.path"
        class="tabbar-item"
        :class="{ 'is-active': route.path === tab.path }"
      >
        <span class="tabbar-icon">{{ tab.icon }}</span>
        <span class="tabbar-label">{{ tab.label }}</span>
      </router-link>
    </nav>
  </div>
</template>

<style scoped>
.mobile-shell {
  display: flex;
  flex-direction: column;
  min-height: 100%;
  max-width: var(--content-max-width);
  margin: 0 auto;
  background: var(--color-bg);
}

.mobile-content {
  flex: 1;
  padding-bottom: calc(var(--tabbar-height) + var(--space-md));
}

.tabbar {
  position: fixed;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 100%;
  max-width: var(--content-max-width);
  height: var(--tabbar-height);
  display: flex;
  background: var(--color-surface);
  border-top: 1px solid var(--color-border);
}

.tabbar-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  color: var(--color-text-secondary);
  font-size: 11px;
}

.tabbar-item.is-active {
  color: var(--color-primary);
  font-weight: 600;
}

.tabbar-icon {
  font-size: 18px;
  line-height: 1;
}
</style>
