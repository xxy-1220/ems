import { http } from './client'

export type ReportTargetType = 'ITEM' | 'USER'
export type ReportReasonType = 'FAKE' | 'BANNED_GOODS' | 'FRAUD' | 'HARASS' | 'INFRINGE' | 'OTHER'
export type ReportStatus = 'PENDING' | 'PROCESSING' | 'RESOLVED' | 'REJECTED' | 'APPEALING' | 'REVOKED'

export interface ReportCreatePayload {
  target_type: ReportTargetType
  target_id: number
  reason_type: ReportReasonType
  description: string
  evidence?: string[]
}

export interface ReportCreateResult {
  report_no: string
  status: ReportStatus
  created_at: string | null
}

export const REPORT_REASON_LABEL: Record<ReportReasonType, string> = {
  FAKE: '虚假信息',
  BANNED_GOODS: '违禁物品',
  FRAUD: '诈骗',
  HARASS: '骚扰',
  INFRINGE: '侵权',
  OTHER: '其他',
}

export const REPORT_STATUS_LABEL: Record<ReportStatus, string> = {
  PENDING: '待受理',
  PROCESSING: '处理中',
  RESOLVED: '已处置',
  REJECTED: '已驳回',
  APPEALING: '申诉中',
  REVOKED: '已撤销',
}

export const reportApi = {
  create: (payload: ReportCreatePayload) => http.post<ReportCreateResult>('/reports', payload),
  mine: (targetType: ReportTargetType, targetId: number) =>
    http.get<{ id: number; report_no: string; status: ReportStatus } | null>('/reports/mine', {
      target_type: targetType,
      target_id: targetId,
    }),
}
