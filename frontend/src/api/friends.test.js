import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from './axios'
import { friendsApi } from './friends'

vi.mock('./axios', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
}))

describe('friendsApi', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('sends friend request with normalized user id', () => {
    friendsApi.sendRequest('42', 'play together')

    expect(api.post).toHaveBeenCalledWith('friends/requests/', {
      user_id: 42,
      message: 'play together',
    })
  })

  it('requests relation and presence endpoints', () => {
    friendsApi.relation(15)
    friendsApi.getPresence()

    expect(api.get).toHaveBeenCalledWith('friends/status/15/')
    expect(api.get).toHaveBeenCalledWith('friends/presence/')
  })

  it('unfriends a user', () => {
    friendsApi.unfriend(9)

    expect(api.delete).toHaveBeenCalledWith('friends/9/')
  })
})
