<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { ApiError } from '@/api/client'
import { adminApi, type DictEntry, type DictType } from '@/api/admin'

const tabs: { key: DictType; label: string }[] = [
  { key: 'categories', label: '分类' },
  { key: 'campuses', label: '校区' },
  { key: 'reasons', label: '违规原因模板' },
  { key: 'sensitive', label: '敏感词' },
]

const active = ref<DictType>('categories')
const items = ref<DictEntry[]>([])
const loading = ref(false)
const errorMessage = ref('')

const dialogVisible = ref(false)
const editing = ref<DictEntry | null>(null)
const form = ref({ name: '', sort_order: 0, scope: 'both', level: 'MEDIUM' })
const submitting = ref(false)

async function load(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminApi.dict(active.value)
    items.value = result.items
  } catch (error) {
    errorMessage.value = error instanceof ApiError ? error.message : '字典加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})

function switchTab(key: DictType): void {
  active.value = key
  void load()
}

function openCreate(): void {
  editing.value = null
  form.value = { name: '', sort_order: items.value.length + 1, scope: 'both', level: 'MEDIUM' }
  dialogVisible.value = true
}

function openEdit(row: DictEntry): void {
  editing.value = row
  form.value = {
    name: row.name,
    sort_order: row.sort_order,
    scope: row.scope ?? 'both',
    level: row.level ?? 'MEDIUM',
  }
  dialogVisible.value = true
}

async function submit(): Promise<void> {
  if (!form.value.name.trim()) {
    ElMessage.warning('名称不能为空')
    return
  }
  submitting.value = true
  try {
    const payload: { name: string; sort_order: number; scope?: string; level?: string } = {
      name: form.value.name.trim(),
      sort_order: form.value.sort_order,
    }
    if (active.value === 'categories') payload.scope = form.value.scope
    if (active.value === 'sensitive') payload.level = form.value.level
    if (editing.value) {
      await adminApi.updateDict(active.value, editing.value.id, payload)
      ElMessage.success('已保存')
    } else {
      await adminApi.createDict(active.value, payload)
      ElMessage.success('已新增')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '保存失败')
  } finally {
    submitting.value = false
  }
}

async function toggle(row: DictEntry): Promise<void> {
  try {
    await adminApi.updateDict(active.value, row.id, { is_active: !row.is_active })
    ElMessage.success(row.is_active ? '已停用' : '已启用')
    await load()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '操作失败')
  }
}

async function remove(row: DictEntry): Promise<void> {
  try {
    await ElMessageBox.confirm(
      row.ref_count
        ? `「${row.name}」已被 ${row.ref_count} 条数据引用，只能停用。是否停用？`
        : `确认删除「${row.name}」？`,
      '删除字典项',
      { type: 'warning', confirmButtonText: '确认', cancelButtonText: '取消' },
    )
    await adminApi.deleteDict(active.value, row.id)
    ElMessage.success('已停用')
    await load()
  } catch (error) {
    if (error instanceof ApiError) ElMessage.error(error.message)
  }
}

function changeTab(name: string | number): void {
  switchTab(name as DictType)
}
</script>

<template>
  <section class="admin-page">
    <header class="page-head">
      <div>
        <h1>字典管理</h1>
        <p class="sub">分类与校区有引用时只能停用；敏感词分级中 HIGH 会被直接拦截。</p>
      </div>
      <el-button type="primary" @click="openCreate">新增{{ tabs.find((tab) => tab.key === active)?.label }}</el-button>
    </header>

    <el-tabs :model-value="active" @tab-change="changeTab">
      <el-tab-pane v-for="tab in tabs" :key="tab.key" :label="tab.label" :name="tab.key" />
    </el-tabs>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <el-table v-loading="loading" :data="items" size="small" row-key="id">
      <el-table-column prop="name" label="名称" min-width="180" />
      <el-table-column v-if="active === 'categories'" prop="scope" label="适用范围" width="110" />
      <el-table-column v-if="active === 'sensitive'" prop="level" label="分级" width="100" />
      <el-table-column prop="sort_order" label="排序" width="90" />
      <el-table-column label="引用数" width="100">
        <template #default="{ row }">{{ row.ref_count }}</template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'" size="small">{{ row.is_active ? '启用' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" :type="row.is_active ? 'warning' : 'success'" plain @click="toggle(row)">
            {{ row.is_active ? '停用' : '启用' }}
          </el-button>
          <el-button size="small" type="danger" plain @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <p class="empty">暂无字典项，点击右上角新增。</p>
      </template>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑字典项' : '新增字典项'" width="420px">
      <el-form label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="form.name" maxlength="32" placeholder="名称" />
        </el-form-item>
        <el-form-item v-if="active === 'categories'" label="适用范围">
          <el-select v-model="form.scope" style="width: 100%">
            <el-option label="通用" value="both" />
            <el-option label="失物招领" value="lost" />
            <el-option label="二手交易" value="trade" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="active === 'sensitive'" label="分级">
          <el-select v-model="form.level" style="width: 100%">
            <el-option label="高危（直接拦截）" value="HIGH" />
            <el-option label="中危（转人工）" value="MEDIUM" />
            <el-option label="低危（记录）" value="LOW" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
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
</style>
