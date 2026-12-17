import { http } from './client'

export interface DictionaryItem {
  id: number
  name: string
}

export interface CategoryItem extends DictionaryItem {
  scope: string
}

export interface Dictionaries {
  campuses: DictionaryItem[]
  categories: CategoryItem[]
}

export const metaApi = {
  dictionaries: () => http.get<Dictionaries>('/meta/dictionaries'),
}
