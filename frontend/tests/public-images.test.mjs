import test from 'node:test'
import assert from 'node:assert/strict'
import { imagePath } from '../src/public-images.mjs'

test('known public artwork and demo covers use versioned WebP paths', () => {
  assert.equal(imagePath('/illustrations/campus-desk-books.jpg'), '/v1/campus-desk-books.webp')
  assert.equal(imagePath('/static/uploads/products/101_1.jpg'), '/v1/101_1.webp')
  assert.equal(imagePath('/static/uploads/products/102_1.png'), '/v1/102_1.webp')
})

test('private, unknown and user-uploaded images never use the public CDN', () => {
  for (const src of [null, '', '/static/uploads/products/abc123.png', '/api/v1/messages/3/image',
    'https://example.org/photo.jpg', '/static/uploads/products/101_1.jpg?private=1']) {
    assert.equal(imagePath(src), null)
  }
})
