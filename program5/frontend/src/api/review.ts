import { http } from './client'

export interface ReviewResult {
  ok: boolean
  review: { id: number; score: number; content: string | null; created_at: string | null } | null
}

export const reviewApi = {
  create: (orderId: number, score: number, content?: string) =>
    http.post<ReviewResult>(`/orders/${orderId}/review`, { score, content: content?.trim() || null }),
}
