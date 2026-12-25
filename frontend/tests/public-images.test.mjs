import test from 'node:test'
import assert from 'node:assert/strict'
import { imagePath, publicImages } from '../src/public-images.mjs'

test('the three original illustrations and two named reference photos use the CDN', () => {
  assert.equal(publicImages.size, 5)
  assert.equal(imagePath('/static/uploads/products/101_reference.jpg'), '/v1/software-engineering-6.webp')
  assert.equal(imagePath('/static/uploads/products/102_reference.jpg'), '/v1/m330-silent-plus.webp')
  for (const name of ['campus-desk-books', 'campus-errand-bike', 'campus-lost-keys']) {
    assert.equal(imagePath('/illustrations/' + name + '.jpg'), '/v1/' + name + '.webp')
  }
})

test('product photos and private images stay on the original host', () => {
  for (const src of [null, '', '/static/uploads/products/101_1.jpg', '/static/uploads/products/102_1.png',
    '/api/v1/messages/3/image', 'https://example.org/photo.jpg', '/illustrations/campus-desk-books.jpg?private=1']) {
    assert.equal(imagePath(src), null)
  }
})
