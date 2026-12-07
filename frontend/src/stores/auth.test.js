import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import api from '../api/axios'
import { useAuthStore } from './auth'

vi.mock('../api/axios', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    defaults: { headers: { common: {} } },
  },
}))

describe('useAuthStore', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
    setActivePinia(createPinia())
  })

  it('stores and removes a token', () => {
    const store = useAuthStore()

    store.setToken('test-token')
    expect(store.token).toBe('test-token')
    expect(localStorage.getItem('gh_token')).toBe('test-token')

    store.clearLocal()
    expect(store.token).toBeNull()
    expect(localStorage.getItem('gh_token')).toBeNull()
  })

  it('fetches the current user', async () => {
    api.get.mockResolvedValue({ data: { id: 7, username: 'player' } })
    const store = useAuthStore()

    await expect(store.fetchMe()).resolves.toEqual({ id: 7, username: 'player' })
    expect(store.user).toEqual({ id: 7, username: 'player' })
  })

  it('opens the auth prompt for protected actions', () => {
    const store = useAuthStore()

    expect(store.requireAuth('Sign in')).toBe(false)
    expect(store.loginPromptOpen).toBe(true)
    expect(store.loginPromptReason).toBe('Sign in')
  })
})
