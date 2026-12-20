// 二手交易模块 · V6/V7 后端接口封装。
//
// 页面只使用本文件归一化后的字段：
// - id 一律为字符串；
// - 金额一律使用 price_cents（整数分）；
// - 时间保持后端 UTC ISO 字符串；
// - 封面统一为 cover_image_url，同时提供 cover_url 别名；
// - 卖家统一为 seller_id / seller_name，同时提供 owner_id / owner_nickname 别名。
//
// 后端契约：
//  - GET    /api/v1/products?page=&page_size=&keyword=&category_id=&sort=&order=
//  - GET    /api/v1/products/categories
//  - POST   /api/v1/products/images（multipart，字段 file，需要登录）
//  - GET    /api/v1/products/{id}
//  - POST   /api/v1/products
//  - PUT    /api/v1/products/{id}
//  - PUT    /api/v1/products/{id}/off-shelf
//  - PUT    /api/v1/products/{id}/on-shelf

import request from '@/utils/request'
import { formatCentsToYuan } from '@/utils/format'
import {
  isProductImageUrl,
  normalizeProduct,
  normalizeProductPage,
  validateProductImages,
} from './product-normalize.js'

/** 商品分类 fallback；优先使用 GET /products/categories。 */
export const PRODUCT_CATEGORIES = [
  { id: 1, code: 'books', name: '书籍教材', sort_order: 10 },
  { id: 2, code: 'electronics', name: '数码电子', sort_order: 20 },
  { id: 3, code: 'daily', name: '生活用品', sort_order: 30 },
  { id: 4, code: 'sports', name: '运动户外', sort_order: 40 },
  { id: 5, code: 'clothing', name: '服饰鞋包', sort_order: 50 },
  { id: 6, code: 'others', name: '其他闲置', sort_order: 99 },
]

export { isProductImageUrl, validateProductImages }

function normalizeCategoryList(data) {
  if (!Array.isArray(data)) return []
  return data
    .map((category) => ({
      id: Number(category?.id),
      code: String(category?.code || ''),
      name: String(category?.name || ''),
      sort_order: Number(category?.sort_order) || 0,
    }))
    .filter((category) => Number.isFinite(category.id) && category.name)
    .sort((left, right) => left.sort_order - right.sort_order || left.id - right.id)
}

/** 商品大厅：服务端分页、搜索、分类、排序。 */
export async function fetchProductsPage({
  page = 1,
  page_size = 12,
  keyword = '',
  category_id = null,
  sort = 'created_at',
  order = 'desc',
} = {}) {
  const params = { page, page_size, sort, order }
  const normalizedKeyword = String(keyword || '').trim()
  if (normalizedKeyword) params.keyword = normalizedKeyword
  if (category_id !== null && category_id !== undefined && category_id !== '') {
    params.category_id = Number(category_id)
  }

  const response = await request.get('/products', { params })
  return normalizeProductPage(response?.data)
}

/** 动态商品分类；后端不可用时才使用静态 fallback。 */
export async function fetchProductCategories() {
  try {
    const response = await request.get('/products/categories', {
      skipErrorToast: true,
    })
    const categories = normalizeCategoryList(response?.data)
    if (categories.length) return categories
  } catch {
    // fall through to static fallback
  }
  return PRODUCT_CATEGORIES.map((category) => ({ ...category }))
}

/** 商品详情。 */
export async function fetchProductDetail(id, config = {}) {
  const response = await request.get(`/products/${encodeURIComponent(id)}`, config)
  return normalizeProduct(response?.data)
}

/** 卖家下架本人商品。 */
export async function offShelfProduct(id) {
  const response = await request.put(`/products/${encodeURIComponent(id)}/off-shelf`)
  return response?.data
}

/** 卖家重新上架本人商品。 */
export async function onShelfProduct(id) {
  const response = await request.put(`/products/${encodeURIComponent(id)}/on-shelf`)
  return response?.data
}

/** 发布商品。图片必须先通过 POST /products/images 上传。 */
export async function createProduct(payload) {
  const images = validateProductImages(payload?.images)
  const priceCents = Number(payload?.price_cents)
  if (!Number.isFinite(priceCents) || priceCents <= 0) {
    throw new Error('商品价格必须大于 0')
  }

  const response = await request.post('/products', {
    title: String(payload?.title || '').trim(),
    price_cents: Math.round(priceCents),
    category_id: Number(payload?.category_id),
    description: String(payload?.description || '').trim(),
    contact_info: String(payload?.contact_info || '').trim(),
    images,
  })

  return { id: String(response?.data?.id ?? '') }
}

/** 卖家编辑商品。后端 ProductUpdate 支持 title/category/price/description/contact/images。 */
export async function updateProduct(id, payload = {}) {
  const body = {}
  if (payload.title !== undefined) body.title = String(payload.title).trim()
  if (payload.category_id !== undefined) body.category_id = Number(payload.category_id)
  if (payload.price_cents !== undefined) body.price_cents = Number(payload.price_cents)
  if (payload.description !== undefined) body.description = String(payload.description).trim()
  if (payload.contact_info !== undefined) body.contact_info = String(payload.contact_info).trim()
  if (payload.images !== undefined) body.images = validateProductImages(payload.images)

  return request
    .put(`/products/${encodeURIComponent(id)}`, body)
    .then((response) => response?.data)
}

/**
 * 上传商品图片。
 * POST /products/images，multipart 字段 file；返回 { url, file_size_bytes, mime_type }。
 */
export async function uploadProductImage(file) {
  const formData = new FormData()
  formData.append('file', file)
  return request
    .post('/products/images', formData, { skipErrorToast: true })
    .then((response) => response?.data)
}

/** 价格展示：统一使用 price_cents。 */
export function formatProductPrice(product) {
  if (!product) return '--'
  const cents = product.price_cents
  if (cents === null || cents === undefined || Number.isNaN(Number(cents))) return '--'
  return formatCentsToYuan(Number(cents))
}
