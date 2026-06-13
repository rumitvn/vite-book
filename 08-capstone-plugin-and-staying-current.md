# Chapter 8 — Capstone: Write a Plugin & Stay Current

> **Goal:** Put it together. Write a real Vite plugin with a **virtual module** — exercising `resolveId`,
> `load`, and `transform` from Chapter 2 and the dev pipeline from Chapter 3 — then learn to read a merged
> Vite PR unaided, and re-sync this book's citations after you re-pin to a newer tag. Grounded in
> `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 8.1 Why it matters

You've read the machine; now build something that plugs into it. A plugin is the proof that you understand
the plugin container (Ch 2) and the transform pipeline (Ch 3) — and the virtual-module pattern is the
single most useful plugin shape, the one behind `vite/client`, env injection, and a dozen ecosystem
plugins. Then two skills keep your knowledge from rotting: reading the source's *changes* (PRs), and
re-pinning the book when Vite moves — which it does fast on the v8 line.

---

## 8.2 The `Plugin` interface, one more time

Everything you'll write conforms to `Plugin` (`packages/vite/src/node/plugin.ts:101`), which extends
Rolldown's plugin type and adds Vite's hooks. The four you've already met carry almost all real plugins:

| Hook | Strategy (§2.4) | Job |
|------|-----------------|-----|
| `resolveId(id, importer)` | first-wins | claim a specifier, return an id (or `null`) |
| `load(id)` | first-wins | produce source for an id you claimed (or `null`) |
| `transform(code, id)` | fold | rewrite source you didn't necessarily claim |
| `configResolved(config)` | — | capture the `ResolvedConfig` (Ch 2) for later hooks |

Add `enforce: 'pre' | 'post'` to control where you slot into the pipeline (§2.3), and `applyToEnvironment`
to opt in/out per environment (§7.5).

---

## 8.3 Capstone plugin — a virtual module

A *virtual module* is a module that has no file on disk — your plugin invents both its id and its contents.
The convention (which you can verify against any built-in): a public id like `virtual:build-info`, resolved
to a `\0`-prefixed internal id so no other plugin or the filesystem touches it.

```ts
// labs/vite-hello/plugins/build-info.ts
import type { Plugin } from 'vite'

export function buildInfo(): Plugin {
  const VIRTUAL_ID = 'virtual:build-info'
  const RESOLVED_ID = '\0' + VIRTUAL_ID   // \0 = "this is mine, leave it alone"
  let mode = 'development'

  return {
    name: 'demo:build-info',

    configResolved(config) {           // Ch 2 — grab resolved config
      mode = config.command === 'build' ? 'production' : 'development'
    },

    resolveId(id) {                    // Ch 2 — first-wins: claim the id
      if (id === VIRTUAL_ID) return RESOLVED_ID
    },

    load(id) {                         // Ch 2 — produce its source
      if (id === RESOLVED_ID) {
        return `export const buildMode = ${JSON.stringify(mode)}
export const builtAt = ${JSON.stringify(new Date().toISOString())}`
      }
    },
  }
}
```

Wire it up and import the virtual module from your app:

```ts
// vite.config.ts
import { buildInfo } from './plugins/build-info'
export default { plugins: [buildInfo()] }

// src/main.ts
import { buildMode, builtAt } from 'virtual:build-info'
console.log(buildMode, builtAt)
```

Trace what happens against Chapter 3: the browser requests the rewritten URL for `virtual:build-info`;
`transformRequest` → `resolveId` returns your `\0`-id (so the filesystem fallback in `loadAndTransform`,
`transformRequest.ts:284`, is skipped); `load` returns your generated source; `import-analysis` (§3.5)
processes it like any other module and puts it in the graph. You've inserted a node into the dev server's
graph that corresponds to no file. That's the whole pattern.

> 💡 **Tip:** the `\0` (null byte) prefix is a Rollup/Rolldown convention meaning "internal id — don't
> resolve to a file, don't expose in sourcemaps." The transform middleware even has a placeholder swap for
> it (`server/middlewares/transform.ts` `unwrapId`), because a `\0` can't survive a URL. Use it for every
> virtual id.

---

## 8.4 Lab 8a — build the plugin, watch it resolve

```bash
cd labs/vite-hello
# add plugins/build-info.ts (above), wire it in vite.config.ts, import it in main.ts
DEBUG=vite:resolve,vite:load pnpm dev
# load the page, watch the terminal, then run: pnpm build
```

> 🧪 **Record in `labs/lab8-capstone.md`:** the `vite:resolve`/`vite:load` lines for `virtual:build-info`,
> and the `buildMode` your console logs in dev vs after `pnpm build && pnpm preview`. Expected: in dev,
> `buildMode === 'development'`; in a built+previewed bundle, `'production'` — proving your `configResolved`
> hook saw the command flip from §6.2, and that the same plugin ran in both the dev server and the Rolldown
> build. You've exercised Ch 2, 3, and 6 in fifteen lines.

---

## 8.5 Reading a real PR unaided

The final literacy test: open a merged Vite PR and understand it without help. A repeatable method:

```bash
# from the vite clone
gh pr list --repo vitejs/vite --state merged --limit 20
gh pr view <number> --repo vitejs/vite          # title, description, discussion
gh pr diff <number> --repo vitejs/vite          # the actual change
```

For each PR, answer four questions, mapping it back to this book:

1. **Which layer?** Server, plugin container, module graph, optimizer, build, environments? (Ch 1's map.)
2. **Which file(s)?** Do they match a chapter's citations? Open them in the clone.
3. **What invariant changed?** A new cache key, a new hook order, a new environment field?
4. **Could you have predicted the fix?** Given what you know, was the change "obvious in retrospect"?

> 🔎 Good first PRs to read are ones touching files you now know cold: `server/transformRequest.ts`,
> `plugins/importAnalysis.ts`, `server/hmr.ts`, or anything under `optimizer/`. You'll find the diffs
> readable because you've already read the surrounding code.

---

## 8.6 Staying current: re-pinning the book

Vite v8 moves fast, and Rolldown faster. When you re-pin, **line numbers drift** and APIs may shift. The
re-sync workflow:

```bash
# 1) pick the new stable vite-core tag (plain vX.Y.Z, not create-vite@* or plugin tags)
git ls-remote --tags --refs https://github.com/vitejs/vite \
  | awk '{print $2}' | sed 's#refs/tags/##' \
  | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -5

# 2) re-clone at the new tag, verify it's vite core
git clone --depth 1 --branch <newtag> https://github.com/vitejs/vite vite-new
node -e "console.log(require('./vite-new/packages/vite/package.json').version)"

# 3) re-verify each citation: do the line numbers still resolve to the named symbol?
sed -n '78p' vite-new/packages/vite/src/node/server/transformRequest.ts   # expect: transformRequest(
```

> ⚠️ **Watch for architectural drift, not just line drift.** Between pins, check three things specifically,
> because they're the v8 frontier: (a) is the bundler still Rolldown, and at what version (`packages/vite/package.json`)?
> (b) does the optimizer still scan with esbuild and bundle with Rolldown (§5.2)? (c) has `ssrLoadModule`
> finished migrating onto the module runner (§7.4)? If any of those moved, the affected chapter needs more
> than a line-number bump — re-read the relevant source.

> 🧪 **Record in `labs/lab8-capstone.md`:** the newest stable tag at the time you read this, and whether the
> three §8.6 invariants still hold. That note is your personal changelog against the book.

---

## 8.7 Checkpoint

1. Name the four plugin hooks you used in the capstone and the strategy (first-wins vs fold) of each.
2. Why does a virtual module resolve to a `\0`-prefixed id, and what would break without it?
3. Trace a request for `virtual:build-info` through `transformRequest` — which step is skipped, and why?
4. Give the four questions you ask when reading a Vite PR, and the Chapter-1 artifact you'd consult first.
5. List the three architectural invariants to re-check when re-pinning, and why each is on the v8 frontier.

> If #3 is shaky, re-read §8.3's trace alongside §3.3 — the virtual module is the cleanest possible exercise
> of the pipeline. You've finished the book; the next thing to read is the source itself.

---

## 🔌 Connect to your past (mang / temlet)

You came in able to *use* Vite; you leave able to *extend* and *reason about* it. For **mang**, the
virtual-module pattern is immediately practical: a `virtual:registered-apps` module that your plugin
generates from the micro-app registry means your command-K shell imports its app list from a module that
doesn't exist on disk — regenerated on change, hot-reloaded, type-safe. That's a cleaner architecture than a
generated file you have to keep in sync. For **temlet**, the PR-reading skill is what keeps the Tauri
frontend toolchain from becoming a black box again: when a Vite upgrade changes build output, you can read
the PR, map it to a chapter, and know whether your `dist/` will change. And the re-pin workflow is the habit
that keeps all of this true a year from now. The deepest takeaway is the one that generalizes past Vite:
*you can read any tool from its source if you know its layers, its hot path, and its seams* — which is
exactly what the last eight chapters gave you for this one.

---

*You've reached the end. Re-read anything shaky against the source, do the labs you skipped, and then go
read a PR. A RumitX publication · [rumitx.com](https://rumitx.com)*
