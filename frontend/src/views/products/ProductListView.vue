<script setup>
import HostedImage from '@/components/HostedImage.vue'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Plus, RefreshCw } from 'lucide-vue-next'
import {
  PRODUCT_CATEGORIES,
  fetchProductCategories,
  fetchProductsPage,
  formatProductPrice,
} from '@/api/product'
import AppPagination from '@/components/AppPagination.vue'
import EditorialIllustration from '@/components/EditorialIllustration.vue'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import SearchBar from '@/components/SearchBar.vue'
import StatusTag from '@/components/StatusTag.vue'
import ProductCover from '@/components/ProductCover.vue'

const router = useRouter()

const keyword = ref('')
const selectedCategory = ref(null)
const sortMode = ref('created_at:desc')
const page = ref(1)
const pageSize = ref(12)
const items = ref([])
const total = ref(0)
const categories = ref(PRODUCT_CATEGORIES.map((category) => ({ ...category })))
const loading = ref(true)
const loadError = ref('')

const quickCategories = computed(() => [
  { label: '全部闲置', value: null },
  ...categories.value.map((category) => ({
    label: category.name,
    value: category.id,
  })),
])

const hasFilters = computed(
  () => Boolean(keyword.value.trim()) || selectedCategory.value != null
)

async function loadCategories() {
  categories.value = await fetchProductCategories()
}

async function loadProducts() {
  loading.value = true
  loadError.value = ''

  try {
    const [sort, order] = sortMode.value.split(':')
    const data = await fetchProductsPage({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value,
      category_id: selectedCategory.value,
      sort,
      order,
    })
    items.value = data.items
    total.value = data.total

    // 服务端分页后当前页可能越界，回到第一页重新取数
    if (page.value > 1 && items.value.length === 0 && total.value > 0) {
      page.value = 1
      await loadProducts()
    }
  } catch (error) {
    items.value = []
    total.value = 0
    loadError.value =
      error?.response?.data?.message ||
      error?.message ||
      '商品加载失败，请确认后端与数据库已启动'
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  loadProducts()
}

function handleCategoryChange() {
  // 兼容 Element Plus 清空时可能给出的 '' / undefined
  if (selectedCategory.value === '' || selectedCategory.value === undefined) {
    selectedCategory.value = null
  }
  page.value = 1
  loadProducts()
}

function selectCategory(value) {
  selectedCategory.value = value
  page.value = 1
  loadProducts()
}

function handleSortChange() {
  page.value = 1
  loadProducts()
}

function handlePageChange(payload) {
  page.value = payload.page
  pageSize.value = payload.pageSize
  loadProducts()
}

function clearFilters() {
  keyword.value = ''
  selectedCategory.value = null
  page.value = 1
  loadProducts()
}

onMounted(() => {
  loadCategories()
  loadProducts()
})
</script>

<template>
  <div class="ct-page">
    <PageHeader
      eyebrow="01 · 二手交易"
      title="商品大厅"
      description="浏览同校师生发布的闲置物品，按分类与关键词快速筛选，线下当面交易。"
    >
      <template #actions>
        <el-button type="primary" round class="hall-btn" @click="router.push('/products/create')">
          <Plus :size="15" :stroke-width="1.5" />
          <span>发布商品</span>
        </el-button>
      </template>
    </PageHeader>

    <section class="hall-showcase" aria-label="商品分类导航">
      <div class="hall-showcase__thumb" aria-hidden="true">
        <HostedImage
          src="/illustrations/campus-desk-books.jpg"
          alt=""
          class="hall-showcase__img is-cropped"
        />
      </div>

      <div class="hall-showcase__body">
        <span class="hall-showcase__title">校园闲置分类索引</span>
        <p class="hall-showcase__desc">
          教材教辅、数码外设与宿舍日用，按分类快速浏览同校师生发布的闲置好物。
        </p>
        <div class="hall-showcase__tabs" role="tablist" aria-label="快捷分类筛选">
          <button
            v-for="item in quickCategories"
            :key="String(item.value)"
            type="button"
            :class="['hall-chip', { 'is-active': selectedCategory === item.value }]"
            @click="selectCategory(item.value)"
          >
            {{ item.label }}
          </button>
        </div>
      </div>

      <EditorialIllustration scene="stamp" :size="76" class="hall-showcase__stamp" />
    </section>

    <SearchBar
      v-model="keyword"
      placeholder="搜索商品标题或描述，例如「鼠标」「教材」"
      :maxlength="64"
      @search="handleSearch"
    >
      <template #filters>
        <el-select
          v-model="selectedCategory"
          clearable
          placeholder="全部分类"
          style="width: 140px"
          :value-on-clear="null"
          @change="handleCategoryChange"
        >
          <el-option
            v-for="category in categories"
            :key="category.id"
            :label="category.name"
            :value="category.id"
          />
        </el-select>
        <el-select
          v-model="sortMode"
          aria-label="排序方式"
          style="width: 150px"
          @change="handleSortChange"
        >
          <el-option label="最新发布" value="created_at:desc" />
          <el-option label="最早发布" value="created_at:asc" />
          <el-option label="价格从低到高" value="price:asc" />
          <el-option label="价格从高到低" value="price:desc" />
        </el-select>
      </template>
    </SearchBar>

    <section class="ct-panel product-panel">
      <div class="ct-panel__header">
        <span class="ct-panel__title">
          全部商品
          <span class="product-panel__count ct-num">{{ total }}</span>
        </span>
        <div class="ct-panel__aside">
          <span class="product-panel__hint">仅展示在售商品</span>
          <StatusTag type="product" status="on_sale" size="small" />
        </div>
      </div>

      <div v-loading="loading" class="ct-panel__body product-panel__body">
        <div v-if="loadError && !loading" class="product-panel__state">
          <EmptyState scene="archive-empty" :description="loadError">
            <el-button type="primary" :icon="RefreshCw" @click="loadProducts">
              重新加载
            </el-button>
          </EmptyState>
        </div>

        <div v-else-if="items.length" class="product-grid">
          <router-link
            v-for="item in items"
            :key="item.id"
            :to="`/products/${item.id}`"
            class="product-card"
          >
            <ProductCover
              :src="item.cover_image_url"
              :alt="item.title"
              :category-name="item.category_name"
            />

            <div class="product-card__body">
              <div class="product-card__top">
                <span class="product-card__category">{{ item.category_name }}</span>
                <StatusTag type="product" :status="item.status" size="small" />
              </div>

              <h3 class="product-card__title">{{ item.title }}</h3>

              <p class="product-card__price">
                <span class="product-card__currency">¥</span>
                <span>{{ formatProductPrice(item) }}</span>
              </p>

              <div class="product-card__foot">
                <span class="product-card__seller">卖家 {{ item.seller_name }}</span>
                <span class="product-card__more">
                  查看详情
                  <ArrowRight :size="13" :stroke-width="1.5" />
                </span>
              </div>
            </div>
          </router-link>
        </div>

        <EmptyState
          v-else-if="!loading"
          scene="books"
          :description="
            hasFilters
              ? '没有找到符合条件的商品，换个关键词或分类试试'
              : '还没有在售的闲置，成为第一个发布的同学吧'
          "
        >
          <el-button v-if="hasFilters" @click="clearFilters">清除筛选</el-button>
          <el-button type="primary" round @click="router.push('/products/create')">
            发布商品
          </el-button>
        </EmptyState>
      </div>

      <div v-if="total > 0" class="ct-panel__footer">
        <AppPagination
          v-model:page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[8, 12, 24, 48]"
          @change="handlePageChange"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
:deep(.hall-btn > span) {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.product-panel__body {
  min-height: 320px;
  padding: 18px 20px;
}

.product-panel__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 20px;
  margin-left: 6px;
  padding: 0 7px;
  border-radius: var(--ct-radius-round);
  background-color: var(--ct-accent-soft);
  color: var(--ct-accent);
  font-family: var(--ct-font-mono);
  font-size: 11px;
  font-weight: 600;
  vertical-align: 1px;
}

.product-panel__state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 260px;
}

.ct-panel__aside {
  display: flex;
  align-items: center;
  gap: 10px;
}

.product-panel__hint {
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
}

.product-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

.product-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-lg);
  background-color: var(--ct-bg-surface);
  color: inherit;
  transition: var(--ct-transition);
}

.product-card:hover {
  transform: translateY(-2px);
  border-color: var(--ct-border-strong);
  box-shadow: var(--ct-shadow-md);
}

.product-card__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 7px;
  padding: 12px 14px 14px;
}

.product-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.product-card__category {
  overflow: hidden;
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-card__title {
  display: -webkit-box;
  overflow: hidden;
  min-height: 2.9em;
  color: var(--ct-text-primary);
  font-size: var(--ct-font-size-md);
  font-weight: 600;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  transition: var(--ct-transition);
}

.product-card:hover .product-card__title {
  color: var(--ct-accent);
}

.product-card__price {
  display: flex;
  align-items: baseline;
  gap: 2px;
  color: var(--ct-accent);
  font-family: var(--ct-font-serif);
  font-size: var(--ct-font-size-xl);
  font-weight: 600;
  line-height: 1.2;
}

.product-card__currency {
  font-family: var(--ct-font-sans);
  font-size: var(--ct-font-size-sm);
  font-weight: 500;
}

.product-card__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: auto;
  padding-top: 9px;
  border-top: 1px dashed var(--ct-border-dashed);
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
}

.product-card__seller {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-card__more {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  gap: 2px;
  color: var(--ct-text-secondary);
  transition: var(--ct-transition);
}

.product-card:hover .product-card__more {
  color: var(--ct-accent);
}

.hall-showcase {
  position: relative;
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 16px 20px;
  background-color: var(--ct-bg-surface);
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-lg);
  overflow: hidden;
}

.hall-showcase__thumb {
  width: 160px;
  height: 108px;
  flex-shrink: 0;
  overflow: hidden;
  border-radius: var(--ct-radius-md);
  border: 1px solid var(--ct-border);
  background-color: var(--ct-bg-canvas);
}

.hall-showcase__img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.hall-showcase__img.is-cropped {
  transform: scale(1.08);
}

.hall-showcase__body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hall-showcase__title {
  font-size: var(--ct-font-size-sm);
  font-weight: 600;
  color: var(--ct-text-primary);
}

.hall-showcase__desc {
  font-size: var(--ct-font-size-sm);
  color: var(--ct-text-secondary);
}

.hall-showcase__tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 2px;
}

.hall-chip {
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-round);
  background-color: var(--ct-bg-canvas);
  font-family: inherit;
  font-size: var(--ct-font-size-xs);
  font-weight: 500;
  color: var(--ct-text-secondary);
  cursor: pointer;
  transition: var(--ct-transition);
}

.hall-chip:hover {
  border-color: var(--ct-border-strong);
  background-color: var(--ct-bg-subtle);
  color: var(--ct-text-primary);
}

.hall-chip.is-active {
  background-color: var(--ct-accent);
  border-color: var(--ct-accent);
  color: var(--ct-bg-surface);
}

.hall-showcase__stamp {
  opacity: 0.28;
  transform: rotate(10deg);
  pointer-events: none;
}

@media (max-width: 1024px) {
  .product-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .product-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
}

@media (max-width: 720px) {
  .hall-showcase {
    flex-direction: column;
    align-items: flex-start;
  }

  .hall-showcase__thumb {
    width: 100%;
    height: 132px;
  }

  .hall-showcase__stamp {
    display: none;
  }
}

@media (max-width: 520px) {
  .product-grid {
    grid-template-columns: 1fr;
  }
}
</style>
