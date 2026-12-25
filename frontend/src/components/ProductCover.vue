<script setup>
import { imagePath } from '@/public-images.mjs'
import HostedImage from '@/components/HostedImage.vue'
import { computed, ref, watch } from 'vue'
import { ImageOff } from 'lucide-vue-next'

const props = defineProps({
  src: {
    type: String,
    default: '',
  },
  alt: {
    type: String,
    default: '商品图片',
  },
  categoryName: {
    type: String,
    default: '',
  },
  variant: {
    type: String,
    default: 'card',
    validator: (value) => ['card', 'hero', 'thumb'].includes(value),
  },
  showTag: {
    type: Boolean,
    default: true,
  },
})

const reference = computed(() => props.src?.startsWith('/static/uploads/products/') && !!imagePath(props.src))
const failed = ref(false)

watch(
  () => props.src,
  () => {
    failed.value = false
  }
)

const hasSrc = computed(() => Boolean(String(props.src || '').trim()))
const showImage = computed(() => hasSrc.value && !failed.value)
const state = computed(() => {
  if (!hasSrc.value) return 'empty'
  return failed.value ? 'error' : 'image'
})
const stateText = computed(() => (state.value === 'error' ? '图像加载失败' : '暂无图片'))

const tone = computed(() => {
  const name = props.categoryName
  if (name.includes('书')) return 'books'
  if (name.includes('数码') || name.includes('电子')) return 'electronics'
  if (name.includes('生活')) return 'daily'
  if (name.includes('运动') || name.includes('户外')) return 'sports'
  if (name.includes('服饰') || name.includes('鞋') || name.includes('包')) return 'clothing'
  if (name.includes('其他')) return 'others'
  return 'default'
})

function handleError() {
  failed.value = true
}
</script>

<template>
  <div
    :class="[
      'product-cover',
      `is-${tone}`,
      `is-${variant}`,
      `is-${state}`,
    ]"
  >
    <HostedImage
      v-if="showImage"
      :src="src"
      :alt="alt"
      class="product-cover__img"
      :class="{ 'is-reference': reference }"
      :loading="variant === 'hero' ? 'eager' : 'lazy'"
      @error="handleError"
    />

    <div v-else class="product-cover__fallback">
      <ImageOff :size="variant === 'hero' ? 34 : variant === 'thumb' ? 15 : 24" :stroke-width="1.5" />
      <span class="product-cover__status">{{ stateText }}</span>
      <span v-if="variant !== 'thumb' && categoryName" class="product-cover__category">
        {{ categoryName }}
      </span>
    </div>

    <span v-if="showImage && reference && variant !== 'thumb'" class="product-cover__source">网络参考图</span>
    <span v-if="showImage && showTag && categoryName" class="product-cover__tag">
      {{ categoryName }}
    </span>
  </div>
</template>

<style scoped>
.product-cover {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border-radius: var(--ct-radius-md);
  border: 1px solid var(--ct-border);
  background-color: var(--ct-bg-canvas);
  isolation: isolate;
}

.product-cover__img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  transition: transform 320ms ease;
}

.product-cover__img.is-reference {
  object-fit: contain;
  background: white;
}

.product-cover__source {
  position: absolute;
  right: 8px;
  bottom: 8px;
  padding: 2px 6px;
  border-radius: 4px;
  background: rgb(255 255 255 / 90%);
  color: #665c51;
  font-size: 11px;
}

.product-cover__fallback {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 16px;
  text-align: center;
  background:
    linear-gradient(135deg, rgba(255, 255, 255, 0.48), transparent 62%),
    var(--cover-bg, var(--ct-bg-subtle));
  color: var(--cover-ink, var(--ct-text-secondary));
}

.product-cover__fallback::before {
  content: '';
  position: absolute;
  inset: 10px;
  border: 1px dashed currentColor;
  border-radius: calc(var(--ct-radius-md) - 2px);
  opacity: 0.22;
  pointer-events: none;
}

.product-cover__status {
  position: relative;
  font-family: var(--ct-font-serif);
  font-size: var(--ct-font-size-sm);
  font-weight: 600;
  letter-spacing: 0.04em;
}

.product-cover__category {
  position: relative;
  font-family: var(--ct-font-mono);
  font-size: 10px;
  letter-spacing: 0.12em;
  opacity: 0.62;
}

.product-cover.is-error .product-cover__fallback {
  color: var(--ct-danger, #8f4a43);
}

.product-cover__tag {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 1;
  padding: 2px 8px;
  border: 1px solid rgba(255, 254, 251, 0.5);
  border-radius: var(--ct-radius-round);
  background-color: rgba(30, 26, 23, 0.62);
  color: #fffefb;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.6;
  backdrop-filter: blur(4px);
}

.product-cover.is-hero .product-cover__status {
  font-size: var(--ct-font-size-md);
}

.product-cover.is-thumb {
  aspect-ratio: auto;
  height: 100%;
  border: 0;
  border-radius: 0;
  background-color: var(--ct-bg-subtle);
}

.product-cover.is-thumb .product-cover__fallback {
  gap: 3px;
  padding: 4px;
}

.product-cover.is-thumb .product-cover__fallback::before {
  inset: 4px;
}

.product-cover.is-thumb .product-cover__status {
  font-size: 9px;
  font-weight: 500;
  line-height: 1.2;
}

.product-cover.is-books {
  --cover-bg: linear-gradient(145deg, #e6eee7, #d3e0d7);
  --cover-ink: #3f5b4a;
}

.product-cover.is-electronics {
  --cover-bg: linear-gradient(145deg, #e6eaee, #d3dbe2);
  --cover-ink: #435564;
}

.product-cover.is-daily {
  --cover-bg: linear-gradient(145deg, #f2ead9, #e6d9be);
  --cover-ink: #6f5a34;
}

.product-cover.is-sports {
  --cover-bg: linear-gradient(145deg, #e2ece5, #cadccf);
  --cover-ink: #3d5e49;
}

.product-cover.is-clothing {
  --cover-bg: linear-gradient(145deg, #f0e6e5, #e1d0ce);
  --cover-ink: #6d4c48;
}

.product-cover.is-others {
  --cover-bg: linear-gradient(145deg, #efe8df, #e2d5c7);
  --cover-ink: #5f5144;
}

.product-cover.is-default {
  --cover-bg: linear-gradient(145deg, #f2ede5, #e6ddd1);
  --cover-ink: #5b5147;
}
</style>
