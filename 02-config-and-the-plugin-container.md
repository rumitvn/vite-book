# Chapter 2 — Config Resolution & the Plugin Container

> **Goal:** Understand the two pieces of machinery every later chapter sits on: how `resolveConfig` turns
> your sparse `vite.config.ts` into a dense, predictable `ResolvedConfig`; how user plugins are split into
> **pre / normal / post** and woven into the ordered list of built-ins; and how the **plugin container** —
> Rollup-compatible and, in v8, *environment-aware* — runs `resolveId`, `load`, and `transform` across that
> list. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 2.1 Why it matters

The dev server (Ch 3) is a thin shell around two questions: *what is the final, ordered list of plugins?*
and *how do I run a hook across all of them?* Get those two right and `transformRequest` is almost trivial;
get them wrong and nothing resolves. This chapter answers both. It's the least glamorous chapter and the
one that makes the flagship readable — skip it and Chapter 3 will feel like magic instead of mechanism.

---

## 2.2 `resolveConfig`: sparse in, dense out

Your `vite.config.ts` is an `InlineConfig` (or `UserConfig`): mostly optional, full of "string | function |
undefined." Before anything runs, Vite normalizes it exactly once into a `ResolvedConfig` — defaults filled,
paths made absolute, env loaded, plugins ordered. That normalizer is `resolveConfig`
(`packages/vite/src/node/config.ts:1379`):

```ts
export async function resolveConfig(
  inlineConfig: InlineConfig,
  command: 'build' | 'serve',
  defaultMode = 'development',
  // …
): Promise<ResolvedConfig>
```

It's a long function because it has a long checklist: load the config file from disk, merge inline +
file + mode-specific config, run each plugin's `config` and `configResolved` hooks, resolve the root and
base paths, set up the environments map, and finally freeze the result. Two outputs matter most downstream:

- **`config.root`, `config.base`, `config.command`** — the absolute facts every plugin reads.
- **`config.plugins`** — the *ordered, resolved* plugin array. Producing it is §2.3.

> 💡 **Tip:** `resolveConfig` runs **once per process**, not per request. When you see `config: ResolvedConfig`
> threaded through the server and plugins, it's this frozen object. That's why a config change forces a full
> server restart — there's no way to re-resolve it in place.

---

## 2.3 Plugin ordering — pre / normal / post, then the built-ins

Vite gives plugin authors one ordering knob: `enforce: 'pre' | 'post'` (or nothing = "normal").
`sortUserPlugins` (`config.ts:2220`) is the entire implementation — and it's worth reading in full because
it's refreshingly small:

```ts
export function sortUserPlugins(
  plugins: (Plugin | Plugin[])[] | undefined,
): [Plugin[], Plugin[], Plugin[]] {
  const prePlugins: Plugin[] = []
  const postPlugins: Plugin[] = []
  const normalPlugins: Plugin[] = []
  if (plugins) {
    plugins.flat().forEach((p) => {
      if (p.enforce === 'pre') prePlugins.push(p)
      else if (p.enforce === 'post') postPlugins.push(p)
      else normalPlugins.push(p)
    })
  }
  return [prePlugins, normalPlugins, postPlugins]
}
```

Three buckets, preserving registration order within each. But these three are not the final list — they're
*slotted into* the built-in pipeline by `resolvePlugins` (`plugins/index.ts:43`). Reading that function
top to bottom is the single best way to understand "what runs when." The order, abridged from the real
return array:

```text
  optimizedDepsPlugin, watchPackageData, preAlias, alias        (plugins/index.ts:62–88)
  …prePlugins                                  ← your enforce:'pre'   (:90)
  modulePreloadPolyfill, oxcResolvePlugin,     ← resolution           (:92–95)
  css analysis, cssPlugin, oxcRuntimePlugin, oxcPlugin  ← TS/JSX transpile (:116–127)
  …normalPlugins                               ← your normal plugins  (:136)
  definePlugin, …buildPlugins.pre                                     (:139–144)
  …postPlugins                                 ← your enforce:'post'  (:148)
  …buildPlugins.post                                                  (:150)
  importAnalysisPlugin(config)                 ← ALWAYS LAST          (:156)
```

Two facts to carry forward:

1. **`import-analysis` runs last** (`plugins/index.ts:156`). It's the dev-server plugin that rewrites
   imports (Ch 3), and it deliberately runs *after* every other transform so it sees fully-processed,
   already-transpiled JavaScript. Remember this — it's why §3 works.
2. **TS/JSX transpilation is `oxc`, not esbuild, in v8** (`oxcPlugin`, `plugins/index.ts:127`). Vite v8
   replaced its esbuild transform plugin with **oxc** (a Rust toolchain). esbuild still appears — but only
   as the dependency *scanner* (Ch 5). This is a common "wait, I thought Vite used esbuild?" gotcha.

> ⚠️ The ordering is *not* "user plugins, then Vite's." Your `pre` plugins run before resolution; your
> `normal` plugins run after transpilation but before `define`; your `post` plugins run near the very end,
> just before `import-analysis`. If your plugin's `transform` needs to see raw source, use `enforce: 'pre'`;
> if it needs final code, use `enforce: 'post'`.

---

## 2.4 The plugin container: one hook, every plugin

You have an ordered list of plugins. Now you need to *run a hook across it* — call every plugin's
`resolveId` until one returns non-null, chain every plugin's `transform`, etc. That's the **plugin
container**. It is Vite's emulation of Rollup's plugin driver, so the same plugins work in dev (this
container) and build (Rolldown's own driver).

In v8 the container is **per-environment**. The factory is `createEnvironmentPluginContainer`
(`packages/vite/src/node/server/pluginContainer.ts:150`), which builds an `EnvironmentPluginContainer`
(`pluginContainer.ts:175`) bound to one environment (client, ssr, or a custom one — Ch 7). A back-compat
`PluginContainer` facade (`pluginContainer.ts:1182`) wraps the per-environment containers so older code
that says `server.pluginContainer` still works.

The three hooks you'll meet constantly:

**`resolveId` — first non-null wins** (`pluginContainer.ts:352`):

```ts
async resolveId(rawId, importer = …, options) {
  // …iterate plugins in order; the FIRST plugin whose resolveId
  // returns non-null determines the resolved id, then stop.
}
```

A specifier (`'vue'`, `'./App.vue'`, `/src/main.ts`) goes in; an absolute id (or virtual id, or null) comes
out. The container walks plugins in order and **stops at the first hit** — so plugin order is resolution
priority. The alias and oxc-resolve plugins from §2.3 do most of the real work here.

**`load` — first non-null wins** (`pluginContainer.ts:478`):

```ts
async load(id): Promise<LoadResult | null> {
  // …first plugin to return code (or {code, map}) wins; null = "not me"
}
```

Given an id, produce source text. Most ids fall through every plugin's `load` and return `null` — meaning
"no plugin claimed this; read it from the filesystem" (you saw that fallback in `loadAndTransform`,
Ch 3). Virtual modules (Ch 8) are the plugins that *do* claim ids in `load`.

**`transform` — chained / reduce** (`pluginContainer.ts:529`):

```ts
async transform(code, id, options) {
  // …run EVERY plugin's transform in order; each receives the
  // output of the previous one. Accumulate code + sourcemaps.
}
```

Unlike `resolveId`/`load`, `transform` is not first-wins — it's a **pipeline**. Every plugin gets a turn,
each sees the previous plugin's output, sourcemaps are composed along the way. This is why `import-analysis`
running last (§2.3) matters: it transforms the *result* of all prior transforms.

```text
   resolveId : specifier ─►[p1?]─►[p2?]─►[p3✓ id]      (FIRST hit wins, then stop)
   load      : id        ─►[p1?]─►[p2✓ code]            (FIRST hit wins, then stop)
   transform : code      ─►[p1]─►[p2]─►[p3]─► code'     (ALL run, chained, reduce)
                                              └─ import-analysis is the last p
```

> 🧠 **Mental model:** the plugin container is a **tiny interpreter** over your plugin list, with two
> evaluation strategies: *short-circuit* (resolveId, load — "who claims this?") and *fold* (transform —
> "everyone gets to rewrite it"). Once you see those two strategies, every hook in Vite and Rollup reads the
> same way.

---

## 2.5 Lab 2 — see the order, see the short-circuit

Drop a tiny logging plugin into `labs/vite-hello/vite.config.ts` to watch resolution and the transform
chain in real time:

```ts
import { defineConfig } from 'vite'

const spy = (enforce?: 'pre' | 'post') => ({
  name: `spy-${enforce ?? 'normal'}`,
  enforce,
  resolveId(id: string) { if (id.includes('main')) console.log(`[${enforce ?? 'normal'}] resolveId`, id); return null },
  transform(code: string, id: string) { if (id.includes('main.ts')) console.log(`[${enforce ?? 'normal'}] transform`, id); return null },
})

export default defineConfig({
  plugins: [spy('pre'), spy(), spy('post')],
})
```

```bash
cd labs/vite-hello && pnpm dev
# then load the page in the browser and read the terminal
```

> 🧪 **Record in `labs/lab2-plugins.md`:** the order the three `transform` lines print for `main.ts`.
> Expected: `[pre]`, then `[normal]`, then `[post]` — and all three fire (transform is a fold, §2.4), unlike
> `resolveId` where returning a non-null id from one plugin would stop the rest. You've just observed plugin
> ordering and the short-circuit-vs-fold distinction from the source.

---

## 2.6 Checkpoint

1. What does `resolveConfig` produce, how often does it run, and why does a config edit restart the server?
2. What are the three plugin buckets `sortUserPlugins` returns, and where do they slot into the built-in
   pipeline?
3. Which built-in plugin runs *last*, and why is that deliberate?
4. In v8, what transpiles your TS/JSX in dev — and what is esbuild still used for?
5. Contrast the evaluation strategy of `resolveId`/`load` with that of `transform`. Why the difference?

> If #3 or #5 is shaky, re-read §2.4 — the "short-circuit vs fold" distinction is the one idea from this
> chapter you must carry into the flagship. If #4 surprised you, that's the v8 architecture shift; note it
> for Chapters 5 and 6.

---

## 🔌 Connect to your past (mang / temlet)

In **mang** you've felt the pain of "which transform ran first?" — when a micro-app's CSS or env injection
landed in the wrong order and you couldn't tell why. Vite's answer is the `enforce` knob plus a *readable*
ordering in `plugins/index.ts:43`: you can literally point to the line where your plugin slots in. That's a
superpower for a shell that hosts many independently-authored apps — you control the transform order
centrally. For **temlet**, the plugin container is the abstraction that let you stop caring whether code is
running under Next's compiler or Vite's: a Rollup-compatible `transform` hook is a portable contract. The
v8 detail that oxc (Rust) now does the transpile is the same story you lived through with native bridges —
the hot path migrates to a faster language while the *interface* stays put. Knowing that, you can reason
about mang's build performance without rewriting a single plugin.

**Next:** [Chapter 3 — The Dev Server, Module Graph & Transform Pipeline ★ →](03-the-dev-server-and-module-graph.md)
