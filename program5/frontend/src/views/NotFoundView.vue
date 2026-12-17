<script setup lang="ts">
</script>

<template>
  <section class="page">
    <h1>页面不存在</h1>
    <p class="hint">你访问的页面已被移动或删除。</p>
    <router-link to="/home">返回首页</router-link>
  </section>
</template>

<style scoped>
.page {
  padding: var(--space-xl) var(--space-md);
  text-align: center;
}

h1 {
  margin: 0 0 var(--space-sm);
  font-size: 18px;
}

.hint {
  margin: 0 0 var(--space-md);
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
