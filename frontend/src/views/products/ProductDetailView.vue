<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Copy, MessageCircle, PenLine, RefreshCw, RotateCcw } from 'lucide-vue-next'
import {
  fetchProductDetail,
  formatProductPrice,
  offShelfProduct,
  onShelfProduct,
} from '@/api/product'
import { createConversation } from '@/api/message'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { useAuthStore } from '@/stores/auth'
import { formatUtcToLocal } from '@/utils/format'
import ProductCover from '@/components/ProductCover.vue'
import ProductEditDialog from '@/components/ProductEditDialog.vue'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const loading = ref(true)
const offShelving = ref(false)
const onShelving = ref(false)
const editVisible = ref(false)
const contacting = ref(false)
const notFound = ref(false)
const errorMessage = ref('')
const product = ref(null)
const gallery = ref([])
const activeIndex = ref(0)

const price = computed(() => formatProductPrice(product.value))
const activeImage = computed(() => gallery.value[activeIndex.value] || '')
const isOnSale = computed(() => product.value?.status === 'on_sale')
const isTakenDown = computed(() => product.value?.moderation_status === 'taken_down')
const isSeller = computed(
  () =>
    authStore.isLoggedIn &&
    Boolean(product.value?.seller_id) &&
    String(product.value.seller_id) === String(authStore.userInfo?.id || '')
)
const canOffShelf = computed(() => isSeller.value && isOnSale.value && !isTakenDown.value)
const canOnShelf = computed(() => isSeller.value && !isOnSale.value && !isTakenDown.value)
const canEdit = computed(() => isSeller.value && !isTakenDown.value)
const canContact = computed(() => isOnSale.value && Boolean(product.value?.contact_info))
const canMessage = computed(() => isOnSale.value && !isTakenDown.value && !isSeller.value)
const publishedAt = computed(() =>
  formatUtcToLocal(product.value?.created_at, { fallback: '--' })
)

function collectGallery(data) {
  const images = []
  if (data?.cover_image_url) images.push(data.cover_image_url)
  if (Array.isArray(data?.images)) images.push(...data.images)
  return [...new Set(images.filter(Boolean))]
}

async function load() {
  loading.value = true
  notFound.value = false
  errorMessage.value = ''
  product.value = null
  gallery.value = []
  activeIndex.value = 0

  try {
    const data = await fetchProductDetail(route.params.id)
    product.value = data
    gallery.value = collectGallery(data)
  } catch (error) {
    notFound.value = true
    errorMessage.value = error?.message || '商品加载失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

function selectImage(index) {
  activeIndex.value = index
}

async function copyContact() {
  const contact = product.value?.contact_info
  if (!contact) return

  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(contact)
      ElMessage.success('卖家联系方式已复制')
      return
    }
    throw new Error('clipboard unavailable')
  } catch {
    ElMessage.info(`卖家联系方式：${contact}`)
  }
}

async function contactSeller() {
  const productId = product.value?.id
  if (!productId || !canMessage.value || contacting.value) return
  if (!authStore.isLoggedIn) {
    await router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  const token = authStore.token
  contacting.value = true
  try {
    const conversation = await createConversation(productId)
    if (authStore.token === token && String(product.value?.id) === String(productId)) {
      await router.push({ name: 'Messages', params: { id: conversation.id } })
    }
  } catch {
    // Shared request interceptor reports the API error.
  } finally {
    contacting.value = false
  }
}

async function handleOffShelf() {
  if (!product.value || offShelving.value) return
  try {
    await ElMessageBox.confirm('下架后将隐藏联系方式，并从商品大厅移除。确认下架？', '下架商品', {
      confirmButtonText: '确认下架',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }

  offShelving.value = true
  try {
    await offShelfProduct(product.value.id)
    ElMessage.success('商品已下架')
    await load()
  } catch (error) {
    // request.js 已统一弹出错误提示；状态冲突时刷新最新数据
    if (error?.response?.status === 409) await load()
  } finally {
    offShelving.value = false
  }
}

async function handleOnShelf() {
  if (!product.value || onShelving.value) return
  try {
    await ElMessageBox.confirm('重新上架后该商品会回到商品大厅。确认上架？', '重新上架', {
      confirmButtonText: '确认上架',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }

  onShelving.value = true
  try {
    await onShelfProduct(product.value.id)
    ElMessage.success('商品已重新上架')
    await load()
  } catch (error) {
    // request.js 已统一弹出错误提示；状态冲突时刷新最新数据
    if (error?.response?.status === 409) await load()
  } finally {
    onShelving.value = false
  }
}

watch(() => route.params.id, load)
onMounted(load)
</script>

<template>
  <div class="ct-page detail-page">
    <PageHeader
      :back="{ to: '/products', label: '商品大厅' }"
      title="商品详情"
      description="核对商品信息，与卖家确认交易方式，在校内公共区域当面交易。"
    >
      <template #meta>
        <span class="ct-mono">编号 #{{ route.params.id }}</span>
      </template>

      <template #actions>
        <el-button :icon="RefreshCw" :loading="loading" @click="load">刷新</el-button>
      </template>
    </PageHeader>

    <section v-loading="loading" class="ct-panel detail-panel">
      <template v-if="product">
        <div class="ct-panel__body">
          <div class="product-detail">
            <div class="product-detail__media">
              <ProductCover
                :src="activeImage"
                :alt="product.title"
                :category-name="product.category_name"
                variant="hero"
              />

              <div v-if="gallery.length > 1" class="product-detail__thumbs" role="tablist">
                <button
                  v-for="(image, index) in gallery"
                  :key="image"
                  type="button"
                  role="tab"
                  :aria-selected="activeIndex === index"
                  :aria-label="`查看第 ${index + 1} 张图片`"
                  :class="['product-detail__thumb', { 'is-active': activeIndex === index }]"
                  @click="selectImage(index)"
                >
                  <ProductCover
                    :src="image"
                    :alt="`${product.title} 图片 ${index + 1}`"
                    :category-name="product.category_name"
                    variant="thumb"
                    :show-tag="false"
                  />
                </button>
              </div>
            </div>

            <div class="product-detail__info">
              <div class="product-detail__badges">
                <span class="product-detail__category">{{ product.category_name }}</span>
                <StatusTag type="product" :status="product.status" size="small" />
                <StatusTag
                  v-if="isTakenDown"
                  type="moderation"
                  status="taken_down"
                  size="small"
                />
              </div>

              <h2 class="product-detail__title">{{ product.title }}</h2>

              <p class="product-detail__price">
                <span class="product-detail__currency">¥</span>
                <span>{{ price }}</span>
              </p>

              <p v-if="isTakenDown" class="product-detail__notice">
                该商品已被管理员违规下架，联系方式与交易入口已关闭。
              </p>
              <p v-else-if="!isOnSale" class="product-detail__notice">
                该商品已下架，联系方式与交易入口已关闭。
              </p>

              <div class="ct-kv product-detail__kv">
                <div class="ct-kv__row">
                  <span class="ct-kv__label">卖家</span>
                  <span class="ct-kv__value">{{ product.seller_name }}</span>
                </div>
                <div class="ct-kv__row">
                  <span class="ct-kv__label">分类</span>
                  <span class="ct-kv__value">{{ product.category_name }}</span>
                </div>
                <div class="ct-kv__row">
                  <span class="ct-kv__label">发布时间</span>
                  <span class="ct-kv__value ct-num">{{ publishedAt }}</span>
                </div>
              </div>

              <div class="product-detail__desc">
                <span class="product-detail__desc-label">商品描述</span>
                <p>{{ product.description || '卖家暂未填写商品描述。' }}</p>
              </div>

              <div v-if="canContact" class="product-detail__contact">
                <div class="product-detail__contact-head">
                  <span>联系方式</span>
                  <el-button text size="small" :icon="Copy" @click="copyContact">
                    复制
                  </el-button>
                </div>
                <p class="ct-num">{{ product.contact_info }}</p>
              </div>
              <div v-else class="product-detail__contact is-muted">
                <span>联系方式</span>
                <p>
                  {{
                    isTakenDown
                      ? '商品违规下架，联系方式已隐藏。'
                      : !isOnSale
                        ? '商品已下架，联系方式已隐藏。'
                        : '卖家暂未提供联系方式。'
                  }}
                </p>
              </div>

              <p class="product-detail__tips">
                建议在校内公共区域当面验货交易，谨防先付款后发货等风险。
              </p>

              <div class="product-detail__actions">
                <el-button
                  v-if="canEdit"
                  :icon="PenLine"
                  @click="editVisible = true"
                >
                  编辑商品
                </el-button>
                <el-button
                  v-if="canOnShelf"
                  :icon="RotateCcw"
                  :loading="onShelving"
                  @click="handleOnShelf"
                >
                  重新上架
                </el-button>
                <el-button
                  v-if="canOffShelf"
                  type="danger"
                  plain
                  :loading="offShelving"
                  @click="handleOffShelf"
                >
                  下架商品
                </el-button>
                <el-button
                  type="primary"
                  v-if="!isSeller"
                  :disabled="!canMessage"
                  :loading="contacting"
                  :icon="MessageCircle"
                  @click="contactSeller"
                >
                  联系卖家
                </el-button>
                <el-button @click="router.push('/products')">继续逛逛</el-button>
                <el-button text type="primary" @click="router.push('/products/create')">
                  我也要发布
                </el-button>
              </div>
            </div>
          </div>
        </div>
      </template>

      <div v-else-if="notFound && !loading" class="ct-panel__body">
        <EmptyState :description="errorMessage || '该商品不存在、已下架或暂时无法加载'">
          <el-button type="primary" @click="load">重新加载</el-button>
          <el-button @click="router.push('/products')">返回商品大厅</el-button>
        </EmptyState>
      </div>
    </section>

    <ProductEditDialog
      v-model="editVisible"
      :product="product"
      @saved="load"
    />
  </div>
</template>

<style scoped>
.detail-page {
  max-width: 980px;
  margin: 0 auto;
}

.detail-panel {
  min-height: 320px;
  overflow: hidden;
}

.product-detail {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
  gap: 28px;
  align-items: start;
}

.product-detail__media {
  min-width: 0;
}

.product-detail__thumbs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.product-detail__thumb {
  width: 62px;
  height: 62px;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-sm);
  background-color: var(--ct-bg-canvas);
  cursor: pointer;
  transition: var(--ct-transition);
}

.product-detail__thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.product-detail__thumb:hover,
.product-detail__thumb.is-active {
  border-color: var(--ct-accent);
  box-shadow: 0 0 0 2px var(--ct-accent-soft);
}

.product-detail__info {
  min-width: 0;
}

.product-detail__badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.product-detail__category {
  padding: 2px 8px;
  border-radius: var(--ct-radius-sm);
  background-color: var(--ct-accent-soft);
  color: var(--ct-accent);
  font-size: var(--ct-font-size-xs);
  font-weight: 500;
  line-height: 1.6;
}

.product-detail__title {
  margin-top: 12px;
  color: var(--ct-text-primary);
  font-family: var(--ct-font-serif);
  font-size: var(--ct-font-size-2xl);
  font-weight: 600;
  line-height: 1.35;
}

.product-detail__price {
  display: flex;
  align-items: baseline;
  gap: 3px;
  margin-top: 12px;
  color: var(--ct-accent);
  font-family: var(--ct-font-serif);
  font-size: 32px;
  font-weight: 600;
  line-height: 1.1;
}

.product-detail__currency {
  font-family: var(--ct-font-sans);
  font-size: var(--ct-font-size-lg);
  font-weight: 500;
}

.product-detail__notice {
  margin-top: 10px;
  padding: 8px 10px;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-sm);
  background-color: var(--ct-info-soft);
  color: var(--ct-text-secondary);
  font-size: var(--ct-font-size-sm);
}

.product-detail__kv {
  margin-top: 16px;
  padding-top: 4px;
  border-top: 1px dashed var(--ct-border-dashed);
}

.product-detail__desc {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px dashed var(--ct-border-dashed);
}

.product-detail__desc-label {
  display: block;
  margin-bottom: 6px;
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
  font-weight: 500;
  letter-spacing: 0.04em;
}

.product-detail__desc p {
  color: var(--ct-text-secondary);
  font-size: var(--ct-font-size-sm);
  line-height: 1.75;
  white-space: pre-wrap;
}

.product-detail__contact {
  margin-top: 14px;
  padding: 10px 12px;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-md);
  background-color: var(--ct-bg-canvas);
}

.product-detail__contact-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
}

.product-detail__contact > span {
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
}

.product-detail__contact p {
  margin-top: 2px;
  color: var(--ct-text-primary);
  font-size: var(--ct-font-size-md);
  font-weight: 500;
}

.product-detail__contact.is-muted p {
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-sm);
  font-weight: 400;
}

.product-detail__tips {
  margin-top: 12px;
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
  line-height: 1.7;
}

.product-detail__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}

.product-detail__actions .el-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

@media (max-width: 760px) {
  .product-detail {
    grid-template-columns: 1fr;
    gap: 20px;
  }
}
</style>
