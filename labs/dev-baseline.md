# Dev Baseline — Vite `v8.0.16` (commit `f94df87`)

Captured during Chapter 0 setup. Reference line for every later lab.

## Machine
- Device/CPU: **<fill in: e.g. Apple M-series, x86_64>**, OS **<fill in>**, arch **<fill in>**
- Package manager: **pnpm** (via Corepack)

## Versions & build
| measure | command | result |
|---------|---------|--------|
| pinned commit | `cd ../vite && git log -1 --format='%h %d'` | **<fill: f94df87 (tag: v8.0.16)>** |
| vite-core version | `node -e "console.log(require('../vite/packages/vite/package.json').version)"` | **<fill: 8.0.16>** |
| Node version | `node --version` | **<fill: e.g. v22.12.0 (need ^20.19 or >=22.12)>** |
| pnpm version | `pnpm --version` | **<fill: e.g. 10.34.1>** |
| green build | `cd ../vite && pnpm install && pnpm --filter vite build` | **<fill: pass / fail + first failure>** |

## First app (the artifact — later labs reuse it)
```bash
cd labs/vite-hello && pnpm install && pnpm dev
```
| probe | what to look at | result |
|-------|-----------------|--------|
| startup time | the `ready in NNN ms` line vite prints | **<fill: e.g. 180 ms>** |
| per-module fetches | devtools → Network → JS, on reload | **<fill: main.ts, counter.ts, style.css separately>** |
| a pre-bundled dep | a `/node_modules/.vite/deps/…` request | **<fill: the dep url + ?v=hash>** |

## Quick interpretation
- The pinned commit matching `f94df87` = your `file:line` citations will resolve.
- Startup well under a second with no bundle step = the native-ESM dev server (§0.4, §1.2).
- Individual `.ts` modules fetched separately = "no bundling in dev" (Ch 3), live.
- A `?v=<hash>` dep url = the optimizer pre-bundled it (Ch 5) and import-analysis rewrote it (§3.5).

## Reproduce
```bash
cd ~/Documents/learning/vite
git log -1 --format='%h %d'
node -e "console.log(require('./packages/vite/package.json').version)"
pnpm install && pnpm --filter vite build
```

## TODO (fill in later chapters)
- [ ] Ch3: record `vite:cache [memory]` / 304 on a plain reload in `lab3-pipeline.md`.
- [ ] Ch4: record self-accept (hot update) vs no-accept (full reload) in `lab4-hmr.md`.
- [ ] Ch5: record `node_modules/.vite/deps/_metadata.json` hash + a mid-session reload in `lab5-optimizer.md`.
- [ ] Ch6: record the hashed chunk names + `manifest.json` in `lab6-build.md`.
- [ ] Ch8: record the newest stable vite tag + whether the three §8.6 invariants still hold.
