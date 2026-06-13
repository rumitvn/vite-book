# Chapter 3 — The Dev Server, Module Graph & Transform Pipeline ★

> **Goal:** Understand Vite's central abstraction: **serve every module on demand**. We dissect
> `transformRequest` — the function the whole dev server orbits — then the `EnvironmentModuleGraph` that
> caches and connects modules, then the `import-analysis` plugin that rewrites imports so the browser's
> cascade can continue, and finally the cache + invalidation machinery that makes the second request cheap.
> Four case studies, simplest to subtlest. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).
>
> This is the flagship chapter. Take your time; read every cited file.

---

## 3.1 Why it matters

A bundler's hot loop runs at build time, once. Vite's dev server has no build step — so its hot loop runs
**per module, per request, live, while you wait**. Every `.ts` the browser asks for goes through one
function, `transformRequest`, and that function had better be fast, correct, and cacheable. Understanding
it teaches you the whole "unbundled dev" idea that Vite pioneered and that nearly every modern tool
(including Next's Turbopack) has since chased: turn "compile the world up front" into "compile one module
when someone actually asks."

Everything in Chapters 4 (HMR) and 5 (pre-bundling) is in service of *this* chapter's machinery. The module
graph built here is what HMR walks; the dep URLs rewritten here are what the optimizer fills in.

---

## 3.2 The contract: `transformRequest(environment, url)`

Strip away the middleware and the dev server is one promise: give me a URL, I'll give you runnable code.
That promise is `transformRequest` (`packages/vite/src/node/server/transformRequest.ts:78`):

```ts
export function transformRequest(
  environment: DevEnvironment,
  url: string,
  options: TransformOptionsInternal,
): Promise<TransformResult | null>
```

A `TransformResult` (`transformRequest.ts:48`) is just `{ code, map, etag, deps }` — the rewritten source,
its sourcemap, an etag for caching, and the list of modules it imports. That's the unit the dev server
trades in.

```text
        ┌──────────────────────────────────────────────────────┐
   URL  │  transformRequest(env, url)                            │  → { code, map, etag, deps }
        │    ├─ pending-request dedupe         (case study 4)    │
        │    ├─ doTransform                                       │
        │    │    ├─ moduleGraph cache check   (case study 2,4)  │
        │    │    ├─ pluginContainer.resolveId (case study 1)    │
        │    │    └─ loadAndTransform                             │
        │    │         ├─ pluginContainer.load   (case study 1)  │
        │    │         ├─ pluginContainer.transform              │
        │    │         │     └─ import-analysis  (case study 3)  │
        │    │         └─ updateModuleTransformResult (cs 2,4)   │
        └──────────────────────────────────────────────────────┘
```

Let's read each — four case studies.

---

## 3.3 Case study 1 — the resolve → load → transform pipeline

This is the spine. `transformRequest` delegates to `doTransform`
(`transformRequest.ts:150`), which does three things in order: check the cache (case study 4), resolve the
URL to an id, then call `loadAndTransform` (`transformRequest.ts:237`).

**Resolve.** Before a module can be loaded, its URL (`/src/main.ts`) must become a real id (an absolute
file path, or a virtual id). `doTransform` asks the plugin container (`transformRequest.ts:172`):

```ts
const resolved = module
  ? undefined
  : ((await pluginContainer.resolveId(url, undefined)) ?? undefined)
const id = module?.id ?? resolved?.id ?? url
```

If the module is already in the graph, its id is known and resolution is skipped — otherwise the container's
`resolveId` (Ch 2) runs the alias and oxc-resolve plugins until one returns an id.

**Load.** `loadAndTransform` calls `pluginContainer.load(id)` (`transformRequest.ts:269`). Most app modules
aren't claimed by any plugin's `load`, so the result is `null` — and Vite falls back to reading the file
straight off disk (`transformRequest.ts:284`):

```ts
const loadResult = await pluginContainer.load(id)
if (loadResult == null) {
  // …no plugin claimed it — read the file from the filesystem
  code = await fsp.readFile(file, 'utf-8')
}
```

> 💡 **Tip:** this fallback is why you almost never write a `load` hook for ordinary files — the filesystem
> *is* the default loader. You only write `load` for things that aren't files: virtual modules, generated
> code, `?raw` imports (Ch 8).

**Transform.** Then the chained transform (`transformRequest.ts:358`):

```ts
const transformResult = await pluginContainer.transform(code, id, { inMap: map, moduleType })
```

Every plugin's `transform` runs in order (the fold from §2.4), TS/JSX gets transpiled by oxc, CSS gets
processed, and — running last — `import-analysis` rewrites the imports (case study 3). If
`config.dev.moduleRunnerTransform` is set (the SSR/Environment path, Ch 7), the result is further passed
through `ssrTransform` (`transformRequest.ts:424`); otherwise the code is returned with a weak etag
(`transformRequest.ts:435`).

> 🧠 **Mental model:** `resolveId → load → transform` is "where is it? → what's its text? → rewrite the
> text." Resolve and load are *short-circuit* (first plugin wins); transform is a *fold* (everyone runs).
> This is the same pipeline Rollup runs at build — Vite just runs it one module at a time, on demand. That
> single design choice *is* Vite.

---

## 3.4 Case study 2 — the module graph

A dev server that re-transformed every module on every request would be unusable. The
`EnvironmentModuleGraph` (`packages/vite/src/node/server/moduleGraph.ts:90`) is the memory that prevents
that. It is four maps over the same node objects:

```ts
export class EnvironmentModuleGraph {
  urlToModuleMap:  Map<string, EnvironmentModuleNode>   // /src/main.ts        → node
  idToModuleMap:   Map<string, EnvironmentModuleNode>   // /abs/src/main.ts    → node
  etagToModuleMap: Map<string, EnvironmentModuleNode>   // etag                → node
  fileToModulesMap: Map<string, Set<EnvironmentModuleNode>> // one file, many queries
}
```

The node itself (`EnvironmentModuleNode`, `moduleGraph.ts:14`) carries everything HMR and caching need:

```ts
export class EnvironmentModuleNode {
  url: string
  id: string | null
  file: string | null
  importers:       Set<EnvironmentModuleNode>   // who imports me
  importedModules: Set<EnvironmentModuleNode>   // who I import
  acceptedHmrDeps: Set<EnvironmentModuleNode>   // (Ch 4)
  isSelfAccepting?: boolean                     // (Ch 4)
  transformResult: TransformResult | null       // ← the cache (case study 4)
  lastHMRTimestamp: number
  lastInvalidationTimestamp: number
  invalidationState: TransformResult | 'HARD_INVALIDATED' | undefined
}
```

The two `Set`s — `importers` and `importedModules` — are the **edges**. They make the graph a graph, and
they're maintained by `updateModuleInfo` (`moduleGraph.ts:252`), called from `import-analysis` once it knows
what a module imports (case study 3). A node enters the graph lazily via `ensureEntryFromUrl`
(`moduleGraph.ts:333`), which is how a never-before-seen URL gets a node created and resolved on first sight.

```text
        importers (who depends on me)        importedModules (who I depend on)
              ╲                                      ╱
        ┌──────╲──────────── main.ts node ─────────╱──────┐
        │  url: /src/main.ts                                │
        │  id:  /abs/src/main.ts                            │
        │  transformResult: { code, etag } ← cache          │
        │  isSelfAccepting / acceptedHmrDeps ← HMR (Ch 4)   │
        └───────────────────────────────────────────────────┘
   counter.ts ─importers→ main.ts ─importedModules→ counter.ts, style.css
```

> 🧠 **Mental model:** the module graph is **a cache keyed three ways (url, id, etag) plus a dependency
> graph**. The cache half makes repeat requests cheap; the graph half makes HMR possible. Same node objects,
> two jobs. When you see a perf bug or a stale-module bug in dev, this is the data structure you inspect.

The `getModuleByUrl` method (`moduleGraph.ts:123`) is the lookup `doTransform` uses to find a cached node;
`invalidateModule` (`moduleGraph.ts:166`) is how HMR (Ch 4) clears a node's `transformResult` so the next
request re-transforms it. A back-compat `ModuleGraph` facade (`server/mixedModuleGraph.ts:248`) presents a
merged view across environments for old plugins — but the per-environment graph above is the real one.

---

## 3.5 Case study 3 — `import-analysis` ★ (the rewrite that makes it all work)

This is the plugin that earns Vite its dev server. Recall §0.4: the browser refuses `import 'vue'`.
`import-analysis` (`packages/vite/src/node/plugins/importAnalysis.ts:225`) is what turns every offending
import into a URL the browser can fetch — and it runs **last** in the pipeline (§2.3) so it sees fully
transpiled JS.

Its `transform` hook (`importAnalysis.ts:264`) does four things:

**1. Parse the imports.** Using `es-module-lexer` — a tiny, fast WASM tokenizer, not a full AST
(`importAnalysis.ts:280`):

```ts
await init
;[imports, exports] = parseImports(source)
```

**2. Look up the importer in the graph** (`importAnalysis.ts:294`). Because import-analysis runs during the
importer's own transform, its node already exists — `getModuleById(importer)` returns it. This is the node
whose edges we're about to populate.

**3. Rewrite each specifier** via the inner `normalizeUrl` (`importAnalysis.ts:337`). For each import:
   - a **bare** specifier (`'vue'`) is resolved through the container; if it's a pre-bundled dep it becomes
     `/node_modules/.vite/deps/vue.js?v=<hash>` (Ch 5 builds that file);
   - a **relative** specifier (`'./counter'`) becomes an absolute, served URL (`/src/counter.ts`), often
     with a `?t=<timestamp>` query appended after an HMR update so the browser bypasses its own cache;
   - the rewrite is applied with `MagicString` so the sourcemap survives.

**4. Wire the graph and inject HMR.** Once it knows the resolved imports, it calls
`moduleGraph.updateModuleInfo(importerModule, …)` (`importAnalysis.ts:307`) to record the
`importedModules`/`importers` edges from case study 2, and — if the module calls `import.meta.hot` — injects
the HMR client glue (Ch 4).

So `import 'vue'; import './counter'` becomes, roughly:

```js
import "/node_modules/.vite/deps/vue.js?v=8a3f1c2b"
import "/src/counter.ts"
```

…and *that* is what the browser receives, runs, and then issues the next two `GET`s for — the cascade from
§1.4, continuing. Without this plugin the cascade dies at the first bare import.

> 🧠 **Mental model:** `import-analysis` is the **edge-painter**. Every other layer materializes a node;
> this one reads the node's source, finds its outgoing edges, rewrites them into fetchable URLs, and records
> them in the graph. It's the single most important plugin in the dev server, and it's the reason "no
> bundling" is even possible.

> ⚠️ The `?v=<hash>` on deps and `?t=<timestamp>` on app modules are not cosmetic — they're cache-control.
> `?v` lets the browser cache pre-bundled deps *forever* (they're content-hashed); `?t` busts the cache for
> exactly the modules an HMR update touched. Mix them up and you get either staleness or no caching.

---

## 3.6 Case study 4 — the cache and the 304

Now the part that makes it fast on the *second* request. Three layers of caching stack up:

**Layer 1 — in-memory transform result.** After a successful transform, `doTransform` stores the result on
the node (`transformRequest.ts:441` → `moduleGraph.updateModuleTransformResult`). The next `doTransform`
for that URL finds the node via `getModuleByUrl` and returns `module.transformResult` directly
(`getCachedTransformResult`, `transformRequest.ts:209`) — no resolve, no load, no transform.

**Layer 2 — HTTP 304.** The result carries a weak `etag` (`transformRequest.ts:435`). The
`cachedTransformMiddleware` (`server/index.ts:960`, ahead of `transformMiddleware` at `:1001`) compares the
browser's `If-None-Match` against the cached etag and answers **304 Not Modified** without even calling
`transformRequest`. (CSS has its own inline 304 check in the transform middleware,
`server/middlewares/transform.ts:244`, because direct vs imported CSS can collide on etags.) For pre-bundled
deps, the middleware sends `Cache-Control: max-age=31536000,immutable` (`transform.ts:266`) so the browser
never even asks again.

**Layer 3 — pending-request dedupe.** If two requests for the same URL arrive while the first is still
transforming, `transformRequest` (`transformRequest.ts:110`) returns the *in-flight* promise instead of
starting a second transform — unless the module was invalidated in between, in which case it aborts and
retries. This is what stops a burst of imports from stampeding the same expensive transform.

And the inverse — **invalidation** — is how the cache stays correct. A node can be:
- **hard-invalidated** (`invalidationState = 'HARD_INVALIDATED'`): its `transformResult` is cleared, the
  next request re-runs the full pipeline;
- **soft-invalidated** (`invalidationState` holds the old result): only import timestamps need refreshing,
  so `handleModuleSoftInvalidation` (`transformRequest.ts:453`) rewrites the `?t=` queries in the cached
  code and reuses it — far cheaper than a full re-transform.

The `lastInvalidationTimestamp` vs the request `timestamp` comparison (`transformRequest.ts:440`) is the
guard that prevents caching a result that went stale *while it was being computed* — the subtle correctness
detail that a naive cache would get wrong.

> 🧠 **Mental model:** three caches, coarsest-first: dedupe the in-flight request, answer 304 from the etag,
> and only then read the in-memory transform result. Invalidation is the other half — soft (just bump
> timestamps) when an importer changed, hard (recompute) when the file itself changed. HMR (Ch 4) is mostly
> "decide which kind of invalidation, then notify the browser."

---

## 3.7 Lab 3 — watch the pipeline and the cache

With `labs/vite-hello` running, turn on Vite's internal debug logging to *see* every stage from §3.3–§3.6:

```bash
cd labs/vite-hello
DEBUG=vite:resolve,vite:load,vite:transform,vite:cache pnpm dev
# load the page once, then reload (no edits), then edit src/counter.ts and save
```

> 🧪 **Record in `labs/lab3-pipeline.md`:** for one module (say `counter.ts`), the log lines on (a) first
> load, (b) a plain reload, (c) after an edit. Expected: first load prints `vite:load [fs]` and
> `vite:transform`; the plain reload prints `vite:cache [memory]` (Layer 1) or yields a 304 (Layer 2) — no
> re-transform; the edit prints a fresh `vite:transform` because the file change hard-invalidated the node.
> You've just watched the resolve→load→transform pipeline run once and then *not* run on a cache hit — the
> entire point of the module graph.

---

## 3.8 Checkpoint

1. State the `transformRequest` contract from memory. What's in a `TransformResult`?
2. Walk `resolveId → load → transform`: which steps short-circuit on the first plugin, and which folds over
   all of them? Where does the filesystem fallback happen?
3. What two `Set`s on a module node form the dependency graph, and which plugin populates them?
4. Exactly what does `import-analysis` do to `import 'vue'`, and why must it run last?
5. Name the three caching layers in case study 4, coarsest to finest. What does the
   `lastInvalidationTimestamp` comparison protect against?
6. Distinguish soft from hard invalidation. When is each used?

> If #4 is shaky, re-read §3.5 — it's the keystone of the dev server. If #5 or #6 is shaky, re-read §3.6;
> the cache and its invalidation are two halves of one idea, and Chapter 4 assumes you hold both.

---

## 🔌 Connect to your past (mang / temlet)

This chapter is the answer to a question you've already asked about **mang**: *why does the shell stay
instant even as I register more micro-apps?* Because nothing is paid for until a module is requested —
`transformRequest` only fires for the apps the current view actually imports, and the module graph means the
second visit is a 304. When you profile mang's dev cold start, you can now name each request: app-shell
modules hitting `vite:transform`, vendored deps hitting the `immutable` cache, and the import-analysis
rewrite stitching them together. For **temlet** under Tauri, the same pipeline runs behind the webview — and
the soft/hard invalidation distinction is exactly what you want to understand when a Tauri-hosted edit
either hot-swaps cleanly or forces a reload. The deeper lesson is portable: "compile on demand, cache by a
graph, invalidate precisely" is the pattern behind every fast dev tool you'll touch, Turbopack included.
You now know it from the source, not the blog post.

**Next:** [Chapter 4 — HMR: Boundary Propagation & import.meta.hot →](04-hmr.md)
