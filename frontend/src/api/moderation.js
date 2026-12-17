import api from './axios'

export const moderationApi = {
  createReport: (data) => api.post('reports/', data),
  myReports: () => api.get('reports/my/'),
}
