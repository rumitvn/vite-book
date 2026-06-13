# Chapter 7 — SSR, the Module Runner & the Environment API

> **Goal:** Understand how the same module pipeline runs your code *on the server*, and the v8
> generalization that makes it first-class. We read `ssrTransform` (the form modules take to run outside a
> browser), the **module runner** that executes them, and the **Environment API** — the reframing of
> "client vs SSR" into named, self-contained environments, each with its own module graph, plugin
> container, and optimizer. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 7.1 Why it matters

Server-side rendering looks like a totally different feature — but in Vite it's *the same dev pipeline
pointed at a different runtime*. Your `App.tsx` still goes through `resolveId → load → transform`; it just
gets a final transform that makes it runnable in Node instead of a browser, and it's executed by a runner
instead of fetched by `<script>`. Seeing SSR as "the dev server, minus the browser" is the unlock — and it's
exactly the mental model the Environment API codifies, by saying: there is no privileged "client"; there are
just *environments*, and client and server are two of them.

This is the most forward-looking chapter. The Environment API (new in the v6→v8 line) is how Vite expects to
serve React Server Components, edge runtimes, and Cloudflare Workers — each as its own environment with its
own graph. It's also the cleanest expression of the web→native generalization you've lived through.

---

## 7.2 The problem: code that runs without a browser

In the browser, a transformed module is ESM the runtime fetches and evaluates. On the server you want to
*import* your modules into a Node process, render to HTML, and — crucially — pick up code changes without
restarting the process. Two needs follow:

1. **A runnable form.** The module's imports must be intercepted so the runner can resolve them against
   Vite's graph (and apply HMR), rather than letting Node's own loader handle them.
2. **An executor with a cache.** Something that takes that form, evaluates it in a server context, caches
   the module instances, and re-evaluates on change.

Vite calls these `ssrTransform` and the **module runner**.

---

## 7.3 `ssrTransform`: the runnable form

When an environment's `config.dev.moduleRunnerTransform` is set, `loadAndTransform` routes its output
through `ssrTransform` (you saw this branch in the flagship — `transformRequest.ts:424`). The function
itself is `ssrTransform` (`packages/vite/src/node/ssr/ssrTransform.ts:33`):

```ts
export async function ssrTransform(
  code: string,
  inMap: SourceMap | { mappings: '' } | null,
  url: string,
  originalCode: string,
  // …
)
```

It rewrites ESM `import`/`export` syntax into calls against an injected runtime — roughly, `import { x }
from 'y'` becomes a `__vite_ssr_import__('y')` call, and exports become assignments to
`__vite_ssr_exports__`. The result is code that *doesn't* rely on the host's native ESM loader: every import
is a function call the runner controls. That control is what lets the runner resolve through Vite's plugin
pipeline and invalidate modules for HMR.

> 🧠 **Mental model:** `import-analysis` (§3.5) rewrites imports into *URLs* for the browser to fetch;
> `ssrTransform` rewrites imports into *function calls* for the runner to resolve. Same goal — "intercept
> the imports" — two targets. The browser is a fetch-driven runner; the module runner is a call-driven one.

---

## 7.4 The module runner: executing on the server

The runner is created by `createServerModuleRunner`
(`packages/vite/src/node/ssr/runtime/serverModuleRunner.ts:143`):

```ts
export function createServerModuleRunner(
  environment: DevEnvironment,
  options: ServerModuleRunnerOptions = {},
): ModuleRunner
```

Hand it an entry, and it asks the environment's `transformRequest` for the transformed (ssr-form) code,
evaluates it in a controlled scope where `__vite_ssr_import__` resolves each dependency back through the
runner (recursively transforming and caching them), and returns the module's exports. Because it owns the
module cache, an HMR invalidation (Ch 4) simply drops a module from that cache, so the next access
re-evaluates the fresh version — server-side hot reload without a process restart.

> 💡 **Tip:** the older `ssrLoadModule` API you may have seen in tutorials is being re-expressed on top of
> this runner — the comment on the module node fields (`moduleGraph.ts:38`) literally says the legacy
> `ssrModule`/`ssrError` fields "are no longer needed… once `ssrLoadModule` is re-implemented on top of the
> new APIs, we can delete these." You're reading the codebase mid-migration; the module runner is the
> future, `ssrLoadModule` the past.

---

## 7.5 The Environment API: there is no "client," only environments

Here's the v8 reframing. Everything in Chapters 3–5 — the module graph, the plugin container, the deps
optimizer, the HMR channel — was attached not to "the server" but to a **`DevEnvironment`**
(`packages/vite/src/node/server/environment.ts:54`):

```ts
export class DevEnvironment extends BaseEnvironment {
  moduleGraph: EnvironmentModuleGraph        // its own graph
  depsOptimizer?: DepsOptimizer              // its own optimizer
  get pluginContainer(): EnvironmentPluginContainer<DevEnvironment>  // its own container
  hot: NormalizedHotChannel                  // its own HMR channel
  _pendingRequests: Map<…>                    // its own in-flight dedupe
}
```

That's why the flagship's `transformRequest(environment, url)` took an *environment* as its first argument
(§3.2): every piece of dev machinery is per-environment. The dev server holds a map of them
(`server.environments`), seeded with `client` and `ssr`, but you can define more in
`config.environments`. Each is a fully independent dev-server-for-one-target: its own module graph, its own
pre-bundled deps, its own plugin pipeline (plugins opt in/out per environment via `applyToEnvironment` —
recall `import-analysis` does exactly this at `importAnalysis.ts:260`).

```text
        ┌──────────────── ViteDevServer ────────────────┐
        │  environments: {                                │
        │    client: DevEnvironment ── moduleGraph        │
        │              ├── pluginContainer (browser-aimed)│
        │              ├── depsOptimizer                  │
        │              └── hot (WebSocket → browser)      │
        │    ssr:    DevEnvironment ── moduleGraph        │
        │              ├── pluginContainer (server-aimed) │
        │              ├── depsOptimizer                  │
        │              └── hot (channel → module runner)  │
        │    (edge? rsc? workerd? — add your own)         │
        │  }                                              │
        └─────────────────────────────────────────────────┘
   transformRequest(env, url) runs against ONE of these. Same code, many worlds.
```

The shared base is `BaseEnvironment` (`packages/vite/src/node/baseEnvironment.ts:104`), which holds the
config and resolved plugins common to dev and build — so the *build* (Ch 6) is environment-aware too, which
is why `vite build` can emit a client bundle and an SSR bundle from one command.

> 🧠 **Mental model:** the Environment API is "the dev server, but parameterized over the runtime." The old
> world had one privileged client pipeline and SSR bolted on the side. The new world says every target is
> just a `DevEnvironment` with its own graph and container, and `transformRequest` is a pure function of
> `(environment, url)`. This is the same generalization you made going web→native: stop treating one host as
> the default and the rest as exceptions; make the host a parameter.

---

## 7.6 Lab 7 — see two environments

You can observe the per-environment split without writing an SSR app. Enable debug and look at the optimizer
and graph being maintained separately for client and ssr. With a Vite SSR example (or
`pnpm create vite` + an SSR template), or by adding `environments` to `labs/vite-hello`:

```bash
cd labs/vite-hello
DEBUG=vite:deps pnpm dev
# observe that the optimizer logs an environment name (client) for its work;
# in an SSR setup you'll see a second environment (ssr) with its own deps dir:
ls node_modules/.vite          # deps_<environment> directories appear per environment
```

> 🧪 **Record in `labs/lab7-environments.md`:** the environment name(s) in the `vite:deps` output and any
> per-environment directories under `node_modules/.vite/`. Expected: at least a client environment with its
> own optimized-deps cache; in an SSR project, a distinct ssr environment alongside it — two module graphs,
> two optimizer caches, one server. That's §7.5's diagram on disk.

---

## 7.7 Checkpoint

1. In one sentence, how is SSR "the same dev pipeline" as the browser path? Where does it diverge?
2. Contrast what `import-analysis` and `ssrTransform` each do to an `import`. Why the different targets?
3. What does the module runner own that lets it hot-reload server code without a process restart?
4. Name four pieces of dev machinery that hang off a `DevEnvironment` rather than off "the server."
5. Why did the flagship's `transformRequest` take an `environment` as its first parameter? What does that
   tell you about Vite's architecture?

> If #2 is shaky, re-read §7.3 alongside §3.5 — the two rewrites are the same idea aimed at two runtimes. If
> #4/#5 are shaky, re-read §7.5; the Environment API is the lens that makes the whole book's machinery
> "obviously" per-target in retrospect.

---

## 🔌 Connect to your past (mang / temlet)

The Environment API is the most direct echo of your own work in this whole book. Going from Next.js to Tauri
in **temlet**, you stopped treating "the Node server" as the privileged runtime and started treating the
*host* — browser, webview, native shell — as a parameter. That's precisely the move Vite made: `client` and
`ssr` are no longer special, they're two `DevEnvironment`s, and you can add a third for an edge runtime or a
native bridge. For **mang**, this is the architecture you'd reach for if micro-apps ever need to run in
different contexts — a main-thread environment, a worker environment, a server-rendered environment — each
with its own module graph and optimizer cache, all from one dev server. And the module runner is the
server-side analogue of mang's app loader: a thing that takes transformed code, executes it in a controlled
scope, caches the instance, and swaps it on change. You've built that pattern by hand; here it is in the
source, generalized.

**Next:** [Chapter 8 — Capstone: Write a Plugin & Stay Current →](08-capstone-plugin-and-staying-current.md)
