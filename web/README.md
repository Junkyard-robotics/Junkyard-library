# Junkyard website

A static site generated from the library build. People and agents read the
same files: the pages are built from `dist/` and `dist/` is copied into the site.

```sh
uv run junkyard build      # in the repository root: writes dist/
cd web
pnpm install
pnpm dev                   # or: pnpm build && pnpm preview
```

- `scripts/sync-data.mjs` copies `../dist` into `public/` and regenerates the colour tokens.
- `src/scripts/plate.js` draws and animates a plate from a motion file.
- `src/scripts/mechanism.js` drives the mechanism page (sliders, graph, 3D view).
- `scripts/check_site.py <dist>` checks the built pages; `scripts/screenshots.mjs`
  takes screenshots at 375 and 1440 px and fails on sideways scroll.

Set `JUNKYARD_BASE` (for example `/Junkyard-library/`) when the site is served from a sub-path.
