<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowLeft, ArrowRight, ImagePlus, Star, Trash2 } from 'lucide-vue-next'
import { isProductImageUrl, uploadProductImage } from '@/api/product'
import ProductCover from './ProductCover.vue'

const props = defineProps({
  modelValue: {
    type: Array,
    default: () => [],
  },
  max: {
    type: Number,
    default: 6,
  },
})

const emit = defineEmits(['update:modelValue'])

const inputRef = ref(null)
const uploading = ref(false)

const images = computed(() => (Array.isArray(props.modelValue) ? props.modelValue : []))
const canUpload = computed(() => images.value.length < props.max && !uploading.value)

function update(nextImages) {
  emit('update:modelValue', nextImages)
}

function setCover(index) {
  if (index <= 0) return
  const next = images.value.slice()
  const [cover] = next.splice(index, 1)
  next.unshift(cover)
  update(next)
}

function move(index, offset) {
  const target = index + offset
  if (target < 0 || target >= images.value.length) return
  const next = images.value.slice()
  ;[next[index], next[target]] = [next[target], next[index]]
  update(next)
}

function remove(index) {
  update(images.value.filter((_, itemIndex) => itemIndex !== index))
}

async function handleFileChange(event) {
  const file = event.target.files && event.target.files[0]
  event.target.value = ''
  if (!file) return

  if (images.value.length >= props.max) {
    ElMessage.warning(`最多上传 ${props.max} 张图片`)
    return
  }
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    ElMessage.warning('仅支持 JPEG、PNG 或 WebP 图片')
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    ElMessage.warning('图片大小不能超过 5MB')
    return
  }

  uploading.value = true
  try {
    const data = await uploadProductImage(file)
    const url = String(data?.url || '').trim()
    if (!isProductImageUrl(url)) {
      throw new Error('上传接口返回的图片地址无效')
    }
    if (images.value.includes(url)) {
      ElMessage.warning('该图片已添加')
      return
    }
    update([...images.value, url])
    ElMessage.success('图片上传成功')
  } catch (error) {
    ElMessage.error(
      error?.response?.data?.message || error?.message || '图片上传失败，请稍后重试'
    )
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="product-image-manager">
    <div v-if="images.length" class="product-image-manager__grid">
      <div
        v-for="(image, index) in images"
        :key="image"
        class="product-image-manager__item"
      >
        <div class="product-image-manager__cover">
          <ProductCover
            :src="image"
            :alt="`商品图片 ${index + 1}`"
            variant="thumb"
            :show-tag="false"
          />
          <span v-if="index === 0" class="product-image-manager__badge">封面</span>
        </div>
        <div class="product-image-manager__actions">
          <el-button
            text
            type="primary"
            size="small"
            :icon="Star"
            :disabled="index === 0"
            aria-label="设为封面"
            title="设为封面"
            @click="setCover(index)"
          />
          <el-button
            text
            size="small"
            :icon="ArrowLeft"
            :disabled="index === 0"
            aria-label="向前移动"
            title="向前移动"
            @click="move(index, -1)"
          />
          <el-button
            text
            size="small"
            :icon="ArrowRight"
            :disabled="index === images.length - 1"
            aria-label="向后移动"
            title="向后移动"
            @click="move(index, 1)"
          />
          <el-button
            text
            type="danger"
            size="small"
            :icon="Trash2"
            aria-label="删除图片"
            title="删除图片"
            @click="remove(index)"
          />
        </div>
      </div>
    </div>

    <div v-else class="product-image-manager__empty">
      <ProductCover src="" alt="暂无商品图片" variant="thumb" :show-tag="false" />
      <span>暂无图片</span>
    </div>

    <div class="product-image-manager__upload-row">
      <input
        ref="inputRef"
        class="product-image-manager__input"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        @change="handleFileChange"
      />
      <el-button
        :icon="ImagePlus"
        :loading="uploading"
        :disabled="!canUpload"
        @click="inputRef?.click()"
      >
        上传图片
      </el-button>
      <span class="product-image-manager__count">{{ images.length }} / {{ max }}</span>
    </div>

    <p class="product-image-manager__hint">
      至少 1 张、最多 6 张；首张为封面。支持 JPEG/PNG/WebP，单张不超过 5MB。
    </p>
  </div>
</template>

<style scoped>
.product-image-manager {
  width: 100%;
}

.product-image-manager__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(156px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.product-image-manager__item {
  overflow: hidden;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-md);
  background: var(--ct-bg-surface);
}

.product-image-manager__cover {
  position: relative;
}

.product-image-manager__cover :deep(.product-cover) {
  border-radius: 0;
}

.product-image-manager__badge {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--ct-accent);
  color: var(--ct-bg-surface);
  font-size: var(--ct-font-size-xs);
}

.product-image-manager__actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 4px;
  border-top: 1px solid var(--ct-border);
}

.product-image-manager__empty {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
  margin-bottom: 12px;
}

.product-image-manager__empty :deep(.item-thumb),
.product-image-manager__empty :deep(.product-cover) {
  width: 96px;
}

.product-image-manager__upload-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.product-image-manager__input {
  display: none;
}

.product-image-manager__count {
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
  font-family: var(--ct-font-mono);
}

.product-image-manager__hint {
  margin: 8px 0 0;
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
  line-height: 1.7;
}
</style>
