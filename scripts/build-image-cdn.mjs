// From the repo root: npm install --no-save --no-package-lock sharp@0.34.5
// node scripts/build-image-cdn.mjs  (publish only image-dist/)
import { mkdir, stat } from 'node:fs/promises'
import { dirname } from 'node:path'
import sharp from 'sharp'
import { publicImages, imagePath } from '../frontend/src/public-images.mjs'

for (const src of publicImages.keys()) {
  const illustration = src.startsWith('/illustrations/')
  const input = (illustration ? 'frontend/public' : 'backend') + src
  const output = 'image-dist' + imagePath(src)
  await mkdir(dirname(output), { recursive: true })
  const result = await sharp(input)
    .rotate()
    .resize({ width: illustration ? 800 : 960, withoutEnlargement: true })
    .webp({ quality: 80, effort: 5 })
    .toFile(output)
  console.log(src, (await stat(input)).size, '->', output, result.size)
}
