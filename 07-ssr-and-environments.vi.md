# Chapter 7 — SSR, the Module Runner & the Environment API

> **Goal:** Hiểu cách cùng một module pipeline chạy code của bạn *trên server*, và cái tổng quát hoá ở v8
> khiến điều đó trở thành first-class. Ta đọc `ssrTransform` (dạng mà module biến thành để chạy được bên
> ngoài browser), **module runner** thực thi chúng, và **Environment API** — cách đóng khung lại "client vs
> SSR" thành những environment có tên, tự chứa, mỗi cái có module graph, plugin container và optimizer
> riêng. Grounded trong `vitejs/vite` tại **`v8.0.16`** (`f94df87`).

---

## 7.1 Vì sao quan trọng

Server-side rendering nhìn thì có vẻ là một tính năng hoàn toàn khác — nhưng trong Vite nó *chính là cùng
một dev pipeline, chỉ hướng vào một runtime khác*. `App.tsx` của bạn vẫn đi qua `resolveId → load →
transform`; nó chỉ nhận thêm một transform cuối làm cho nó chạy được trong Node thay vì browser, và nó được
một runner thực thi thay vì `<script>` fetch về. Nhìn SSR như "dev server, trừ đi browser" chính là chìa
khoá — và đó đúng là mental model mà Environment API mã hoá lại, khi nói: không có "client" nào được ưu
tiên cả; chỉ có các *environment*, và client với server là hai trong số đó.

Đây là chương hướng về tương lai nhất. Environment API (mới ở nhánh v6→v8) là cách Vite dự định phục vụ
React Server Components, edge runtime, và Cloudflare Workers — mỗi thứ là một environment riêng với graph
riêng. Nó cũng là cách diễn đạt gọn gàng nhất cái tổng quát hoá web→native mà bạn từng sống qua.

---

## 7.2 Bài toán: code chạy mà không có browser

Trong browser, một module đã transform là ESM được runtime fetch về rồi evaluate. Trên server bạn muốn
*import* module của mình vào một Node process, render ra HTML, và — quan trọng nhất — bắt được code thay đổi
mà không phải restart process. Từ đó nảy ra hai nhu cầu:

1. **Một dạng chạy được.** Các import của module phải bị chặn lại để runner resolve chúng qua graph của Vite
   (và áp dụng HMR), thay vì để loader riêng của Node xử lý.
2. **Một executor có cache.** Cái gì đó nhận dạng chạy được ấy, evaluate nó trong một server context, cache
   các module instance, và re-evaluate khi có thay đổi.

Vite gọi hai thứ này là `ssrTransform` và **module runner**.

---

## 7.3 `ssrTransform`: dạng chạy được

Khi `config.dev.moduleRunnerTransform` của một environment được set, `loadAndTransform` định tuyến output
của nó qua `ssrTransform` (bạn đã thấy nhánh này trong chương flagship — `transformRequest.ts:424`). Bản thân
hàm là `ssrTransform` (`packages/vite/src/node/ssr/ssrTransform.ts:33`):

```ts
export async function ssrTransform(
  code: string,
  inMap: SourceMap | { mappings: '' } | null,
  url: string,
  originalCode: string,
  // …
)
```

Nó viết lại cú pháp ESM `import`/`export` thành các lời gọi vào một runtime được inject vào — đại khái,
`import { x } from 'y'` biến thành một lời gọi `__vite_ssr_import__('y')`, còn export biến thành phép gán vào
`__vite_ssr_exports__`. Kết quả là code *không* phụ thuộc vào native ESM loader của host: mỗi import là một
lời gọi hàm mà runner kiểm soát. Chính sự kiểm soát đó cho phép runner resolve qua plugin pipeline của Vite
và invalidate module cho HMR.

> 🧠 **Mental model:** `import-analysis` (§3.5) viết lại import thành *URL* để browser fetch; `ssrTransform`
> viết lại import thành *lời gọi hàm* để runner resolve. Cùng mục tiêu — "chặn các import lại" — hai đích
> khác nhau. Browser là một runner chạy bằng fetch; module runner là một runner chạy bằng lời gọi hàm.

---

## 7.4 Module runner: thực thi trên server

Runner được tạo bởi `createServerModuleRunner`
(`packages/vite/src/node/ssr/runtime/serverModuleRunner.ts:143`):

```ts
export function createServerModuleRunner(
  environment: DevEnvironment,
  options: ServerModuleRunnerOptions = {},
): ModuleRunner
```

Đưa cho nó một entry, nó hỏi `transformRequest` của environment để lấy code đã transform (dạng ssr),
evaluate trong một scope được kiểm soát nơi `__vite_ssr_import__` resolve từng dependency ngược lại qua
runner (đệ quy transform và cache chúng), rồi trả về export của module. Vì nó sở hữu module cache, một cú
HMR invalidation (Ch 4) chỉ đơn giản là bỏ một module khỏi cache đó, nên lần truy cập kế tiếp sẽ re-evaluate
bản mới — hot reload phía server mà không phải restart process.

> 💡 **Tip:** cái API `ssrLoadModule` cũ hơn mà bạn có thể đã gặp trong tutorial đang được diễn đạt lại trên
> nền runner này — comment trên các field của module node (`moduleGraph.ts:38`) nói thẳng rằng field legacy
> `ssrModule`/`ssrError` "are no longer needed… once `ssrLoadModule` is re-implemented on top of the new
> APIs, we can delete these." Bạn đang đọc codebase ngay giữa một cuộc migration; module runner là tương
> lai, `ssrLoadModule` là quá khứ.

---

## 7.5 Environment API: không có "client", chỉ có các environment

Đây là cách v8 đóng khung lại. Mọi thứ trong Chương 3–5 — module graph, plugin container, deps optimizer,
HMR channel — không gắn vào "server" mà gắn vào một **`DevEnvironment`**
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

Đó là lý do `transformRequest(environment, url)` của chương flagship nhận một *environment* làm tham số đầu
tiên (§3.2): mọi mảnh máy móc dev đều theo-từng-environment. Dev server giữ một map chứa chúng
(`server.environments`), khởi tạo sẵn với `client` và `ssr`, nhưng bạn có thể định nghĩa thêm trong
`config.environments`. Mỗi cái là một dev-server-cho-một-target hoàn toàn độc lập: module graph riêng, deps
pre-bundle riêng, plugin pipeline riêng (plugin opt in/out theo từng environment qua `applyToEnvironment` —
nhớ lại `import-analysis` làm đúng điều này ở `importAnalysis.ts:260`).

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

Base dùng chung là `BaseEnvironment` (`packages/vite/src/node/baseEnvironment.ts:104`), giữ config và
resolved plugin chung cho cả dev lẫn build — nên *build* (Ch 6) cũng environment-aware, và đó là lý do
`vite build` có thể phát ra một client bundle và một SSR bundle từ một lệnh duy nhất.

> 🧠 **Mental model:** Environment API là "dev server, nhưng được tham số hoá theo runtime." Thế giới cũ có
> một client pipeline được ưu tiên và SSR gắn thêm ở bên hông. Thế giới mới nói mọi target chỉ là một
> `DevEnvironment` với graph và container riêng, và `transformRequest` là một hàm thuần của
> `(environment, url)`. Đây đúng là cái tổng quát hoá bạn đã làm khi đi web→native: thôi coi một host là mặc
> định còn phần
> còn lại là ngoại lệ; biến host thành một tham số.

---

## 7.6 Lab 7 — thấy hai environment

Bạn có thể quan sát sự phân tách theo-từng-environment mà không cần viết một app SSR. Bật debug lên rồi nhìn
optimizer và graph được duy trì riêng cho client và ssr. Với một ví dụ Vite SSR (hoặc `pnpm create vite` +
một SSR template), hoặc bằng cách thêm `environments` vào `labs/vite-hello`:

```bash
cd labs/vite-hello
DEBUG=vite:deps pnpm dev
# observe that the optimizer logs an environment name (client) for its work;
# in an SSR setup you'll see a second environment (ssr) with its own deps dir:
ls node_modules/.vite          # deps_<environment> directories appear per environment
```

> 🧪 **Record in `labs/lab7-environments.md`:** tên (các) environment trong output `vite:deps` và mọi
> directory theo-từng-environment dưới `node_modules/.vite/`. Expected: ít nhất một client environment với
> optimized-deps cache riêng; trong một project SSR, một ssr environment riêng biệt nằm cạnh nó — hai module
> graph, hai optimizer cache, một server. Đó là diagram của §7.5 hiện ra trên đĩa.

---

## 7.7 Checkpoint

1. Trong một câu, SSR "cùng một dev pipeline" với đường browser như thế nào? Nó rẽ nhánh ở đâu?
2. So sánh việc `import-analysis` và `ssrTransform` mỗi cái làm gì với một `import`. Vì sao đích khác nhau?
3. Module runner sở hữu cái gì để nó hot-reload được server code mà không phải restart process?
4. Kể tên bốn mảnh máy móc dev treo trên một `DevEnvironment` thay vì trên "server".
5. Vì sao `transformRequest` của chương flagship nhận một `environment` làm tham số đầu tiên? Điều đó nói
   lên gì về kiến trúc của Vite?

> Nếu câu #2 còn mờ, đọc lại §7.3 song song với §3.5 — hai phép viết lại là cùng một ý nhắm vào hai runtime.
> Nếu #4/#5 còn mờ, đọc lại §7.5; Environment API là lăng kính khiến toàn bộ máy móc của cuốn sách "hiển
> nhiên" là theo-từng-target khi nhìn lại.

---

## 🔌 Connect to your past (mang / temlet)

Environment API là tiếng vọng trực tiếp nhất cho chính công việc của bạn trong cả cuốn sách này. Khi đi từ
Next.js sang Tauri trong **temlet**, bạn đã thôi coi "Node server" là runtime được ưu tiên và bắt đầu coi
*host* — browser, webview, native shell — như một tham số. Đó chính xác là nước đi Vite đã làm: `client` và
`ssr` không còn đặc biệt nữa, chúng là hai `DevEnvironment`, và bạn có thể thêm cái thứ ba cho một edge
runtime hay một native bridge. Với **mang**, đây là kiến trúc bạn sẽ tìm đến nếu các micro-app có lúc cần
chạy trong những context khác nhau — một main-thread environment, một worker environment, một
server-rendered environment — mỗi cái với module graph và optimizer cache riêng, tất cả từ một dev server.
Và module runner là bản tương đương phía server của app loader trong mang: một thứ nhận code đã transform,
thực thi nó trong một scope được kiểm soát, cache instance, rồi swap nó khi có thay đổi. Bạn đã tự tay dựng
pattern đó rồi; ở đây nó nằm sẵn trong source, đã được tổng quát hoá.

**Next:** [Chapter 8 — Capstone: Write a Plugin & Stay Current →](08-capstone-plugin-and-staying-current.md)
