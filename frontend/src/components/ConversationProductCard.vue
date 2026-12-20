<script setup>
import { computed, ref, watch } from 'vue'
import { ChevronRight, RefreshCw } from 'lucide-vue-next'
import { fetchProductDetail, formatProductPrice } from '@/api/product'
import ProductCover from '@/components/ProductCover.vue'
import StatusTag from '@/components/StatusTag.vue'

const props = defineProps({
  conversation: { type: Object, required: true },
  refreshKey: { type: Number, default: 0 },
})

const product = ref(null)
const loading = ref(false)
const unavailable = ref(false)
const retryKey = ref(0)
const productId = computed(() => String(props.conversation.product_id || ''))
const title = computed(() => product.value?.title || props.conversation.product_title || '关联商品')
const price = computed(() => product.value?.price_cents == null ? '' : formatProductPrice(product.value))
const status = computed(() => product.value?.status || props.conversation.product_status)
const takenDown = computed(() => product.value?.moderation_status === 'taken_down')

watch(
  [productId, () => props.conversation.product_status, () => props.refreshKey, retryKey],
  async ([id], _, onCleanup) => {
    const controller = new AbortController()
    let current = true
    onCleanup(() => {
      current = false
      controller.abort()
    })

    // Never display the previous conversation's product while a new one loads.
    if (String(product.value?.id || '') !== id) product.value = null
    unavailable.value = false
    if (!id) {
      loading.value = false
      return
    }

    loading.value = true
    try {
      const detail = await fetchProductDetail(id, {
        signal: controller.signal,
        skipErrorToast: true,
        skipAuthRedirect: true,
      })
      if (!current) return
      if (String(detail?.id || '') !== id) throw new Error('Invalid product detail')
      product.value = detail
    } catch {
      if (!current) return
      // The historical conversation is still usable even if the product
      // cannot be retrieved. Do not present an old price as a current price.
      product.value = null
      unavailable.value = true
    } finally {
      if (current) loading.value = false
    }
  },
  { immediate: true },
)
</script>

<template>
  <section class="conversation-product" aria-label="本次交易商品">
    <div class="conversation-product__cover">
      <ProductCover
        :src="product?.cover_image_url || ''"
        :alt="title"
        :category-name="product?.category_name || ''"
        variant="thumb"
        :show-tag="false"
      />
    </div>
    <div class="conversation-product__info">
      <div class="conversation-product__top">
        <h3 :title="title">{{ title }}</h3>
        <StatusTag v-if="takenDown" type="moderation" status="taken_down" size="small" />
        <StatusTag v-else-if="!unavailable && status" type="product" :status="status" size="small" />
        <span v-else-if="unavailable" class="conversation-product__muted">详情暂不可用</span>
      </div>
      <div class="conversation-product__meta">
        <strong v-if="price" class="conversation-product__price">¥{{ price }}</strong>
        <span v-else class="conversation-product__muted">{{ loading ? '正在加载价格…' : '价格暂不可用' }}</span>
        <span v-if="product?.category_name">{{ product.category_name }}</span>
        <span v-if="product?.seller_name">卖家：{{ product.seller_name }}</span>
      </div>
      <p v-if="product?.description" class="conversation-product__description" :title="product.description">
        {{ product.description }}
      </p>
      <p v-else class="conversation-product__description">商品编号 #{{ productId }}</p>
    </div>
    <router-link
      v-if="product && !takenDown"
      class="conversation-product__action"
      :to="{ name: 'ProductDetail', params: { id: productId } }"
    >
      查看商品 <ChevronRight :size="15" :stroke-width="1.7" aria-hidden="true" />
    </router-link>
    <el-button
      v-else-if="unavailable"
      text
      :icon="RefreshCw"
      @click="retryKey++"
    >重试</el-button>
  </section>
</template>

<style scoped>
.conversation-product {
  flex-shrink: 0;
  display: grid;
  grid-template-columns: 78px minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--ct-border);
  background: var(--ct-bg-surface);
}
.conversation-product__cover {
  width: 78px;
  height: 78px;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-sm);
  overflow: hidden;
}
.conversation-product__info { min-width: 0; }
.conversation-product__top { display: flex; align-items: center; gap: 8px; }
.conversation-product__top h3 {
  color: var(--ct-text-primary);
  font-size: 15px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin: 0;
  min-width: 0;
}
.conversation-product__top :deep(.ct-status-tag) { flex-shrink: 0; }
.conversation-product__meta {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin: 5px 0;
  white-space: nowrap;
  overflow: hidden;
  color: var(--ct-text-secondary);
  font-size: 12px;
}
.conversation-product__meta > span { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.conversation-product__price {
  flex-shrink: 0;
  color: var(--ct-accent);
  font-size: 20px;
  font-weight: 600;
  font-family: var(--ct-font-serif);
}
.conversation-product__description, .conversation-product__muted {
  color: var(--ct-text-tertiary);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin: 0;
}
.conversation-product__action {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 6px 10px;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-sm);
  background: var(--ct-bg-canvas);
  color: var(--ct-accent);
  font-size: 13px;
  white-space: nowrap;
}
.conversation-product__action:hover { background: var(--ct-bg-subtle); border-color: var(--ct-border-strong); }
@media (max-width: 760px) {
  .conversation-product { padding: 9px 12px; grid-template-columns: 58px minmax(0, 1fr) auto; gap: 9px; }
  .conversation-product__cover { width: 58px; height: 58px; }
  .conversation-product__top h3 { font-size: 13px; }
  .conversation-product__price { font-size: 17px; }
  .conversation-product__meta > span:last-child:not(.conversation-product__muted) { display: none; }
  .conversation-product__description { display: none; }
  .conversation-product__action { font-size: 12px; padding: 5px 6px; }
}
</style>
