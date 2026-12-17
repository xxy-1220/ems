<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { ApiError } from '@/api/client'
import { adminApi, type StatsOverview } from '@/api/admin'
import { metaApi, type DictionaryItem } from '@/api/meta'
import { useAuthStore } from '@/stores/auth'
import { formatPrice, formatTime } from '@/utils/format'

const auth = useAuthStore()

const range = ref<[Date, Date] | null>(null)
const campusId = ref<number | undefined>(undefined)
const campuses = ref<DictionaryItem[]>([])
const overview = ref<StatsOverview | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const exporting = ref<'items' | 'orders' | 'reports' | null>(null)

const fromIso = computed(() => (range.value ? range.value[0].toISOString() : undefined))
const toIso = computed(() => (range.value ? new Date(range.value[1].getTime() + 86400000).toISOString() : undefined))

const maxTrend = computed(() => {
  if (!overview.value) return 1
  return Math.max(1, ...overview.value.trend.map((row) => Math.max(row.publish, row.trade)))
})

function percent(value: number): string {
  return `${(value * 100).toFixed(1)}%`
}

async function load(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    overview.value = await adminApi.stats({ from: fromIso.value, to: toIso.value, campus_id: campusId.value })
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '看板数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const end = new Date()
  const start = new Date(end.getTime() - 29 * 86400000)
  range.value = [start, end]
  try {
    const dictionaries = await metaApi.dictionaries()
    campuses.value = dictionaries.campuses
  } catch {
    campuses.value = []
  }
  await load()
})

async function exportCsv(type: 'items' | 'orders' | 'reports'): Promise<void> {
  exporting.value = type
  try {
    const blob = await adminApi.exportCsv({
      type,
      from: fromIso.value,
      to: toIso.value,
      campus_id: campusId.value,
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${type}-${new Date().toISOString().slice(0, 10)}.csv`
    link.click()
    URL.revokeObjectURL(url)
    ElMessage.success('导出已开始下载，导出行为已记入审计日志')
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '导出失败，请缩小范围后重试')
  } finally {
    exporting.value = null
  }
}
</script>

<template>
  <section class="admin-page">
    <header class="page-head">
      <div>
        <h1>数据看板</h1>
        <p class="sub">核心指标与趋势，支持按校区筛选与明细导出。</p>
      </div>
      <span v-if="overview" class="updated">数据更新至 {{ formatTime(overview.updated_at) }}</span>
    </header>

    <div class="filters">
      <el-date-picker
        v-model="range"
        type="daterange"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        size="default"
        @change="load"
      />
      <el-select v-model="campusId" placeholder="全部校区" clearable style="width: 160px" @change="load">
        <el-option v-for="campus in campuses" :key="campus.id" :label="campus.name" :value="campus.id" />
      </el-select>
      <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <div v-if="overview" class="cards">
      <div class="metric-card">
        <span class="label">发布量</span>
        <strong>{{ overview.cards.publish_count }}</strong>
        <span class="foot">条信息</span>
      </div>
      <div class="metric-card">
        <span class="label">成交量</span>
        <strong>{{ overview.cards.trade_count }}</strong>
        <span class="foot">笔已完成订单</span>
      </div>
      <div class="metric-card">
        <span class="label">成交额</span>
        <strong>{{ formatPrice(overview.cards.trade_amount) }}</strong>
        <span class="foot">按成交价统计</span>
      </div>
      <div class="metric-card">
        <span class="label">失物找回率</span>
        <strong>{{ percent(overview.cards.lost_recovery_rate) }}</strong>
        <span class="foot">已归还 ÷ 发布</span>
      </div>
    </div>

    <div v-if="overview" class="cards secondary">
      <div class="metric-card small">
        <span class="label">认领成功率</span>
        <strong>{{ percent(overview.cards.claim_success_rate) }}</strong>
      </div>
      <div class="metric-card small">
        <span class="label">举报量</span>
        <strong>{{ overview.cards.report_count }}</strong>
      </div>
      <div class="metric-card small">
        <span class="label">平均处理时长</span>
        <strong>{{ overview.cards.avg_handle_hours }} h</strong>
      </div>
    </div>

    <div v-if="overview" class="panel">
      <div class="panel-head">
        <h2>趋势</h2>
        <span class="legend"><i class="dot publish"></i>发布 <i class="dot trade"></i>成交</span>
      </div>
      <div class="trend">
        <div v-for="row in overview.trend" :key="row.date" class="trend-row">
          <span class="date">{{ row.date.slice(5) }}</span>
          <div class="bars">
            <span class="bar publish" :style="{ width: `${(row.publish / maxTrend) * 100}%` }"></span>
            <span class="value">{{ row.publish }}</span>
          </div>
          <div class="bars">
            <span class="bar trade" :style="{ width: `${(row.trade / maxTrend) * 100}%` }"></span>
            <span class="value">{{ row.trade }}</span>
          </div>
        </div>
      </div>
    </div>

    <div v-if="overview" class="panel">
      <div class="panel-head">
        <h2>分校区对比</h2>
      </div>
      <el-table :data="overview.campus_compare" size="small">
        <el-table-column prop="campus_name" label="校区" min-width="140" />
        <el-table-column prop="publish" label="发布量" width="120" />
        <el-table-column prop="trade" label="成交量" width="120" />
      </el-table>
    </div>

    <div v-if="overview" class="panel">
      <div class="panel-head">
        <h2>明细导出</h2>
        <span class="sub">单次上限 5 万行，导出行为记入审计日志</span>
      </div>
      <div class="export-row">
        <template v-if="auth.isSuperAdmin">
          <el-button :loading="exporting === 'items'" @click="exportCsv('items')">导出发布明细</el-button>
          <el-button :loading="exporting === 'orders'" @click="exportCsv('orders')">导出订单明细</el-button>
          <el-button :loading="exporting === 'reports'" @click="exportCsv('reports')">导出举报明细</el-button>
        </template>
        <span v-else class="sub">当前角色无导出权限（仅管理员可导出）</span>
      </div>
      <p class="notes">{{ overview.notes }}</p>
    </div>

    <p v-if="loading && !overview" class="tip">加载中…</p>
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
  gap: var(--space-md);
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

.updated {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.filters {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  flex-wrap: wrap;
}

.cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-md);
}

.cards.secondary {
  grid-template-columns: repeat(3, 1fr);
}

.metric-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.metric-card.small strong {
  font-size: 20px;
}

.metric-card .label {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.metric-card strong {
  font-size: 26px;
  color: var(--color-primary);
}

.metric-card .foot {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.panel {
  padding: var(--space-md);
  background: var(--color-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-sm);
}

.panel-head h2 {
  margin: 0;
  font-size: 15px;
}

.legend {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--color-text-secondary);
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  display: inline-block;
}

.dot.publish {
  background: var(--color-primary);
}

.dot.trade {
  background: var(--color-success);
}

.trend {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 360px;
  overflow-y: auto;
}

.trend-row {
  display: grid;
  grid-template-columns: 52px 1fr 1fr;
  align-items: center;
  gap: var(--space-sm);
}

.trend-row .date {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.bars {
  display: flex;
  align-items: center;
  gap: 6px;
}

.bar {
  height: 10px;
  border-radius: 999px;
  min-width: 2px;
}

.bar.publish {
  background: var(--color-primary);
}

.bar.trade {
  background: var(--color-success);
}

.bars .value {
  font-size: 11px;
  color: var(--color-text-secondary);
}

.export-row {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
}

.notes {
  margin: var(--space-sm) 0 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.error {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.tip {
  color: var(--color-text-secondary);
  font-size: 13px;
}
</style>
