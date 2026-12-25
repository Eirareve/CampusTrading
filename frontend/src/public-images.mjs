// Only these public repository assets may be served by the image CDN.
// Never forward user uploads, query strings, private messages or authenticated URLs.
export const publicImages = new Map([
  ['/illustrations/campus-desk-books.jpg', 'campus-desk-books'],
  ['/illustrations/campus-errand-bike.jpg', 'campus-errand-bike'],
  ['/illustrations/campus-lost-keys.jpg', 'campus-lost-keys'],
  // 清华大学出版社《软件工程导论（第6版）》 https://www.tup.tsinghua.edu.cn/bookscenter/book_05016406.html
  ['/static/uploads/products/101_reference.jpg', 'software-engineering-6'],
  // Logitech M330 SILENT PLUS https://secure.logitech.com/en-us/product/m330-silent-plus
  ['/static/uploads/products/102_reference.jpg', 'm330-silent-plus'],
])

export function imagePath(src) {
  const name = publicImages.get(src)
  return name ? '/v1/' + name + '.webp' : null
}
