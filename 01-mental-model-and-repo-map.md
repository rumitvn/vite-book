# Chapter 1 — Mental Model & Repo Map

> **Goal:** Build the map you'll navigate by for the rest of the book — Vite's defining **dev-vs-build
> duality**, the layer model from the `vite` CLI down to the module graph, where each layer lives in
> `packages/vite/src/node/`, and a real **end-to-end trace** of one browser request for `/src/main.ts`.
> Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 1.1 Why it matters

Vite is two programs wearing one name. The `vite` command you run in development and the `vite build` you
run for production share configuration, plugins, and a plugin-container abstraction — but they are
fundamentally different machines. The dev server **never bundles**; it serves unbundled native ESM and
transforms modules on demand. The build **always bundles**; it hands everything to Rolldown and produces
optimized chunks. Almost every confusion about Vite ("why does it work in dev but break in build?") traces
to not holding these two apart.

This chapter gives you the two-machine mental model, then walks one request through the dev machine so you
have a concrete spine to hang Chapters 2–5 on.

---

## 1.2 The dev-vs-build duality

```text
        ┌──────────────────────────── vite (CLI) ────────────────────────────┐
        │                         resolveConfig()                              │
        │                    (config.ts — shared by both)                      │
        └───────────────┬─────────────────────────────────┬───────────────────┘
                        │                                 │
            vite dev / serve                       vite build
                        │                                 │
                        ▼                                 ▼
          ┌─────────────────────────┐        ┌──────────────────────────┐
          │   DEV SERVER             │        │   PRODUCTION BUILD        │
          │  • no bundling           │        │  • Rolldown bundles all   │
          │  • native ESM, on-demand │        │  • tree-shake, split      │
          │  • transformRequest()    │        │  • hashed assets+manifest │
          │  • module graph + HMR    │        │  • one big graph, once    │
          │  • pre-bundle deps (esb) │        │  (Ch 6)                   │
          │  (Ch 3, 4, 5)            │        │                           │
          └─────────────────────────┘        └──────────────────────────┘
                        ╲                                 ╱
                         ╲      shared plugin container   ╱
                          ╲   (Rollup/Rolldown-compatible)╱
                           ╲        + Environment API     ╱
                            ▼          (Ch 2, 7)         ▼
                       the same plugins run in both worlds
```

The genius and the hazard both live in the seam: plugins are written once against a Rollup-compatible hook
interface, and Vite runs them in *both* worlds. In dev, hooks fire one module at a time as the browser
asks; in build, they fire as Rolldown crawls the graph. A plugin author mostly doesn't care which — that's
the point — but the two worlds have different timing, and Chapter 2's plugin container is what makes the
illusion hold.

> 🧠 **Mental model:** "dev = a web server that transforms modules lazily; build = a bundler that
> transforms modules eagerly." Same plugins, opposite scheduling. When you internalize that one line, most
> of Vite's surprising behavior stops being surprising.

---

## 1.3 The layer model

Top to bottom, the dev request path is five layers. Each maps to a directory under
`packages/vite/src/node/`:

| Layer | Responsibility | Lives in |
|-------|----------------|----------|
| **CLI** | parse argv, pick dev/build/preview | `cli.ts` |
| **Config** | `InlineConfig` → `ResolvedConfig`, order plugins | `config.ts`, `plugins/index.ts` |
| **Server** | HTTP middleware, the dev server object | `server/index.ts`, `server/middlewares/` |
| **Pipeline** | resolve → load → transform a module | `server/transformRequest.ts`, `server/pluginContainer.ts` |
| **Graph** | remember every module + its edges, for caching & HMR | `server/moduleGraph.ts`, `server/hmr.ts` |

A quick tour of the source tree so you know where you are (`packages/vite/src/node/`):

```text
node/
├── cli.ts                 # the `vite` command
├── config.ts              # resolveConfig() — Ch 2
├── build.ts               # vite build → Rolldown — Ch 6
├── plugin.ts              # the Plugin interface — Ch 8
├── baseEnvironment.ts     # BaseEnvironment — Ch 7
├── server/
│   ├── index.ts           # createServer / _createServer — Ch 3
│   ├── environment.ts     # DevEnvironment — Ch 3, 7
│   ├── transformRequest.ts# the transform pipeline — Ch 3 ★
│   ├── pluginContainer.ts  # the plugin container — Ch 2
│   ├── moduleGraph.ts     # EnvironmentModuleGraph/Node — Ch 3
│   ├── mixedModuleGraph.ts# back-compat ModuleGraph facade — Ch 3
│   ├── hmr.ts             # handleHMRUpdate, propagateUpdate — Ch 4
│   ├── ws.ts              # WebSocket server — Ch 4
│   └── middlewares/       # the Connect middleware stack — Ch 3
├── plugins/
│   ├── index.ts           # resolvePlugins() — the ordered built-ins — Ch 2
│   ├── importAnalysis.ts  # the import rewrite — Ch 3 ★
│   └── …                  # ~30 built-in plugins
├── optimizer/             # dependency pre-bundling — Ch 5
└── ssr/                   # ssrTransform, module runner — Ch 7
```

> 📁 The whole `node/` tree is roughly **55k lines**. You will not read all of it. You'll read maybe 2,000
> lines deeply — the ones cited in this book — and that's enough to reason about the rest.

---

## 1.4 End-to-end trace — one request for `/src/main.ts`

Here is the spine. The browser, having loaded `index.html`, hits a `<script type="module" src="/src/main.ts">`
and issues `GET /src/main.ts`. Follow it:

```text
1. GET /src/main.ts
       │
2. Connect middleware stack (server/index.ts)
   …→ cachedTransformMiddleware  (index.ts:960)   ── etag? maybe 304 and stop
   …→ transformMiddleware        (index.ts:1001)
       │   (server/middlewares/transform.ts:112)
3.     environment.transformRequest('/src/main.ts')   (transform.ts:257)
       │   (server/transformRequest.ts:78)
4.     doTransform()                                   (transformRequest.ts:150)
       │   • moduleGraph.getModuleByUrl() — cache hit? return it
       │   • pluginContainer.resolveId('/src/main.ts') → id = /abs/src/main.ts
5.     loadAndTransform()                               (transformRequest.ts:237)
       │   • pluginContainer.load(id)      → source text   (:269)
       │   • pluginContainer.transform(code, id)          (:358)
       │       └─ vite:import-analysis rewrites each import
       │          (plugins/importAnalysis.ts:264)
6.     moduleGraph.updateModuleTransformResult(mod, result)  (transformRequest.ts:441)
       │
7. send(code, etag, cache headers)                     (transform.ts:263)
       │
8. browser runs the module, sees its rewritten imports,
   issues the next GET for each — back to step 1.
```

Two things to notice now, because they recur:

- **It's recursive.** Step 8 feeds step 1. A page load is not one request; it's a *cascade* of them, one
  per module, the browser pulling the graph into existence edge by edge. The module graph (step 6) is what
  remembers the result so the second request for the same module is a cache hit (step 4) or a 304 (step 2).
- **The transform that matters most is `import-analysis`.** It's the plugin that rewrites the imports in
  step 5 so that step 8 fires at all. Without it, the browser would choke on `import 'vue'` exactly as in
  §0.4. It is the hinge of the dev server, and it gets its own deep read in Chapter 3.

> 🧠 **Mental model:** picture the dev server as a **lazy graph-builder**. The browser is the crawler; each
> rewritten import is an edge it hasn't walked yet; `transformRequest` is the function that materializes one
> node on demand and caches it. The "graph" in "module graph" is built by the *browser's* fetches, not by
> Vite scanning your files up front. (Production inverts this — Ch 6 — where Rolldown does the crawling.)

---

## 1.5 Lab 1 — watch the cascade

With `labs/vite-hello/` running (`pnpm dev` from Ch 0), open devtools → Network, filter to JS, and reload.
Then edit `src/main.ts` to add one import of a new local file and save. Watch the Network tab.

```bash
cd labs/vite-hello && pnpm dev
# browser: devtools → Network → JS, reload, then add an import and save
```

> 🧪 **Record in `labs/lab1-trace.md`:** the ordered list of module URLs fetched on first load, and what
> changed after you added the import. Expected: on first load you see `main.ts`, its imports, and a
> `/node_modules/.vite/deps/…` request for any bare import; after adding a local import + save, you see a
> single new module fetched (and an HMR update over the WebSocket, not a full reload) — the cascade
> extending by exactly one node. That's step 8 → step 1, live.

---

## 1.6 Checkpoint

1. State the dev-vs-build duality in one sentence. What do the two machines *share*?
2. Name the five layers of the dev request path and the directory each lives in.
3. In the §1.4 trace, which middleware can short-circuit with a 304, and which one actually transforms?
4. Why is a single page load a *cascade* of requests rather than one? What makes the second request for the
   same module cheap?
5. Which plugin rewrites imports, and what would break without it?

> If #1 is shaky, re-read §1.2 — it's the frame for the whole book. If #4 is shaky, re-read §1.4's two
> "notice" bullets; the recursion is the single most important idea in this chapter.

---

## 🔌 Connect to your past (mang / temlet)

Next.js gave you one machine with two *modes* (dev and `next build`) but hid the seam so thoroughly you
couldn't reason about it — when a server component behaved differently in production, you guessed. Vite
hands you the seam explicitly: dev and build are visibly different code paths (`server/` vs `build.ts`) that
*share* config and plugins. For **mang**, this is exactly the lever you want: your micro-apps need
dev-server speed (lazy, per-module) and production leanness (bundled, split) from the *same* source, and
now you can see precisely where those two worlds diverge and where they agree. For **temlet** under Tauri,
the trace in §1.4 *is* what runs behind the webview in dev — when you debug a slow cold start there, you're
debugging this exact cascade. Keep `labs/vite-hello` and your real app side by side; the shapes are the
same.

**Next:** [Chapter 2 — Config Resolution & the Plugin Container →](02-config-and-the-plugin-container.md)
