// Only these public repository assets may be served by the image CDN.
// Never forward user uploads, query strings, private messages or authenticated URLs.
export const publicImages = new Map([
  ['/illustrations/campus-desk-books.jpg', 'campus-desk-books'],
  ['/illustrations/campus-errand-bike.jpg', 'campus-errand-bike'],
  ['/illustrations/campus-lost-keys.jpg', 'campus-lost-keys'],
  ['/static/uploads/products/101_1.jpg', '101_1'],
  ['/static/uploads/products/101_2.jpg', '101_2'],
  ['/static/uploads/products/102_1.png', '102_1'],
  ['/static/uploads/products/103_1.webp', '103_1'],
  ['/static/uploads/products/104_1.jpg', '104_1'],
])

export function imagePath(src) {
  const name = publicImages.get(src)
  return name ? '/v1/' + name + '.webp' : null
}
