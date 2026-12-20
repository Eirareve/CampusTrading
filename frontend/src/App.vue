<script setup>
import { onUnmounted, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/message'

const auth = useAuthStore()
const messages = useMessageStore()

watch(
  () => auth.sessionVerified ? auth.token : '',
  (token) => messages.connect(token),
  { immediate: true },
)
onUnmounted(() => messages.disconnect())
</script>

<template>
  <router-view />
</template>
