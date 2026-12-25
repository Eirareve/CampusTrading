<script setup>
import { computed, ref, watch } from 'vue'
import { imagePath } from '@/public-images.mjs'

const props = defineProps({ src: { type: String, default: '' } })
const emit = defineEmits(['error'])
const useLocal = ref(false)
watch(() => props.src, () => { useLocal.value = false })

const url = computed(() => {
  const path = imagePath(props.src)
  if (!import.meta.env.PROD || useLocal.value || !path) return props.src
  return 'https://campus-trading-images.onrender.com' + path
})

function onError(event) {
  if (url.value !== props.src) useLocal.value = true
  else emit('error', event)
}
</script>

<template>
  <img :key="url" :src="url" decoding="async" @error="onError" />
</template>
