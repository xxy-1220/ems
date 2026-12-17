import { http } from './client'

export type ItemType = 'LOST' | 'FOUND' | 'SALE'
export type ItemCondition = 'NEW' | 'LIKE_NEW' | 'LIGHT_USED' | 'USED'
export type ItemStatus =
  | 'DRAFT'
  | 'PENDING'
  | 'REJECTED'
  | 'PUBLISHED'
  | 'CLAIMING'
  | 'TO_HANDOVER'
  | 'RETURNED'
  | 'ON_SALE'
  | 'RESERVED'
  | 'SOLD'
  | 'CLOSED'
  | 'OFF_SHELF'
  | 'EXPIRED'
  | 'REMOVED'

export interface ItemImage {
  url: string
  width: number | null
  height: number | null
  sort?: number
}

export interface ItemSummary {
  id: number
  item_no: string
  type: ItemType
  title: string
  status: ItemStatus
  category: { id: number; name: string | null }
  campus: { id: number; name: string | null }
  location_text: string
  price: string | null
  original_price: string | null
  item_condition: ItemCondition | null
  cover_url: string | null
  view_count: number
  expire_at: string | null
  published_at: string | null
  created_at: string | null
  claim_count: number
  bid_count: number
}

export interface ItemPublisher {
  id: number
  nickname: string
  college: string
  avatar_url: string | null
  violation_count: number
}

export interface ItemDetail extends ItemSummary {
  description: string
  happened_at: string | null
  negotiable: boolean
  verify_question: string | null
  close_reason: string | null
  reject_reason: string | null
  updated_at: string | null
  images: ItemImage[]
  publisher: ItemPublisher | null
  capabilities: string[]
  /** 当前登录用户对该信息最近一次认领申请（未登录或未申请为 null） */
  my_claim: { id: number; status: string; created_at: string | null } | null
  /** 当前登录用户对该商品的出价（卖家、未登录或未出价为 null） */
  my_bid: {
    id: number
    bid_price: string
    status: string
    is_highest: boolean
    created_at: string | null
  } | null
  bid_summary: { bid_count: number; highest_price: string | null }
  /** 当前登录用户是否已收藏（未登录为 false） */
  favorited: boolean
  favorite_count: number
  /** 当前登录用户对该信息的举报记录（未举报为 null） */
  my_report: { report_no: string; status: string; created_at: string | null } | null
}

export interface ItemPayload {
  type: ItemType
  title: string
  category_id: number
  campus_id: number
  location_text: string
  description: string
  happened_at?: string
  price?: string
  original_price?: string
  item_condition?: ItemCondition
  negotiable?: boolean
  verify_question?: string
  verify_answer?: string
  images?: { url: string; width?: number | null; height?: number | null }[]
  submit?: boolean
  confirm_high_price?: boolean
}

export interface ItemCreateResult {
  id: number
  item_no: string
  status: ItemStatus
  duplicate_hint: string | null
}

export interface ItemUpdateResult extends ItemCreateResult {
  detail: ItemDetail
}

export interface ItemActionResult {
  id: number
  item_no: string
  status: ItemStatus
}

export interface ItemDeleteResult {
  id: number
  deleted: boolean
}

export interface MyItemsResult {
  items: ItemSummary[]
  total: number
  page: number
  page_size: number
}

export const ITEM_TYPE_LABEL: Record<ItemType, string> = {
  LOST: '失物',
  FOUND: '招领',
  SALE: '二手',
}

export const ITEM_CONDITION_LABEL: Record<ItemCondition, string> = {
  NEW: '全新',
  LIKE_NEW: '几乎全新',
  LIGHT_USED: '轻微使用痕迹',
  USED: '使用痕迹明显',
}

export const ITEM_STATUS_LABEL: Record<ItemStatus, string> = {
  DRAFT: '草稿',
  PENDING: '待审核',
  REJECTED: '审核驳回',
  PUBLISHED: '公示中',
  CLAIMING: '认领审核中',
  TO_HANDOVER: '待交接',
  RETURNED: '已归还',
  ON_SALE: '在售',
  RESERVED: '已预订',
  SOLD: '已售出',
  CLOSED: '已关闭',
  OFF_SHELF: '已下架',
  EXPIRED: '已过期',
  REMOVED: '违规下架',
}

export interface MyItemsQuery {
  status?: string
  type?: ItemType
  page?: number
  page_size?: number
}

export const itemApi = {
  create: (payload: ItemPayload) => http.post<ItemCreateResult>('/items', payload),
  detail: (id: number) => http.get<ItemDetail>(`/items/${id}`),
  update: (id: number, payload: ItemPayload) => http.patch<ItemUpdateResult>(`/items/${id}`, payload),
  mine: (query: MyItemsQuery = {}) => http.get<MyItemsResult>('/items/mine', { ...query }),
  offline: (id: number, reason: string) => http.post<ItemActionResult>(`/items/${id}/offline`, { reason }),
  close: (id: number, reason: string) => http.post<ItemActionResult>(`/items/${id}/close`, { reason }),
  repost: (id: number) => http.post<ItemActionResult>(`/items/${id}/repost`),
  withdraw: (id: number) => http.post<ItemActionResult>(`/items/${id}/withdraw`),
  remove: (id: number) => http.delete<ItemDeleteResult>(`/items/${id}`),
}
