import { http } from './client'
import type { ItemSummary } from './item'

export interface FavoriteToggleResult {
  item_id: number
  favorited: boolean
  favorite_count: number
}

export interface FavoriteList {
  items: ItemSummary[]
  total: number
  page: number
  page_size: number
}

export const favoriteApi = {
  toggle: (itemId: number) => http.post<FavoriteToggleResult>(`/items/${itemId}/favorite`),
  mine: (query: { page?: number; page_size?: number } = {}) =>
    http.get<FavoriteList>('/favorites', { ...query }),
}
