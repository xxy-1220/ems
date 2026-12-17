<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { ApiError } from '@/api/client'
import { adminApi, type PendingItem, type PendingResult } from '@/api/admin'
import { ITEM_TYPE_LABEL, type ItemType } from '@/api/item'
import { formatTime } from '@/utils/format'

const REJECT_REASONS: { value: string; label: string }[] = [
  { value: 'FAKE', label: '虚假信息' },
  { value: 'BANNED', label: '违禁物品' },
  { value: 'MISMATCH', label: '描述不符' },
  { value: 'IMAGE', label: '图片违规' },
  { value: 'OTHER', label: '其他' },
]

const stats = ref<PendingResult['stats']>({ pending: 0, today_approved: 0, today_rejected: 0 })
const items = ref<PendingItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const typeFilter = ref<ItemType | ''>('')
const keyword = ref('')
const loading = ref(false)
const errorMessage = ref('')

const rejectVisible = ref(false)
const rejectTarget = ref<PendingItem | null>(null)
const rejectCode = ref('')
const rejectNote = ref('')
const submitting = ref(false)

async function load(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminApi.pendingItems({
      type: typeFilter.value || undefined,
      keyword: keyword.value.trim() || undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = result.items
    total.value = result.total
    stats.value = result.stats
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '待审列表加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})

async function approve(item: PendingItem): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认通过《${item.title}》？通过后立即公开展示。`, '审核通过', {
      confirmButtonText: '通过',
      cancelButtonText: '再检查',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await adminApi.reviewItem(item.id, 'approve')
    ElMessage.success('已通过审核')
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '操作失败')
  }
}

function openReject(item: PendingItem): void {
  rejectTarget.value = item
  rejectCode.value = ''
  rejectNote.value = ''
  rejectVisible.value = true
}

async function submitReject(): Promise<void> {
  if (!rejectTarget.value) return
  if (!rejectCode.value) {
    ElMessage.warning('请选择驳回原因')
    return
  }
  submitting.value = true
  try {
    await adminApi.reviewItem(rejectTarget.value.id, 'reject', rejectCode.value, rejectNote.value.trim() || undefined)
    ElMessage.success('已驳回并通知发布者')
    rejectVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '驳回失败')
  } finally {
    submitting.value = false
  }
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
        <h1>待审工作台</h1>
        <p class="sub">按提交时间排队，逐条确认；驳回必须选择原因。</p>
      </div>
      <div class="stats">
        <span>待审 <strong>{{ stats.pending }}</strong></span>
        <span>今日通过 <strong>{{ stats.today_approved }}</strong></span>
        <span>今日驳回 <strong>{{ stats.today_rejected }}</strong></span>
      </div>
    </header>

    <div class="filters">
      <el-select v-model="typeFilter" placeholder="全部类型" clearable style="width: 140px" @change="search">
        <el-option label="失物" value="LOST" />
        <el-option label="招领" value="FOUND" />
        <el-option label="二手" value="SALE" />
      </el-select>
      <el-input v-model="keyword" placeholder="按标题搜索" clearable style="width: 220px" @keyup.enter="search" />
      <el-button type="primary" :loading="loading" @click="search">查询</el-button>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <el-table v-loading="loading" :data="items" size="small" row-key="id" class="table">
      <el-table-column type="expand">
        <template #default="{ row }">
          <div class="expand">
            <div v-if="row.images.length" class="images">
              <img v-for="image in row.images" :key="image.url" :src="image.url" :alt="row.title" />
            </div>
            <p class="desc">{{ row.description }}</p>
            <p class="hint">地点：{{ row.location_text }} · 发生时间：{{ formatTime(row.happened_at) }}</p>
            <div v-if="row.sensitive_hits.length" class="hits">
              敏感词命中：
              <el-tag
                v-for="hit in row.sensitive_hits"
                :key="hit.word"
                :type="hit.level === 'HIGH' ? 'danger' : 'warning'"
                size="small"
              >
                {{ hit.word }} · {{ hit.level }}
              </el-tag>
            </div>
            <p v-else class="hint">未命中敏感词</p>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="title" label="标题" min-width="200" />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">{{ ITEM_TYPE_LABEL[row.type as ItemType] }}</template>
      </el-table-column>
      <el-table-column label="提交时间" width="170">
        <template #default="{ row }">{{ formatTime(row.submitted_at) }}</template>
      </el-table-column>
      <el-table-column label="发布者" width="160">
        <template #default="{ row }">
          <span v-if="row.publisher">{{ row.publisher.nickname }}（违规 {{ row.publisher.violation_count }}）</span>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column label="敏感词" width="90">
        <template #default="{ row }">
          <el-tag v-if="row.sensitive_hits.length" type="danger" size="small">命中</el-tag>
          <span v-else class="hint">无</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="170" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="success" @click="approve(row)">通过</el-button>
          <el-button size="small" type="danger" plain @click="openReject(row)">驳回</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <p class="empty">今日待审已清空。</p>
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

    <el-dialog v-model="rejectVisible" title="驳回原因" width="420px">
      <p class="dialog-tip">驳回原因必选，补充说明会随通知发送给发布者。</p>
      <el-radio-group v-model="rejectCode" class="reasons">
        <el-radio v-for="reason in REJECT_REASONS" :key="reason.value" :value="reason.value">
          {{ reason.label }}
        </el-radio>
      </el-radio-group>
      <el-input
        v-model="rejectNote"
        type="textarea"
        :rows="3"
        maxlength="200"
        show-word-limit
        placeholder="补充说明（选填）"
      />
      <template #footer>
        <el-button @click="rejectVisible = false">取消</el-button>
        <el-button type="danger" :loading="submitting" @click="submitReject">确认驳回</el-button>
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

.stats {
  display: flex;
  gap: var(--space-md);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.stats strong {
  color: var(--color-primary);
  font-size: 18px;
}

.filters {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.table {
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.expand {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  padding: var(--space-sm);
}

.images {
  display: flex;
  gap: var(--space-sm);
}

.images img {
  width: 120px;
  height: 90px;
  object-fit: cover;
  border-radius: var(--radius-md);
}

.desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
}

.hint {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.hits {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.empty {
  padding: var(--space-lg);
  text-align: center;
  color: var(--color-text-secondary);
}

.error {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}

.dialog-tip {
  margin: 0 0 var(--space-sm);
  font-size: 12px;
  color: var(--color-text-secondary);
}

.reasons {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: var(--space-sm);
}
</style>
