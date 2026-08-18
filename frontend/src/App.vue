<template>
  <div id="app">
    <header class="app-header">
      <nav>
        <router-link to="/">录入</router-link>
        <router-link to="/timeline">时间流</router-link>
        <router-link to="/search">搜索</router-link>
        <router-link to="/chat">对话</router-link>
      </nav>
    </header>
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>

<style>
* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
    'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
  background: #f5f7fa;
  color: #303133;
}

.app-header {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  padding: 0 24px;
}

.app-header nav {
  display: flex;
  gap: 24px;
  max-width: 960px;
  margin: 0 auto;
}

.app-header nav a {
  display: inline-block;
  padding: 14px 4px;
  text-decoration: none;
  color: #606266;
}

.app-header nav a.router-link-active {
  color: #409eff;
  border-bottom: 2px solid #409eff;
}

.app-main {
  max-width: 960px;
  margin: 24px auto;
  padding: 0 24px;
}
</style>
