# Chapter 6 — The Production Build (Rolldown)

> **Goal:** Bước qua đường nối tới "cỗ máy kia" từ Chương 1. Ta đọc `vite build`: nó re-resolve config
> cho production ra sao, dựng options cho **Rolldown** thế nào (với `index.html` là entry mặc định), làm
> sao *cùng bộ plugins* của Chương 2–3 lại lái một bundle eager thay vì một dev server lazy, và output —
> các hashed chunk, code-split asset, và cái `manifest.json` mà server của bạn đọc — được sinh ra bằng
> cách nào. Grounded trên `vitejs/vite` tại **`v8.0.16`** (`f94df87`).

---

## 6.1 Vì sao quan trọng

Cái "không bundling" của dev server thì tuyệt cho vòng lặp phát triển nhưng lại sai cho production: ship
hàng trăm request module chưa bundle tới người dùng thật qua network thật sẽ chậm, và bạn mất luôn
tree-shaking, minification, cùng long-term caching. Nên `vite build` là một cỗ máy khác với chiến lược
ngược hẳn — **bundle mọi thứ, eager, một lần**. Hiểu được nó là khép kín vòng lặp: bạn sẽ biết vì sao một
plugin có thể pass ở dev mà fail ở build (khác scheduling, §1.2), và bạn đọc được cái output mà bản deploy
của bạn thực sự phục vụ.

Ở v8 bundler là **Rolldown** — một bản viết lại bằng Rust của model Rollup, API-compatible đủ để config của
Vite vẫn gọi options là `rollupOptions`. Chương này là nơi cái "Rolldown" bạn nghe nhắc từ Chương 0 cuối
cùng làm đúng việc của nó.

---

## 6.2 Entry point: `build()`

`build` (`packages/vite/src/node/build.ts:551`) ngắn gọn, và hình dáng của nó đã kể trọn câu chuyện:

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

Hai điểm cần để ý ngay:

- Return type là `RolldownOutput` — Rolldown nằm thẳng trong public signature, không giấu.
- Nó build **theo từng environment** (`builder.environments`). Mặc định chỉ có một (client), nhưng
  Environment API (Ch 7) cho phép bạn build nhiều cái — client và SSR — từ một lệnh. Build cũng
  environment-aware y như dev server.

Config được re-resolve cho production bởi `resolveConfigToBuild` (`build.ts:560`), gọi đúng cái
`resolveConfig` từ Chương 2 nhưng với `command: 'build'`, `mode: 'production'`. Một argument đó lật cả thế
giới: `resolvePlugins` (§2.3) giờ gồm luôn các plugin build-only (`buildPlugins.pre`/`.post`), và
`config.command === 'build'` gác hành vi ở khắp nơi.

> 🧠 **Mental model:** `vite` và `vite build` là *cùng một* `resolveConfig` được gọi với một argument khác,
> rồi trao cho hai driver khác nhau — middleware của dev server (Ch 3) hoặc Rolldown (ở đây). Nửa đầu dùng
> chung là lý do config và plugins của bạn "just work" ở cả hai; nửa sau khác nhau là lý do hành vi của
> chúng rẽ nhánh.

---

## 6.3 Rolldown options: `index.html` chính là entry

Trước khi Rolldown chạy, Vite dựng options của nó bằng `resolveRolldownOptions`
(`packages/vite/src/node/build.ts:576`). Chi tiết bất ngờ nhất là **input** mặc định
(`build.ts:600`):

```ts
const input = libOptions
  ? /* library mode entry */
  : typeof options.ssr === 'string'
    ? resolve(options.ssr)              // SSR: a dedicated JS entry
    : options.rollupOptions.input || resolve('index.html')   // ← default: the HTML file
```

Trong một app build thông thường, entry là **`index.html`** của bạn, không phải một file JS. HTML plugin của
Vite đọc các thẻ `<script type="module">` ra khỏi đó, coi chúng là entry JS thật, rồi rewrite lại HTML để
trỏ tới các output chunk đã hash. Đây là lý do một app Vite "just builds" từ một file HTML — HTML *chính là*
gốc của graph. (Library mode và SSR thì dùng entry JS, như các nhánh cho thấy.)

Cũng để ý `options.rollupOptions` — field config vẫn giữ tên thời-Rollup vì tương thích dù Rolldown mới là
thứ tiêu thụ nó. Khi bạn truyền `build.rollupOptions.output.manualChunks`, nó chảy thẳng vào Rolldown ngay
tại đây.

---

## 6.4 Chạy Rolldown

Với options đã lắp xong, bundle chạy (`build.ts:874`):

```ts
const { rolldown } = await import('rolldown')
bundle = await rolldown(rollupOptions)
// …then bundle.write(outputOptions) per output
```

`rolldown(options)` tạo bundle bằng cách **eager crawl module graph** từ entry: nó gọi
`resolveId → load → transform` của plugin container cho mọi module reachable (đúng những hook từ §2.4 và
§3.3, nhưng do crawler của Rolldown lái thay vì các fetch của trình duyệt), tree-shake các export không dùng,
rồi `bundle.write()` phát ra output chunk và asset.

Phía output làm phần việc chỉ-có-ở-production mà dev server không bao giờ đụng tới:

- **Code splitting** — module dùng chung và các ranh giới `import()` động thành chunk riêng để trình duyệt
  cache và load chúng độc lập. `manualChunks` (qua `rollupOptions.output`) cho bạn lái nó.
- **Content hashing** — tên file của chunk và asset nhận một content hash (`app.4f3a1c.js`) để phục vụ
  `immutable` mãi mãi và cache-bust chính xác khi có thay đổi — cùng triết lý hashing với dep optimizer
  (§5.4), giờ áp lên chính code của bạn.
- **The manifest** — khi bật `build.manifest`, Vite phát ra một `manifest.json` ánh xạ source file tới
  output đã hash, để một backend (hay một lớp SSR) có thể inject đúng thẻ `<script>`/`<link>`. Đây là phiên
  bản production của cái import-analysis rewrite ở dev: ở dev URL được rewrite live; ở build ánh xạ được ghi
  vào một manifest.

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

> 💡 **Tip:** cái gotcha dev-vs-build nằm ngay đây. Ở dev, module được transform tách biệt, từng cái một,
> theo yêu cầu; ở build, Rolldown thấy *cả graph cùng lúc* và có thể tree-shake, hoist, hay reorder theo
> những cách phơi ra một plugin bug vô hình ở dev. Khi "works in dev, breaks in build" xảy ra, nguyên nhân
> gần như luôn là một plugin có `transform` giả định sự cô lập từng-module. Đường nối từ §1.2 không phải
> chuyện học thuật — nó là nguồn số 1 của những cơn bối rối Vite thực thụ.

---

## 6.5 Lab 6 — đọc chính output build của bạn

Build `labs/vite-hello` cho production rồi đọc cái ra:

```bash
cd labs/vite-hello
pnpm build                         # vite build → dist/
ls -R dist
cat dist/index.html                # note the hashed script/link URLs
# enable the manifest and rebuild:
#   build: { manifest: true }  in vite.config.ts
pnpm build && cat dist/.vite/manifest.json
```

> 🧪 **Record in `labs/lab6-build.md`:** nội dung của `dist/`, các hashed filename trong `index.html`, và một
> đoạn của `manifest.json`. Expected: cái HTML bạn viết được rewrite để trỏ tới `assets/*.js`/`*.css` đã
> content-hash; `manifest.json` ánh xạ `index.html` và source entry của bạn tới những file đã hash đó. So một
> chunk với tab Network ở dev từ Chương 1 — cùng code đó, nhưng bundled và hashed thay vì served raw. Bạn đang
> nhìn output của *cỗ máy kia*.

---

## 6.6 Checkpoint

1. `build()` tái dùng `resolveConfig` của Chương 2 như thế nào, và argument duy nhất nào lật dev thành build?
2. Đâu là **input** mặc định của Rolldown cho một app build, và vì sao build "từ một file HTML" lại hợp lý?
3. Vì sao config của Vite vẫn gọi options là `rollupOptions` khi Rolldown mới là bundler?
4. Kể ba việc `bundle.write()` làm mà dev server không bao giờ làm.
5. Giải thích một bug "works in dev, breaks in build" theo đường nối §1.2. Giả định nào của plugin thường gây
   ra nó?

> Nếu câu #2 còn mờ, đọc lại §6.3 — chi tiết HTML-as-entry giải thích toàn bộ luồng app-build. Nếu câu #5 còn
> mờ, đọc lại tip của §6.4 cùng với §1.2; khác biệt scheduling eager-vs-lazy là bài học mà chương này tồn tại
> để dạy.

---

## 🔌 Connect to your past (mang / temlet)

Đây là chương quan trọng nhất cho việc ship **mang** và **temlet** tới người dùng. Với mang, code splitting là
cơ chế cho phép hàng chục micro-app chia sẻ một vendor chunk và lazy-load code riêng của chúng — cái
command-K shell của bạn có thể ship một entry tí hon rồi kéo chunk của từng app vào lúc first launch, đúng cái
bundle shape mà một nền tảng micro-app muốn, và giờ bạn lái được nó với `manualChunks`. Cái `manifest.json` là
cầu nối của bạn tới bất kỳ backend nào cần inject đúng asset — đúng vai trò mà build manifest của Next từng
đóng, nhưng là cái bạn đọc và suy luận được. Với **temlet** dưới Tauri, `vite build` sinh ra cái static `dist/`
mà Tauri đóng gói vào native app — nên output này *chính là* thứ ship trong binary. Còn đường nối "works in
dev, breaks in build" là cái bẫy bạn sẽ dính lúc migration: một plugin ngon lành dưới lazy transform của dev
nhưng vỡ dưới eager crawl của Rolldown. Biết đường nối đó tồn tại, bạn debug nó trong vài phút thay vì vài ngày.

**Next:** [Chapter 7 — SSR, the Module Runner & the Environment API →](07-ssr-and-environments.md)
