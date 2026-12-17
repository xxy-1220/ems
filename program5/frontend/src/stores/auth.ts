import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { authApi, type AuthUser } from '@/api/auth'
import { clearToken, getRefreshToken, getToken, setRefreshToken, setToken } from '@/api/client'
import { userApi, type ProfileUpdatePayload } from '@/api/user'

const PROFILE_KEY = 'campus_profile'

function readProfile(): AuthUser | null {
  const raw = localStorage.getItem(PROFILE_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as AuthUser
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(getToken())
  const refreshToken = ref(getRefreshToken())
  const profile = ref<AuthUser | null>(readProfile())

  const isLoggedIn = computed(() => Boolean(token.value))
  const isAdmin = computed(() => profile.value?.role === 'ADMIN' || profile.value?.role === 'AUDITOR')
  const isSuperAdmin = computed(() => profile.value?.role === 'ADMIN')
  const mustChangePassword = computed(() => Boolean(profile.value?.must_change_pwd))

  function persist(user: AuthUser | null): void {
    profile.value = user
    if (user) localStorage.setItem(PROFILE_KEY, JSON.stringify(user))
    else localStorage.removeItem(PROFILE_KEY)
  }

  async function login(studentNo: string, password: string): Promise<AuthUser> {
    const result = await authApi.login(studentNo, password)
    token.value = result.access_token
    refreshToken.value = result.refresh_token
    setToken(result.access_token)
    setRefreshToken(result.refresh_token)
    persist(result.user)
    return result.user
  }

  async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
    await authApi.changePassword(oldPassword, newPassword)
    if (profile.value) persist({ ...profile.value, must_change_pwd: false })
  }

  async function refreshProfile(): Promise<AuthUser | null> {
    if (!token.value) return null
    const me = await userApi.me()
    persist(me)
    return me
  }

  async function updateProfile(payload: ProfileUpdatePayload): Promise<AuthUser> {
    const updated = await userApi.updateMe(payload)
    persist(updated)
    return updated
  }

  function signOut(): void {
    token.value = ''
    refreshToken.value = ''
    clearToken()
    persist(null)
  }

  return {
    token,
    refreshToken,
    profile,
    isLoggedIn,
    isAdmin,
    isSuperAdmin,
    mustChangePassword,
    login,
    changePassword,
    refreshProfile,
    updateProfile,
    signOut,
  }
})
