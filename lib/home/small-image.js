// The small copy of a project picture: /media/project-twist.webp -> /media/small/project-twist-480.webp.
// scripts/small-images.mjs makes the files; the project tiles and the ring of projects show them.
export const smallImage = (src, width) =>
  src.replace(/^\/media\/(.+)\.\w+$/, `/media/small/$1-${width}.webp`);
