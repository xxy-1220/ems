import { http } from './client'

export interface AuthUser {
  id: number
  student_no: string
  nickname: string
  avatar_url: string | null
  college: string
  grade: string
  campus_id: number
  phone_masked: string
  role: 'USER' | 'AUDITOR' | 'ADMIN'
  status: 'ACTIVE' | 'LIMITED' | 'BANNED'
  must_change_pwd: boolean
  violation_count: number
}

export interface LoginResult {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  must_change_pwd: boolean
  user: AuthUser
}

export interface RefreshResult {
  access_token: string
  token_type: string
  expires_in: number
}

export const authApi = {
  login: (studentNo: string, password: string) =>
    http.post<LoginResult>('/auth/login', { student_no: studentNo, password }),
  changePassword: (oldPassword: string, newPassword: string) =>
    http.post<{ must_change_pwd: boolean }>('/auth/change-password', {
      old_password: oldPassword,
      new_password: newPassword,
    }),
  refresh: (refreshToken: string) => http.post<RefreshResult>('/auth/refresh', { refresh_token: refreshToken }),
}
