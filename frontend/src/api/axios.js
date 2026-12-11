import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL
    ? `${import.meta.env.VITE_API_URL.replace(/\/$/, '')}/api/`
    : '/api/',
  withCredentials: true,
})

let csrfTokenPromise

async function getCsrfToken() {
  if (!csrfTokenPromise) {
    csrfTokenPromise = api.get('csrf/').then((response) => {
      const csrfToken = response.data?.csrfToken
      if (!csrfToken) throw new Error('CSRF endpoint returned no token')
      return csrfToken
    }).finally(() => {
      csrfTokenPromise = null
    })
  }
  return csrfTokenPromise
}

api.interceptors.request.use(async (config) => {
  const token = localStorage.getItem('gh_token')
  if (token) {
    config.headers.Authorization = `Token ${token}`
  }

  const method = (config.method || 'get').toLowerCase()
  const isUnsafeMethod = !['get', 'head', 'options', 'trace'].includes(method)
  const authorization = config.headers?.Authorization
    || config.headers?.get?.('Authorization')
  if (isUnsafeMethod && !authorization) {
    config.headers['X-CSRFToken'] = await getCsrfToken()
  }

  return config
})

api.interceptors.response.use(
  (r) => r,
  (err) => {
    return Promise.reject(err)
  }
)

export default api