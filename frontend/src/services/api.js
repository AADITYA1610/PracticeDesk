
import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('practice_desk_token')

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  // FormData must use the browser-generated multipart boundary.
  if (
    typeof FormData !== 'undefined' &&
    config.data instanceof FormData
  ) {
    if (config.headers.delete) {
      config.headers.delete('Content-Type')
    }

    delete config.headers['Content-Type']
    delete config.headers['content-type']
  }

  return config
})

export function getApiError(error) {
  const detail = error.response?.data?.detail

  if (typeof detail === 'string') return detail

  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg).join(', ')
  }

  if (error.response?.status) {
    return `Request failed (${error.response.status}): ${
      error.message || 'Please try again.'
    }`
  }

  return error.message || 'Something went wrong. Please try again.'
}

export default api
