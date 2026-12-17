import { http } from './client'

export type NotificationType = 'BUSINESS' | 'SYSTEM'

export interface NotificationCard {
  id: number
  type: NotificationType
  event: string
  title: string
  body: string | null
  ref_type: string | null
  ref_id: number | null
  link: string | null
  read: boolean
  read_at: string | null
  created_at: string | null
}

export interface NotificationList {
  items: NotificationCard[]
  unread: number
  total: number
  page: number
  page_size: number
}

export const NOTIFICATION_TYPE_LABEL: Record<NotificationType, string> = {
  BUSINESS: '业务通知',
  SYSTEM: '系统通知',
}

export const notificationApi = {
  list: (query: { type?: NotificationType; page?: number; page_size?: number } = {}) =>
    http.get<NotificationList>('/notifications', { ...query }),
  unread: () => http.get<{ unread: number }>('/notifications/unread'),
  read: (ids: number[]) => http.post<{ unread: number }>('/notifications/read', { ids }),
  readAll: () => http.post<{ unread: number }>('/notifications/read-all'),
}
