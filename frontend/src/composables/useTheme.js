/**
 * 主题切换: 浅色「纸墨」/ 深色「暗夜」
 * 支持三态偏好 light | dark | auto(跟随系统),持久化到 localStorage。
 * data-theme 挂在 <html> 上,同时同步 Element Plus 的 dark 类。
 */
import { ref, watchEffect } from 'vue'

const PREF_KEY = 'mindsight.theme-pref'

const preference = ref(localStorage.getItem(PREF_KEY) || 'auto')
const systemDark = ref(window.matchMedia('(prefers-color-scheme: dark)').matches)

window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
  systemDark.value = e.matches
})

const resolved = ref('light')

watchEffect(() => {
  resolved.value = preference.value === 'auto' ? (systemDark.value ? 'dark' : 'light') : preference.value
  const root = document.documentElement
  root.dataset.theme = resolved.value
  root.classList.toggle('dark', resolved.value === 'dark')
})

export function useTheme() {
  function setPreference(pref) {
    preference.value = pref
    localStorage.setItem(PREF_KEY, pref)
  }

  /** 在 light/dark 之间直接翻转(auto 时按当前解析值翻) */
  function toggle() {
    setPreference(resolved.value === 'dark' ? 'light' : 'dark')
  }

  return { preference, resolved, setPreference, toggle }
}
