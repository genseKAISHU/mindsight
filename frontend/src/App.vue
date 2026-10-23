<script setup>
/**
 * 应用壳: 左侧栏 + 主内容区。
 * 主内容区限宽,聊天/洞察页可用更宽布局(由各视图自行声明)。
 */
import SideBar from './components/SideBar.vue'
</script>

<template>
  <div class="app-shell">
    <SideBar />
    <main class="app-main">
      <router-view v-slot="{ Component }">
        <component :is="Component" class="page-enter" />
      </router-view>
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
}

.app-main {
  flex: 1;
  min-width: 0;
  height: 100vh;
  overflow-y: auto;
  /* 纸面质感: 极淡的横向肌理 + 顶部光 */
  background:
    radial-gradient(1200px 480px at 70% -10%, var(--bg-raised) 0%, transparent 62%),
    var(--bg-base);
}

/* 让路由组件自身控制限宽与滚动 */
.app-main > :deep(*) {
  min-height: 100%;
}
</style>
