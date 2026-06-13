# Chapter 6 — The Production Build (Rolldown)

> **Goal:** Cross the seam from Chapter 1's "other machine." We read `vite build`: how it re-resolves
> config for production, how it constructs **Rolldown** options (with `index.html` as the default entry),
> how the *same plugins* from Chapters 2–3 drive an eager bundle instead of a lazy dev server, and how the
> output — hashed chunks, code-split assets, and the `manifest.json` your server reads — is produced.
> Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 6.1 Why it matters

The dev server's "no bundling" is wonderful for iteration and wrong for production: shipping hundreds of
unbundled module requests to real users over real networks would be slow, and you'd lose tree-shaking,
minification, and long-term caching. So `vite build` is a different machine with the opposite strategy —
**bundle everything, eagerly, once**. Understanding it closes the loop: you'll know why a plugin can pass in
dev and fail in build (different scheduling, §1.2), and you'll be able to read the output that your
deployment actually serves.

In v8 the bundler is **Rolldown** — a Rust reimplementation of Rollup's model, API-compatible enough that
Vite's config still calls the options `rollupOptions`. This chapter is where the "Rolldown" you've seen
named since Chapter 0 finally does its job.

---

## 6.2 The entry: `build()`

`build` (`packages/vite/src/node/build.ts:551`) is short, and its shape tells the story:

```ts
export async function build(
  inlineConfig: InlineConfig = {},
): Promise<RolldownOutput | RolldownOutput[] | RolldownWatcher> {
  const builder = await createBuilder(inlineConfig, true)
  const environment = Object.values(builder.environments)[0]
  if (!environment) throw new Error('No environment found')
  return builder.build(environment)
}
```

Two things to note immediately:

- The return type is `RolldownOutput` — Rolldown is in the public signature, not hidden.
- It builds **per environment** (`builder.environments`). The default has one (client), but the Environment
  API (Ch 7) lets you build several — client and SSR — from one command. Build is environment-aware just
  like the dev server.

Config is re-resolved for production by `resolveConfigToBuild` (`build.ts:560`), which calls the same
`resolveConfig` from Chapter 2 but with `command: 'build'`, `mode: 'production'`. That single argument flips
the world: `resolvePlugins` (§2.3) now includes the build-only plugins (`buildPlugins.pre`/`.post`), and
`config.command === 'build'` gates behavior throughout.

> 🧠 **Mental model:** `vite` and `vite build` are the *same* `resolveConfig` called with one different
> argument, then handed to two different drivers — the dev server's middleware (Ch 3) or Rolldown (here).
> The shared front half is why your config and plugins "just work" in both; the different back half is why
> their behavior diverges.

---

## 6.3 Rolldown options: `index.html` is the entry

Before Rolldown runs, Vite builds its options with `resolveRolldownOptions`
(`packages/vite/src/node/build.ts:576`). The most surprising detail is the default **input**
(`build.ts:600`):

```ts
const input = libOptions
  ? /* library mode entry */
  : typeof options.ssr === 'string'
    ? resolve(options.ssr)              // SSR: a dedicated JS entry
    : options.rollupOptions.input || resolve('index.html')   // ← default: the HTML file
```

In a normal app build, the entry is your **`index.html`**, not a JS file. Vite's HTML plugin reads the
`<script type="module">` tags out of it, treats those as the real JS entries, and rewrites the HTML to point
at the hashed output chunks. This is why a Vite app "just builds" from an HTML file — the HTML *is* the
graph root. (Library mode and SSR use JS entries instead, as the branches show.)

Note also `options.rollupOptions` — the config field kept its Rollup-era name for compatibility even though
Rolldown consumes it. When you pass `build.rollupOptions.output.manualChunks`, that's flowing straight into
Rolldown here.

---

## 6.4 Running Rolldown

With options assembled, the bundle runs (`build.ts:874`):

```ts
const { rolldown } = await import('rolldown')
bundle = await rolldown(rollupOptions)
// …then bundle.write(outputOptions) per output
```

`rolldown(options)` creates the bundle by **eagerly crawling the module graph** from the entry: it calls the
plugin container's `resolveId → load → transform` for every reachable module (the same hooks from §2.4 and
§3.3, but driven by Rolldown's crawler instead of the browser's fetches), tree-shakes unused exports, and
then `bundle.write()` emits the output chunks and assets.

The output side does the production-only work the dev server never touches:

- **Code splitting** — shared modules and dynamic `import()` boundaries become separate chunks so the
  browser caches and loads them independently. `manualChunks` (via `rollupOptions.output`) lets you steer it.
- **Content hashing** — chunk and asset filenames get a content hash (`app.4f3a1c.js`) so they can be served
  `immutable` forever and cache-bust precisely on change — the same hashing philosophy as the dep optimizer
  (§5.4), now applied to your code.
- **The manifest** — with `build.manifest` enabled, Vite emits a `manifest.json` mapping source files to
  their hashed outputs, so a backend (or an SSR layer) can inject the right `<script>`/`<link>` tags. This
  is the production analogue of dev's import-analysis rewrite: in dev the URL is rewritten live; in build the
  mapping is written to a manifest.

```text
   index.html ──► Rolldown crawls from <script> entries
        │            resolveId → load → transform   (same hooks, EAGER)
        ▼
   tree-shake ─► code-split ─► minify ─► content-hash
        │
        ▼
   dist/
   ├── index.html              (rewritten to hashed chunks)
   ├── assets/app.4f3a1c.js    (immutable)
   ├── assets/vendor.9b2e.js
   └── .vite/manifest.json     (source → hashed output map)
```

> 💡 **Tip:** the dev-vs-build gotcha lives right here. In dev, modules are transformed in isolation, one at
> a time, on demand; in build, Rolldown sees the *whole graph at once* and may tree-shake, hoist, or reorder
> in ways that expose a plugin bug invisible in dev. When "works in dev, breaks in build" happens, the cause
> is almost always a plugin whose `transform` assumed per-module isolation. The seam from §1.2 is not
> academic — it's the #1 source of real Vite confusion.

---

## 6.5 Lab 6 — read your own build output

Build `labs/vite-hello` for production and read what comes out:

```bash
cd labs/vite-hello
pnpm build                         # vite build → dist/
ls -R dist
cat dist/index.html                # note the hashed script/link URLs
# enable the manifest and rebuild:
#   build: { manifest: true }  in vite.config.ts
pnpm build && cat dist/.vite/manifest.json
```

> 🧪 **Record in `labs/lab6-build.md`:** the contents of `dist/`, the hashed filenames in `index.html`, and
> a snippet of `manifest.json`. Expected: the HTML you wrote is rewritten to point at content-hashed
> `assets/*.js`/`*.css`; `manifest.json` maps `index.html` and your source entry to those hashed files.
> Compare a chunk to your dev Network tab from Chapter 1 — the same code, bundled and hashed instead of
> served raw. You're looking at the *other machine's* output.

---

## 6.6 Checkpoint

1. How does `build()` reuse Chapter 2's `resolveConfig`, and what single argument flips dev into build?
2. What is the default Rolldown **input** for an app build, and why does building "from an HTML file" make
   sense?
3. Why does Vite's config still call the options `rollupOptions` when Rolldown is the bundler?
4. Name three things `bundle.write()` does that the dev server never does.
5. Explain a "works in dev, breaks in build" bug in terms of the §1.2 seam. What plugin assumption usually
   causes it?

> If #2 is shaky, re-read §6.3 — the HTML-as-entry detail explains the whole app-build flow. If #5 is shaky,
> re-read §6.4's tip together with §1.2; the eager-vs-lazy scheduling difference is the lesson this chapter
> exists to teach.

---

## 🔌 Connect to your past (mang / temlet)

This is the chapter that matters most for shipping **mang** and **temlet** to users. For mang, code splitting
is the mechanism that lets dozens of micro-apps share a vendor chunk and lazy-load their own code — your
command-K shell can ship a tiny entry and pull each app's chunk on first launch, exactly the bundle shape a
micro-app platform wants, and now you can steer it with `manualChunks`. The `manifest.json` is your bridge
to any backend that needs to inject the right assets — the same role Next's build manifest played, but one
you can read and reason about. For **temlet** under Tauri, `vite build` produces the static `dist/` that
Tauri packages into the native app — so this output *is* what ships in the binary. And the "works in dev,
breaks in build" seam is the trap you'll hit during the migration: a plugin that behaved under dev's lazy
transform but breaks under Rolldown's eager crawl. Knowing the seam exists, you'll debug it in minutes
instead of days.

**Next:** [Chapter 7 — SSR, the Module Runner & the Environment API →](07-ssr-and-environments.md)
