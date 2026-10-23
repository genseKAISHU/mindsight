<script setup>
/**
 * 洞察页(/insights): 热力图 + 情绪曲线 + 总览 + 心灵棱镜(六视角)。
 * ECharts 按需引入,主题切换时重建图表。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import AppIcon from '../components/icons/AppIcons.vue'
import { getHeatmap, getMoodCurve, getSummary } from '../api/stats'
import { listPerspectives, runInsight, listInsightReports } from '../api/insights'
import { renderMarkdown } from '../utils/md'
import { relativeTime } from '../utils/time'
import { useTheme } from '../composables/useTheme'

const { resolved } = useTheme()

const summary = ref({ total_cards: 0, total_tags: 0, streak_days: 0, today_count: 0 })
const moodDays = ref(30)

const heatEl = ref(null)
const curveEl = ref(null)
let heatChart = null
let curveChart = null

/* —— 心灵棱镜(六视角) —— */
const perspectives = ref([])
const reports = ref([])
const running = ref('') // 正在运行的视角 key
const activeReport = ref(null)

async function loadPrism() {
  try {
    const [p, r] = await Promise.all([listPerspectives(), listInsightReports()])
    perspectives.value = p.data
    reports.value = r.data
    if (r.data.length) activeReport.value = r.data[0]
  } catch {
    /* 后端未就绪 */
  }
}

async function run(p) {
  if (running.value) return
  running.value = p.key
  try {
    const { data } = await runInsight(p.key)
    activeReport.value = data
    reports.value = [data, ...reports.value]
    ElMessage.success({ message: `「${p.name}」照完了`, duration: 2000 })
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    running.value = ''
  }
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

async function loadAll() {
  try {
    const [s] = await Promise.all([getSummary()])
    summary.value = s.data
  } catch {
    /* 后端未就绪 */
  }
  await Promise.all([renderHeatmap(), renderCurve()])
}

async function renderHeatmap() {
  if (!heatEl.value) return
  const end = new Date()
  const start = new Date(end)
  start.setDate(start.getDate() - 20 * 7) // 近 20 周
  const fmt = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  let items = []
  try {
    const { data } = await getHeatmap({ start: fmt(start), end: fmt(end) })
    items = data.items
  } catch {
    return
  }
  const map = new Map(items.map((i) => [i.date, i]))
  const data = []
  for (let d = new Date(start); d <= end; d.setDate(d.getDate() + 1)) {
    const key = fmt(d)
    const rec = map.get(key)
    data.push([key, rec?.count ?? 0, rec?.dominant_mood ?? '', rec?.mood_score ?? null])
  }

  const echarts = await import('echarts/core')
  await Promise.all([
    import('echarts/charts'),
    import('echarts/components'),
    import('echarts/renderers')
  ]).then(([c, comp, r]) => {
    echarts.use([c.HeatmapChart, c.LineChart, comp.CalendarComponent, comp.TooltipComponent, comp.VisualMapComponent, comp.GridComponent, comp.LegendComponent, r.CanvasRenderer])
  })

  heatChart?.dispose()
  heatChart = echarts.init(heatEl.value)
  const dark = resolved.value === 'dark'
  heatChart.setOption({
    tooltip: {
      formatter: (p) => {
        const [date, count, mood] = p.value
        const m = mood ? `<br/>主导情绪:${mood}` : ''
        return `${date}<br/>记录 ${count} 张${m}`
      },
      backgroundColor: cssVar('--bg-raised'),
      borderColor: cssVar('--line'),
      textStyle: { color: cssVar('--ink'), fontFamily: 'var(--font-body)' }
    },
    visualMap: {
      min: 0,
      max: Math.max(4, ...data.map((d) => d[1])),
      type: 'piecewise',
      orient: 'horizontal',
      left: 'center',
      bottom: 0,
      itemWidth: 12,
      itemHeight: 12,
      textStyle: { color: cssVar('--ink-3'), fontSize: 10 },
      inRange: {
        color: dark
          ? ['transparent', '#3a3a68', '#5b54a0', '#7a6fd0', cssVar('--primary')]
          : ['transparent', '#ddd5c2', '#b3bfd0', '#7d97b8', cssVar('--primary')]
      }
    },
    calendar: {
      top: 30,
      left: 40,
      right: 12,
      cellSize: [15, 15],
      range: [fmt(start), fmt(end)],
      itemStyle: { color: 'transparent', borderColor: cssVar('--bg-base'), borderWidth: 2 },
      splitLine: { show: false },
      yearLabel: { show: false },
      monthLabel: { color: cssVar('--ink-3'), fontSize: 10, fontFamily: 'var(--font-mono)' },
      dayLabel: { show: false }
    },
    series: [
      {
        type: 'heatmap',
        coordinateSystem: 'calendar',
        data,
        itemStyle: { borderRadius: 3 }
      }
    ]
  })
}

async function renderCurve() {
  if (!curveEl.value) return
  let items = []
  try {
    const { data } = await getMoodCurve(moodDays.value)
    items = data.items
  } catch {
    return
  }
  const echarts = await import('echarts/core')
  await Promise.all([import('echarts/charts'), import('echarts/components'), import('echarts/renderers')]).then(
    ([c, comp, r]) => {
      echarts.use([c.LineChart, comp.TooltipComponent, comp.GridComponent, r.CanvasRenderer])
    }
  )
  curveChart?.dispose()
  curveChart = echarts.init(curveEl.value)
  const primary = cssVar('--primary')
  curveChart.setOption({
    grid: { top: 26, left: 38, right: 16, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: cssVar('--bg-raised'),
      borderColor: cssVar('--line'),
      textStyle: { color: cssVar('--ink') },
      formatter: (ps) => {
        const p = ps[0]
        const mood = p.data[2] || '无情绪卡'
        return `${p.data[0]}<br/>情绪均分 ${p.data[1] == null ? '—' : p.data[1]}<br/>主导:${mood}`
      }
    },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: cssVar('--line-strong') } },
      axisLabel: { color: cssVar('--ink-3'), fontSize: 10, fontFamily: 'var(--font-mono)' },
      splitLine: { show: false }
    },
    yAxis: {
      min: -3,
      max: 3,
      interval: 1,
      axisLabel: { color: cssVar('--ink-3'), fontSize: 10 },
      splitLine: { lineStyle: { color: cssVar('--line'), type: 'dashed' } }
    },
    series: [
      {
        type: 'line',
        smooth: 0.4,
        symbolSize: 7,
        connectNulls: true,
        lineStyle: { color: primary, width: 2.5 },
        itemStyle: { color: primary },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: primary, opacity: 0.22 },
              { offset: 1, color: primary, opacity: 0.01 }
            ]
          }
        },
        data: items.map((i) => [i.date, i.avg_score, i.dominant_mood])
      }
    ]
  })
}

function resize() {
  heatChart?.resize()
  curveChart?.resize()
}

watch(resolved, () => {
  renderHeatmap()
  renderCurve()
})

watch(moodDays, renderCurve)

onMounted(() => {
  loadAll()
  loadPrism()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  heatChart?.dispose()
  curveChart?.dispose()
})
</script>

<template>
  <div class="page page-wide">
    <header class="page-head">
      <h1 class="page-title">洞察</h1>
      <span class="page-sub">数字会说谎,但曲线不会</span>
    </header>

    <!-- 总览瓦片 -->
    <section class="tiles">
      <div class="tile">
        <span class="tile-num font-display">{{ summary.total_cards }}</span>
        <span class="tile-label">累计卡片</span>
      </div>
      <div class="tile">
        <span class="tile-num font-display">{{ summary.total_tags }}</span>
        <span class="tile-label">标签体系</span>
      </div>
      <div class="tile">
        <span class="tile-num font-display">{{ summary.streak_days }}<i class="unit">天</i></span>
        <span class="tile-label"><AppIcon name="flame" :size="12" /> 连续记录</span>
      </div>
      <div class="tile">
        <span class="tile-num font-display">{{ summary.today_count }}</span>
        <span class="tile-label">今日新记</span>
      </div>
    </section>

    <!-- 热力图 -->
    <section class="panel">
      <div class="panel-head">
        <h2 class="panel-title font-display">记录的密度</h2>
        <span class="panel-sub mono">近 20 周</span>
      </div>
      <div ref="heatEl" class="heat-box"></div>
    </section>

    <!-- 情绪曲线 -->
    <section class="panel">
      <div class="panel-head">
        <h2 class="panel-title font-display">情绪的潮线</h2>
        <div class="range-seg">
          <button
            v-for="d in [14, 30, 90]"
            :key="d"
            :class="{ on: moodDays === d }"
            @click="moodDays = d"
          >
            {{ d }} 天
          </button>
        </div>
      </div>
      <div ref="curveEl" class="curve-box"></div>
      <p class="curve-note text-faint">分数来自每日心情卡的情绪均分:开心 +2 → 愤怒 −2.5</p>
    </section>

    <!-- 心灵棱镜: 六视角 -->
    <section class="panel">
      <div class="panel-head">
        <h2 class="panel-title font-display">心灵棱镜</h2>
        <span class="panel-sub mono">六面镜子 · 本地模型生成</span>
      </div>
      <div class="prism-grid">
        <button
          v-for="p in perspectives"
          :key="p.key"
          class="prism-card"
          :class="{ busy: running === p.key }"
          :disabled="Boolean(running)"
          @click="run(p)"
        >
          <span class="prism-icon">{{ p.icon }}</span>
          <span class="prism-name font-display">{{ p.name }}</span>
          <span class="prism-desc">{{ p.desc }}</span>
          <span class="prism-cta mono">{{ running === p.key ? '正在照镜子…' : '照一照 →' }}</span>
        </button>
      </div>

      <!-- 当前报告 -->
      <div v-if="activeReport" class="report md-body">
        <div class="report-head">
          <span class="report-title font-display">{{ activeReport.title }}</span>
          <span class="report-time mono">{{ relativeTime(activeReport.created_at) }} · 引用 {{ (activeReport.cards_used || []).length }} 张卡片</span>
        </div>
        <div v-html="renderMarkdown(activeReport.content)"></div>
      </div>

      <!-- 历史 -->
      <div v-if="reports.length" class="report-history">
        <span class="hist-label">往期:</span>
        <button
          v-for="r in reports.slice(0, 8)"
          :key="r.id"
          class="hist-chip"
          :class="{ on: activeReport && r.id === activeReport.id }"
          @click="activeReport = r"
        >
          {{ r.title }}
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.tiles {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  margin-bottom: 18px;
}

.tile {
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  padding: 16px 18px 13px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  box-shadow: var(--shadow-sm);
  transition: transform var(--dur-fast) var(--ease-out), box-shadow var(--dur-fast);
}

.tile:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.tile-num {
  font-size: 30px;
  font-weight: 700;
  color: var(--ink);
  line-height: 1.2;
}

.tile-num .unit {
  font-style: normal;
  font-size: 13px;
  color: var(--ink-3);
  margin-left: 4px;
}

.tile-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--ink-3);
  letter-spacing: 0.08em;
}

.panel {
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-sm);
  padding: 18px 20px 14px;
  margin-bottom: 18px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.panel-title {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--ink);
}

.panel-sub {
  font-size: 11px;
  color: var(--ink-3);
  letter-spacing: 0.15em;
}

.heat-box {
  width: 100%;
  height: 240px;
}

.curve-box {
  width: 100%;
  height: 300px;
}

.curve-note {
  font-size: 11.5px;
  padding: 4px 2px 0;
}

.range-seg {
  display: inline-flex;
  background: var(--bg-sunken);
  border-radius: 99px;
  padding: 2px;
}

.range-seg button {
  border: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 12px;
  color: var(--ink-2);
  padding: 4px 12px;
  border-radius: 99px;
  cursor: pointer;
}

.range-seg button.on {
  background: var(--bg-raised);
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}

@media (max-width: 760px) {
  .tiles {
    grid-template-columns: repeat(2, 1fr);
  }
}

/* —— 心灵棱镜 —— */
.prism-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin: 8px 0 16px;
}

@media (max-width: 900px) {
  .prism-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.prism-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  text-align: left;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: var(--bg-base);
  padding: 14px 15px 12px;
  cursor: pointer;
  font-family: var(--font-body);
  transition: all var(--dur-fast) var(--ease-out);
}

.prism-card:hover:not(:disabled) {
  border-color: var(--primary);
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.prism-card:disabled {
  opacity: 0.55;
  cursor: wait;
}

.prism-card.busy {
  border-color: var(--primary);
  animation: breathe 2.4s ease-in-out infinite;
}

.prism-icon {
  font-size: 19px;
  color: var(--primary);
  line-height: 1;
  margin-bottom: 5px;
}

.prism-name {
  font-size: 15.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--ink);
}

.prism-desc {
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.5;
}

.prism-cta {
  margin-top: 8px;
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--primary);
}

/* 报告 */
.report {
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-card);
  background: var(--bg-base);
  padding: 16px 18px;
  font-size: 14px;
  line-height: 1.9;
  color: var(--ink);
}

.report-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--line);
}

.report-title {
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0.05em;
  color: var(--primary);
}

.report-time {
  font-size: 11px;
  color: var(--ink-3);
}

.report-history {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

.hist-label {
  font-size: 12px;
  color: var(--ink-3);
}

.hist-chip {
  border: 1px solid var(--line);
  background: transparent;
  font-family: var(--font-body);
  font-size: 12px;
  color: var(--ink-2);
  padding: 3px 11px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.hist-chip:hover {
  color: var(--primary);
  border-color: var(--primary);
}

.hist-chip.on {
  background: var(--primary-soft);
  border-color: var(--primary);
  color: var(--primary);
}
</style>
