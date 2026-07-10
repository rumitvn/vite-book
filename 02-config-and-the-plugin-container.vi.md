# Chapter 2 — Config Resolution & the Plugin Container

> **Goal:** Nắm hai bộ máy mà mọi chương sau đều đứng lên trên: `resolveConfig` biến file `vite.config.ts`
> thưa thớt của bạn thành một `ResolvedConfig` dày đặc và dễ đoán ra sao; user plugin được tách thành
> **pre / normal / post** rồi đan vào danh sách built-in đã sắp thứ tự thế nào; và **plugin container** —
> tương thích Rollup, và ở v8 còn *environment-aware* — chạy `resolveId`, `load`, `transform` xuyên qua
> danh sách đó bằng cách nào. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 2.1 Vì sao quan trọng

Dev server (Ch 3) chỉ là một lớp vỏ mỏng quanh hai câu hỏi: *danh sách plugin cuối cùng, đã sắp thứ tự, là
gì?* và *làm sao chạy một hook xuyên qua tất cả chúng?* Trả lời đúng hai câu này thì `transformRequest` gần
như hiển nhiên; trả lời sai thì chẳng gì resolve nổi. Chương này giải quyết cả hai. Đây là chương ít hào
nhoáng nhất nhưng lại là chương làm cho chương flagship đọc được — bỏ qua nó thì Chương 3 sẽ giống phép màu
thay vì cơ chế.

---

## 2.2 `resolveConfig`: vào thì thưa, ra thì dày

`vite.config.ts` của bạn là một `InlineConfig` (hoặc `UserConfig`): phần lớn là optional, đầy những "string |
function | undefined." Trước khi bất cứ thứ gì chạy, Vite normalize nó đúng một lần thành một `ResolvedConfig`
— default đã điền, path đã tuyệt đối hoá, env đã load, plugin đã sắp thứ tự. Bộ normalize đó là `resolveConfig`
(`packages/vite/src/node/config.ts:1379`):

```ts
export async function resolveConfig(
  inlineConfig: InlineConfig,
  command: 'build' | 'serve',
  defaultMode = 'development',
  // …
): Promise<ResolvedConfig>
```

Nó dài vì có một checklist dài: load file config từ disk, merge inline + file + config theo mode, chạy hook
`config` và `configResolved` của từng plugin, resolve root và base path, dựng environments map, rồi cuối cùng
freeze kết quả. Hai output quan trọng nhất về sau:

- **`config.root`, `config.base`, `config.command`** — những sự thật tuyệt đối mà mọi plugin đều đọc.
- **`config.plugins`** — mảng plugin *đã sắp thứ tự, đã resolve*. Cách nó được tạo ra là §2.3.

> 💡 **Tip:** `resolveConfig` chạy **một lần cho mỗi process**, không phải mỗi request. Khi bạn thấy
> `config: ResolvedConfig` được luồn qua server và plugin, chính là object đã freeze này. Đó là lý do một
> thay đổi trong config buộc phải restart server toàn bộ — chẳng có cách nào re-resolve nó tại chỗ.

---

## 2.3 Sắp thứ tự plugin — pre / normal / post, rồi tới built-in

Vite cho tác giả plugin đúng một nút vặn để sắp thứ tự: `enforce: 'pre' | 'post'` (hoặc không có = "normal").
`sortUserPlugins` (`config.ts:2220`) là toàn bộ phần cài đặt — và đáng đọc trọn vẹn vì nó nhỏ đến mức dễ chịu:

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

Ba cái bucket, giữ nguyên thứ tự đăng ký bên trong mỗi cái. Nhưng ba cái này không phải danh sách cuối cùng —
chúng được *nhét vào* pipeline built-in bởi `resolvePlugins` (`plugins/index.ts:43`). Đọc hàm đó từ trên
xuống dưới là cách tốt nhất để hiểu "cái gì chạy khi nào." Thứ tự, rút gọn từ mảng return thật:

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

Hai sự thật cần mang theo:

1. **`import-analysis` chạy cuối cùng** (`plugins/index.ts:156`). Nó là plugin của dev server, chuyên viết lại
   các import (Ch 3), và cố ý chạy *sau* mọi transform khác để nó nhìn thấy JavaScript đã xử lý xong, đã
   transpile hết. Nhớ điều này — đó là lý do §3 hoạt động.
2. **TS/JSX transpile là `oxc`, không phải esbuild, ở v8** (`oxcPlugin`, `plugins/index.ts:127`). Vite v8 đã
   thay plugin esbuild transform bằng **oxc** (một toolchain Rust). esbuild vẫn xuất hiện — nhưng chỉ với vai
   trò *scanner* dependency (Ch 5). Đây là cái bẫy "khoan, tôi tưởng Vite dùng esbuild?" hay gặp.

> ⚠️ Thứ tự *không* phải là "user plugin trước, rồi tới của Vite." Plugin `pre` của bạn chạy trước resolution;
> plugin `normal` của bạn chạy sau transpile nhưng trước `define`; plugin `post` của bạn chạy gần cuối cùng,
> ngay trước `import-analysis`. Nếu `transform` của plugin cần thấy raw source, dùng `enforce: 'pre'`; nếu nó
> cần code cuối cùng, dùng `enforce: 'post'`.

---

## 2.4 Plugin container: một hook, mọi plugin

Bạn đã có danh sách plugin đã sắp thứ tự. Giờ bạn cần *chạy một hook xuyên qua nó* — gọi `resolveId` của mọi
plugin cho tới khi có một cái trả về non-null, chain `transform` của mọi plugin, v.v. Đó là **plugin
container**. Nó là bản mô phỏng của Vite cho plugin driver của Rollup, nên cùng một tập plugin chạy được ở cả
dev (container này) lẫn build (driver riêng của Rolldown).

Ở v8, container là **per-environment**. Factory là `createEnvironmentPluginContainer`
(`packages/vite/src/node/server/pluginContainer.ts:150`), nó dựng một `EnvironmentPluginContainer`
(`pluginContainer.ts:175`) gắn với một environment (client, ssr, hoặc một cái tự định nghĩa — Ch 7). Một
façade `PluginContainer` để back-compat (`pluginContainer.ts:1182`) bọc quanh các container per-environment
để code cũ viết `server.pluginContainer` vẫn chạy.

Ba cái hook bạn sẽ gặp suốt:

**`resolveId` — cái non-null đầu tiên thắng** (`pluginContainer.ts:352`):

```ts
async resolveId(rawId, importer = …, options) {
  // …iterate plugins in order; the FIRST plugin whose resolveId
  // returns non-null determines the resolved id, then stop.
}
```

Một specifier (`'vue'`, `'./App.vue'`, `/src/main.ts`) đi vào; một id tuyệt đối (hoặc virtual id, hoặc null)
đi ra. Container duyệt plugin theo thứ tự và **dừng ở lần trúng đầu tiên** — nên thứ tự plugin chính là độ ưu
tiên resolution. Plugin alias và oxc-resolve từ §2.3 làm phần lớn công việc thật ở đây.

**`load` — cái non-null đầu tiên thắng** (`pluginContainer.ts:478`):

```ts
async load(id): Promise<LoadResult | null> {
  // …first plugin to return code (or {code, map}) wins; null = "not me"
}
```

Cho một id, tạo ra source text. Phần lớn id rơi xuyên qua `load` của mọi plugin rồi trả về `null` — nghĩa là
"không plugin nào nhận cái này; đọc nó từ filesystem" (bạn đã thấy cái fallback đó trong `loadAndTransform`,
Ch 3). Virtual module (Ch 8) chính là những plugin *có* nhận id trong `load`.

**`transform` — chained / reduce** (`pluginContainer.ts:529`):

```ts
async transform(code, id, options) {
  // …run EVERY plugin's transform in order; each receives the
  // output of the previous one. Accumulate code + sourcemaps.
}
```

Khác với `resolveId`/`load`, `transform` không phải first-wins — nó là một **pipeline**. Mọi plugin đều được
lượt của mình, mỗi cái thấy output của plugin trước, sourcemap được ghép dọc đường. Đây chính là lý do
`import-analysis` chạy cuối (§2.3) lại quan trọng: nó transform cái *kết quả* của tất cả transform trước đó.

```text
   resolveId : specifier ─►[p1?]─►[p2?]─►[p3✓ id]      (FIRST hit wins, then stop)
   load      : id        ─►[p1?]─►[p2✓ code]            (FIRST hit wins, then stop)
   transform : code      ─►[p1]─►[p2]─►[p3]─► code'     (ALL run, chained, reduce)
                                              └─ import-analysis is the last p
```

> 🧠 **Mental model:** plugin container là một **interpreter tí hon** chạy trên danh sách plugin của bạn, với
> hai chiến lược đánh giá: *short-circuit* (resolveId, load — "ai nhận cái này?") và *fold* (transform —
> "ai cũng được viết lại nó"). Một khi bạn nhìn ra hai chiến lược đó, mọi hook trong Vite và Rollup đều đọc
> theo cùng một kiểu.

---

## 2.5 Lab 2 — thấy thứ tự, thấy short-circuit

Thả một logging plugin bé xíu vào `labs/vite-hello/vite.config.ts` để xem resolution và chain transform diễn
ra theo thời gian thực:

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

> 🧪 **Record in `labs/lab2-plugins.md`:** thứ tự ba dòng `transform` in ra cho `main.ts`. Kỳ vọng:
> `[pre]`, rồi `[normal]`, rồi `[post]` — và cả ba đều nổ (transform là một fold, §2.4), khác với `resolveId`
> nơi việc một plugin trả về id non-null sẽ chặn phần còn lại. Bạn vừa tận mắt thấy cách plugin sắp thứ tự và
> sự khác biệt short-circuit-vs-fold ngay từ source.

---

## 2.6 Checkpoint

1. `resolveConfig` tạo ra cái gì, chạy bao lâu một lần, và vì sao sửa config lại restart server?
2. Ba cái plugin bucket mà `sortUserPlugins` trả về là gì, và chúng nhét vào chỗ nào trong pipeline built-in?
3. Built-in plugin nào chạy *cuối cùng*, và vì sao điều đó là cố ý?
4. Ở v8, cái gì transpile TS/JSX của bạn lúc dev — và esbuild còn được dùng cho việc gì?
5. So sánh chiến lược đánh giá của `resolveId`/`load` với của `transform`. Vì sao khác nhau?

> Nếu #3 hoặc #5 còn lung lay, đọc lại §2.4 — sự phân biệt "short-circuit vs fold" là ý tưởng duy nhất từ
> chương này mà bạn buộc phải mang theo vào chương flagship. Nếu #4 làm bạn bất ngờ, đó chính là cú dịch chuyển
> kiến trúc của v8; ghi nhớ cho Chương 5 và 6.

---

## 🔌 Connect to your past (mang / temlet)

Trong **mang** bạn đã nếm cái đau của "transform nào chạy trước?" — khi CSS hay env injection của một micro-app
rơi sai thứ tự mà bạn không rõ tại sao. Câu trả lời của Vite là nút `enforce` cộng với một thứ tự *đọc được*
trong `plugins/index.ts:43`: bạn có thể chỉ thẳng vào dòng nơi plugin của mình chèn vào. Đó là siêu năng lực
cho một shell chứa nhiều app viết độc lập — bạn kiểm soát thứ tự transform một cách tập trung. Với **temlet**,
plugin container chính là abstraction giúp bạn thôi bận tâm code đang chạy dưới compiler của Next hay của Vite:
một hook `transform` tương thích Rollup là một hợp đồng portable. Cái chi tiết ở v8 rằng oxc (Rust) giờ đảm
nhận việc transpile chính là câu chuyện bạn từng sống qua với native bridge — hot path di cư sang một ngôn ngữ
nhanh hơn trong khi *interface* vẫn nằm nguyên. Biết vậy, bạn có thể suy luận về hiệu năng build của mang mà
không cần viết lại một plugin nào.

**Next:** [Chapter 3 — The Dev Server, Module Graph & Transform Pipeline ★ →](03-the-dev-server-and-module-graph.md)
