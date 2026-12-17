<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { ApiError } from '@/api/client'
import { adminApi, type AuditRow } from '@/api/admin'
import { formatTime } from '@/utils/format'

const operatorId = ref<number | undefined>(undefined)
const range = ref<[Date, Date] | null>(null)
const items = ref<AuditRow[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const errorMessage = ref('')

async function load(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminApi.auditLogs({
      operator_id: operatorId.value,
      from: range.value ? range.value[0].toISOString() : undefined,
      to: range.value ? new Date(range.value[1].getTime() + 86400000).toISOString() : undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = result.items
    total.value = result.total
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '审计日志加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})

function search(): void {
  page.value = 1
  void load()
}

function changePage(value: number): void {
  page.value = value
  void load()
}
</script>

<template>
  <section class="admin-page">
    <header class="page-head">
      <div>
        <h1>审计日志</h1>
        <p class="sub">审核、处置、封禁与字典变更全部留痕；日志只读，不可编辑或删除。</p>
      </div>
      <span class="total">共 {{ total }} 条</span>
    </header>

    <div class="filters">
      <el-input-number v-model="operatorId" :min="1" placeholder="操作人 ID" :controls="false" style="width: 150px" />
      <el-date-picker
        v-model="range"
        type="daterange"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
      />
      <el-button type="primary" :loading="loading" @click="search">查询</el-button>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <el-table v-loading="loading" :data="items" size="small" row-key="id">
      <el-table-column label="时间" width="170">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作人" width="140">
        <template #default="{ row }">{{ row.operator_name ?? `#${row.operator_id}` }}</template>
      </el-table-column>
      <el-table-column prop="action" label="动作" width="180" />
      <el-table-column label="对象" width="150">
        <template #default="{ row }">
          {{ row.target_type ?? '—' }}<template v-if="row.target_id"> #{{ row.target_id }}</template>
        </template>
      </el-table-column>
      <el-table-column label="变更前" min-width="180">
        <template #default="{ row }"><code>{{ row.before ? JSON.stringify(row.before) : '—' }}</code></template>
      </el-table-column>
      <el-table-column label="变更后" min-width="180">
        <template #default="{ row }"><code>{{ row.after ? JSON.stringify(row.after) : '—' }}</code></template>
      </el-table-column>
      <template #empty>
        <p class="empty">暂无审计日志。</p>
      </template>
    </el-table>

    <el-pagination
      v-if="total > pageSize"
      layout="prev, pager, next"
      :total="total"
      :page-size="pageSize"
      :current-page="page"
      @current-change="changePage"
    />
  </section>
</template>

<style scoped>
.admin-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
}

.page-head h1 {
  margin: 0;
  font-size: 20px;
}

.sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.total {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.filters {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
}

.empty {
  padding: var(--space-lg);
  text-align: center;
  color: var(--color-text-secondary);
}

code {
  font-size: 11px;
  color: var(--color-text-secondary);
  word-break: break-all;
}

.error {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}
</style>
