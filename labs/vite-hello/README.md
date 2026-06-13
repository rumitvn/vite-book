# vite-hello

The minimal runnable Vite app used across the labs in the [Vite Internals Handbook](../../README.md).
Pinned to `vite@8.0.16` to match the book's source citations into `../../../vite`.

## Run

```bash
pnpm install
pnpm dev               # serves http://localhost:5173 — open devtools → Network

# watch the dev server narrate itself (Ch 3 / 5 labs):
DEBUG=vite:resolve,vite:load,vite:transform,vite:cache pnpm dev
DEBUG=vite:hmr pnpm dev
DEBUG=vite:deps pnpm dev

# the production build (Ch 6):
pnpm build && pnpm preview
```

## What each part demonstrates

| File | Chapter | Concept |
|------|---------|---------|
| `index.html` (`<script src="/src/main.ts">`) | 6 | HTML is the build entry (§6.3) |
| `import './counter'` (relative) | 1, 3 | rewritten to a served URL; the request cascade (§3.5) |
| `import { capitalize } from 'lodash-es'` (bare) | 5 | pre-bundled, rewritten to `?v=<hash>` (§3.5, §5) |
| `import './style.css'` | 3 | CSS as its own module + the 304 path (§3.6) |
| `import.meta.hot.accept()` (commented in `counter.ts`) | 4 | a self-accepting HMR boundary (§4.3) |
| `vite.config.ts` `plugins` | 2, 8 | plugin order; the virtual-module capstone (§2.5, §8.3) |

## Probes

The chapter labs ask you to add small things here — a spy plugin (Ch 2), an `accept()` block (Ch 4), a
virtual-module plugin under `plugins/` (Ch 8) — and watch the dev server's `DEBUG` output. Keep your
filled-in results in the parent `labs/labN-*.md` notes.

> Prefer to scaffold fresh instead? `pnpm create vite@latest vite-hello -- --template vanilla-ts` produces
> an equivalent app; just pin `vite` to `8.0.16` in its `package.json` to keep citations aligned.
