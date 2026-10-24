<script setup>
/**
 * 应用壳: 左侧栏 + 主内容区 + 环境背景画布(星网/墨尘)。
 * 主内容区限宽,聊天/洞察页可用更宽布局(由各视图自行声明)。
 */
import SideBar from './components/SideBar.vue'
import StarfieldCanvas from './components/StarfieldCanvas.vue'
</script>

<template>
  <div class="app-shell">
    <StarfieldCanvas />
    <SideBar />
    <main class="app-main">
      <router-view v-slot="{ Component }">
        <transition name="route" mode="out-in">
          <component :is="Component" class="page-enter" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
  position: relative;
  z-index: 1;
}

.app-main {
  flex: 1;
  min-width: 0;
  height: 100vh;
  overflow-y: auto;
  position: relative;
  /* 纸面质感: 纸纹颗粒(烘进背景,透明度在 SVG 内控制在 3.5%)+ 顶部柔光 + 底色 */
  background-image:
    radial-gradient(1200px 480px at 70% -10%, var(--bg-raised) 0%, transparent 62%),
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.035'/%3E%3C/svg%3E");
  background-color: var(--bg-base);
  background-attachment: local, fixed;
}

/* 让路由组件自身控制限宽与滚动 */
.app-main > :deep(*) {
  min-height: 100%;
}

/* 路由切换: 轻柔的升幕 */
.route-enter-active,
.route-leave-active {
  transition: opacity 280ms var(--ease-out), transform 280ms var(--ease-out);
}

.route-enter-from {
  opacity: 0;
  transform: translateY(14px);
}

.route-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
</style>
