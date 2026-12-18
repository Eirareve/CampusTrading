<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  PRODUCT_CATEGORIES,
  createProduct,
  fetchProductCategories,
  validateProductImages,
} from '@/api/product'
import PageHeader from '@/components/PageHeader.vue'
import { yuanToCents } from '@/utils/format'
import ProductImageManager from '@/components/ProductImageManager.vue'

const router = useRouter()

const formRef = ref(null)
const submitting = ref(false)
const submitError = ref('')
const categories = ref(PRODUCT_CATEGORIES.map((category) => ({ ...category })))

const form = reactive({
  title: '',
  category_id: null,
  price: '',
  description: '',
  contact_info: '',
  images: [],
})

const maxPriceCents = 10000000 // 10 万元

async function loadCategories() {
  categories.value = await fetchProductCategories()
}

onMounted(loadCategories)

function validatePrice(_rule, value, callback) {
  if (value === '' || value === null || value === undefined) {
    callback(new Error('请输入商品价格'))
    return
  }
  const cents = yuanToCents(String(value).trim())
  if (!Number.isFinite(cents) || cents <= 0) {
    callback(new Error('请输入大于 0 的有效金额，最多两位小数'))
    return
  }
  if (cents > maxPriceCents) {
    callback(new Error('商品价格不能超过 100000 元'))
    return
  }
  callback()
}

function validateImages(_rule, value, callback) {
  try {
    validateProductImages(value)
    callback()
  } catch (error) {
    callback(error)
  }
}

const rules = {
  title: [
    { required: true, message: '请输入商品标题', trigger: 'blur' },
    { max: 64, message: '商品标题不超过 64 个字符', trigger: 'blur' },
  ],
  category_id: [{ required: true, message: '请选择商品分类', trigger: 'change' }],
  price: [{ required: true, validator: validatePrice, trigger: 'blur' }],
  description: [
    { required: true, message: '请填写商品描述', trigger: 'blur' },
    { max: 1000, message: '商品描述不超过 1000 个字符', trigger: 'blur' },
  ],
  contact_info: [
    { required: true, message: '请输入联系方式', trigger: 'blur' },
    { max: 100, message: '联系方式不超过 100 个字符', trigger: 'blur' },
  ],
  images: [{ required: true, validator: validateImages, trigger: 'change' }],
}

async function handleSubmit() {
  if (!formRef.value) return

  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  let images
  try {
    images = validateProductImages(form.images)
  } catch (error) {
    submitError.value = error.message
    return
  }

  submitError.value = ''
  const priceCents = yuanToCents(String(form.price).trim())
  submitting.value = true
  try {
    const created = await createProduct({
      title: form.title.trim(),
      price_cents: priceCents,
      category_id: Number(form.category_id),
      description: form.description.trim(),
      contact_info: form.contact_info.trim(),
      images,
    })

    ElMessage.success('发布成功，正在跳转商品详情')
    if (created?.id) {
      router.replace(`/products/${created.id}`)
    } else {
      router.replace('/products')
    }
  } catch (error) {
    submitError.value =
      error?.response?.data?.message || error?.message || '发布失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="ct-page create-page">
    <PageHeader
      :back="{ to: '/products', label: '商品大厅' }"
      title="发布商品"
      description="写清成色、价格与交易方式，方便同学快速做决定。"
    />

    <section class="ct-panel">
      <div class="ct-panel__header">
        <span class="ct-panel__title">商品信息</span>
        <span class="create-panel__hint">带 * 的为必填项</span>
      </div>

      <div class="ct-panel__body">
        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          require-asterisk-position="right"
          class="create-form"
          @submit.prevent="handleSubmit"
        >
          <el-form-item label="商品标题" prop="title">
            <el-input
              v-model="form.title"
              placeholder="如：软件工程导论（第六版）九成新"
              maxlength="64"
              show-word-limit
            />
          </el-form-item>

          <div class="create-form__row">
            <el-form-item label="商品分类" prop="category_id" class="create-form__category">
              <el-select
                v-model="form.category_id"
                placeholder="请选择分类"
                style="width: 100%"
              >
                <el-option
                  v-for="category in categories"
                  :key="category.id"
                  :label="category.name"
                  :value="category.id"
                />
              </el-select>
            </el-form-item>

            <el-form-item label="价格（元）" prop="price" class="create-form__price">
              <el-input v-model="form.price" placeholder="如：25.00" maxlength="10">
                <template #prepend>¥</template>
              </el-input>
            </el-form-item>
          </div>

          <el-form-item label="商品描述" prop="description">
            <el-input
              v-model="form.description"
              type="textarea"
              :rows="5"
              placeholder="描述成色、使用情况、配件与交易地点等，最多 1000 字"
              maxlength="1000"
              show-word-limit
            />
          </el-form-item>

          <el-form-item label="联系方式" prop="contact_info">
            <el-input
              v-model="form.contact_info"
              placeholder="手机号或微信号，便于买家联系"
              maxlength="100"
              show-word-limit
            />
          </el-form-item>

          <el-form-item label="商品图片" prop="images">
            <ProductImageManager v-model="form.images" />
          </el-form-item>

          <el-alert
            v-if="submitError"
            type="error"
            :closable="false"
            :title="submitError"
            class="create-form__error"
          />

          <div class="create-form__actions">
            <router-link to="/products">
              <el-button>取消</el-button>
            </router-link>
            <el-button type="primary" native-type="submit" :loading="submitting">
              确认发布
            </el-button>
          </div>
        </el-form>
      </div>
    </section>
  </div>
</template>

<style scoped>
.create-page {
  max-width: 820px;
  margin: 0 auto;
}

.create-panel__hint {
  color: var(--ct-text-tertiary);
  font-size: var(--ct-font-size-xs);
}

.create-form__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
}

.create-form__category,
.create-form__price {
  min-width: 0;
}

.create-form__error {
  margin-top: 8px;
}

.create-form__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}

@media (max-width: 640px) {
  .create-form__row {
    grid-template-columns: 1fr;
    gap: 0;
  }
}
</style>
