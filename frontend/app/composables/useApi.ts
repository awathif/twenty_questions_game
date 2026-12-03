export interface Player {
  id: number
  player_id: string
  email: string
  username: string
  created_at: number
}

export interface GameLine { who: 'you' | 'host'; text: string }
export interface GameView {
  id: string
  category: string
  history: GameLine[]
  used: number
  max: number
  status: 'playing' | 'won' | 'lost'
  hint_ready: boolean
  hinted?: boolean
  answer: string | null
}

export interface LeaderboardEntry {
  player_id: string
  username: string
  wins: number
  questions_used: number
}

export function useApi() {
  const config = useRuntimeConfig()
  return function api<T>(path: string, options: Record<string, unknown> = {}) {
    return $fetch<T>(path, {
      baseURL: config.public.apiBase as string,
      credentials: 'include',
      ...options,
    })
  }
}

export function errorMessage(error: unknown, fallback = 'Something went wrong. Please try again.') {
  const value = error as { data?: { detail?: string }; message?: string }
  return value?.data?.detail || value?.message || fallback
}
