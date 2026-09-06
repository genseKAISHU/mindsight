<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import CardForm from '../components/CardForm.vue'
import { createCard } from '../api/cards'

const formKey = ref(0)

async function onSubmit(payload) {
  try {
    await createCard(payload)
    ElMessage.success('已保存')
    formKey.value += 1
  } catch (e) {
    ElMessage.error(e.message)
  }
}
</script>

<template>
  <div>
    <h1>录入</h1>
    <el-card>
      <CardForm :key="formKey" submit-text="保存卡片" @submit="onSubmit" />
    </el-card>
  </div>
</template>
