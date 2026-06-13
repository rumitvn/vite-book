# Labs

Hands-on counterparts to each chapter. Run them with **pnpm** beside the pinned clone in `../vite`.
Most labs are "run the dev server, open devtools, observe" — the dev server *is* the subject of this book,
so watching it work is the lab. Several use Vite's `DEBUG=vite:*` logging so you can see the pipeline,
cache, HMR, and optimizer narrate themselves.

## What's here

- **`dev-baseline.md`** — the baseline template you fill in once during Chapter 0 (your Node/pnpm version,
  the pin SHA, the green-build result) and reference throughout.
- **`vite-hello/`** — a minimal runnable Vite app (one entry, a local module, a stylesheet, one bare
  dependency). It's the artifact every later lab builds on: turn on a `DEBUG` flag, edit a file, read the
  output.

## How labs work

Each chapter ends with a lab and tells you to record results in a `labN-*.md` file here (e.g.
`lab3-pipeline.md`). Create that file, paste the command + its **expected** observation + what you actually
saw, and note any surprise. Those notes are the proof points in the README's progress checklist.

Suggested files (create as you go):

```text
labs/
├── lab0-build.md         # the pin, Node/pnpm version, green build, first dev server
├── lab1-trace.md         # the per-module request cascade in the Network tab
├── lab2-plugins.md       # plugin order: pre → normal → post, fold vs short-circuit
├── lab3-pipeline.md      # resolve→load→transform + the cache (memory / 304)   ← the big one
├── lab4-hmr.md           # boundary search: self-accept vs full-reload
├── lab5-optimizer.md     # pre-bundled deps dir + _metadata hash + a mid-session reload
├── lab6-build.md         # dist/ output: hashed chunks + manifest.json
├── lab7-environments.md  # client vs ssr: two graphs, two optimizer caches
└── lab8-capstone.md      # your virtual-module plugin + a PR you read + the re-pin note
```

## Bootstrap the artifact

```bash
cd labs/vite-hello
pnpm install
pnpm dev               # serves http://localhost:5173 — open devtools → Network

# turn on the dev server's own narration for the deep labs:
DEBUG=vite:resolve,vite:load,vite:transform,vite:cache pnpm dev
```

> The artifact is pinned to `vite@8.0.16` to match the book's `file:line` citations into `../vite`. If you
> bump it, expect line numbers to drift (Chapter 8 covers re-syncing).
