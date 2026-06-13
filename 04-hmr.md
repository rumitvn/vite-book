# Chapter 4 — HMR: Boundary Propagation & `import.meta.hot`

> **Goal:** Understand how a saved file becomes a hot update instead of a full reload. We trace the path
> from the file watcher through `handleHMRUpdate` → `updateModules` → `propagateUpdate` (the importer-walk
> that finds an *accepting boundary*), the WebSocket channel that carries the update, and the client-side
> `import.meta.hot` API that applies it. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 4.1 Why it matters

HMR is the feature you feel most and understand least. You save a file; the component updates with its
state intact; you didn't lose your scroll position or your half-filled form. When it works it's invisible;
when it fails (a full reload, a stale module) you have no idea why. The mechanism is a precise graph walk
over the module graph from Chapter 3, and once you can read it, "why did that edit reload the whole page?"
becomes a question with a *findable answer* rather than a shrug.

The whole thing rests on one idea: **an update propagates up the importer chain until it hits a module that
said "I can handle changes to my dependencies." That module is the boundary. If the walk reaches a module
with no importers and no acceptance, there's no boundary — and Vite falls back to a full reload.**

---

## 4.2 The trigger: a file changed

Vite watches your source files (chokidar). When one changes, the watcher calls `handleHMRUpdate`
(`packages/vite/src/node/server/hmr.ts:380`):

```ts
export async function handleHMRUpdate(
  type: 'create' | 'delete' | 'update',
  file: string,
  server: ViteDevServer,
): Promise<void>
```

It looks up which module node(s) that file produced (a file can map to several — recall `fileToModulesMap`
from §3.4), runs any plugin `handleHotUpdate`/`hotUpdate` hooks that might customize the set, and then hands
off to `updateModules` (`hmr.ts:642`) for the real work:

```ts
export function updateModules(
  environment: DevEnvironment,
  file: string,
  modules: EnvironmentModuleNode[],
  timestamp: number,
  // …
)
```

`updateModules` does three things: **invalidate** each changed module (clear its `transformResult` so the
next request re-transforms — §3.6), **compute boundaries** by calling `propagateUpdate` for each, and then
either send a list of `update` messages over the WebSocket or, if any module hit a dead end, send a single
`full-reload`.

---

## 4.3 `propagateUpdate`: the importer walk

This is the heart of HMR (`hmr.ts:768`). Given a changed node, walk *up* through its `importers` looking for
a boundary. Read it as a recursive search with four exit conditions:

```ts
function propagateUpdate(node, traversedModules, boundaries, currentChain): HasDeadEnd {
  // (a) the module accepts its own updates → it IS the boundary
  if (node.isSelfAccepting) { boundaries.push({ boundary: node, acceptedVia: node }); return false }

  // (b) no importers and doesn't accept → dead end → caller must full-reload
  if (!node.acceptedHmrExports && !node.importers.size) { return true }

  // (c) walk each importer
  for (const importer of node.importers) {
    if (importer.acceptedHmrDeps.has(node)) {        // importer accepts THIS dep → boundary
      boundaries.push({ boundary: importer, acceptedVia: node }); continue
    }
    // (d) otherwise recurse up; if any branch dead-ends, the whole update dead-ends
    if (propagateUpdate(importer, traversedModules, boundaries, …)) return true
  }
  return false
}
```

The four cases (paraphrased from the source — `hmr.ts:791`, `:816`, `:824`, `:847`):

| Case | Source line | Meaning | Result |
|------|-------------|---------|--------|
| (a) self-accepting | `hmr.ts:791` | the changed module called `import.meta.hot.accept()` | it's a boundary; stop |
| (b) no importers, no accept | `hmr.ts:816` | top of the chain, nobody handles it | **dead end → full reload** |
| (c) importer accepts this dep | `hmr.ts:824` | a parent called `accept(['./dep'], …)` | parent is a boundary; stop this branch |
| (d) keep climbing | `hmr.ts:847` | nobody here accepts; try their importers | recurse |

```text
   edit counter.ts
        │ propagateUpdate walks UP the importers
        ▼
   counter.ts ──importer──► main.ts ──importer──► (entry, no importers)
        │                      │                        │
   self-accept?            accepts './counter'?     no accept + no importers
     no                       maybe                      → DEAD END
        └─ climb ──────────────┘                         → full-reload
                if main.ts accepted ./counter → main.ts is the boundary,
                send { type:'update', path:/src/main.ts, acceptedPath:/src/counter.ts }
```

> 🧠 **Mental model:** HMR is a **search for a responsible adult**. The changed module asks "can I handle
> this myself?" (self-accept). If not, it asks each parent "do you accept changes to me?" If a parent does,
> *that* parent is the boundary and only it re-runs. If the search climbs all the way to a module with no
> importers and nobody accepted, there's no adult in the room — full reload. This is why a leaf component
> with `accept()` hot-swaps, but editing a shared util with no accept handlers reloads the page.

---

## 4.4 The channel and the client

When `updateModules` has its boundaries, it serializes them and pushes them down the **WebSocket** created
by `createWebSocketServer` (`packages/vite/src/node/server/ws.ts:118`). The message is structured — for a
hot update it's roughly `{ type: 'update', updates: [{ type: 'js-update', path, acceptedPath, timestamp }] }`;
for a dead end it's `{ type: 'full-reload' }`.

On the browser side, the client injected into your app (`packages/vite/src/client/client.ts`) runs an
`HMRClient` (`packages/vite/src/shared/hmr.ts:170`) that listens for these messages. When a `js-update`
arrives, it re-imports the `acceptedPath` module (with a fresh `?t=<timestamp>` so the browser fetches the
new version, not its cache — §3.5) and invokes the accept callback the module registered.

That registration is the `import.meta.hot` API, implemented by `HMRContext`
(`packages/vite/src/shared/hmr.ts:24`):

```ts
// in your module:
if (import.meta.hot) {
  import.meta.hot.accept((newModule) => {
    // newModule is the freshly-imported version — swap it in, keep state
  })
}
```

`accept()` with no deps sets `isSelfAccepting` (case a); `accept(['./dep'], cb)` adds to the importer's
`acceptedHmrDeps` (case c); `dispose()` lets you tear down side effects before the swap; `invalidate()` lets
a module give up and propagate the update further up. Every field on the module node from §3.4
(`isSelfAccepting`, `acceptedHmrDeps`, `acceptedHmrExports`) is set by exactly these client calls, recorded
back during `import-analysis` (§3.5).

> 💡 **Tip:** frameworks wire `import.meta.hot.accept` for you — `@vitejs/plugin-react` and Vue's plugin
> inject self-accepting glue into components, which is why *your* components hot-swap without you writing a
> single `accept` call. When you write a plain `.ts` util with no framework plugin, it has no accept handler
> — so editing it triggers case (d)→(b) and reloads. That asymmetry is not a bug; it's the boundary search.

---

## 4.5 Lab 4 — make the boundary visible

With `labs/vite-hello` running, you can *watch* the difference between a hot update and a full reload. Add
an explicit accept handler to one module and not another:

```ts
// src/counter.ts — add at the bottom:
if (import.meta.hot) {
  import.meta.hot.accept(() => console.log('[hmr] counter self-accepted'))
}
```

```bash
cd labs/vite-hello
DEBUG=vite:hmr pnpm dev
# 1) edit counter.ts (which now self-accepts) and save — watch the terminal + browser console
# 2) remove the accept block, edit counter.ts again — compare
```

> 🧪 **Record in `labs/lab4-hmr.md`:** the `vite:hmr` log and browser behavior for both cases. Expected:
> *with* the accept block, you see an `update` (the `[hmr] counter self-accepted` log fires, no reload —
> case a); *without* it, the walk climbs to a non-accepting top and you get a `full-reload` (case b). You've
> just made `propagateUpdate`'s boundary search observable.

---

## 4.6 Checkpoint

1. Name the three functions in the server-side HMR path, in order, and what each contributes.
2. State the four exit conditions of `propagateUpdate`. Which one causes a full reload?
3. What is an "accepting boundary," and what two module-node fields can mark one?
4. What does the server send over the WebSocket for a hot update vs a dead end?
5. Why do framework components hot-swap without you writing `import.meta.hot.accept`, while a plain util
   often forces a reload?

> If #2 is shaky, re-read §4.3 and the table — the four cases are the whole algorithm. If #5 is shaky,
> re-read §4.4's tip together with §3.5; the accept handlers are recorded during import-analysis, so the two
> chapters connect there.

---

## 🔌 Connect to your past (mang / temlet)

HMR is exactly the property **mang** needs and the one micro-frontend architectures historically botch: you
want to edit one micro-app and hot-swap *just that app*, not blow away the shell's state or the other apps'
mounted views. `propagateUpdate`'s boundary search is the mechanism that makes that possible — if each
micro-app's entry self-accepts (or your shell registers `accept(['./app-x'])`), an edit stops at that
boundary and the command-K shell never reloads. Knowing the algorithm, you can *design* your micro-app
contract so updates stay local: give each app a self-accepting entry and you've turned mang's HMR from "hope
it doesn't full-reload" into a property you control. For **temlet** under Tauri, the WebSocket channel runs
between the dev server and the webview — when HMR mysteriously full-reloads there, you now know to check
whether the edited module had a boundary above it, not to blame Tauri.

**Next:** [Chapter 5 — Dependency Pre-Bundling (the Optimizer) →](05-dependency-pre-bundling.md)
