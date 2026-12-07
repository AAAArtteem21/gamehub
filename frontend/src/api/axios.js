import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL
    ? `${import.meta.env.VITE_API_URL.replace(/\/$/, '')}/api/`
    : '/api/',
  withCredentials: true,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('gh_token')
  if (token) {
    config.headers.Authorization = `Token ${token}`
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