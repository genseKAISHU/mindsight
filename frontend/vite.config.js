import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api/settings/backup': {
        target: 'http://127.0.0.1:8000',
        // 保留浏览器请求的 Host，拒绝从网络地址访问备份接口。
        changeOrigin: false,
      },
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false
      }
    }
  }
})
