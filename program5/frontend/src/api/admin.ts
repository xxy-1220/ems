import { download, http } from './client'
import type { ItemImage, ItemSummary, ItemType } from './item'
import type { ReportReasonType, ReportStatus } from './report'

export interface SensitiveHit {
  word: string
  level: 'HIGH' | 'MEDIUM' | 'LOW'
}

export interface PendingItem extends ItemSummary {
  description: string
  happened_at: string | null
  submitted_at: string | null
  images: ItemImage[]
  publisher: { id: number; nickname: string; college: string; violation_count: number } | null
  sensitive_hits: SensitiveHit[]
}

export interface PendingResult {
  items: PendingItem[]
  total: number
  page: number
  page_size: number
  stats: { pending: number; today_approved: number; today_rejected: number }
}

export interface AdminUser {
  id: number
  student_no: string
  nickname: string
  college: string
  grade: string
  campus: { id: number; name: string | null }
  phone_masked: string
  violation_count: number
  status: 'ACTIVE' | 'LIMITED' | 'BANNED'
  role: 'USER' | 'AUDITOR' | 'ADMIN'
  limited_until: string | null
  banned_until: string | null
  last_login_at: string | null
  created_at: string | null
  publish_count: number
  trade_count: number
}

export interface AdminUserList {
  items: AdminUser[]
  total: number
  page: number
  page_size: number
}

export interface AdminUserDetail extends AdminUser {
  violations: {
    id: number
    type: string
    action: string
    reason: string | null
    start_at: string | null
    end_at: string | null
  }[]
  recent_items: ItemSummary[]
}

export interface AdminReport {
  id: number
  report_no: string
  target_type: 'ITEM' | 'USER'
  target_id: number
  target_title: string
  target_report_count: number
  reporter_id: number
  reporter: { id: number; nickname: string; college: string } | null
  reason_type: ReportReasonType
  reason_label: string
  status: ReportStatus
  description: string
  evidence_images: string[]
  action_taken: string | null
  note: string | null
  created_at: string | null
  handled_at: string | null
  handled_by: number | null
}

export interface AdminReportList {
  items: AdminReport[]
  total: number
  page: number
  page_size: number
}

export interface DictEntry {
  id: number
  name: string
  parent_id: number | null
  sort_order: number
  is_active: boolean
  level: string | null
  scope: string | null
  ref_count: number
}

export interface DictList {
  type: string
  label: string
  items: DictEntry[]
}

export interface AuditRow {
  id: number
  operator_id: number
  operator_name: string | null
  action: string
  target_type: string | null
  target_id: number | null
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  created_at: string | null
}

export interface AuditList {
  items: AuditRow[]
  total: number
  page: number
  page_size: number
}

export interface StatsOverview {
  range: { from: string | null; to: string | null }
  cards: {
    publish_count: number
    trade_count: number
    trade_amount: string
    lost_recovery_rate: number
    claim_success_rate: number
    report_count: number
    avg_handle_hours: number
  }
  trend: { date: string; publish: number; trade: number }[]
  campus_compare: { campus_id: number; campus_name: string; publish: number; trade: number }[]
  updated_at: string | null
  notes: string
}

export type DictType = 'categories' | 'campuses' | 'reasons' | 'sensitive'
export type ReportHandleAction = 'DISMISS' | 'REMOVE' | 'WARN' | 'LIMIT' | 'BAN'

export const REPORT_ACTION_LABEL: Record<ReportHandleAction, string> = {
  DISMISS: '驳回举报',
  REMOVE: '下架内容',
  WARN: '警告',
  LIMIT: '限制发布或交易',
  BAN: '封禁',
}

export const adminApi = {
  dashboard: () =>
    http.get<{
      pending_items: number
      pending_reports: number
      today_users: number
      categories: number
      campuses: number
    }>('/admin/dashboard'),
  pendingItems: (query: { type?: ItemType; keyword?: string; page?: number; page_size?: number } = {}) =>
    http.get<PendingResult>('/admin/items/pending', { ...query }),
  reviewItem: (itemId: number, action: 'approve' | 'reject', reasonCode?: string, note?: string) =>
    http.post<{ id: number; status: string }>(`/admin/items/${itemId}/review`, {
      action,
      reason_code: reasonCode ?? null,
      note: note ?? null,
    }),
  users: (query: { keyword?: string; status?: string; sort?: string; page?: number; page_size?: number } = {}) =>
    http.get<AdminUserList>('/admin/users', { ...query }),
  userDetail: (userId: number) => http.get<AdminUserDetail>(`/admin/users/${userId}`),
  banUser: (userId: number, reason: string, until: string) =>
    http.post<{ id: number; status: string }>(`/admin/users/${userId}/ban`, { reason, until }),
  unbanUser: (userId: number, reason: string) =>
    http.post<{ id: number; status: string }>(`/admin/users/${userId}/unban`, { reason }),
  resetPassword: (userId: number) =>
    http.post<{ id: number; initial_password: string }>(`/admin/users/${userId}/reset-password`),
  reports: (query: { status?: string; target_type?: string; page?: number; page_size?: number } = {}) =>
    http.get<AdminReportList>('/admin/reports', { ...query }),
  acceptReport: (reportId: number) =>
    http.post<{ id: number; status: string }>(`/admin/reports/${reportId}/accept`),
  handleReport: (reportId: number, actionTaken: ReportHandleAction, note: string, days?: number) =>
    http.post<{ id: number; status: string }>(`/admin/reports/${reportId}/handle`, {
      action_taken: actionTaken,
      note,
      days: days ?? null,
    }),
  dict: (type: DictType) => http.get<DictList>(`/admin/dict/${type}`),
  createDict: (type: DictType, payload: { name: string; sort_order?: number; level?: string; scope?: string }) =>
    http.post<DictEntry>(`/admin/dict/${type}`, payload),
  updateDict: (
    type: DictType,
    id: number,
    payload: { name?: string; sort_order?: number; is_active?: boolean; level?: string },
  ) => http.patch<DictEntry>(`/admin/dict/${type}/${id}`, payload),
  deleteDict: (type: DictType, id: number) => http.delete<{ id: number; is_active: boolean }>(`/admin/dict/${type}/${id}`),
  auditLogs: (query: { operator_id?: number; from?: string; to?: string; page?: number; page_size?: number } = {}) =>
    http.get<AuditList>('/admin/audit-logs', { ...query }),
  stats: (query: { from?: string; to?: string; campus_id?: number } = {}) =>
    http.get<StatsOverview>('/admin/stats/overview', { ...query }),
  exportCsv: (query: { type: 'items' | 'orders' | 'reports'; from?: string; to?: string; campus_id?: number }) =>
    download('/admin/stats/export', { ...query }),
}
