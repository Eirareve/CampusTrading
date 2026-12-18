import test from 'node:test'
import assert from 'node:assert/strict'
import {
  isProductImageUrl,
  normalizePersonalProduct,
  normalizeProduct,
  normalizeProductPage,
  validateProductImages,
} from '../src/api/product-normalize.js'

test('product images only accept backend upload URLs', () => {
  assert.equal(isProductImageUrl('/static/uploads/products/abc_123.jpg'), true)
  assert.equal(isProductImageUrl('/static/uploads/products/abc_123.PNG'), true)
  assert.equal(isProductImageUrl('/bad.txt'), false)
  assert.equal(isProductImageUrl('https://example.com/a.jpg'), false)
  assert.equal(isProductImageUrl('/illustrations/campus-desk-books.jpg'), false)
  assert.equal(isProductImageUrl('/static/uploads/products/../a.jpg'), false)
  assert.equal(isProductImageUrl('/static/uploads/products/a\\b.jpg'), false)
})

test('product image validation enforces 1-6 images, dedupe and extension', () => {
  assert.deepEqual(
    validateProductImages([
      '/static/uploads/products/a.jpg',
      '/static/uploads/products/b.png',
    ]),
    ['/static/uploads/products/a.jpg', '/static/uploads/products/b.png']
  )
  assert.throws(() => validateProductImages([]), /至少上传 1 张/)
  assert.throws(
    () => validateProductImages(Array.from({ length: 7 }, (_, index) =>
      `/static/uploads/products/${index}.jpg`)),
    /最多上传 6 张/
  )
  assert.throws(
    () => validateProductImages([
      '/static/uploads/products/a.jpg',
      '/static/uploads/products/a.jpg',
    ]),
    /不能重复/
  )
  assert.throws(
    () => validateProductImages(['/bad.txt']),
    /仅支持本站上传/
  )
})

test('public product normalization converges id, price, cover and seller fields', () => {
  const product = normalizeProduct({
    id: 101,
    seller_id: 2,
    seller_name: '林同学',
    title: '教材',
    price_cents: 2500,
    category_id: 1,
    cover_image_url: '/static/uploads/products/a.jpg',
    images: ['/static/uploads/products/a.jpg'],
    created_at: '2026-11-20T08:00:00Z',
  })
  assert.equal(product.id, '101')
  assert.equal(product.seller_id, '2')
  assert.equal(product.seller_name, '林同学')
  assert.equal(product.owner_id, '2')
  assert.equal(product.owner_nickname, '林同学')
  assert.equal(product.cover_image_url, '/static/uploads/products/a.jpg')
  assert.equal(product.cover_url, '/static/uploads/products/a.jpg')
  assert.equal(product.price_cents, 2500)
})

test('personal product normalization exposes the same cover/seller aliases', () => {
  const product = normalizePersonalProduct({
    id: '101',
    seller_id: '2',
    publisher_nickname: '林同学',
    price_cents: 2500,
    cover_url: '/static/uploads/products/a.jpg',
    status: 'off_shelf',
    moderation_status: 'normal',
  })
  assert.equal(product.id, '101')
  assert.equal(product.publisher_nickname, '林同学')
  assert.equal(product.seller_name, '林同学')
  assert.equal(product.cover_image_url, '/static/uploads/products/a.jpg')
  assert.equal(product.cover_url, '/static/uploads/products/a.jpg')
  assert.equal(product.price_cents, 2500)
})

test('product page normalization keeps backend pagination fields', () => {
  const page = normalizeProductPage({
    page: 2,
    page_size: 12,
    total: 25,
    items: [{ id: 1, seller_id: 2, title: 'A', price_cents: 100 }],
  })
  assert.equal(page.page, 2)
  assert.equal(page.page_size, 12)
  assert.equal(page.total, 25)
  assert.equal(page.items[0].id, '1')
  assert.equal(page.items[0].seller_id, '2')
})
