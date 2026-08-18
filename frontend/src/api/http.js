import axios from 'axios'

// 统一 axios 实例：baseURL 走 Vite 代理 /api -> 127.0.0.1:8000
const http = axios.create({
  baseURL: '/api',
  timeout: 10000
})

// 统一错误：提取后端 {detail: "中文提示"}
http.interceptors.response.use(
  (resp) => resp,
  (err) => {
    const detail = err?.response?.data?.detail || '请求失败，请稍后重试'
    return Promise.reject(new Error(detail))
  }
)

export default http
