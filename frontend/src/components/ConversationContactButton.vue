<script setup>
import { onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { MessageCircle } from 'lucide-vue-next'
import { createSubjectConversation } from '@/api/message'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/message'
const props = defineProps({
  kind: { type: String, required: true },
  subjectId: { type: [String, Number], required: true },
  label: { type: String, default: '联系发布者' },
})
const route = useRoute(), router = useRouter(), auth = useAuthStore(), messages = useMessageStore()
const loading = ref(false)
let disposed = false
onBeforeUnmount(() => { disposed = true })
async function openChat() {
  if (loading.value) return
  if (!auth.isLoggedIn) {
    await router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  const token = auth.token, kind = props.kind, id = String(props.subjectId)
  loading.value = true
  try {
    const thread = await createSubjectConversation(kind, id)
    if (disposed || auth.token !== token || props.kind !== kind || String(props.subjectId) !== id) return
    messages.invalidate()
    await router.push({ name: 'Messages', params: { id: thread.id } })
  } catch {
    // request interceptor shows the API error.
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <el-button type="primary" :icon="MessageCircle" :loading="loading" @click="openChat">{{ label }}</el-button>
</template>
