<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import CardForm from '../components/CardForm.vue'
import { deleteCard, listCards, updateCard } from '../api/cards'

const cards = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)

const editDialogVisible = ref(false)
const editingCard = ref(null)

async function load(append = false) {
  loading.value = true
  try {
    const { data } = await listCards({ page: page.value, page_size: pageSize })
    total.value = data.total
    cards.value = append ? [...cards.value, ...data.items] : data.items
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function loadMore() {
  page.value += 1
  load(true)
}

function openEdit(card) {
  editingCard.value = card
  editDialogVisible.value = true
}

async function onSubmitEdit(payload) {
  try {
    await updateCard(editingCard.value.id, payload)
    ElMessage.success('已更新')
    editDialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

async function onDelete(card) {
  try {
    await ElMessageBox.confirm('确定删除这张卡片吗？', '提示', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCard(card.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

function formatTime(value) {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

onMounted(() => load())
</script>

<template>
  <div>
    <h1>时间流</h1>

    <el-empty v-if="!loading && cards.length === 0" description="还没有卡片，去录入一张吧" />

    <div v-loading="loading" class="card-list">
      <el-card v-for="card in cards" :key="card.id" class="card-item" shadow="hover">
        <div class="card-head">
          <el-tag :type="card.type === 'mood' ? 'warning' : 'primary'" size="small">
            {{ card.type === 'mood' ? '心情' : '知识' }}
          </el-tag>
          <el-tag v-if="card.mood" type="danger" size="small" effect="plain">{{ card.mood }}</el-tag>
          <span class="card-time">{{ formatTime(card.created_at) }}</span>
        </div>
        <p class="card-content">{{ card.content }}</p>
        <div class="card-foot">
          <div class="card-tags">
            <el-tag v-for="tag in card.tag_names" :key="tag" size="small" effect="plain">
              {{ tag }}
            </el-tag>
          </div>
          <div class="card-actions">
            <el-button size="small" @click="openEdit(card)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="onDelete(card)">删除</el-button>
          </div>
        </div>
      </el-card>
    </div>

    <div v-if="cards.length < total" class="load-more">
      <el-button :loading="loading" @click="loadMore">加载更多</el-button>
    </div>

    <el-dialog v-model="editDialogVisible" title="编辑卡片" width="560px">
      <CardForm
        v-if="editingCard"
        :initial="editingCard"
        submit-text="更新"
        @submit="onSubmitEdit"
        @cancel="editDialogVisible = false"
      />
    </el-dialog>
  </div>
</template>

<style scoped>
.card-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 80px;
}

.card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.card-time {
  margin-left: auto;
  font-size: 12px;
  color: #909399;
}

.card-content {
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
  color: #303133;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 12px;
}

.card-tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.load-more {
  margin-top: 16px;
  text-align: center;
}
</style>
