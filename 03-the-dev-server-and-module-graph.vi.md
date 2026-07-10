# Chapter 3 — The Dev Server, Module Graph & Transform Pipeline ★

> **Goal:** Hiểu cho được abstraction trung tâm của Vite: **serve mọi module theo yêu cầu, ngay lúc cần**. Ta
> mổ xẻ `transformRequest` — cái function mà cả dev server xoay quanh — rồi tới `EnvironmentModuleGraph` lo
> việc cache và nối các module lại với nhau, rồi plugin `import-analysis` viết lại các import để cái cascade
> của browser chạy tiếp được, và cuối cùng là bộ máy cache + invalidation khiến request thứ hai gần như miễn phí.
> Bốn case study, đi từ đơn giản nhất tới tinh tế nhất. Neo vào `vitejs/vite` tại **`v8.0.16`** (`f94df87`).
>
> Đây là chương flagship. Cứ thong thả; đọc kỹ từng file được trích dẫn.

---

## 3.1 Vì sao quan trọng

Vòng lặp nóng của một bundler chạy ở build time, đúng một lần. Dev server của Vite không có bước build — nên
vòng lặp nóng của nó chạy **mỗi module một lần, mỗi request một lần, live, ngay trong lúc bạn ngồi đợi**. Mọi
`.ts` mà browser hỏi tới đều đi qua đúng một function, `transformRequest`, và cái function đó tốt nhất là phải
nhanh, đúng, và cache được. Hiểu nó là hiểu luôn cả ý tưởng "unbundled dev" mà Vite khai phá, và gần như mọi
công cụ hiện đại (kể cả Turbopack của Next) sau này đều đuổi theo: biến "compile cả thế giới từ trước" thành
"compile một module đúng lúc có người thật sự hỏi tới nó."

Mọi thứ trong Chương 4 (HMR) và Chương 5 (pre-bundling) đều phục vụ cho bộ máy của *chính* chương này. Module
graph dựng ở đây là cái mà HMR đi dọc theo; các dep URL được viết lại ở đây là cái mà optimizer điền vào.

---

## 3.2 Bản hợp đồng: `transformRequest(environment, url)`

Bóc hết middleware đi thì dev server chỉ còn lại một lời hứa: đưa tôi một URL, tôi trả lại code chạy được. Lời
hứa đó là `transformRequest` (`packages/vite/src/node/server/transformRequest.ts:78`):

```ts
export function transformRequest(
  environment: DevEnvironment,
  url: string,
  options: TransformOptionsInternal,
): Promise<TransformResult | null>
```

Một `TransformResult` (`transformRequest.ts:48`) chỉ đơn giản là `{ code, map, etag, deps }` — source đã viết
lại, sourcemap của nó, một etag để cache, và danh sách các module mà nó import. Đó là đơn vị mà dev server đem
ra trao đổi.

```text
        ┌──────────────────────────────────────────────────────┐
   URL  │  transformRequest(env, url)                            │  → { code, map, etag, deps }
        │    ├─ pending-request dedupe         (case study 4)    │
        │    ├─ doTransform                                       │
        │    │    ├─ moduleGraph cache check   (case study 2,4)  │
        │    │    ├─ pluginContainer.resolveId (case study 1)    │
        │    │    └─ loadAndTransform                             │
        │    │         ├─ pluginContainer.load   (case study 1)  │
        │    │         ├─ pluginContainer.transform              │
        │    │         │     └─ import-analysis  (case study 3)  │
        │    │         └─ updateModuleTransformResult (cs 2,4)   │
        └──────────────────────────────────────────────────────┘
```

Đọc từng cái một — bốn case study.

---

## 3.3 Case study 1 — pipeline resolve → load → transform

Đây là xương sống. `transformRequest` uỷ thác cho `doTransform`
(`transformRequest.ts:150`), và nó làm ba việc theo thứ tự: kiểm tra cache (case study 4), resolve URL thành
một id, rồi gọi `loadAndTransform` (`transformRequest.ts:237`).

**Resolve.** Trước khi một module được load, URL của nó (`/src/main.ts`) phải trở thành một id thật (một
đường dẫn file tuyệt đối, hoặc một virtual id). `doTransform` hỏi plugin container (`transformRequest.ts:172`):

```ts
const resolved = module
  ? undefined
  : ((await pluginContainer.resolveId(url, undefined)) ?? undefined)
const id = module?.id ?? resolved?.id ?? url
```

Nếu module đã có sẵn trong graph, id của nó đã biết và bước resolution được bỏ qua — còn không thì `resolveId`
của container (Ch 2) chạy lần lượt các plugin alias và oxc-resolve cho tới khi một plugin trả về được id.

**Load.** `loadAndTransform` gọi `pluginContainer.load(id)` (`transformRequest.ts:269`). Phần lớn module của
app không được `load` của plugin nào nhận, nên kết quả là `null` — và Vite quay về đọc thẳng file ngay trên
disk (`transformRequest.ts:284`):

```ts
const loadResult = await pluginContainer.load(id)
if (loadResult == null) {
  // …no plugin claimed it — read the file from the filesystem
  code = await fsp.readFile(file, 'utf-8')
}
```

> 💡 **Tip:** cái fallback này là lý do bạn gần như không bao giờ phải viết một `load` hook cho file thường —
> filesystem *chính là* loader mặc định. Bạn chỉ viết `load` cho những thứ không phải file: virtual module,
> code sinh động, các import `?raw` (Ch 8).

**Transform.** Rồi tới chuỗi transform (`transformRequest.ts:358`):

```ts
const transformResult = await pluginContainer.transform(code, id, { inMap: map, moduleType })
```

`transform` của mọi plugin chạy lần lượt (cái fold từ §2.4), TS/JSX được oxc transpile, CSS được xử lý, và —
chạy sau cùng — `import-analysis` viết lại các import (case study 3). Nếu
`config.dev.moduleRunnerTransform` được bật (đường SSR/Environment, Ch 7), kết quả còn được đẩy tiếp qua
`ssrTransform` (`transformRequest.ts:424`); nếu không thì code được trả về kèm một weak etag
(`transformRequest.ts:435`).

> 🧠 **Mental model:** `resolveId → load → transform` là "nó ở đâu? → text của nó là gì? → viết lại cái text
> đó." Resolve và load là *short-circuit* (plugin đầu tiên thắng); transform là một *fold* (ai cũng chạy).
> Đây đúng là cái pipeline mà Rollup chạy lúc build — Vite chỉ khác ở chỗ chạy nó mỗi lần một module, theo yêu
> cầu. Chính lựa chọn thiết kế đó *là* Vite.

---

## 3.4 Case study 2 — module graph

Một dev server mà transform lại mọi module ở mỗi request thì không xài nổi. `EnvironmentModuleGraph`
(`packages/vite/src/node/server/moduleGraph.ts:90`) là bộ nhớ ngăn chuyện đó xảy ra. Nó là bốn cái map trỏ lên
cùng một tập node object:

```ts
export class EnvironmentModuleGraph {
  urlToModuleMap:  Map<string, EnvironmentModuleNode>   // /src/main.ts        → node
  idToModuleMap:   Map<string, EnvironmentModuleNode>   // /abs/src/main.ts    → node
  etagToModuleMap: Map<string, EnvironmentModuleNode>   // etag                → node
  fileToModulesMap: Map<string, Set<EnvironmentModuleNode>> // one file, many queries
}
```

Bản thân node (`EnvironmentModuleNode`, `moduleGraph.ts:14`) mang theo mọi thứ mà HMR và caching cần:

```ts
export class EnvironmentModuleNode {
  url: string
  id: string | null
  file: string | null
  importers:       Set<EnvironmentModuleNode>   // who imports me
  importedModules: Set<EnvironmentModuleNode>   // who I import
  acceptedHmrDeps: Set<EnvironmentModuleNode>   // (Ch 4)
  isSelfAccepting?: boolean                     // (Ch 4)
  transformResult: TransformResult | null       // ← the cache (case study 4)
  lastHMRTimestamp: number
  lastInvalidationTimestamp: number
  invalidationState: TransformResult | 'HARD_INVALIDATED' | undefined
}
```

Hai cái `Set` — `importers` và `importedModules` — chính là các **cạnh** (edge). Chúng biến cái graph thành
graph, và được `updateModuleInfo` (`moduleGraph.ts:252`) duy trì, gọi từ `import-analysis` ngay khi nó biết
một module import những gì (case study 3). Một node vào graph một cách lazy qua `ensureEntryFromUrl`
(`moduleGraph.ts:333`), đó là cách một URL chưa từng thấy bao giờ được tạo node và resolve ngay lần đầu chạm mặt.

```text
        importers (who depends on me)        importedModules (who I depend on)
              ╲                                      ╱
        ┌──────╲──────────── main.ts node ─────────╱──────┐
        │  url: /src/main.ts                                │
        │  id:  /abs/src/main.ts                            │
        │  transformResult: { code, etag } ← cache          │
        │  isSelfAccepting / acceptedHmrDeps ← HMR (Ch 4)   │
        └───────────────────────────────────────────────────┘
   counter.ts ─importers→ main.ts ─importedModules→ counter.ts, style.css
```

> 🧠 **Mental model:** module graph là **một cache key theo ba đường (url, id, etag) cộng với một dependency
> graph**. Nửa cache khiến request lặp lại rẻ; nửa graph khiến HMR làm được. Cùng một tập node object, hai nhiệm
> vụ. Khi bạn gặp một perf bug hay một stale-module bug trong dev, đây chính là data structure bạn phải soi.

Method `getModuleByUrl` (`moduleGraph.ts:123`) là cái lookup mà `doTransform` dùng để tìm một node đã cache;
`invalidateModule` (`moduleGraph.ts:166`) là cách HMR (Ch 4) xoá `transformResult` của một node để request kế
tiếp transform lại nó. Một facade `ModuleGraph` tương thích ngược (`server/mixedModuleGraph.ts:248`) trình bày
một góc nhìn gộp qua các environment cho các plugin cũ — nhưng cái graph theo-environment ở trên mới là cái thật.

---

## 3.5 Case study 3 — `import-analysis` ★ (cú rewrite khiến mọi thứ chạy được)

Đây là plugin làm cho Vite xứng đáng có dev server. Nhớ lại §0.4: browser từ chối `import 'vue'`.
`import-analysis` (`packages/vite/src/node/plugins/importAnalysis.ts:225`) là cái biến mỗi import phạm luật đó
thành một URL mà browser fetch được — và nó chạy **sau cùng** trong pipeline (§2.3) nên nó thấy được JS đã
transpile trọn vẹn.

`transform` hook của nó (`importAnalysis.ts:264`) làm bốn việc:

**1. Parse các import.** Dùng `es-module-lexer` — một WASM tokenizer nhỏ, nhanh, không phải AST đầy đủ
(`importAnalysis.ts:280`):

```ts
await init
;[imports, exports] = parseImports(source)
```

**2. Tra importer trong graph** (`importAnalysis.ts:294`). Vì import-analysis chạy ngay trong lúc transform
của chính importer, node của nó đã tồn tại rồi — `getModuleById(importer)` trả về nó. Đây chính là cái node mà
ta sắp đi điền các cạnh cho.

**3. Viết lại từng specifier** qua `normalizeUrl` bên trong (`importAnalysis.ts:337`). Với mỗi import:
   - một specifier **bare** (`'vue'`) được resolve qua container; nếu nó là một pre-bundled dep thì nó trở
     thành `/node_modules/.vite/deps/vue.js?v=<hash>` (Ch 5 dựng ra file đó);
   - một specifier **relative** (`'./counter'`) trở thành một URL tuyệt đối, đã được serve (`/src/counter.ts`),
     thường kèm thêm một query `?t=<timestamp>` sau một HMR update để browser đi vòng qua cache của chính nó;
   - cú rewrite được áp bằng `MagicString` nên sourcemap vẫn sống.

**4. Nối graph và tiêm HMR.** Một khi biết được các import đã resolve, nó gọi
`moduleGraph.updateModuleInfo(importerModule, …)` (`importAnalysis.ts:307`) để ghi lại các cạnh
`importedModules`/`importers` từ case study 2, và — nếu module có gọi `import.meta.hot` — tiêm vào đoạn glue
của HMR client (Ch 4).

Vậy nên `import 'vue'; import './counter'` trở thành, đại khái:

```js
import "/node_modules/.vite/deps/vue.js?v=8a3f1c2b"
import "/src/counter.ts"
```

…và *đó* là thứ browser nhận được, chạy, rồi phát tiếp hai `GET` kế tiếp cho nó — cái cascade từ §1.4, chạy
tiếp. Không có plugin này thì cái cascade chết ngay ở bare import đầu tiên.

> 🧠 **Mental model:** `import-analysis` là **kẻ vẽ cạnh** (edge-painter). Mọi tầng khác chỉ dựng ra một node;
> tầng này đọc source của node, tìm các cạnh đi ra của nó, viết lại chúng thành các URL fetch được, và ghi lại
> vào graph. Nó là plugin quan trọng nhất trong dev server, và là lý do vì sao "không bundling" có thể tồn tại.

> ⚠️ Cái `?v=<hash>` trên dep và `?t=<timestamp>` trên module của app không phải để làm cảnh — chúng là
> cache-control. `?v` cho phép browser cache pre-bundled dep *mãi mãi* (vì chúng đã content-hash); `?t` xoá
> cache đúng cho những module mà một HMR update chạm tới. Lẫn lộn hai cái là hoặc bị stale, hoặc mất cache.

---

## 3.6 Case study 4 — cache và cái 304

Giờ tới phần khiến nó nhanh ở request *thứ hai*. Ba tầng cache chồng lên nhau:

**Layer 1 — transform result trong bộ nhớ.** Sau một cú transform thành công, `doTransform` lưu kết quả lên
node (`transformRequest.ts:441` → `moduleGraph.updateModuleTransformResult`). Lần `doTransform` kế tiếp cho URL
đó tìm được node qua `getModuleByUrl` và trả về `module.transformResult` thẳng luôn
(`getCachedTransformResult`, `transformRequest.ts:209`) — không resolve, không load, không transform.

**Layer 2 — HTTP 304.** Kết quả mang theo một weak `etag` (`transformRequest.ts:435`).
`cachedTransformMiddleware` (`server/index.ts:960`, đứng trước `transformMiddleware` tại `:1001`) so
`If-None-Match` của browser với etag đã cache và trả về **304 Not Modified** mà thậm chí không gọi
`transformRequest`. (CSS có check 304 inline riêng trong transform middleware,
`server/middlewares/transform.ts:244`, vì CSS trực tiếp và CSS được import có thể đụng etag của nhau.) Với
pre-bundled dep, middleware gửi `Cache-Control: max-age=31536000,immutable` (`transform.ts:266`) nên browser
thậm chí không bao giờ hỏi lại.

**Layer 3 — dedupe request đang chờ.** Nếu hai request cho cùng một URL tới trong lúc cái đầu tiên còn đang
transform, `transformRequest` (`transformRequest.ts:110`) trả về cái promise *đang bay* thay vì khởi động một
cú transform thứ hai — trừ khi module bị invalidate ở giữa chừng, thì nó abort rồi thử lại. Đây là cái ngăn một
loạt import khỏi dẫm đạp lên cùng một cú transform tốn kém.

Và chiều ngược lại — **invalidation** — là cách cache giữ được sự đúng đắn. Một node có thể bị:
- **hard-invalidate** (`invalidationState = 'HARD_INVALIDATED'`): `transformResult` của nó bị xoá, request kế
  tiếp chạy lại toàn bộ pipeline;
- **soft-invalidate** (`invalidationState` giữ kết quả cũ): chỉ cần làm tươi lại các timestamp của import,
  nên `handleModuleSoftInvalidation` (`transformRequest.ts:453`) viết lại các query `?t=` trong code đã cache
  rồi tái sử dụng nó — rẻ hơn nhiều so với transform lại từ đầu.

Cú so sánh `lastInvalidationTimestamp` với `timestamp` của request (`transformRequest.ts:440`) là cái chốt
chặn không cho cache một kết quả đã stale *trong chính lúc nó đang được tính toán* — cái chi tiết đúng-sai tinh
tế mà một cache ngây thơ sẽ làm sai.

> 🧠 **Mental model:** ba cache, thô nhất trước: dedupe request đang bay, trả 304 từ etag, rồi mới đọc transform
> result trong bộ nhớ. Invalidation là nửa còn lại — soft (chỉ bump timestamp) khi một importer thay đổi, hard
> (tính lại) khi chính file thay đổi. HMR (Ch 4) phần lớn là "quyết định loại invalidation nào, rồi báo cho
> browser."

---

## 3.7 Lab 3 — quan sát pipeline và cache

Với `labs/vite-hello` đang chạy, bật debug logging nội bộ của Vite lên để *tận mắt thấy* từng stage từ §3.3–§3.6:

```bash
cd labs/vite-hello
DEBUG=vite:resolve,vite:load,vite:transform,vite:cache pnpm dev
# load the page once, then reload (no edits), then edit src/counter.ts and save
```

> 🧪 **Record in `labs/lab3-pipeline.md`:** với một module (ví dụ `counter.ts`), các dòng log ở (a) lần load
> đầu, (b) một cú reload thường, (c) sau một cú edit. Kỳ vọng: lần load đầu in `vite:load [fs]` và
> `vite:transform`; cú reload thường in `vite:cache [memory]` (Layer 1) hoặc trả về một 304 (Layer 2) — không
> transform lại; cú edit in ra một `vite:transform` mới toanh vì thay đổi file đã hard-invalidate cái node. Bạn
> vừa tận mắt thấy pipeline resolve→load→transform chạy một lần rồi *không* chạy lại ở một cache hit — đúng cái
> mục đích tồn tại của module graph.

---

## 3.8 Checkpoint

1. Phát biểu lại bản hợp đồng của `transformRequest` từ trí nhớ. Trong một `TransformResult` có gì?
2. Đi qua `resolveId → load → transform`: bước nào short-circuit ở plugin đầu tiên, bước nào fold qua tất cả?
   Cái filesystem fallback xảy ra ở đâu?
3. Hai cái `Set` nào trên một module node tạo thành dependency graph, và plugin nào điền chúng?
4. `import-analysis` làm chính xác cái gì với `import 'vue'`, và vì sao nó phải chạy sau cùng?
5. Kể tên ba caching layer trong case study 4, từ thô tới mịn. Cú so sánh `lastInvalidationTimestamp` bảo vệ
   chống lại chuyện gì?
6. Phân biệt soft với hard invalidation. Mỗi loại được dùng khi nào?

> Nếu câu #4 còn mờ, đọc lại §3.5 — nó là viên đá đỉnh vòm của dev server. Nếu câu #5 hoặc #6 còn mờ, đọc lại
> §3.6; cache và invalidation của nó là hai nửa của cùng một ý tưởng, và Chương 4 mặc định bạn nắm cả hai.

---

## 🔌 Connect to your past (mang / temlet)

Chương này là câu trả lời cho một câu hỏi bạn từng đặt ra về **mang**: *vì sao cái shell vẫn tức thời kể cả khi
tôi đăng ký thêm nhiều micro-app?* Vì không có gì bị tính tiền cho tới khi một module được yêu cầu —
`transformRequest` chỉ nổ cho những app mà view hiện tại thật sự import, và module graph nghĩa là lần ghé thăm
thứ hai là một cái 304. Khi bạn profile cold start của dev bên mang, giờ bạn gọi tên được từng request:
app-shell module đập vào `vite:transform`, các vendored dep đập vào cache `immutable`, và cú rewrite của
import-analysis khâu chúng lại với nhau. Với **temlet** dưới Tauri, cùng cái pipeline đó chạy phía sau webview —
và cái phân biệt soft/hard invalidation đúng là thứ bạn muốn hiểu khi một cú edit host bởi Tauri hoặc hot-swap
gọn ghẽ hoặc buộc phải reload. Bài học sâu hơn thì mang đi đâu cũng dùng được: "compile theo yêu cầu, cache
bằng một graph, invalidate thật chính xác" là cái pattern nằm sau mọi công cụ dev nhanh mà bạn sẽ đụng tới,
kể cả Turbopack. Giờ bạn biết nó từ source, không phải từ bài blog.

**Next:** [Chapter 4 — HMR: Boundary Propagation & import.meta.hot →](04-hmr.md)
