const PRODUCT_IMAGE_URL_PREFIX = '/static/uploads/products/'
const PRODUCT_IMAGE_URL_RE = /^\/static\/uploads\/products\/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)$/i

export { PRODUCT_IMAGE_URL_PREFIX }

export function normalizeProductImages(images) {
  if (!Array.isArray(images)) return []
  return images.map((image) => String(image || '').trim()).filter(Boolean)
}

export function isProductImageUrl(value) {
  const url = String(value || '').trim()
  if (!url || url.length > 512) return false
  if (url.includes('..') || url.includes('\\')) return false
  return PRODUCT_IMAGE_URL_RE.test(url)
}

/**
 * 与后端 _validate_image_urls 对齐：
 * - 至少 1 张、最多 6 张；
 * - 仅允许 /static/uploads/products/ 下的 JPEG/PNG/WebP；
 * - 不允许重复。
 */
export function validateProductImages(images) {
  const cleaned = normalizeProductImages(images)

  if (cleaned.length === 0) {
    throw new Error('至少上传 1 张商品图片')
  }
  if (cleaned.length > 6) {
    throw new Error('商品图片最多上传 6 张')
  }
  if (new Set(cleaned).size !== cleaned.length) {
    throw new Error('商品图片不能重复')
  }
  if (cleaned.some((url) => !isProductImageUrl(url))) {
    throw new Error('商品图片地址无效，仅支持本站上传的图片')
  }
  return cleaned
}

function normalizeId(value, fallback = '') {
  return value === null || value === undefined || value === '' ? fallback : String(value)
}

function normalizePriceCents(value) {
  if (value === null || value === undefined || value === '') return null
  const numeric = Number(value)
  return Number.isFinite(numeric) ? Math.round(numeric) : null
}

function normalizeProduct(item = {}) {
  const images = normalizeProductImages(item.images)
  const cover = item.cover_image_url || item.cover_url || images[0] || null
  const sellerIdValue = item.seller_id ?? item.owner_id ?? item.publisher_id ?? null
  const sellerId = normalizeId(sellerIdValue, null)
  const sellerName =
    item.seller_name || item.owner_nickname || item.publisher_nickname || ''

  return {
    ...item,
    id: normalizeId(item.id),
    seller_id: sellerId,
    seller_name: sellerName,
    owner_id: sellerId,
    owner_nickname: sellerName,
    publisher_nickname: item.publisher_nickname || sellerName,
    publisher_id: normalizeId(item.publisher_id ?? sellerIdValue, null),
    price_cents: normalizePriceCents(item.price_cents),
    category_id:
      item.category_id === null || item.category_id === undefined || item.category_id === ''
        ? null
        : Number(item.category_id),
    cover_image_url: cover,
    cover_url: cover,
    images,
    moderation_status: item.moderation_status || 'normal',
    created_at: item.created_at || null,
    updated_at: item.updated_at || null,
    off_shelf_at: item.off_shelf_at || null,
  }
}

export function normalizeProductPage(payload) {
  const items = Array.isArray(payload?.items) ? payload.items : []
  return {
    items: items.map(normalizeProduct),
    total: Number(payload?.total) || 0,
    page: Number(payload?.page) || 1,
    page_size: Number(payload?.page_size) || items.length,
  }
}

export function normalizePersonalProduct(item = {}) {
  return normalizeProduct(item)
}

export function normalizePersonalProductPage(payload) {
  return normalizeProductPage(payload)
}

export { normalizeProduct }
