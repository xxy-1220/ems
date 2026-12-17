import { http } from './client'
import type { AuthUser } from './auth'

export interface ProfileUpdatePayload {
  nickname?: string
  avatar_url?: string
  college?: string
  grade?: string
  campus_id?: number
  phone?: string
  password?: string
}

export const userApi = {
  me: () => http.get<AuthUser>('/users/me'),
  updateMe: (payload: ProfileUpdatePayload) => http.patch<AuthUser>('/users/me', payload),
}
