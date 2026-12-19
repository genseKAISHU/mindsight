<script setup>
/**
 * 手绘感线性图标集: 统一 24×24 视窗、1.7 描边、圆角端点。
 * 用法: <AppIcon name="today" :size="18" />
 */
defineProps({
  name: { type: String, required: true },
  size: { type: [Number, String], default: 20 }
})
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.7"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <!-- 今日: 一支落于纸上的笔 -->
    <template v-if="name === 'today'">
      <path d="M4 20l1-4.5L15.5 5a2.1 2.1 0 0 1 3 3L8 18.5 4 20z" />
      <path d="M13.5 7l3 3" />
    </template>

    <!-- 时间流: 三条向右流动的河 -->
    <template v-else-if="name === 'timeline'">
      <path d="M4 7h11" />
      <path d="M4 12h16" />
      <path d="M4 17h8" />
      <circle cx="18.5" cy="7" r="1.6" />
      <circle cx="15.5" cy="17" r="1.6" />
    </template>

    <!-- 搜索: 放大镜里的一颗星 -->
    <template v-else-if="name === 'search'">
      <circle cx="10.5" cy="10.5" r="6" />
      <path d="M15.2 15.2L20 20" />
      <path d="M10.5 7.8l.8 1.7 1.9.3-1.4 1.3.3 1.9-1.6-.9-1.7.9.3-1.9-1.3-1.3 1.9-.3z" stroke-width="1.1" />
    </template>

    <!-- 对话: 一枚气泡与回声 -->
    <template v-else-if="name === 'chat'">
      <path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v7a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4A2.5 2.5 0 0 1 4 13.5z" />
      <path d="M8.5 9.5h7" />
      <path d="M8.5 12.5h4" />
    </template>

    <!-- 漫步: 风的足迹 -->
    <template v-else-if="name === 'stroll'">
      <path d="M4 17c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2" />
      <path d="M4 12c2.5 0 2.5-2 5-2s2.5 2 5 2" />
      <path d="M8 5.5c1.2-.8 2.2-.8 3.4 0s2.2.8 3.4 0" />
    </template>

    <!-- 洞察: 晶体与星芒 -->
    <template v-else-if="name === 'insights'">
      <path d="M12 3l4.5 5v8L12 21l-4.5-5V8z" />
      <path d="M12 3v18" stroke-dasharray="2 3" />
      <path d="M7.5 8h9" />
    </template>

    <!-- 标签 -->
    <template v-else-if="name === 'tag'">
      <path d="M4 4h7l9 9-7 7-9-9z" />
      <circle cx="8.2" cy="8.2" r="1.3" />
    </template>

    <!-- 太阳 -->
    <template v-else-if="name === 'sun'">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5 5l1.4 1.4M17.6 17.6L19 19M19 5l-1.4 1.4M6.4 17.6L5 19" />
    </template>

    <!-- 月亮 -->
    <template v-else-if="name === 'moon'">
      <path d="M20 13.5A8 8 0 1 1 10.5 4 6.5 6.5 0 0 0 20 13.5z" />
    </template>

    <!-- 关闭 -->
    <template v-else-if="name === 'close'">
      <path d="M6 6l12 12M18 6L6 18" />
    </template>

    <!-- 发送: 纸飞机 -->
    <template v-else-if="name === 'send'">
      <path d="M4 11.5L20 4l-7.5 16-2-6.5z" />
      <path d="M10.5 13.5L20 4" />
    </template>

    <!-- 心情水滴 -->
    <template v-else-if="name === 'mood'">
      <path d="M12 3.5s6.5 6.6 6.5 11a6.5 6.5 0 0 1-13 0c0-4.4 6.5-11 6.5-11z" />
      <path d="M9.5 15a3 3 0 0 0 5 0" />
    </template>

    <!-- 知识书卷 -->
    <template v-else-if="name === 'note'">
      <path d="M5 4h11a2 2 0 0 1 2 2v14H7a2 2 0 0 1-2-2z" />
      <path d="M8 8h7M8 11.5h7M8 15h4" />
    </template>

    <!-- 富文本预览 -->
    <template v-else-if="name === 'preview'">
      <rect x="4" y="5" width="16" height="14" rx="2" />
      <path d="M7 9h10M7 12h7M7 15h4" />
    </template>

    <!-- Markdown 代码符号 -->
    <template v-else-if="name === 'code'">
      <path d="M9 7L4 12l5 5M15 7l5 5-5 5" />
    </template>

    <!-- 编辑 -->
    <template v-else-if="name === 'edit'">
      <path d="M4 20l1-4L16 5a2 2 0 0 1 3 3L8 19z" />
    </template>

    <!-- 设置齿轮 -->
    <template v-else-if="name === 'gear'">
      <circle cx="12" cy="12" r="3.2" />
      <path d="M12 2.8l1 2.6 2.7-.8 1.5 2.4-2 1.9 2 1.9-1.5 2.4-2.7-.8-1 2.6h-.1l-1-2.6-2.7.8-1.5-2.4 2-1.9-2-1.9 1.5-2.4 2.7.8 1-2.6z" stroke-width="1.2" />
    </template>

    <!-- 下载 -->
    <template v-else-if="name === 'download'">
      <path d="M12 4v10" />
      <path d="M8 11l4 4 4-4" />
      <path d="M5 19h14" />
    </template>

    <!-- 上传 -->
    <template v-else-if="name === 'upload'">
      <path d="M12 15V5" />
      <path d="M8 8l4-4 4 4" />
      <path d="M5 19h14" />
    </template>

    <!-- 删除 -->
    <template v-else-if="name === 'trash'">
      <path d="M5 7h14" />
      <path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
      <path d="M7 7l1 13h8l1-13" />
    </template>

    <!-- 火焰(连续记录) -->
    <template v-else-if="name === 'flame'">
      <path d="M12 3c1 3.5-3 4.5-3 8a3.5 3.5 0 0 0 7 0c0-1.5-.8-2.5-1.5-3.5.5 2-1 2.5-1 1 0-1.5-.5-3.5-1.5-5.5z" />
      <path d="M6.5 13.5A6.5 6.5 0 0 0 12 21a6.5 6.5 0 0 0 5.5-7.5" />
    </template>

    <!-- 印章品牌标: 三张错落的卡 -->
    <template v-else-if="name === 'brand'">
      <rect x="4" y="4" width="9" height="11" rx="2" transform="rotate(-6 8.5 9.5)" />
      <rect x="8" y="7" width="10" height="12" rx="2" transform="rotate(4 13 13)" />
    </template>
  </svg>
</template>
