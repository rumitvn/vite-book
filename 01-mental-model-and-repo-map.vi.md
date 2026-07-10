# Chapter 1 — Mental Model & Repo Map

> **Goal:** Dựng tấm bản đồ bạn sẽ dùng để định hướng suốt phần còn lại của cuốn sách — cái **dev-vs-build
> duality** làm nên bản sắc của Vite, layer model đi từ `vite` CLI xuống tới module graph, chỗ mỗi layer
> nằm trong `packages/vite/src/node/`, và một **end-to-end trace** thật của một browser request cho
> `/src/main.ts`. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 1.1 Vì sao quan trọng

Vite là hai chương trình đội chung một cái tên. Câu lệnh `vite` bạn chạy lúc development và `vite build` bạn
chạy để ra production dùng chung configuration, plugins, và một plugin-container abstraction — nhưng về bản
chất chúng là hai cỗ máy khác nhau. Dev server **không bao giờ bundle**; nó phục vụ native ESM chưa bundle và
transform module theo yêu cầu. Build thì **luôn luôn bundle**; nó giao mọi thứ cho Rolldown và cho ra các
chunk đã tối ưu. Gần như mọi bối rối về Vite ("sao chạy được ở dev mà lại vỡ khi build?") đều bắt nguồn từ
việc không tách bạch được hai cái này.

Chương này trao cho bạn cái two-machine mental model, rồi dẫn một request đi xuyên qua dev machine để bạn có
một cái xương sống cụ thể mà treo Chương 2–5 lên đó.

---

## 1.2 Cái dev-vs-build duality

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

Cả cái hay lẫn cái nguy hiểm đều nằm ở đường nối: plugin được viết một lần dựa trên một Rollup-compatible hook
interface, và Vite chạy chúng ở *cả hai* thế giới. Ở dev, hook fire từng module một khi browser hỏi tới; ở
build, chúng fire khi Rolldown bò qua graph. Người viết plugin phần lớn chẳng cần quan tâm là bên nào — đó
chính là mục đích — nhưng hai thế giới có timing khác nhau, và plugin container ở Chương 2 mới là thứ giữ cho
ảo giác đó đứng vững.

> 🧠 **Mental model:** "dev = một web server transform module một cách lazy; build = một bundler transform
> module một cách eager." Cùng plugin, ngược nhau về scheduling. Khi bạn thấm được đúng một dòng đó, phần lớn
> những hành vi bất ngờ của Vite thôi bất ngờ.

---

## 1.3 Layer model

Từ trên xuống dưới, dev request path gồm năm layer. Mỗi layer map tới một directory dưới
`packages/vite/src/node/`:

| Layer | Trách nhiệm | Nằm trong |
|-------|----------------|----------|
| **CLI** | parse argv, chọn dev/build/preview | `cli.ts` |
| **Config** | `InlineConfig` → `ResolvedConfig`, order plugins | `config.ts`, `plugins/index.ts` |
| **Server** | HTTP middleware, cái dev server object | `server/index.ts`, `server/middlewares/` |
| **Pipeline** | resolve → load → transform một module | `server/transformRequest.ts`, `server/pluginContainer.ts` |
| **Graph** | nhớ mọi module + các edge của nó, để cache & HMR | `server/moduleGraph.ts`, `server/hmr.ts` |

Một vòng dạo nhanh qua source tree để bạn biết mình đang ở đâu (`packages/vite/src/node/`):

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

> 📁 Toàn bộ cây `node/` cỡ khoảng **55k dòng**. Bạn sẽ không đọc hết đâu. Bạn sẽ đọc kỹ chừng 2,000 dòng —
> những dòng được cite trong cuốn sách này — và bấy nhiêu là đủ để suy luận ra phần còn lại.

---

## 1.4 End-to-end trace — một request cho `/src/main.ts`

Đây là xương sống. Browser, sau khi đã load `index.html`, gặp một `<script type="module" src="/src/main.ts">`
và phát ra `GET /src/main.ts`. Bám theo nó:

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

Hai điều đáng để ý ngay bây giờ, vì chúng còn quay lại nhiều lần:

- **Nó đệ quy.** Bước 8 nuôi lại bước 1. Một lần load trang không phải là một request; nó là một *cascade* các
  request, mỗi module một cái, browser kéo cái graph ra thành hình từng edge một. Module graph (bước 6) mới là
  thứ nhớ lại kết quả để request thứ hai cho cùng một module là một cache hit (bước 4) hoặc một 304 (bước 2).
- **Cái transform quan trọng nhất là `import-analysis`.** Đó là plugin rewrite các import ở bước 5 để bước 8
  có thể fire được. Không có nó, browser sẽ nghẹn ngay ở `import 'vue'` đúng y như trong §0.4. Nó là bản lề của
  dev server, và nó có riêng một phần đọc sâu ở Chương 3.

> 🧠 **Mental model:** hình dung dev server như một **lazy graph-builder**. Browser là con crawler; mỗi
> rewritten import là một edge nó chưa đi tới; `transformRequest` là hàm materialize một node theo yêu cầu rồi
> cache nó lại. Cái "graph" trong "module graph" được dựng bởi các fetch của *browser*, chứ không phải bởi Vite
> quét file của bạn từ trước. (Production làm ngược lại — Ch 6 — nơi Rolldown mới là kẻ crawl.)

---

## 1.5 Lab 1 — watch the cascade

Với `labs/vite-hello/` đang chạy (`pnpm dev` từ Ch 0), mở devtools → Network, filter về JS, rồi reload. Sau đó
sửa `src/main.ts` để thêm một import của một file local mới rồi save. Nhìn cái Network tab.

```bash
cd labs/vite-hello && pnpm dev
# browser: devtools → Network → JS, reload, then add an import and save
```

> 🧪 **Record in `labs/lab1-trace.md`:** danh sách có thứ tự các module URL được fetch ở lần load đầu, và cái gì
> đổi sau khi bạn thêm import. Expected: ở lần load đầu bạn thấy `main.ts`, các import của nó, và một request
> `/node_modules/.vite/deps/…` cho bất kỳ bare import nào; sau khi thêm một local import + save, bạn thấy đúng
> một module mới được fetch (cùng một HMR update qua WebSocket, chứ không phải full reload) — cái cascade nới
> dài ra đúng một node. Đó là bước 8 → bước 1, tận mắt.

---

## 1.6 Checkpoint

1. Phát biểu cái dev-vs-build duality trong một câu. Hai cỗ máy đó *dùng chung* những gì?
2. Kể tên năm layer của dev request path và directory mỗi cái nằm trong đó.
3. Trong trace §1.4, middleware nào có thể short-circuit bằng một 304, và cái nào thật sự transform?
4. Vì sao một lần load trang lại là một *cascade* các request chứ không phải một request duy nhất? Điều gì làm
   cho request thứ hai cho cùng một module trở nên rẻ?
5. Plugin nào rewrite các import, và không có nó thì cái gì sẽ vỡ?

> Nếu #1 còn mờ, đọc lại §1.2 — đó là khung cho cả cuốn sách. Nếu #4 còn mờ, đọc lại hai bullet "notice" của
> §1.4; cái recursion là ý tưởng quan trọng nhất trong chương này.

---

## 🔌 Connect to your past (mang / temlet)

Next.js cho bạn một cỗ máy với hai *mode* (dev và `next build`) nhưng giấu đường nối kỹ tới mức bạn không thể
suy luận về nó — khi một server component hành xử khác đi ở production, bạn chỉ đoán. Vite trao cho bạn cái
đường nối một cách tường minh: dev và build là những code path khác nhau nhìn thấy được (`server/` vs
`build.ts`) mà *dùng chung* config và plugin. Với **mang**, đây đúng là cái đòn bẩy bạn muốn: các micro-app của
bạn cần dev-server speed (lazy, per-module) và production leanness (bundled, split) từ *cùng một* source, và
giờ bạn thấy được chính xác chỗ hai thế giới đó rẽ nhánh và chỗ chúng đồng thuận. Với **temlet** dưới Tauri,
cái trace ở §1.4 *chính là* thứ chạy sau webview lúc dev — khi bạn debug một cold start chậm ở đó, bạn đang
debug đúng cái cascade này. Cứ để `labs/vite-hello` và app thật của bạn cạnh nhau; hình dạng là như nhau.

**Next:** [Chapter 2 — Config Resolution & the Plugin Container →](02-config-and-the-plugin-container.md)
