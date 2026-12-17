<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { favoriteApi } from '@/api/favorite'
import type { ItemSummary } from '@/api/item'
import ItemCard from '@/components/ItemCard.vue'

const router = useRouter()

const items = ref<ItemSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const errorMessage = ref('')

async function load(reset: boolean): Promise<void> {
  if (reset) {
    page.value = 1
    items.value = []
  }
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await favoriteApi.mine({ page: page.value, page_size: pageSize })
    items.value = reset ? result.items : [...items.value, ...result.items]
    total.value = result.total
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '收藏加载失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load(true)
})

function loadMore(): void {
  page.value += 1
  void load(false)
}
</script>

<template>
  <section class="page">
    <header class="head">
      <button class="back" type="button" @click="router.back()">‹ 返回</button>
      <h1>我的收藏</h1>
      <span class="count">{{ total }} 条</span>
    </header>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>
    <p v-if="!loading && !items.length" class="empty">暂无收藏，在详情页点击「收藏」即可保存感兴趣的信息。</p>

    <div class="list">
      <ItemCard v-for="item in items" :key="item.id" :item="item" />
    </div>

    <button v-if="items.length < total" type="button" class="more" :disabled="loading" @click="loadMore">
      {{ loading ? '加载中…' : '加载更多' }}
    </button>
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
  flex: 1;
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

.count {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.list {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.empty {
  padding: var(--space-xl) var(--space-md);
  text-align: center;
  color: var(--color-text-secondary);
  font-size: 13px;
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  line-height: 1.7;
}

.error {
  margin: 0 0 var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.more {
  width: 100%;
  height: 42px;
  margin-top: var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 14px;
}
</style>
