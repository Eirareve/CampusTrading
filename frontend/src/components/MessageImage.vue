<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { fetchMessageImage } from '@/api/message'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({
  conversationId: { type: String, required: true },
  messageId: { type: String, required: true },
})
const auth = useAuthStore()
const url = ref('')
const failed = ref(false)
let controller = null

function release() {
  controller?.abort()
  controller = null
  if (url.value) URL.revokeObjectURL(url.value)
  url.value = ''
}

async function load() {
  release()
  failed.value = false
  if (!auth.token) return
  const current = new AbortController()
  controller = current
  try {
    const image = await fetchMessageImage(props.conversationId, props.messageId, {
      signal: current.signal,
      skipErrorToast: true,
      skipAuthRedirect: true,
    })
    if (controller !== current) return
    if (!(image instanceof Blob) || image.type !== 'image/jpeg') throw new Error('Invalid image')
    url.value = URL.createObjectURL(image)
  } catch {
    if (controller === current) failed.value = true
  }
}

watch(() => [props.conversationId, props.messageId, auth.token], load, { immediate: true })
onBeforeUnmount(release)
</script>

<template>
  <div class="private-image">
    <el-image
      v-if="url"
      :src="url"
      :preview-src-list="[url]"
      preview-teleported
      fit="contain"
      alt="私信图片，点击查看大图"
      class="private-image__content"
    >
      <template #error><el-button text @click="load">图片显示失败，重试</el-button></template>
    </el-image>
    <el-button v-else-if="failed" text @click="load">图片加载失败，重试</el-button>
    <span v-else>图片加载中…</span>
  </div>
</template>

<style scoped>
.private-image {
  width: min(220px, 52vw);
  height: 158px;
  display: grid;
  place-items: center;
  border: 1px solid var(--ct-border);
  border-radius: 10px;
  overflow: hidden;
  background: var(--ct-bg-surface);
  color: var(--ct-text-tertiary);
  font-size: 12px;
}
.private-image__content { width: 100%; height: 100%; cursor: zoom-in; }
</style>
