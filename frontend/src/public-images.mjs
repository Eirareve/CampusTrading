// Only these public repository assets may be served by the image CDN.
// Never forward user uploads, query strings, private messages or authenticated URLs.
export const publicImages = new Map([
  ['/illustrations/campus-desk-books.jpg', 'campus-desk-books'],
  ['/illustrations/campus-errand-bike.jpg', 'campus-errand-bike'],
  ['/illustrations/campus-lost-keys.jpg', 'campus-lost-keys'],
])

export function imagePath(src) {
  const name = publicImages.get(src)
  return name ? '/v1/' + name + '.webp' : null
}
