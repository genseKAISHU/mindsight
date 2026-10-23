/**
 * 情绪色板: 八种心境,前后端共用的名称约定。
 * score 用于情绪曲线: 正值向阳,负值向阴。
 * 变量名对应 tokens.css 中的 --mood-* 色板。
 */
export const MOODS = [
  { key: '开心', desc: '明亮、雀跃', score: 2, cssVar: '--mood-kaixin', icon: '☀' },
  { key: '感动', desc: '温热、柔软', score: 1.5, cssVar: '--mood-gandong', icon: '❦' },
  { key: '平静', desc: '安稳、澄澈', score: 1, cssVar: '--mood-pingjing', icon: '≋' },
  { key: '平淡', desc: '无波、如常', score: 0, cssVar: '--mood-pingdan', icon: '·' },
  { key: '疲惫', desc: '沉重、倦怠', score: -1, cssVar: '--mood-pibei', icon: '☾' },
  { key: '焦虑', desc: '紧绷、不安', score: -1.5, cssVar: '--mood-jiaolv', icon: '⚡' },
  { key: '低落', desc: '下沉、灰蒙', score: -2, cssVar: '--mood-diluo', icon: '☂' },
  { key: '愤怒', desc: '灼热、翻涌', score: -2.5, cssVar: '--mood-fennu', icon: '✹' }
]

const MOOD_MAP = Object.fromEntries(MOODS.map((m) => [m.key, m]))

/** 按情绪名取色(返回 CSS 变量引用);未知情绪回退为主色 */
export function moodColor(mood) {
  return `var(${MOOD_MAP[mood]?.cssVar || '--primary'})`
}

export function moodScore(mood) {
  return MOOD_MAP[mood]?.score ?? null
}

export function isKnownMood(mood) {
  return Boolean(mood) && mood in MOOD_MAP
}
