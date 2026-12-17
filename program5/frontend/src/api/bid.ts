import { http } from './client'
import type { ItemStatus, ItemSummary } from './item'

export type BidStatus = 'ACTIVE' | 'ACCEPTED' | 'REJECTED' | 'CANCELED' | 'EXPIRED'

export interface BidBuyer {
  id: number
  nickname: string
  college: string | null
  avatar_url: string | null
  violation_count: number | null
}

export interface BidCard {
  id: number
  bid_price: string
  /** 留言与交易约定仅卖家与出价本人可见 */
  message: string | null
  trade_place: string | null
  trade_at: string | null
  status: BidStatus
  is_highest: boolean
  created_at: string | null
  buyer: BidBuyer | null
  capabilities: string[]
}

export interface BidSummary {
  bid_count: number
  highest_price: string | null
}

export interface BidList extends BidSummary {
  items: BidCard[]
  total: number
  page: number
  page_size: number
}

export interface BidSubmitPayload {
  bid_price: string
  message: string
  trade_place: string
  trade_at: string
}

export interface BidSubmitResult {
  bid: BidCard
  bid_summary: BidSummary
}

export interface BidAcceptResult {
  bid_id: number
  status: BidStatus
  item_status: ItemStatus
  order_id: number
  order_no: string
  deal_price: string | null
  reason: string | null
}

export interface MyBidOrder {
  id: number
  order_no: string
  status: string
  deal_price: string | null
  trade_place: string
  trade_at: string | null
}

export interface MyBidCard {
  id: number
  bid_price: string
  message: string
  trade_place: string
  trade_at: string | null
  status: BidStatus
  is_highest: boolean
  created_at: string | null
  item: ItemSummary
  order: MyBidOrder | null
  capabilities: string[]
}

export interface BidMineList {
  items: MyBidCard[]
  total: number
  page: number
  page_size: number
}

export const BID_STATUS_LABEL: Record<BidStatus, string> = {
  ACTIVE: '出价中',
  ACCEPTED: '已成交',
  REJECTED: '未成交',
  CANCELED: '已取消',
  EXPIRED: '已过期',
}

export const ORDER_STATUS_LABEL: Record<string, string> = {
  RESERVED: '已预订',
  COMPLETED: '已完成',
  CANCELED: '已取消',
  EXPIRED: '已过期',
}

export const bidApi = {
  submit: (itemId: number, payload: BidSubmitPayload) => http.post<BidSubmitResult>(`/items/${itemId}/bids`, payload),
  list: (itemId: number, query: { page?: number; page_size?: number } = {}) =>
    http.get<BidList>(`/items/${itemId}/bids`, { ...query }),
  accept: (bidId: number, reason?: string) => http.post<BidAcceptResult>(`/bids/${bidId}/accept`, { reason: reason ?? null }),
  mine: (query: { status?: string; page?: number; page_size?: number } = {}) =>
    http.get<BidMineList>('/bids/mine', { ...query }),
}
