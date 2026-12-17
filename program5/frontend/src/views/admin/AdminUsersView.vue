<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { ApiError } from '@/api/client'
import { adminApi, type AdminUser, type AdminUserDetail } from '@/api/admin'
import { formatTime } from '@/utils/format'

const keyword = ref('')
const statusFilter = ref('')
const sort = ref('')
const items = ref<AdminUser[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const errorMessage = ref('')

const banVisible = ref(false)
const banTarget = ref<AdminUser | null>(null)
const banReason = ref('')
const banUntil = ref<Date | null>(null)
const submitting = ref(false)

const detailVisible = ref(false)
const detail = ref<AdminUserDetail | null>(null)

const STATUS_LABEL: Record<string, string> = { ACTIVE: '正常', LIMITED: '受限', BANNED: '封禁' }

async function load(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminApi.users({
      keyword: keyword.value.trim() || undefined,
      status: statusFilter.value || undefined,
      sort: sort.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = result.items
    total.value = result.total
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '用户列表加载失败'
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

function openBan(row: AdminUser): void {
  banTarget.value = row
  banReason.value = ''
  banUntil.value = new Date(Date.now() + 30 * 86400000)
  banVisible.value = true
}

async function submitBan(): Promise<void> {
  if (!banTarget.value) return
  if (!banReason.value.trim()) {
    ElMessage.warning('封禁必须填写理由')
    return
  }
  if (!banUntil.value) {
    ElMessage.warning('请选择封禁期限')
    return
  }
  submitting.value = true
  try {
    await adminApi.banUser(banTarget.value.id, banReason.value.trim(), banUntil.value.toISOString())
    ElMessage.success('已封禁并通知用户')
    banVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '封禁失败')
  } finally {
    submitting.value = false
  }
}

async function unban(row: AdminUser): Promise<void> {
  try {
    const result = await ElMessageBox.prompt('请填写解封理由（会记入审计日志）', '解封账号', {
      confirmButtonText: '确认解封',
      cancelButtonText: '取消',
      inputPattern: /\S+/,
      inputErrorMessage: '解封理由必填',
    })
    await adminApi.unbanUser(row.id, result.value)
    ElMessage.success('已解封')
    await load()
  } catch (error) {
    if (error instanceof ApiError) ElMessage.error(error.message)
  }
}

async function resetPassword(row: AdminUser): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认重置「${row.nickname}」的密码？将生成一次性初始密码。`, '重置密码', {
      type: 'warning',
      confirmButtonText: '重置',
      cancelButtonText: '取消',
    })
    const result = await adminApi.resetPassword(row.id)
    await ElMessageBox.alert(`初始密码：${result.initial_password}`, '仅展示一次，请转交用户', {
      confirmButtonText: '我已记录',
    })
  } catch (error) {
    if (error instanceof ApiError) ElMessage.error(error.message)
  }
}

async function openDetail(row: AdminUser): Promise<void> {
  detailVisible.value = true
  detail.value = null
  try {
    detail.value = await adminApi.userDetail(row.id)
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '详情加载失败')
  }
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
        <h1>用户管理</h1>
        <p class="sub">按昵称 / 学号 / 学院检索；封禁需理由与期限，操作全部记入审计日志。</p>
      </div>
      <span class="total">共 {{ total }} 人</span>
    </header>

    <div class="filters">
      <el-input v-model="keyword" placeholder="昵称 / 学号 / 学院" clearable style="width: 220px" @keyup.enter="search" />
      <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 130px" @change="search">
        <el-option label="正常" value="ACTIVE" />
        <el-option label="受限" value="LIMITED" />
        <el-option label="封禁" value="BANNED" />
      </el-select>
      <el-select v-model="sort" placeholder="默认排序" clearable style="width: 150px" @change="search">
        <el-option label="按违规次数" value="violation" />
      </el-select>
      <el-button type="primary" :loading="loading" @click="search">查询</el-button>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <el-table v-loading="loading" :data="items" size="small" row-key="id">
      <el-table-column prop="nickname" label="昵称" width="120" />
      <el-table-column prop="student_no" label="学号" width="130" />
      <el-table-column prop="college" label="学院" min-width="140" />
      <el-table-column prop="violation_count" label="违规" width="70" />
      <el-table-column label="发布 / 成交" width="110">
        <template #default="{ row }">{{ row.publish_count }} / {{ row.trade_count }}</template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'ACTIVE' ? 'success' : row.status === 'BANNED' ? 'danger' : 'warning'" size="small">
            {{ STATUS_LABEL[row.status] }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="注册时间" width="160">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="270" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="openDetail(row)">详情</el-button>
          <el-button v-if="row.status !== 'BANNED'" size="small" type="danger" plain @click="openBan(row)">封禁</el-button>
          <el-button v-else size="small" type="success" plain @click="unban(row)">解封</el-button>
          <el-button size="small" plain @click="resetPassword(row)">重置密码</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <p class="empty">没有符合条件的用户，试试清空条件。</p>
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

    <el-dialog v-model="banVisible" title="封禁账号" width="440px">
      <el-form label-width="90px">
        <el-form-item label="封禁理由">
          <el-input v-model="banReason" type="textarea" :rows="3" maxlength="200" show-word-limit placeholder="说明违规事实" />
        </el-form-item>
        <el-form-item label="解除时间">
          <el-date-picker v-model="banUntil" type="datetime" placeholder="选择解除时间" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="banVisible = false">取消</el-button>
        <el-button type="danger" :loading="submitting" @click="submitBan">确认封禁</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="detailVisible" title="用户详情" width="620px">
      <template v-if="detail">
        <div class="detail-head">
          <strong>{{ detail.nickname }}</strong>
          <span>{{ detail.student_no }} · {{ detail.college }} · {{ detail.campus.name ?? '—' }}</span>
          <span>违规 {{ detail.violation_count }} 次 · 发布 {{ detail.publish_count }} · 成交 {{ detail.trade_count }}</span>
        </div>
        <h3>违规记录</h3>
        <p v-if="!detail.violations.length" class="hint">暂无违规记录。</p>
        <ul v-else class="records">
          <li v-for="row in detail.violations" :key="row.id">
            {{ row.action }} · {{ row.reason ?? '—' }} · {{ formatTime(row.start_at) }}
            <template v-if="row.end_at"> 至 {{ formatTime(row.end_at) }}</template>
          </li>
        </ul>
        <h3>最近发布</h3>
        <p v-if="!detail.recent_items.length" class="hint">暂无发布记录。</p>
        <ul v-else class="records">
          <li v-for="row in detail.recent_items" :key="row.id">
            {{ row.title }} · {{ row.status }} · {{ formatTime(row.created_at) }}
          </li>
        </ul>
      </template>
      <p v-else class="hint">加载中…</p>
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
  flex-wrap: wrap;
}

.empty {
  padding: var(--space-lg);
  text-align: center;
  color: var(--color-text-secondary);
}

.hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.detail-head {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--space-sm);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 12px;
}

.detail-head strong {
  font-size: 15px;
}

h3 {
  margin: var(--space-md) 0 var(--space-xs);
  font-size: 13px;
}

.records {
  margin: 0;
  padding-left: 16px;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.9;
}

.error {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  background: rgba(213, 73, 65, 0.1);
  color: var(--color-danger);
  font-size: 13px;
}
</style>
