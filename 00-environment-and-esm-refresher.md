# Chapter 0 — Environment & TS / ESM / Native-Module Refresher

> **Goal:** Get a green build of Vite *from source* with **pnpm**, stand up a throwaway app to poke at,
> and refresh the two language facts the rest of the book leans on: **native ES modules in the browser**
> (and the one thing about them that forces Vite to exist), and the **TypeScript** shape of a Vite plugin
> and config. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).
>
> This chapter is setup and refresher. If your build is already green and you can explain why
> `import 'vue'` fails in a raw browser, skim to §0.5 and move on.

---

## 0.1 Why it matters

You cannot read a codebase you cannot build. And you cannot understand Vite without first feeling, in your
hands, the problem it solves — which is smaller and sharper than "bundling." So this chapter does two
things: it gets `../vite` building locally (so every `file:line` citation in later chapters is a clone you
can `git grep`), and it nails down the single browser limitation that the entire dev server is a workaround
for.

> 🧠 **Mental model:** the whole book rests on one sentence — *the browser can run ES modules natively, but
> only if every import specifier is a real URL.* Vite's dev server exists to make that true for code that
> wasn't written that way. Hold that; everything else is detail.

---

## 0.2 The toolchain

Vite v8 is a pnpm monorepo. Two version facts come straight from the repo root:

```json
// package.json (repo root)
"packageManager": "pnpm@10.34.1",
"engines": { "node": "^20.19.0 || >=22.12.0" }
```

So: **Node 20.19+ or 22.12+**, and **pnpm** (via Corepack). The package we study lives at
`packages/vite/`, and it is itself built by Vite-adjacent tooling — its `build` script
(`packages/vite/package.json`) is `build-bundle && build-types`, and its runtime dependencies already tell
the v8 story:

```json
// packages/vite/package.json (dependencies, abridged)
"esbuild": "^0.28.0",     // still used — the dependency *scanner* (Ch 5)
"rolldown": "1.0.3"       // the bundler — dev pre-bundle AND production build (Ch 5, 6)
```

> 📌 Two bundlers, two jobs. **esbuild** scans your source to discover dependencies; **Rolldown** (Rust,
> the spiritual successor to Rollup) does the actual bundling — both for dev pre-bundling and the
> production build. Vite 8 is the line where Rolldown became the bundler. Keep this in mind: you will see
> source comments that *still say "esbuild"* where the code now calls Rolldown (we flag those in Ch 5).

---

## 0.3 Lab 0a — a green build of Vite from source

Get the pinned clone (if you haven't already — the book assumes `../vite` beside `vite-book/`):

```bash
# from the directory that contains vite-book/
git clone --depth 1 --branch v8.0.16 https://github.com/vitejs/vite
cd vite
git rev-parse --short HEAD        # expect: f94df87
```

Enable pnpm and build just the `vite` package (you do **not** need to build the whole monorepo to read it):

```bash
corepack enable                   # makes the pinned pnpm available
pnpm install                      # install workspace deps (a few minutes)
pnpm --filter vite build          # build-bundle + build-types for packages/vite
```

> 🧪 **Record in `labs/lab0-build.md`:** the short SHA (`f94df87`) and whether `pnpm --filter vite build`
> exited 0. Expected: `packages/vite/dist/` now exists. You don't need this `dist/` to *read* the source —
> but a green build proves your Node/pnpm versions match the pin, so later labs behave.

> ⚠️ You will **not** `pnpm build` the whole monorepo for citations — that's heavy and unnecessary. The
> book cites `packages/vite/src/**`, which you read directly. The build above is a one-time sanity check.

---

## 0.4 The browser fact that makes Vite necessary

Open a scratch directory and create a single HTML file that uses native modules — no Vite, no bundler:

```html
<!-- raw-esm/index.html -->
<!doctype html>
<script type="module">
  import { createApp } from 'vue'   // a *bare* specifier
  console.log(createApp)
</script>
```

Serve it with any static server (`npx serve raw-esm`) and open it. The browser throws:

```text
Uncaught TypeError: Failed to resolve module specifier "vue".
Relative references must start with either "/", "./", or "../".
```

That is the whole problem in one error. The browser's native ESM loader will happily fetch
`import './foo.js'` or `import '/src/main.js'` — those are URLs. But `import 'vue'` is a **bare specifier**,
and the browser has no idea where `vue` lives. Node solves this with filesystem resolution; the browser
deliberately doesn't.

Now change the import to a real path and it works:

```html
<script type="module">
  import { createApp } from '/node_modules/.vite/deps/vue.js'  // a real URL
</script>
```

> 🧠 **Mental model:** Vite's dev server is, at its core, **a thing that rewrites `import 'vue'` into
> `import '/node_modules/.vite/deps/vue.js?v=hash'` on the fly** — and pre-builds that file so it exists.
> The import-analysis plugin (Ch 3) does the rewrite; the optimizer (Ch 5) builds the file. Two thirds of
> this book is the elaboration of that one sentence.

```text
  what you write            what the browser needs        who fixes it
  ───────────────           ────────────────────────      ─────────────
  import 'vue'        ──►    import '/…/.vite/deps/vue.js'  import-analysis (Ch 3)
  import './App.vue'  ──►    import './App.vue?t=…' + a     transformRequest (Ch 3)
                            response the browser can run    + plugins (Ch 2)
  (the vue.js file)   ──►    must actually exist on disk     optimizer (Ch 5)
```

---

## 0.5 TypeScript refresher — the two shapes you'll read everywhere

You don't need advanced type-level wizardry for this book (Vite leans far less on conditional types than,
say, Hono). You need to be fluent in exactly two object shapes, because they recur on nearly every page.

**The plugin.** A Vite plugin is an object with optional *hooks*. Vite's `Plugin` type extends Rolldown's
plugin type (`packages/vite/src/node/plugin.ts:101`), then adds Vite-specific hooks like `transform`,
`configResolved`, `configureServer`, and `applyToEnvironment`:

```ts
export interface Plugin<A = any> extends RolldownPlugin<A> { /* … vite extras … */ }
```

You will read hundreds of these. The three hooks that matter most for the dev server are the universal
Rollup-compatible trio:

```ts
const myPlugin = {
  name: 'demo',
  resolveId(id, importer) { /* turn a specifier into an id (or null) */ },
  load(id)                { /* turn an id into source code (or null)   */ },
  transform(code, id)     { /* rewrite source code (or return null)    */ },
}
```

`resolveId → load → transform` is the spine of Chapter 3. Memorize the order.

**The config.** Your `vite.config.ts` exports an `InlineConfig`. Vite normalizes it into a fully-resolved
`ResolvedConfig` (Ch 2). The difference matters: user config is sparse and full of "maybe a function, maybe
a string"; resolved config is dense and predictable. When source code reads `config.root` or
`config.plugins`, it's reading the *resolved* shape.

> 💡 **Tip:** when you open a Vite source file and see `config: ResolvedConfig`, that's the post-`resolveConfig`
> object — defaults filled, plugins ordered, paths absolute. When you see `InlineConfig`, that's raw user
> input. The transformation between them is `resolveConfig` (`config.ts:1379`), Chapter 2's main event.

---

## 0.6 Lab 0b — a real Vite project to poke at

The book ships a minimal artifact at `labs/vite-hello/`. Create it (or copy from there) and run it:

```bash
pnpm create vite@latest vite-hello -- --template vanilla-ts
cd vite-hello && pnpm install
pnpm dev                       # vite dev server — note the startup time
```

Open the printed URL, then open your browser devtools **Network** tab and reload. You'll see something
revealing: the browser fetches `main.ts`, then `counter.ts`, then `style.css`, then a request to something
under `/node_modules/.vite/deps/`. **Each module is its own request.** Nothing was bundled.

> 🧪 **Record in `labs/lab0-build.md`:** the dev server startup time and the first few module URLs from the
> Network tab. Expected: startup is well under a second even on a cold start, and you can see individual
> `.ts` modules being fetched separately — the native-ESM dev server from §0.4, live. Keep this tab open;
> Chapter 3 explains every one of those requests.

---

## 0.7 Checkpoint

1. What Node and package-manager versions does the pinned repo require, and where is that declared?
2. In one sentence, what is a *bare specifier* and why does a raw browser refuse it?
3. Name the two bundlers Vite v8 ships with and the distinct job each does.
4. State the `resolveId → load → transform` hook order from memory. Which one produces source text?
5. What is the difference between `InlineConfig` and `ResolvedConfig`, and which function converts one to
   the other?

> If #2 is shaky, re-read §0.4 — it's the seed of the whole book. If #3 or #5 is shaky, you'll re-meet both
> in Chapters 5 and 2 respectively; note them and move on.

---

## 🔌 Connect to your past (mang / temlet)

You've felt §0.4's problem without naming it. In **temlet**, when you moved off Next.js, *something* had to
keep turning `import` of a component into something a browser or a Tauri webview could load — Next did it
invisibly with its own compiler; under Tauri, that something is Vite. In **mang**, the reason your
command-K shell boots instantly in dev — even with a dozen micro-apps registered — is precisely that Vite
*doesn't bundle them* to start: it serves each module on demand and only touches the ones the current view
actually imports. The "instant dev server" you've been enjoying is not a speed optimization bolted onto a
bundler; it's a *different architecture* that the rest of this book takes apart. By the end you'll be able
to look at mang's cold-start trace and say exactly which request hit `transformRequest` and which hit the
pre-bundled deps cache.

**Next:** [Chapter 1 — Mental Model & Repo Map →](01-mental-model-and-repo-map.md)
