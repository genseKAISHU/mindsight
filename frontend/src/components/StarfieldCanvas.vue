<script setup>
/**
 * 环境背景画布:
 *  - 暗夜「星网」: 三层视差星点,呼吸式闪烁,偶发流星拖尾
 *  - 暖纸「墨尘」: 缓慢漂浮的暖色微尘与两团极淡的晕光
 * 尊重 prefers-reduced-motion(静态渲染一帧)。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useTheme } from '../composables/useTheme'

const { resolved } = useTheme()
const canvasEl = ref(null)
let ctx = null
let raf = 0
let stars = []
let motes = []
let meteor = null
let w = 0
let h = 0
let dpr = 1
let running = true

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

function makeStars() {
  // 三层: 远(小而多) 中 近(大而少), 亮度呼吸相位随机
  const layers = [
    { n: Math.round((w * h) / 16000), r: [0.4, 0.9], a: [0.18, 0.4] },
    { n: Math.round((w * h) / 42000), r: [0.8, 1.5], a: [0.3, 0.65] },
    { n: Math.round((w * h) / 120000), r: [1.4, 2.2], a: [0.5, 0.95] }
  ]
  stars = []
  layers.forEach((L, li) => {
    for (let i = 0; i < L.n; i++) {
      stars.push({
        x: Math.random() * w,
        y: Math.random() * h,
        r: L.r[0] + Math.random() * (L.r[1] - L.r[0]),
        base: L.a[0] + Math.random() * (L.a[1] - L.a[0]),
        phase: Math.random() * Math.PI * 2,
        speed: 0.4 + Math.random() * 1.2,
        layer: li,
        hue: Math.random() < 0.16 ? 'violet' : Math.random() < 0.1 ? 'gold' : 'plain'
      })
    }
  })
}

function makeMotes() {
  const n = Math.round((w * h) / 60000)
  motes = []
  for (let i = 0; i < n; i++) {
    motes.push({
      x: Math.random() * w,
      y: Math.random() * h,
      r: 0.6 + Math.random() * 1.6,
      vx: (Math.random() - 0.5) * 0.08,
      vy: -0.05 - Math.random() * 0.1,
      a: 0.05 + Math.random() * 0.1,
      phase: Math.random() * Math.PI * 2
    })
  }
}

function resize() {
  dpr = Math.min(window.devicePixelRatio || 1, 2)
  w = window.innerWidth
  h = window.innerHeight
  const c = canvasEl.value
  c.width = w * dpr
  c.height = h * dpr
  c.style.width = `${w}px`
  c.style.height = `${h}px`
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  makeStars()
  makeMotes()
  if (reduceMotion) draw(performance.now())
}

function spawnMeteor() {
  if (meteor || Math.random() > 0.006) return
  meteor = {
    x: w * (0.15 + Math.random() * 0.7),
    y: -20,
    vx: (Math.random() < 0.5 ? -1 : 1) * (1.6 + Math.random() * 1.4),
    vy: 2.6 + Math.random() * 1.8,
    life: 1,
    trail: []
  }
}

function drawStars(t) {
  for (const s of stars) {
    const tw = reduceMotion ? 1 : 0.62 + 0.38 * Math.sin(s.phase + t * 0.001 * s.speed)
    const a = s.base * tw
    ctx.globalAlpha = a
    ctx.fillStyle =
      s.hue === 'violet' ? '#b9aefc' : s.hue === 'gold' ? '#e8c98a' : '#dfe6f5'
    ctx.beginPath()
    ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2)
    ctx.fill()
    // 近层亮星加微光晕
    if (s.layer === 2 && s.r > 1.8) {
      ctx.globalAlpha = a * 0.25
      ctx.beginPath()
      ctx.arc(s.x, s.y, s.r * 3.2, 0, Math.PI * 2)
      ctx.fill()
    }
    // 极缓慢漂移(星移斗转)
    if (!reduceMotion) {
      s.x += 0.008 * (s.layer + 1)
      if (s.x > w + 4) s.x = -4
    }
  }
  ctx.globalAlpha = 1
}

function drawMeteor() {
  if (!meteor) return
  const m = meteor
  m.trail.unshift({ x: m.x, y: m.y })
  if (m.trail.length > 22) m.trail.pop()
  m.x += m.vx
  m.y += m.vy
  m.life -= 0.004
  for (let i = 0; i < m.trail.length; i++) {
    const p = m.trail[i]
    ctx.globalAlpha = m.life * (1 - i / m.trail.length) * 0.8
    ctx.fillStyle = '#eef2ff'
    ctx.beginPath()
    ctx.arc(p.x, p.y, 1.6 * (1 - i / m.trail.length) + 0.3, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.globalAlpha = 1
  if (m.life <= 0 || m.y > h + 40 || m.x < -40 || m.x > w + 40) meteor = null
}

function drawMotes(t) {
  // 两团极淡晕光(缓慢游移)
  const g1 = ctx.createRadialGradient(
    w * (0.28 + 0.04 * Math.sin(t * 0.00012)),
    h * (0.22 + 0.03 * Math.cos(t * 0.0001)),
    0, w * 0.3, h * 0.25, Math.max(w, h) * 0.42
  )
  g1.addColorStop(0, 'rgba(160, 116, 20, 0.05)')
  g1.addColorStop(1, 'rgba(160, 116, 20, 0)')
  ctx.fillStyle = g1
  ctx.fillRect(0, 0, w, h)

  for (const m of motes) {
    const tw = 0.6 + 0.4 * Math.sin(m.phase + t * 0.0009)
    ctx.globalAlpha = m.a * tw
    ctx.fillStyle = '#a08a5f'
    ctx.beginPath()
    ctx.arc(m.x, m.y, m.r, 0, Math.PI * 2)
    ctx.fill()
    if (!reduceMotion) {
      m.x += m.vx
      m.y += m.vy
      m.vy += Math.sin(m.phase + t * 0.0004) * 0.0015
      if (m.y < -6) { m.y = h + 6; m.x = Math.random() * w }
      if (m.x < -6) m.x = w + 6
      if (m.x > w + 6) m.x = -6
    }
  }
  ctx.globalAlpha = 1
}

function draw(t) {
  if (!running) return
  ctx.clearRect(0, 0, w, h)
  if (resolved.value === 'dark') {
    drawStars(t)
    if (!reduceMotion) {
      spawnMeteor()
      drawMeteor()
    }
  } else {
    drawMotes(t)
  }
  if (!reduceMotion) raf = requestAnimationFrame(draw)
}

function start() {
  cancelAnimationFrame(raf)
  running = true
  if (reduceMotion) draw(performance.now())
  else raf = requestAnimationFrame(draw)
}

function onVisibility() {
  // 页面不可见时暂停,回来续跑
  if (document.hidden) {
    running = false
    cancelAnimationFrame(raf)
  } else {
    start()
  }
}

onMounted(() => {
  ctx = canvasEl.value.getContext('2d')
  resize()
  window.addEventListener('resize', resize)
  document.addEventListener('visibilitychange', onVisibility)
  start()
})

onBeforeUnmount(() => {
  running = false
  cancelAnimationFrame(raf)
  window.removeEventListener('resize', resize)
  document.removeEventListener('visibilitychange', onVisibility)
})

watch(resolved, () => {
  if (reduceMotion) draw(performance.now())
})
</script>

<template>
  <canvas ref="canvasEl" class="ambient-canvas" aria-hidden="true"></canvas>
</template>

<style scoped>
.ambient-canvas {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
}
</style>
