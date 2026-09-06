<script setup>
import { computed, reactive } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
  initial: { type: Object, default: null },
  submitText: { type: String, default: '保存' }
})
const emit = defineEmits(['submit', 'cancel'])

const form = reactive({
  type: props.initial?.type || 'note',
  content: props.initial?.content || '',
  mood: props.initial?.mood || '',
  tag_names: [...(props.initial?.tag_names || [])]
})

const isMood = computed(() => form.type === 'mood')

function onSubmit() {
  if (!form.content.trim()) {
    ElMessage.warning('内容不能为空')
    return
  }
  emit('submit', {
    type: form.type,
    content: form.content.trim(),
    mood: isMood.value ? form.mood.trim() || null : null,
    tag_names: form.tag_names
  })
}
</script>

<template>
  <el-form label-width="64px" @submit.prevent>
    <el-form-item label="类型">
      <el-radio-group v-model="form.type">
        <el-radio-button value="mood">心情卡</el-radio-button>
        <el-radio-button value="note">知识卡</el-radio-button>
      </el-radio-group>
    </el-form-item>

    <el-form-item v-if="isMood" label="情绪">
      <el-input v-model="form.mood" placeholder="如：充实 / 焦虑 / 平静" maxlength="32" />
    </el-form-item>

    <el-form-item label="内容">
      <el-input
        v-model="form.content"
        type="textarea"
        :rows="4"
        placeholder="写下此刻的想法…"
        maxlength="10000"
        show-word-limit
      />
    </el-form-item>

    <el-form-item label="标签">
      <el-select
        v-model="form.tag_names"
        multiple
        filterable
        allow-create
        default-first-option
        placeholder="输入标签后回车添加"
        style="width: 100%"
      />
    </el-form-item>

    <el-form-item>
      <el-button type="primary" @click="onSubmit">{{ submitText }}</el-button>
      <el-button @click="emit('cancel')">取消</el-button>
    </el-form-item>
  </el-form>
</template>
