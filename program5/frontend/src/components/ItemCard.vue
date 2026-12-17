<script setup lang="ts">
import { computed } from 'vue'

import { ITEM_STATUS_LABEL, ITEM_TYPE_LABEL, type ItemSummary } from '@/api/item'
import { formatPrice, formatTime } from '@/utils/format'

const props = defineProps<{ item: ItemSummary; keyword?: string }>()

/** FR-03-01：检索结果高亮命中词（纯文本转义后再切分，避免注入）。 */
const titleParts = computed<{ text: string; hit: boolean }[]>(() => {
  const raw = props.keyword?.trim()
  if (!raw) return [{ text: props.item.title, hit: false }]
  const pattern = raw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return props.item.title
    .split(new RegExp(`(${pattern})`, 'gi'))
    .filter((part) => part !== '')
    .map((part) => ({ text: part, hit: part.toLowerCase() === raw.toLowerCase() }))
})

const statusTone = computed<string>(() => {
  const status = props.item.status
  if (['PUBLISHED', 'ON_SALE', 'CLAIMING', 'TO_HANDOVER', 'RESERVED'].includes(status)) return 'active'
  if (['SOLD', 'RETURNED'].includes(status)) return 'done'
  return 'default'
})
</script>

<template>
  <router-link :to="`/items/${item.id}`" class="item-card">
    <div class="thumb">
      <img v-if="item.cover_url" :src="item.cover_url" :alt="item.title" loading="lazy" />
      <span v-else>暂无图片</span>
    </div>
    <div class="body">
      <div class="row">
        <strong>
          <template v-for="(part, index) in titleParts" :key="index">
            <mark v-if="part.hit">{{ part.text }}</mark>
            <template v-else>{{ part.text }}</template>
          </template>
        </strong>
        <span class="status" :class="statusTone">{{ ITEM_STATUS_LABEL[item.status] }}</span>
      </div>
      <p class="meta">
        {{ ITEM_TYPE_LABEL[item.type] }} · {{ item.category.name ?? '未分类' }} · {{ item.campus.name ?? '校区未知' }}
      </p>
      <p class="meta">{{ item.location_text }} · {{ formatTime(item.published_at ?? item.created_at) }}</p>
      <p v-if="item.price" class="price">
        {{ formatPrice(item.price) }}
        <span v-if="item.original_price" class="origin">原价 {{ formatPrice(item.original_price) }}</span>
      </p>
      <p class="meta sub">浏览 {{ item.view_count }}</p>
    </div>
  </router-link>
</template>

<style scoped>
.item-card {
  display: flex;
  gap: var(--space-md);
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  color: var(--color-text);
}

.thumb {
  width: 88px;
  height: 88px;
  flex: 0 0 auto;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-bg);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  font-size: 11px;
}

.thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.row strong {
  flex: 1;
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

mark {
  background: rgba(227, 115, 24, 0.18);
  color: var(--color-warning);
  border-radius: var(--radius-sm);
  padding: 0 1px;
}

.status {
  flex: 0 0 auto;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--color-bg);
  color: var(--color-text-secondary);
  font-size: 11px;
}

.status.active {
  background: rgba(43, 164, 113, 0.14);
  color: var(--color-success);
}

.status.done {
  background: var(--color-primary-soft);
  color: var(--color-primary);
}

.meta {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.price {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-danger);
}

.origin {
  margin-left: var(--space-sm);
  font-size: 11px;
  font-weight: 400;
  color: var(--color-text-secondary);
  text-decoration: line-through;
}

.sub {
  font-size: 11px;
}
</style>
