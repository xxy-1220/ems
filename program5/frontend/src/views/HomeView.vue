<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import type { ItemSummary } from '@/api/item'
import { searchApi } from '@/api/search'
import ItemCard from '@/components/ItemCard.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const entries = [
  { label: '我丢了', desc: '登记丢失信息，等待失主或拾得者联系', to: '/publish?type=LOST' },
  { label: '我捡到了', desc: '登记招领信息，可设置认领验证问题', to: '/publish?type=FOUND' },
  { label: '卖闲置', desc: '发布二手好物，线下验货当面成交', to: '/publish?type=SALE' },
  { label: '失物招领', desc: '查看公示中的失物与招领信息', to: '/lost' },
  { label: '二手交易', desc: '查看在售商品与出价情况', to: '/trade' },
]

const keyword = ref('')
const latest = ref<ItemSummary[]>([])
const loading = ref(false)
const errorMessage = ref('')

function submit(): void {
  const value = keyword.value.trim()
  void router.push(value ? { path: '/search', query: { q: value } } : '/search')
}

async function loadLatest(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    // PG-02：首页取最新 5 条公开信息
    const result = await searchApi.items({ sort: 'latest', page: 1, page_size: 5 })
    latest.value = result.items
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '加载失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadLatest()
})
</script>

<template>
  <section class="page">
    <header class="page-header">
      <div class="header-row">
        <h1>校园失物招领与二手交易</h1>
        <router-link v-if="auth.isLoggedIn" class="bell" to="/notifications">消息中心</router-link>
      </div>
      <p>发布 → 审核 → 认领或出价 → 交接留痕，全流程可追溯</p>
      <form class="search" @submit.prevent="submit">
        <input v-model="keyword" type="search" placeholder="搜物品、地点，如：耳机 东校区" maxlength="50" />
        <button type="submit">搜索</button>
      </form>
    </header>

    <div class="card-grid">
      <router-link v-for="entry in entries" :key="entry.to" :to="entry.to" class="card">
        <strong>{{ entry.label }}</strong>
        <span>{{ entry.desc }}</span>
      </router-link>
    </div>

    <section class="latest">
      <div class="latest-head">
        <h2>最新发布</h2>
        <router-link to="/search">查看全部</router-link>
      </div>
      <p v-if="errorMessage" class="error">
        {{ errorMessage }}
        <button type="button" class="retry" @click="loadLatest">重试</button>
      </p>
      <ul v-if="latest.length" class="latest-list">
        <li v-for="item in latest" :key="item.id">
          <ItemCard :item="item" />
        </li>
      </ul>
      <p v-else-if="!loading && !errorMessage" class="empty">
        还没有公开的信息，
        <router-link to="/publish">发布第一条</router-link>
      </p>
      <p v-if="loading" class="tip">加载中…</p>
    </section>
  </section>
</template>

<style scoped>
.page {
  padding: var(--space-md);
}

.page-header {
  padding: var(--space-lg) var(--space-md);
  background: var(--color-primary);
  color: #fff;
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.page-header h1 {
  margin: 0 0 var(--space-sm);
  font-size: 18px;
}

.header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
}

.header-row h1 {
  margin: 0;
}

.bell {
  flex: 0 0 auto;
  padding: 5px 12px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.18);
  color: #fff;
  font-size: 12px;
}

.page-header p {
  margin: 0;
  font-size: 12px;
  opacity: 0.85;
}

.search {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  margin-top: var(--space-md);
  padding: 4px 4px 4px 12px;
  background: var(--color-surface);
  border-radius: 999px;
}

.search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-size: 13px;
  color: var(--color-text);
}

.search button {
  border: none;
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--color-primary-light);
  color: #fff;
  font-size: 13px;
}

.card-grid {
  display: grid;
  gap: var(--space-md);
  margin-top: var(--space-md);
}

.card {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
  color: var(--color-text);
}

.card span {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.latest {
  margin-top: var(--space-lg);
}

.latest-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: var(--space-sm);
}

.latest-head h2 {
  margin: 0;
  font-size: 16px;
}

.latest-head a {
  font-size: 12px;
}

.latest-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.error {
  margin: 0 0 var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.retry {
  margin-left: var(--space-sm);
  border: none;
  background: transparent;
  color: var(--color-primary);
  font-size: 13px;
  text-decoration: underline;
}

.empty {
  margin: 0;
  padding: var(--space-lg) var(--space-md);
  text-align: center;
  font-size: 13px;
  color: var(--color-text-secondary);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
}

.tip {
  margin: var(--space-md) 0;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
}
</style>
