# Glossary & Source-File Index

Tra cứu nhanh các thuật ngữ nội bộ của Vite dùng trong cuốn sách này. Pinned tag `v8.0.16`
(commit `f94df87`). Mọi citation trỏ vào bản clone local ở `../vite/packages/vite/src/`.

## Core concepts

| Term | One-liner | Chapter |
|------|-----------|---------|
| **Native ESM dev server** | ở chế độ dev Vite không bao giờ bundle; chính module loader của trình duyệt kéo một chuỗi fetch từng module | 0, 1, 3 |
| **Bare specifier** | một import kiểu `'vue'` không có `/`, `./`, `../` — trình duyệt từ chối nó; đây là lý do Vite phải rewrite các import | 0, 3 |
| **Dev-vs-build duality** | `vite` = một server transform module một cách lười biếng; `vite build` = Rolldown bundle ngay lập tức; cùng một config + plugins | 1, 6 |
| **`InlineConfig` → `ResolvedConfig`** | config thưa của user được normalize đúng một lần thành object dày, đã frozen mà mọi tầng đều đọc | 0, 2 |
| **The seam** | phần đầu là plugin-container dùng chung, so với phần sau dev/build tách nhánh; nguồn gốc của chuyện "chạy được ở dev, hỏng ở build" | 1, 6 |
| **The cascade** | một lần load trang là rất nhiều request — mỗi import được rewrite lại kích hoạt `GET` tiếp theo; cả graph do trình duyệt dựng nên | 1, 3 |
| **oxc** | toolchain viết bằng Rust lo phần transpile TS/JSX ở dev (v8 đã thay plugin transform của esbuild) | 2, 5 |
| **Rolldown** | bundler viết bằng Rust, tương thích Rollup, dùng cho pre-bundling ở dev và cho production build (v8) | 5, 6 |

## Config & the plugin container

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`resolveConfig`** | bộ normalize chạy một lần mỗi process: `InlineConfig` → `ResolvedConfig`; sắp thứ tự plugins, resolve paths/env | 2 |
| **`sortUserPlugins`** | chia plugin của user thành `[pre, normal, post]` dựa theo field `enforce` | 2 |
| **`resolvePlugins`** | đan các nhóm plugin của user vào đám built-in đã sắp thứ tự; `import-analysis` nằm cuối | 2 |
| **Plugin container** | phần Vite mô phỏng lại hook driver của Rollup, ở v8 thì tách riêng theo từng environment | 2 |
| **`resolveId` / `load`** | hook short-circuit: plugin đầu tiên trả về non-null là thắng | 2, 3 |
| **`transform`** | một fold hook: mọi plugin đều chạy, plugin sau thấy output của plugin trước; sourcemaps ghép lại với nhau | 2, 3 |
| **`enforce: 'pre' \| 'post'`** | núm chỉnh thứ tự duy nhất: pre chạy trước khi resolve, post chạy ngay trước `import-analysis` | 2 |

## The dev server (the flagship)

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`transformRequest`** | hàm mà cả dev server xoay quanh: URL → `{ code, map, etag, deps }` | 3 |
| **`doTransform` / `loadAndTransform`** | check cache + resolve, rồi load (fallback về fs) + transform theo chuỗi | 3 |
| **`EnvironmentModuleGraph`** | cache theo từng environment (các map url/id/etag) + dependency graph; thứ mà HMR đi dọc theo | 3, 4, 7 |
| **`EnvironmentModuleNode`** | một module: url/id/file, các cạnh `importers`/`importedModules`, `transformResult`, cờ HMR | 3, 4 |
| **`import-analysis`** | plugin cuối cùng; rewrite mỗi import thành một URL fetch được và ghi lại các cạnh của graph | 3 |
| **`?v=<hash>` / `?t=<timestamp>`** | cache key của dep (bất biến) / cache-bust HMR cho app-module | 3, 5 |
| **Three caches** | dedupe các request đang bay → HTTP 304 (etag) → `transformResult` trong bộ nhớ | 3 |
| **Soft vs hard invalidation** | soft = chỉ refresh lại timestamp của import; hard = xoá result và transform lại | 3, 4 |

## HMR

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`handleHMRUpdate`** | cửa vào từ watcher: file đổi → những module node nào → `updateModules` | 4 |
| **`updateModules`** | invalidate, tính các boundary, rồi gửi các `update` hoặc một `full-reload` | 4 |
| **`propagateUpdate`** | vòng đi ngược theo importer để tìm một boundary chịu accept | 4 |
| **Accepting boundary** | một module tự xử lý update của chính nó (`isSelfAccepting`) hoặc của một dep (`acceptedHmrDeps`) | 4 |
| **Dead end → full reload** | vòng đi chạm tới một module không có importer nào và cũng không ai accept | 4 |
| **`import.meta.hot`** | API phía client (`HMRContext`): `accept` / `dispose` / `invalidate` | 4 |

## Dependency pre-bundling

| Term | One-liner | Chapter |
|------|-----------|---------|
| **The optimizer** | bundle `node_modules` của bạn ra `.vite/deps/`; thứ duy nhất Vite bundle ở dev | 5 |
| **Scan (esbuild)** | `scanImports` bò qua source để phát hiện các bare dep (ở v8 vẫn là esbuild) | 5 |
| **Bundle (Rolldown)** | các dep tìm được sẽ do Rolldown bundle, không phải esbuild — dù comment còn cũ | 5 |
| **`_metadata.json` / `getDepHash`** | vân tay nội dung của lockfile + config; check tính hợp lệ của cache và là key `?v=` | 5 |
| **Mid-session discovery** | một dep bị bỏ sót được tìm ra giữa lúc dev sẽ re-bundle và kích hoạt một full reload | 5 |

## Build & environments

| Term | One-liner | Chapter |
|------|-----------|---------|
| **`build()`** | `vite build`: re-resolve config cho production, chạy Rolldown theo từng environment | 6 |
| **`index.html` as entry** | input mặc định của Rolldown cho một app; file HTML là gốc của graph | 6 |
| **`rollupOptions`** | field config giữ nguyên cái tên thời Rollup dù giờ Rolldown mới là bên tiêu thụ nó | 6 |
| **Manifest** | `manifest.json` ánh xạ file source sang output đã hash; bản build tương đương với cú rewrite ở dev | 6 |
| **`ssrTransform`** | rewrite các import thành *lời gọi function* ở runtime (khác với URL của `import-analysis`) | 7 |
| **Module runner** | chạy các module dạng ssr trong một scope server với cache riêng; HMR phía server | 7 |
| **`DevEnvironment`** | cỗ máy dev cho từng target: graph riêng, plugin container, optimizer, hot channel | 3, 7 |
| **Environment API** | client/ssr chỉ là các environment có tên; `transformRequest(env, url)` là một hàm thuần của cả hai | 7 |

## Mechanism / from-the-source habits

| Term | One-liner | Chapter |
|------|-----------|---------|
| **Virtual module** | một module không có file; plugin `resolveId` giành lấy một id có tiền tố `\0` còn `load` tự bịa ra source cho nó | 8 |
| **`\0` prefix** | "id nội bộ — đừng đọc từ disk, đừng lộ ra sourcemap" (quy ước của Rollup/Rolldown) | 8 |
| **Re-pin / re-sync** | clone lại ở một tag mới, verify lại các citation, kiểm ba invariant của v8-frontier | 8 |
| **Comment drift** | khi comment và các import nói ngược nhau (ví dụ ghi "esbuild" ở chỗ Rolldown chạy), hãy tin các import | 5, 8 |

---

## Key files (source index)

Những symbol mà cuốn sách này dựa vào, ánh xạ tới `../vite/packages/vite/src/` ở `v8.0.16` (`f94df87`).
Verify lại bằng `sed -n "<line>p" <file>` sau khi re-pin (Chapter 8).

| Symbol | File:line | Role |
|--------|-----------|------|
| `resolveConfig` | `node/config.ts:1379` | normalize `InlineConfig` → `ResolvedConfig` |
| `sortUserPlugins` | `node/config.ts:2220` | chia plugin của user thành pre/normal/post |
| `resolvePlugins` | `node/plugins/index.ts:43` | danh sách plugin built-in + user đã sắp thứ tự |
| `importAnalysisPlugin` | `node/plugins/index.ts:156` (def at `plugins/importAnalysis.ts:225`) | cú rewrite import — được thêm vào cuối cùng |
| `createEnvironmentPluginContainer` | `node/server/pluginContainer.ts:150` | dựng một plugin container cho từng environment |
| `EnvironmentPluginContainer` | `node/server/pluginContainer.ts:175` | class của container |
| `.resolveId` / `.load` / `.transform` | `pluginContainer.ts:352` / `:478` / `:529` | ba hook driver |
| `createServer` / `_createServer` | `node/server/index.ts:470` / `:476` | factory của dev server |
| `cachedTransformMiddleware` | `node/server/index.ts:960` | etag → 304 trước khi transform |
| `transformMiddleware` | `node/server/index.ts:1001` (def at `server/middlewares/transform.ts:112`) | middleware transform trung tâm |
| `transformRequest` | `node/server/transformRequest.ts:78` | URL → `TransformResult` |
| `doTransform` | `node/server/transformRequest.ts:150` | check cache + resolve |
| `loadAndTransform` | `node/server/transformRequest.ts:237` | load (fallback về fs) + transform theo chuỗi |
| `getCachedTransformResult` | `node/server/transformRequest.ts:209` | hit cache trong bộ nhớ |
| `handleModuleSoftInvalidation` | `node/server/transformRequest.ts:453` | tái dùng code, bump timestamp `?t=` |
| `EnvironmentModuleNode` | `node/server/moduleGraph.ts:14` | một module + các cạnh + cache của nó |
| `EnvironmentModuleGraph` | `node/server/moduleGraph.ts:90` | graph theo từng environment |
| `.getModuleByUrl` / `.invalidateModule` / `.updateModuleInfo` | `moduleGraph.ts:123` / `:166` / `:252` | tra cứu / xoá / nối các cạnh |
| `.ensureEntryFromUrl` | `node/server/moduleGraph.ts:333` | tạo lười một node cho một URL |
| `ModuleGraph` (back-compat facade) | `node/server/mixedModuleGraph.ts:248` | view gộp chung xuyên environment |
| `importAnalysisPlugin` / transform hook | `node/plugins/importAnalysis.ts:225` / `:264` | rewrite các import, chèn HMR |
| `handleHMRUpdate` | `node/server/hmr.ts:380` | cửa vào từ watcher |
| `updateModules` | `node/server/hmr.ts:642` | invalidate + boundary + báo tin |
| `propagateUpdate` | `node/server/hmr.ts:768` | vòng đi ngược importer tìm boundary |
| `createWebSocketServer` | `node/server/ws.ts:118` | kênh HMR |
| `HMRContext` / `HMRClient` | `shared/hmr.ts:24` / `:170` | `import.meta.hot` / phía client |
| `optimizeDeps` | `node/optimizer/index.ts:283` | cửa vào pre-bundle |
| `runOptimizeDeps` | `node/optimizer/index.ts:511` | runner tối ưu chạy lười |
| `discoverProjectDependencies` | `node/optimizer/index.ts:451` | bọc quanh phần scan |
| `scanImports` | `node/optimizer/scan.ts:113` | dep scan bằng esbuild |
| `getDepHash` | `node/optimizer/index.ts:1344` | vân tay lockfile+config |
| `build` | `node/build.ts:551` | cửa vào `vite build` |
| `resolveRolldownOptions` | `node/build.ts:576` | lắp các option cho Rolldown (`index.html` là entry) |
| `rolldown(...)` | `node/build.ts:874` | chạy bundler |
| `DevEnvironment` | `node/server/environment.ts:54` | cỗ máy dev cho từng target |
| `BaseEnvironment` | `node/baseEnvironment.ts:104` | base dùng chung cho dev+build |
| `createServerModuleRunner` | `node/ssr/runtime/serverModuleRunner.ts:143` | module runner cho SSR |
| `ssrTransform` | `node/ssr/ssrTransform.ts:33` | rewrite các import thành lời gọi runner |
| `Plugin` interface | `node/plugin.ts:101` | kiểu plugin của Vite (mở rộng từ Rolldown) |

---

*A RumitX publication · [rumitx.com](https://rumitx.com)*
