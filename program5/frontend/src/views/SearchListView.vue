<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import ItemSearchPanel from '@/components/ItemSearchPanel.vue'

const route = useRoute()

/** 首页搜索框带 q 跳转，这里只负责把关键词透传给检索面板（PG-03）。 */
const keyword = computed(() => (typeof route.query.q === 'string' ? route.query.q : ''))
</script>

<template>
  <ItemSearchPanel :initial-keyword="keyword" heading="检索结果" show-back />
</template>
