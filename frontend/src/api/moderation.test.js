import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from './axios'
import { moderationApi } from './moderation'

vi.mock('./axios', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

describe('moderationApi', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('creates a report', () => {
    const payload = {
      target_type: 'user',
      target_id: 42,
      reason: 'toxic',
      details: 'Оскорблял в чате',
    }
    moderationApi.createReport(payload)

    expect(api.post).toHaveBeenCalledWith('reports/', payload)
  })

  it('loads own reports', () => {
    moderationApi.myReports()

    expect(api.get).toHaveBeenCalledWith('reports/my/')
  })
})
