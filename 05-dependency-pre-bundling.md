# Chapter 5 — Dependency Pre-Bundling (the Optimizer)

> **Goal:** Understand the one thing Vite *does* bundle in development, and why. We read the optimizer:
> why your `node_modules` must be pre-processed before the first request, the **esbuild scan** that
> discovers dependencies, the **Rolldown bundle** that produces the cached `deps/` files (a v8 change), the
> content hash that validates the cache, and the mid-session discovery that occasionally triggers a reload.
> Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 5.1 Why it matters

Chapter 3 sold you "Vite never bundles in dev." That's true for *your* code. It is emphatically false for
your dependencies — and the exception is load-bearing. Two problems force it:

1. **Many dependencies still ship CommonJS** (or a mix). The browser's native ESM loader can't run
   `module.exports`. Something must convert CJS → ESM before the browser sees it.
2. **A single dep can explode into hundreds of internal modules.** `lodash-es` is ~600 files. Served
   unbundled, that's 600 HTTP requests for one `import { debounce }`. Even over HTTP/2 that's a waterfall
   that wrecks dev startup.

Pre-bundling fixes both: convert each dependency to a single ESM file, cached on disk under
`node_modules/.vite/deps/`. The import-analysis rewrite from §3.5 then points `import 'vue'` at that one
file. This is the chapter that explains the `/node_modules/.vite/deps/vue.js?v=<hash>` URL you've been
seeing since Chapter 0.

> 🧠 **Mental model:** the optimizer is "bundle the boring, stable part (deps) once; serve the interesting,
> changing part (your code) unbundled." Deps change rarely and are huge; your code changes constantly and is
> small. Vite bundles exactly the half where bundling pays off.

---

## 5.2 The two-bundler split (and a v8 gotcha)

Pre-bundling has two phases, and in v8 they use **two different tools**:

- **Scan — esbuild.** A fast pass over your source to discover which bare imports you actually use. Driven
  by `scanImports` (`packages/vite/src/node/optimizer/scan.ts:113`), which spins up an esbuild context and
  calls `context.build()` (`scan.ts:161`) purely to crawl imports — it throws the output away and keeps the
  list of discovered specifiers.
- **Bundle — Rolldown.** The discovered deps are then bundled by **Rolldown**, not esbuild. The optimizer
  imports `rolldown` directly (`optimizer/index.ts:13`) and runs it via `prepareRolldownOptimizerRun`
  (`optimizer/index.ts:761`) with the `rolldownDepPlugin` (`optimizer/index.ts:42`). The old
  `esbuildOptions` config field is now **deprecated in favor of `rolldownOptions`** (`optimizer/index.ts:102`).

> ⚠️ **The comments lie.** Several comments in `optimizer/index.ts` still read "Perform a fast scan using
> esbuild" and "We prebundle dependencies with esbuild" (`optimizer/index.ts:448`, `:543`). The *scan* is
> still esbuild; the *bundle* is now Rolldown. This is exactly the kind of drift you learn to distrust in a
> from-the-source read: when a comment and the imports disagree, believe the imports. (`grep -n "rolldown"
> optimizer/index.ts` settles it.)

```text
   your src ──► esbuild scan ──► { 'vue', 'lodash-es', … }   (scan.ts:113)
   (scan.ts)     discovers deps          │
                                         ▼
                         Rolldown bundle each dep        (optimizer/index.ts: prepareRolldownOptimizerRun)
                                         │
                                         ▼
                node_modules/.vite/deps/vue.js  +  _metadata.json (hash)
                                         │
                import-analysis rewrites import 'vue' → /…/.vite/deps/vue.js?v=<hash>  (§3.5)
```

---

## 5.3 The flow: scan → bundle → cache

`optimizeDeps` (`packages/vite/src/node/optimizer/index.ts:283`) is the entry point, run once at server
start. The sequence:

1. **Discover.** `discoverProjectDependencies` (`optimizer/index.ts:451`) wraps `scanImports` to produce the
   initial dep list from your entry points.
2. **Bundle.** Each discovered dep becomes one bundled ESM file written to `node_modules/.vite/deps/`.
3. **Record metadata.** A `_metadata.json` is written alongside, mapping each dep to its output file and the
   overall content hash.

The lazy variant `runOptimizeDeps` (`optimizer/index.ts:511`) is what makes this play nicely with the
on-demand dev server: the bundling can be kicked off and awaited only when actually needed, rather than
blocking startup unconditionally.

> 💡 **Tip:** the first `pnpm dev` after installing a new dependency is slightly slower — that's the
> optimizer bundling it. Subsequent starts are instant because of §5.4's hash check. If you ever see "new
> dependencies optimized" + a page reload in your terminal, that's §5.5 firing.

---

## 5.4 The hash: when is the cache valid?

Re-bundling every dep on every start would throw away the whole point. `getDepHash`
(`packages/vite/src/node/optimizer/index.ts:1344`) computes a hash from the inputs that would change the
output — chiefly your **lockfile** and the relevant **config**:

```ts
function getDepHash(environment: Environment): {
  lockfileHash: string
  configHash: string
  hash: string
}
```

That combined `hash` is stored in `_metadata.json`. On the next start, Vite recomputes it and compares: if
it matches, the existing `deps/` cache is reused verbatim and startup is instant; if it differs (you added a
dependency, bumped a version, or changed optimizer config), the cache is stale and deps are re-bundled.

The same hash is the `?v=<hash>` you see in dep URLs (§3.5). Because the hash changes only when deps change,
the browser can cache `vue.js?v=8a3f1c2b` with `Cache-Control: immutable` (§3.6) and never re-request it
until the hash flips.

> 🧠 **Mental model:** the hash is a **content fingerprint of "what could change the bundle."** Lockfile +
> config in, one string out. It's simultaneously the cache-validity check (server side: rebuild or not) and
> the cache-busting key (browser side: the `?v=`). One hash, two cache layers — the same trick you saw with
> etags in §3.6, applied to deps.

---

## 5.5 Mid-session discovery: the dreaded reload

The scan (§5.2) is fast but not exhaustive — it can miss deps that only appear behind dynamic imports or
conditional code paths. So during dev, if `transformRequest` encounters a bare import that *wasn't*
pre-bundled, the optimizer discovers it on the fly, bundles it, and — because the dep graph and therefore
the hash changed — triggers a **full page reload** so the browser re-fetches everything against the new
hashed URLs.

This is the "new dependencies optimized, reloading" message. It's rare in a stable project and common right
after you add an import to a brand-new package. The reload is the same `full-reload` path from §4.2 — but
caused by the optimizer, not by an un-accepted HMR boundary.

> 📌 This is one of the four invalidation causes listed in the big comment at the top of `transformRequest`
> (`transformRequest.ts:92`): *"A full reload because of pre-bundling newly discovered deps."* The dev server
> and the optimizer are coupled exactly here — a missed dep is the optimizer reaching back into the request
> pipeline and saying "stop, I changed the world, start over."

---

## 5.6 Lab 5 — watch a dep get optimized

With `labs/vite-hello`, observe the cache and a mid-session discovery:

```bash
cd labs/vite-hello
rm -rf node_modules/.vite          # clear the optimizer cache
DEBUG=vite:deps pnpm dev           # first start re-bundles → watch the log
# then, while the server runs, add `import { debounce } from 'lodash-es'`
# to src/main.ts and use it — watch for "new dependencies optimized"
ls node_modules/.vite/deps         # see the bundled files + _metadata.json
```

> 🧪 **Record in `labs/lab5-optimizer.md`:** the contents of `node_modules/.vite/deps/` (especially
> `_metadata.json`'s hash), and what happened in the terminal + browser when you added `lodash-es`. Expected:
> the deps dir holds one bundled `.js` per dependency plus `_metadata.json`; adding a brand-new dep triggers
> "new dependencies optimized" and a full reload (§5.5). Restart the server with the dep already present and
> startup is instant — the §5.4 hash matched.

---

## 5.7 Checkpoint

1. Why does Vite pre-bundle dependencies when it refuses to bundle your own code? Give the two reasons.
2. In v8, which tool *scans* and which tool *bundles*? Why is reading the imports more trustworthy than the
   comments here?
3. What does `getDepHash` hash, and what two distinct caching jobs does the resulting hash do?
4. What is the `?v=<hash>` in a dep URL, and why does it let the browser cache deps as `immutable`?
5. What causes the "new dependencies optimized" full reload, and how does it relate to `transformRequest`'s
   invalidation causes?

> If #2 surprised you, that's the v8 Rolldown migration — re-read §5.2 and run the `grep`. If #3 is shaky,
> re-read §5.4 alongside §3.6; the hash and the etag are the same caching idea at two scopes.

---

## 🔌 Connect to your past (mang / temlet)

Pre-bundling is the single biggest lever for **mang**'s dev startup. A micro-app shell pulls in a lot of
shared vendor code (a UI kit, a date lib, an icon set); served unbundled that's a request storm, but
pre-bundled it collapses to a handful of cached, `immutable` files shared across every micro-app. Knowing
the hash mechanism, you can reason about *when* mang pays the re-bundle cost (you bumped a shared dep) versus
when it's free (the lockfile didn't change) — and you can stop the dreaded mid-session reload by making sure
your common deps are in the entry scan, not hidden behind dynamic imports. For **temlet**, this is the part
of the toolchain that most resembles what Next did silently with its vendor chunking — except here you can
open `_metadata.json`, read the hash, and explain exactly why a cold start was slow. The general lesson —
*bundle the stable half, serve the volatile half raw* — is a design principle you can carry into any system
that mixes slow-changing and fast-changing inputs.

**Next:** [Chapter 6 — The Production Build (Rolldown) →](06-production-build-rolldown.md)
