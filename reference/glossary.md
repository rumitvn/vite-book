# Glossary & Source-File Index

Quick reference for the Vite internals terms used in this book. Pinned tag `v8.0.16`
(commit `f94df87`). Citations are into the local clone at `../vite/packages/vite/src/`.

## Core concepts

| Term | One-liner | Chapter |
|------|-----------|---------|
| **Native ESM dev server** | in dev Vite never bundles; the browser's own module loader drives a per-module fetch cascade | 0, 1, 3 |
| **Bare specifier** | an import like `'vue'` with no `/`, `./`, `../` — the browser refuses it; the reason Vite must rewrite imports | 0, 3 |
| **Dev-vs-build duality** | `vite` = a server that transforms modules lazily; `vite build` = Rolldown bundling eagerly; same config + plugins | 1, 6 |
| **`InlineConfig` → `ResolvedConfig`** | sparse user config normalized once into the dense, frozen object every layer reads | 0, 2 |
| **The seam** | the shared plugin-container front-half vs the divergent dev/build back-half; source of "works in dev, breaks in build" | 1, 6 |
| **The cascade** | a page load is many requests — each rewritten import triggers the next `GET`; the graph is built by the browser | 1, 3 |
| **oxc** | the Rust toolchain that transpiles TS/JSX in dev (v8 replaced the esbuild transform plugin) | 2, 5 |
| **Rolldown** | the Rust, Rollup-compatible bundler used for dev pre-bundling and the production build (v8) | 5, 6 |

## Config & the plugin container

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`resolveConfig`** | the once-per-process normalizer: `InlineConfig` → `ResolvedConfig`; orders plugins, resolves paths/env | 2 |
| **`sortUserPlugins`** | splits user plugins into `[pre, normal, post]` by their `enforce` field | 2 |
| **`resolvePlugins`** | weaves user buckets into the ordered built-ins; `import-analysis` is last | 2 |
| **Plugin container** | Vite's emulation of Rollup's hook driver, per-environment in v8 | 2 |
| **`resolveId` / `load`** | short-circuit hooks: the first plugin to return non-null wins | 2, 3 |
| **`transform`** | a fold hook: every plugin runs, each sees the previous one's output; sourcemaps compose | 2, 3 |
| **`enforce: 'pre' \| 'post'`** | the one ordering knob: pre runs before resolution, post just before `import-analysis` | 2 |

## The dev server (the flagship)

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`transformRequest`** | the function the dev server orbits: URL → `{ code, map, etag, deps }` | 3 |
| **`doTransform` / `loadAndTransform`** | cache-check + resolve, then load (fs fallback) + chained transform | 3 |
| **`EnvironmentModuleGraph`** | per-environment cache (url/id/etag maps) + dependency graph; what HMR walks | 3, 4, 7 |
| **`EnvironmentModuleNode`** | one module: url/id/file, `importers`/`importedModules` edges, `transformResult`, HMR flags | 3, 4 |
| **`import-analysis`** | the last plugin; rewrites each import to a fetchable URL and records graph edges | 3 |
| **`?v=<hash>` / `?t=<timestamp>`** | dep cache key (immutable) / app-module HMR cache-bust | 3, 5 |
| **Three caches** | in-flight dedupe → HTTP 304 (etag) → in-memory `transformResult` | 3 |
| **Soft vs hard invalidation** | soft = just refresh import timestamps; hard = clear result and re-transform | 3, 4 |

## HMR

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`handleHMRUpdate`** | watcher entry: file changed → which module nodes → `updateModules` | 4 |
| **`updateModules`** | invalidate, compute boundaries, then send `update`s or a `full-reload` | 4 |
| **`propagateUpdate`** | the importer-walk that searches for an accepting boundary | 4 |
| **Accepting boundary** | a module that handles its own (`isSelfAccepting`) or a dep's (`acceptedHmrDeps`) updates | 4 |
| **Dead end → full reload** | the walk reached a module with no importers and no acceptance | 4 |
| **`import.meta.hot`** | the client API (`HMRContext`): `accept` / `dispose` / `invalidate` | 4 |

## Dependency pre-bundling

| Term | One-liner | Chapter |
|------|-----------|---------|
| **The optimizer** | bundles your `node_modules` to `.vite/deps/`; the one thing Vite bundles in dev | 5 |
| **Scan (esbuild)** | `scanImports` crawls source to discover bare deps (still esbuild in v8) | 5 |
| **Bundle (Rolldown)** | the discovered deps are bundled by Rolldown, not esbuild — despite stale comments | 5 |
| **`_metadata.json` / `getDepHash`** | the content fingerprint of lockfile + config; cache-validity check and `?v=` key | 5 |
| **Mid-session discovery** | a missed dep found during dev re-bundles and triggers a full reload | 5 |

## Build & environments

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`build()`** | `vite build`: re-resolve config for production, drive Rolldown per environment | 6 |
| **`index.html` as entry** | the default Rolldown input for an app; the HTML is the graph root | 6 |
| **`rollupOptions`** | the config field kept its Rollup-era name even though Rolldown consumes it | 6 |
| **Manifest** | `manifest.json` maps source files to hashed outputs; the build analogue of the dev rewrite | 6 |
| **`ssrTransform`** | rewrites imports into runtime *function calls* (vs `import-analysis`'s URLs) | 7 |
| **Module runner** | executes ssr-form modules in a server scope with its own cache; server-side HMR | 7 |
| **`DevEnvironment`** | the per-target dev machine: own graph, plugin container, optimizer, hot channel | 3, 7 |
| **Environment API** | client/ssr are just named environments; `transformRequest(env, url)` is a pure function of both | 7 |

## Mechanism / from-the-source habits

| Term | One-liner | Chapter |
|------|-----------|---------|
| **Virtual module** | a module with no file; plugin `resolveId` claims a `\0`-prefixed id and `load` invents its source | 8 |
| **`\0` prefix** | "internal id — don't read from disk, don't expose in sourcemaps" (Rollup/Rolldown convention) | 8 |
| **Re-pin / re-sync** | re-clone at a new tag, re-verify citations, check the three v8-frontier invariants | 8 |
| **Comment drift** | when a comment and the imports disagree (e.g. "esbuild" where Rolldown runs), believe the imports | 5, 8 |

---

## Key files (source index)

The symbols this book leans on, mapped to `../vite/packages/vite/src/` at `v8.0.16` (`f94df87`).
Re-verify with `sed -n "<line>p" <file>` after re-pinning (Chapter 8).

| Symbol | File:line | Role |
|--------|-----------|------|
| `resolveConfig` | `node/config.ts:1379` | normalize `InlineConfig` → `ResolvedConfig` |
| `sortUserPlugins` | `node/config.ts:2220` | split user plugins into pre/normal/post |
| `resolvePlugins` | `node/plugins/index.ts:43` | ordered built-in + user plugin list |
| `importAnalysisPlugin` | `node/plugins/index.ts:156` (def at `plugins/importAnalysis.ts:225`) | the import rewrite — added last |
| `createEnvironmentPluginContainer` | `node/server/pluginContainer.ts:150` | build a per-environment plugin container |
| `EnvironmentPluginContainer` | `node/server/pluginContainer.ts:175` | the container class |
| `.resolveId` / `.load` / `.transform` | `pluginContainer.ts:352` / `:478` / `:529` | the three hook drivers |
| `createServer` / `_createServer` | `node/server/index.ts:470` / `:476` | the dev server factory |
| `cachedTransformMiddleware` | `node/server/index.ts:960` | etag → 304 before transform |
| `transformMiddleware` | `node/server/index.ts:1001` (def at `server/middlewares/transform.ts:112`) | the central transform middleware |
| `transformRequest` | `node/server/transformRequest.ts:78` | URL → `TransformResult` |
| `doTransform` | `node/server/transformRequest.ts:150` | cache-check + resolve |
| `loadAndTransform` | `node/server/transformRequest.ts:237` | load (fs fallback) + chained transform |
| `getCachedTransformResult` | `node/server/transformRequest.ts:209` | in-memory cache hit |
| `handleModuleSoftInvalidation` | `node/server/transformRequest.ts:453` | reuse code, bump `?t=` timestamps |
| `EnvironmentModuleNode` | `node/server/moduleGraph.ts:14` | one module + its edges + caches |
| `EnvironmentModuleGraph` | `node/server/moduleGraph.ts:90` | the per-environment graph |
| `.getModuleByUrl` / `.invalidateModule` / `.updateModuleInfo` | `moduleGraph.ts:123` / `:166` / `:252` | lookup / clear / wire edges |
| `.ensureEntryFromUrl` | `node/server/moduleGraph.ts:333` | lazily create a node for a URL |
| `ModuleGraph` (back-compat facade) | `node/server/mixedModuleGraph.ts:248` | merged cross-environment view |
| `importAnalysisPlugin` / transform hook | `node/plugins/importAnalysis.ts:225` / `:264` | rewrite imports, inject HMR |
| `handleHMRUpdate` | `node/server/hmr.ts:380` | watcher entry |
| `updateModules` | `node/server/hmr.ts:642` | invalidate + boundaries + notify |
| `propagateUpdate` | `node/server/hmr.ts:768` | the importer-walk boundary search |
| `createWebSocketServer` | `node/server/ws.ts:118` | the HMR channel |
| `HMRContext` / `HMRClient` | `shared/hmr.ts:24` / `:170` | `import.meta.hot` / the client |
| `optimizeDeps` | `node/optimizer/index.ts:283` | pre-bundle entry |
| `runOptimizeDeps` | `node/optimizer/index.ts:511` | lazy optimization runner |
| `discoverProjectDependencies` | `node/optimizer/index.ts:451` | wrap the scan |
| `scanImports` | `node/optimizer/scan.ts:113` | esbuild dep scan |
| `getDepHash` | `node/optimizer/index.ts:1344` | lockfile+config fingerprint |
| `build` | `node/build.ts:551` | `vite build` entry |
| `resolveRolldownOptions` | `node/build.ts:576` | assemble Rolldown options (`index.html` entry) |
| `rolldown(...)` | `node/build.ts:874` | run the bundler |
| `DevEnvironment` | `node/server/environment.ts:54` | per-target dev machine |
| `BaseEnvironment` | `node/baseEnvironment.ts:104` | shared dev+build base |
| `createServerModuleRunner` | `node/ssr/runtime/serverModuleRunner.ts:143` | the SSR module runner |
| `ssrTransform` | `node/ssr/ssrTransform.ts:33` | rewrite imports to runner calls |
| `Plugin` interface | `node/plugin.ts:101` | the Vite plugin type (extends Rolldown's) |

---

*A RumitX publication · [rumitx.com](https://rumitx.com)*
