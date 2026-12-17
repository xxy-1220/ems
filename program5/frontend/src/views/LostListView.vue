<script setup lang="ts">
import ItemSearchPanel from '@/components/ItemSearchPanel.vue'
</script>

<template>
  <ItemSearchPanel :locked-types="['LOST', 'FOUND']" heading="失物招领" />
</template>
