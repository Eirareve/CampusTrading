<script setup>
import { nextTick, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  PRODUCT_CATEGORIES,
  fetchProductCategories,
  fetchProductDetail,
  updateProduct,
  validateProductImages,
} from '@/api/product'
import { formatCentsToYuan, yuanToCents } from '@/utils/format'
import ProductImageManager from './ProductImageManager.vue'

const props = defineProps({
  modelValue: {
    type: Boolean,
    default: false,
  },
  product: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['update:modelValue', 'saved'])

const formRef = ref(null)
const categories = ref(PRODUCT_CATEGORIES.map((category) => ({ ...category })))
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const submitError = ref('')
const readOnly = ref(false)
const hasVisibleContact = ref(false)

const form = reactive({
  title: '',
  category_id: null,
  price: '',
  description: '',
  contact_info: '',
  images: [],
})

function errorMessage(error, fallback) {
  return error?.response?.data?.message || error?.message || fallback
}

async function loadCategories() {
  categories.value = await fetchProductCategories()
}

function fillForm(product) {
  form.title = product.title || ''
  form.category_id = product.category_id ?? null
  form.price = product.price_cents === null || product.price_cents === undefined
    ? ''
    : formatCentsToYuan(product.price_cents)
  form.description = product.description || ''
  form.contact_info = product.contact_info || ''
  form.images = Array.isArray(product.images) ? product.images.slice(0, 6) : []
  hasVisibleContact.value = Boolean(product.contact_info)
  readOnly.value = product.moderation_status === 'taken_down'
}

async function loadProduct() {
  if (!props.product?.id) return
  loading.value = true
  loadError.value = ''
  submitError.value = ''
  try {
    const detail = await fetchProductDetail(props.product.id)
    fillForm(detail)
  } catch (error) {
    loadError.value = errorMessage(error, '商品信息加载失败，请稍后重试')
  } finally {
    loading.value = false
    await nextTick()
    formRef.value?.clearValidate()
  }
}

watch(
  () => [props.modelValue, props.product?.id],
  async ([visible]) => {
    if (!visible) return
    loadError.value = ''
    submitError.value = ''
    await Promise.all([loadCategories(), loadProduct()])
  },
  { immediate: true }
)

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
  if (cents > 10000000) {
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
    { required: true, message: '填写商品描述', trigger: 'blur' },
    { max: 1000, message: '商品描述不超过 1000 个字符', trigger: 'blur' },
  ],
  contact_info: [{ max: 100, message: '联系方式不超过 100 个字符', trigger: 'blur' }],
  images: [{ required: true, validator: validateImages, trigger: 'change' }],
}

function close() {
  emit('update:modelValue', false)
}

async function handleSubmit() {
  if (!props.product?.id || !formRef.value || loading.value || readOnly.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  let images
  try {
    images = validateProductImages(form.images)
  } catch (error) {
    submitError.value = error.message
    return
  }

  const payload = {
    title: form.title.trim(),
    category_id: Number(form.category_id),
    price_cents: yuanToCents(String(form.price).trim()),
    description: form.description.trim(),
    images,
  }

  // 下架/违规商品的后端详情不返回联系方式；用户不填写时不提交该字段，保留数据库原值。
  if (form.contact_info.trim() || hasVisibleContact.value) {
    payload.contact_info = form.contact_info.trim()
  }

  saving.value = true
  submitError.value = ''
  try {
    await updateProduct(props.product.id, payload)
    ElMessage.success('商品已更新')
    emit('saved')
    close()
  } catch (error) {
    submitError.value = errorMessage(error, '保存失败，请稍后重试')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    title="编辑商品"
    width="min(760px, 94vw)"
    destroy-on-close
    append-to-body
    :close-on-click-modal="false"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="loading" class="product-edit__state">正在加载商品信息…</div>
    <div v-else-if="loadError" class="product-edit__error" role="alert">
      <p>{{ loadError }}</p>
      <el-button @click="loadProduct">重新加载</el-button>
    </div>
    <template v-else>
      <el-alert
        v-if="readOnly"
        type="warning"
        :closable="false"
        title="该商品已被违规下架，只能查看，不能编辑。"
        class="product-edit__alert"
      />
      <el-alert
        v-if="submitError"
        type="error"
        :closable="false"
        :title="submitError"
        class="product-edit__alert"
      />

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        :disabled="readOnly"
        require-asterisk-position="right"
      >
        <el-form-item label="商品标题" prop="title">
          <el-input v-model="form.title" maxlength="64" show-word-limit />
        </el-form-item>

        <div class="product-edit__row">
          <el-form-item label="商品分类" prop="category_id">
            <el-select v-model="form.category_id" placeholder="请选择分类" style="width: 100%">
              <el-option
                v-for="category in categories"
                :key="category.id"
                :label="category.name"
                :value="category.id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="价格（元）" prop="price">
            <el-input v-model="form.price" maxlength="10">
              <template #prepend>¥</template>
            </el-input>
          </el-form-item>
        </div>

        <el-form-item label="商品描述" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="5"
            maxlength="1000"
            show-word-limit
          />
        </el-form-item>

        <el-form-item label="联系方式" prop="contact_info">
          <el-input
            v-model="form.contact_info"
            maxlength="100"
            show-word-limit
            :placeholder="
              hasVisibleContact
                ? '手机号或微信号'
                : '下架商品联系方式不公开；留空表示不修改'
            "
          />
        </el-form-item>

        <el-form-item label="商品图片" prop="images">
          <ProductImageManager v-model="form.images" />
        </el-form-item>
      </el-form>
    </template>

    <template #footer>
      <el-button @click="close">取消</el-button>
      <el-button
        type="primary"
        :loading="saving"
        :disabled="loading || Boolean(loadError) || readOnly"
        @click="handleSubmit"
      >
        保存修改
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.product-edit__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px;
}

.product-edit__state {
  padding: 32px 0;
  color: var(--ct-text-tertiary);
  text-align: center;
}

.product-edit__error {
  padding: 24px 0;
  text-align: center;
  color: var(--ct-danger, #c45656);
}

.product-edit__alert {
  margin-bottom: 12px;
}

@media (max-width: 640px) {
  .product-edit__row {
    grid-template-columns: 1fr;
    gap: 0;
  }
}
</style>
