import { http } from './client'
import type { ItemCondition, ItemStatus, ItemSummary, ItemType } from './item'

export type SearchSort = 'latest' | 'expiring' | 'price_asc' | 'price_desc'
export type SearchTimeRange = '3d' | '7d' | '30d'

export interface FacetValue {
  value: string
  count: number
}

export interface FacetNamed {
  id: number
  name: string | null
  count: number
}

export interface SearchFacets {
  type: FacetValue[]
  category: FacetNamed[]
  campus: FacetNamed[]
  condition: FacetValue[]
  status: FacetValue[]
}

export interface SearchResult {
  items: ItemSummary[]
  total: number
  page: number
  page_size: number
  sort: SearchSort
  facets: SearchFacets
}

export interface SearchQuery {
  q?: string
  type?: string
  category_id?: string
  campus_id?: number
  time_range?: SearchTimeRange
  time_from?: string
  time_to?: string
  price_min?: string
  price_max?: string
  condition?: string
  status?: string
  sort?: SearchSort
  page?: number
  page_size?: number
}

export const SEARCH_SORT_LABEL: Record<SearchSort, string> = {
  latest: '最新发布',
  expiring: '即将过期',
  price_asc: '价格从低到高',
  price_desc: '价格从高到低',
}

export const SEARCH_TIME_LABEL: Record<SearchTimeRange, string> = {
  '3d': '近 3 天',
  '7d': '近 7 天',
  '30d': '近 30 天',
}

/** 状态筛选只允许对外可见状态，与后端 VIEWABLE_STATUSES 保持一致。 */
export const PUBLIC_STATUSES: ItemStatus[] = [
  'PUBLISHED',
  'CLAIMING',
  'TO_HANDOVER',
  'ON_SALE',
  'RESERVED',
  'SOLD',
]

export const PUBLIC_CONDITIONS: ItemCondition[] = ['NEW', 'LIKE_NEW', 'LIGHT_USED', 'USED']

export type { ItemCondition, ItemType }

export const searchApi = {
  items: (query: SearchQuery = {}) => http.get<SearchResult>('/search/items', { ...query }),
}
