<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { ApiError } from '@/api/client'
import {
  REPORT_ACTION_LABEL,
  adminApi,
  type AdminReport,
  type ReportHandleAction,
} from '@/api/admin'
import { REPORT_REASON_LABEL, REPORT_STATUS_LABEL, type ReportReasonType, type ReportStatus } from '@/api/report'
import { formatTime } from '@/utils/format'

const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: 'PENDING', label: '待受理' },
  { value: 'PROCESSING', label: '处理中' },
  { value: 'RESOLVED', label: '已处置' },
  { value: 'REJECTED', label: '已驳回' },
]

const statusFilter = ref('PENDING')
const targetType = ref('')
const items = ref<AdminReport[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const errorMessage = ref('')

const handleVisible = ref(false)
const target = ref<AdminReport | null>(null)
const action = ref<ReportHandleAction>('REMOVE')
const note = ref('')
const days = ref(7)
const submitting = ref(false)

async function load(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminApi.reports({
      status: statusFilter.value || undefined,
      target_type: targetType.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = result.items
    total.value = result.total
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '工单加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})

async function accept(row: AdminReport): Promise<void> {
  try {
    await adminApi.acceptReport(row.id)
    ElMessage.success('已受理，状态转为处理中')
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '受理失败')
  }
}

function openHandle(row: AdminReport): void {
  target.value = row
  action.value = 'REMOVE'
  note.value = ''
  days.value = 7
  handleVisible.value = true
}

async function submitHandle(): Promise<void> {
  if (!target.value) return
  if (!note.value.trim()) {
    ElMessage.warning('处置结论说明必填')
    return
  }
  submitting.value = true
  try {
    await adminApi.handleReport(target.value.id, action.value, note.value.trim(), days.value)
    ElMessage.success('处置完成，已通知举报人与被处置方')
    handleVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '处置失败')
  } finally {
    submitting.value = false
  }
}

function statusTag(status: ReportStatus): 'warning' | 'primary' | 'success' | 'info' {
  if (status === 'PENDING') return 'warning'
  if (status === 'PROCESSING') return 'primary'
  if (status === 'RESOLVED') return 'success'
  return 'info'
}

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
        <h1>举报工单</h1>
        <p class="sub">受理后转为处理中；处置动作与结论必须留痕，双方都会收到通知。</p>
      </div>
      <span class="total">共 {{ total }} 条</span>
    </header>

    <div class="filters">
      <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 140px" @change="search">
        <el-option v-for="option in STATUS_OPTIONS" :key="option.value" :label="option.label" :value="option.value" />
      </el-select>
      <el-select v-model="targetType" placeholder="全部对象" clearable style="width: 130px" @change="search">
        <el-option label="信息" value="ITEM" />
        <el-option label="用户" value="USER" />
      </el-select>
      <el-button type="primary" :loading="loading" @click="search">刷新</el-button>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <el-table v-loading="loading" :data="items" size="small" row-key="id">
      <el-table-column type="expand">
        <template #default="{ row }">
          <div class="expand">
            <p class="hint">举报说明：{{ row.description }}</p>
            <p class="hint">被举报对象：{{ row.target_title }}（#{{ row.target_id }}） · 历史举报 {{ row.target_report_count }} 次</p>
            <p class="hint">举报人：{{ row.reporter?.nickname ?? '—' }} {{ row.reporter?.college ?? '' }}</p>
            <div v-if="row.evidence_images.length" class="images">
              <img v-for="url in row.evidence_images" :key="url" :src="url" alt="举报证据" />
            </div>
            <p class="hint">提交时间：{{ formatTime(row.created_at) }} · 受理时间：{{ formatTime(row.handled_at) }}</p>
            <p v-if="row.note" class="note">处置说明：{{ row.note }}（{{ row.action_taken }}）</p>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="report_no" label="工单号" width="160" />
      <el-table-column label="对象" min-width="200">
        <template #default="{ row }">
          {{ row.target_type === 'ITEM' ? '信息' : '用户' }}：{{ row.target_title }}
        </template>
      </el-table-column>
      <el-table-column label="原因" width="110">
        <template #default="{ row }">{{ REPORT_REASON_LABEL[row.reason_type as ReportReasonType] }}</template>
      </el-table-column>
      <el-table-column label="举报人" width="120">
        <template #default="{ row }">{{ row.reporter?.nickname ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="提交时间" width="170">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusTag(row.status as ReportStatus)" size="small">
            {{ REPORT_STATUS_LABEL[row.status as ReportStatus] }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="170" fixed="right">
        <template #default="{ row }">
          <el-button v-if="row.status === 'PENDING'" size="small" @click="accept(row)">受理</el-button>
          <el-button
            v-if="row.status === 'PENDING' || row.status === 'PROCESSING'"
            size="small"
            type="danger"
            plain
            @click="openHandle(row)"
          >
            处置
          </el-button>
          <span v-if="row.status !== 'PENDING' && row.status !== 'PROCESSING'" class="hint">已完结</span>
        </template>
      </el-table-column>
      <template #empty>
        <p class="empty">暂无待处理举报。</p>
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

    <el-dialog v-model="handleVisible" title="处置工单" width="480px">
      <p class="dialog-tip">处置动作与结论说明均必填；下架仅置为违规下架，原始数据保留可追溯。</p>
      <el-form label-width="90px">
        <el-form-item label="处置动作">
          <el-select v-model="action" style="width: 100%">
            <el-option
              v-for="(label, value) in REPORT_ACTION_LABEL"
              :key="value"
              :label="label"
              :value="value"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="action === 'LIMIT' || action === 'BAN'" label="期限（天）">
          <el-input-number v-model="days" :min="1" :max="365" />
        </el-form-item>
        <el-form-item label="结论说明">
          <el-input v-model="note" type="textarea" :rows="4" maxlength="200" show-word-limit placeholder="说明核实结论与处置依据" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="handleVisible = false">取消</el-button>
        <el-button type="danger" :loading="submitting" @click="submitHandle">确认处置</el-button>
      </template>
    </el-dialog>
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
}

.expand {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--space-sm);
}

.hint {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.note {
  margin: 0;
  font-size: 12px;
  color: var(--color-danger);
}

.images {
  display: flex;
  gap: var(--space-sm);
}

.images img {
  width: 110px;
  height: 82px;
  object-fit: cover;
  border-radius: var(--radius-md);
}

.empty {
  padding: var(--space-lg);
  text-align: center;
  color: var(--color-text-secondary);
}

.dialog-tip {
  margin: 0 0 var(--space-sm);
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.7;
}

.error {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}
</style>
