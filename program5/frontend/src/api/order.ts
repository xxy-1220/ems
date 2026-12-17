import { http } from './client'
import type { ItemSummary } from './item'

export type OrderStatus = 'RESERVED' | 'COMPLETED' | 'CANCELED' | 'EXPIRED'
export type OrderRole = 'buyer' | 'seller'
export type SettleMode = 'BOTH' | 'SINGLE'
export type ConfirmAction = 'RECEIVE' | 'DELIVER'

export interface OrderPerson {
  id: number
  nickname: string
  college: string
  violation_count: number
  phone: string | null
  phone_masked: string
}

export interface OrderCard {
  id: number
  order_no: string
  status: OrderStatus
  role: OrderRole
  listed_price: string
  deal_price: string | null
  trade_place: string
  trade_at: string | null
  buyer_confirmed_at: string | null
  seller_confirmed_at: string | null
  settle_mode: SettleMode | null
  canceled_by: number | null
  cancel_reason: string | null
  completed_at: string | null
  created_at: string | null
  extend_count: number
  /** 已预订订单 24 小时未推进自动取消（BR-08） */
  expire_at: string | null
  item: ItemSummary | null
  counterpart: OrderPerson | null
  capabilities: string[]
  /** 已完成且 7 天内、尚未评价时为 true */
  can_review: boolean
  my_review: { score: number; content: string | null; created_at: string | null } | null
}

export interface OrderList {
  items: OrderCard[]
  total: number
  page: number
  page_size: number
}

export interface OrderConfirmResult {
  order_id: number
  status: OrderStatus
  item_status: string
  settle_mode: SettleMode | null
  buyer_confirmed_at: string | null
  seller_confirmed_at: string | null
}

export interface OrderCancelResult {
  order_id: number
  status: OrderStatus
  item_status: string
  next_order_id: number | null
  next_order_no: string | null
  violation_count: number
}

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  RESERVED: '已预订',
  COMPLETED: '已完成',
  CANCELED: '已取消',
  EXPIRED: '已过期',
}

export const SETTLE_MODE_LABEL: Record<SettleMode, string> = {
  BOTH: '双方确认',
  SINGLE: '单方确认结案',
}

export const orderApi = {
  mine: (query: { role?: OrderRole | 'all'; status?: string; page?: number; page_size?: number } = {}) =>
    http.get<OrderList>('/orders/mine', { ...query }),
  detail: (orderId: number) => http.get<OrderCard>(`/orders/${orderId}`),
  confirm: (orderId: number, action: ConfirmAction) =>
    http.post<OrderConfirmResult>(`/orders/${orderId}/confirm`, { action }),
  cancel: (orderId: number, reason?: string) =>
    http.post<OrderCancelResult>(`/orders/${orderId}/cancel`, { reason: reason ?? null }),
}
