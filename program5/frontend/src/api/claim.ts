import { http } from './client'
import type { ItemStatus, ItemType } from './item'

export type ClaimStatus = 'WAIT' | 'APPROVED' | 'REJECTED' | 'CANCELED' | 'EXPIRED'
export type SettleMode = 'BOTH' | 'SINGLE'
export type HandoverAction = 'DELIVER' | 'RECEIVE'

export interface ClaimPerson {
  id: number
  nickname: string
  college: string
  grade?: string
  violation_count?: number
  phone: string | null
  phone_masked: string
}

export interface ClaimHandover {
  place: string | null
  at: string | null
  deliver_confirmed_at: string | null
  receive_confirmed_at: string | null
  settle_mode: SettleMode | null
  expire_hours: number
}

export interface ClaimItemRef {
  id: number
  item_no: string
  title: string
  type: ItemType
  status: ItemStatus
  location_text?: string
  cover_url?: string | null
  category_name?: string | null
  campus_name?: string | null
}

export interface ItemClaimCard {
  id: number
  status: ClaimStatus
  description: string
  features: string
  evidence_images: string[]
  answer_correct: boolean | null
  created_at: string | null
  reviewed_at: string | null
  reject_reason: string | null
  item: ClaimItemRef
  applicant: ClaimPerson | null
  handover: ClaimHandover
  capabilities: string[]
}

export interface MyClaimCard {
  id: number
  status: ClaimStatus
  description: string
  features: string
  created_at: string | null
  reject_reason: string | null
  item: ClaimItemRef
  publisher: ClaimPerson | null
  handover: ClaimHandover
  capabilities: string[]
}

export interface ClaimList<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface ClaimApplyPayload {
  description: string
  features: string
  evidence_images?: string[]
  answer?: string
}

export interface ClaimApplyResult {
  claim_id: number
  status: ClaimStatus
  item_status: ItemStatus
  answer_correct: boolean | null
}

export interface ClaimActionResult {
  claim_id: number
  status: ClaimStatus
  item_status: ItemStatus
}

export interface ClaimApproveResult extends ClaimActionResult {
  handover: {
    counterpart_phone: string | null
    counterpart_phone_masked: string | null
    expire_hours: number
  }
  rejected_claims: number[]
}

export interface ClaimHandoverResult extends ClaimActionResult {
  settle_mode: SettleMode | null
  handover: ClaimHandover
}

export interface ClaimHandoverPayload {
  action: HandoverAction
  place?: string
  time?: string
}

export const CLAIM_STATUS_LABEL: Record<ClaimStatus, string> = {
  WAIT: '待审批',
  APPROVED: '已通过',
  REJECTED: '已驳回',
  CANCELED: '已撤回',
  EXPIRED: '已失效',
}

export const claimApi = {
  apply: (itemId: number, payload: ClaimApplyPayload) =>
    http.post<ClaimApplyResult>(`/items/${itemId}/claims`, payload),
  forItem: (itemId: number, query: { status?: string; page?: number; page_size?: number } = {}) =>
    http.get<ClaimList<ItemClaimCard>>(`/items/${itemId}/claims`, { ...query }),
  mine: (query: { status?: string; item_id?: number; page?: number; page_size?: number } = {}) =>
    http.get<ClaimList<MyClaimCard>>('/claims/mine', { ...query }),
  approve: (claimId: number) => http.post<ClaimApproveResult>(`/claims/${claimId}/approve`),
  reject: (claimId: number, reason: string) =>
    http.post<ClaimActionResult>(`/claims/${claimId}/reject`, { reason }),
  withdraw: (claimId: number) => http.post<ClaimActionResult>(`/claims/${claimId}/withdraw`),
  handover: (claimId: number, payload: ClaimHandoverPayload) =>
    http.post<ClaimHandoverResult>(`/claims/${claimId}/handover`, payload),
}
