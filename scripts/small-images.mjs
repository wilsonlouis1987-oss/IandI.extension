// Makes the small copies of the website's pictures that phones download: run `node scripts/small-images.mjs`
// after adding or changing a project picture, then commit the files it writes. The originals stay as they are;
// the project viewer opens those. (sharp comes with Next.js.)
import { mkdirSync } from 'node:fs';
import sharp from 'sharp';
import { PROJECTS } from '../lib/home/projects-data.js';
import { smallImage } from '../lib/home/small-image.js';

const media = 'public/media';
const STILL = 58;
mkdirSync(`${media}/small`, { recursive: true });
const save = (from, to, width, quality, options) =>
  sharp(`public${from}`, options)
    .resize({ width, withoutEnlargement: true })
    .webp({ quality, alphaQuality: 75, effort: 6 })
    .toFile(to)
    .then((x) => console.log(`${Math.round(x.size / 1024)} KB  ${to} ${x.width}x${x.height}`));

// The project tiles and the turning ring of projects: 480 px, and 960 px for sharp and large screens.
for (const { img } of PROJECTS)
  for (const width of [480, 960])
    await save(img, 'public' + smallImage(img, width), width, width === 480 ? 68 : 74);
// The logos, and the two section backgrounds (full width, and for phones).
await save('/media/logo-hero.png', `${media}/logo-hero.webp`, 720, 72);
// The footer's logo moves and fades in and out; phones get one still picture of it, with the whole logo showing.
await save('/media/logo-footer.webp', `${media}/small/logo-footer.webp`, 720, 72, { page: STILL });
for (const name of ['bg-families', 'bg-nav-ribbon']) {
  await save(`/media/${name}.jpg`, `${media}/small/${name}.webp`, 1500, 46);
  await save(`/media/${name}.jpg`, `${media}/small/${name}-phone.webp`, 800, 58);
}
