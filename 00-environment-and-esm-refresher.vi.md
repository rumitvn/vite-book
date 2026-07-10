# Chapter 0 — Environment & TS / ESM / Native-Module Refresher

> **Goal:** Có một green build của Vite *từ source* bằng **pnpm**, dựng một app dùng-một-lần để nghịch,
> và ôn lại hai điều về ngôn ngữ mà phần còn lại của cuốn sách dựa vào: **native ES modules trong browser**
> (và cái điểm duy nhất về chúng buộc Vite phải tồn tại), cùng **TypeScript** shape của một Vite plugin
> và config. Grounded trong `vitejs/vite` tại **`v8.0.16`** (`f94df87`).
>
> Chương này là setup và ôn tập. Nếu build của bạn đã green và bạn giải thích được vì sao
> `import 'vue'` fail trong một browser thuần, cứ lướt tới §0.5 rồi đi tiếp.

---

## 0.1 Vì sao quan trọng

Bạn không thể đọc một codebase mà bạn không build được. Và bạn không thể hiểu Vite mà chưa từng tự tay chạm
vào vấn đề nó giải quyết — vốn nhỏ và sắc hơn "bundling" nhiều. Nên chương này làm hai việc: nó giúp
`../vite` build được ở local (để mọi `file:line` citation ở các chương sau đều trỏ vào một clone bạn có thể
`git grep`), và nó chốt lại đúng cái giới hạn duy nhất của browser mà toàn bộ dev server là một cách né tránh
nó.

> 🧠 **Mental model:** cả cuốn sách gói gọn trong một câu — *browser chạy được ES modules một cách native,
> nhưng chỉ khi mọi import specifier là một URL thật.* Dev server của Vite tồn tại để biến điều đó thành đúng
> cho code vốn không được viết theo kiểu đó. Nhớ lấy câu này; mọi thứ khác chỉ là chi tiết.

---

## 0.2 Bộ toolchain

Vite v8 là một pnpm monorepo. Hai fact về version lấy thẳng từ repo root:

```json
// package.json (repo root)
"packageManager": "pnpm@10.34.1",
"engines": { "node": "^20.19.0 || >=22.12.0" }
```

Vậy nên: **Node 20.19+ hoặc 22.12+**, và **pnpm** (qua Corepack). Package mà ta nghiên cứu nằm ở
`packages/vite/`, và bản thân nó cũng được build bằng tooling họ hàng với Vite — cái `build` script của nó
(`packages/vite/package.json`) là `build-bundle && build-types`, và các runtime dependency của nó đã kể sẵn
câu chuyện v8:

```json
// packages/vite/package.json (dependencies, abridged)
"esbuild": "^0.28.0",     // still used — the dependency *scanner* (Ch 5)
"rolldown": "1.0.3"       // the bundler — dev pre-bundle AND production build (Ch 5, 6)
```

> 📌 Hai bundler, hai việc. **esbuild** scan source của bạn để phát hiện dependencies; **Rolldown** (Rust,
> hậu duệ tinh thần của Rollup) làm phần bundling thực sự — cả cho dev pre-bundling lẫn production build.
> Vite 8 là mốc mà Rolldown trở thành bundler. Nhớ điều này: bạn sẽ gặp những source comment *vẫn còn ghi
> "esbuild"* ở chỗ mà code giờ đã gọi Rolldown (ta sẽ đánh dấu chúng ở Ch 5).

---

## 0.3 Lab 0a — a green build of Vite from source

Lấy bản clone đã pin (nếu bạn chưa có — cuốn sách giả định `../vite` nằm cạnh `vite-book/`):

```bash
# from the directory that contains vite-book/
git clone --depth 1 --branch v8.0.16 https://github.com/vitejs/vite
cd vite
git rev-parse --short HEAD        # expect: f94df87
```

Bật pnpm và chỉ build package `vite` (bạn **không** cần build cả monorepo để đọc nó):

```bash
corepack enable                   # makes the pinned pnpm available
pnpm install                      # install workspace deps (a few minutes)
pnpm --filter vite build          # build-bundle + build-types for packages/vite
```

> 🧪 **Record in `labs/lab0-build.md`:** short SHA (`f94df87`) và việc `pnpm --filter vite build` có exit 0
> hay không. Expected: `packages/vite/dist/` giờ đã tồn tại. Bạn không cần cái `dist/` này để *đọc* source —
> nhưng một green build chứng minh version Node/pnpm của bạn khớp với pin, để các lab sau chạy đúng.

> ⚠️ Bạn sẽ **không** `pnpm build` cả monorepo chỉ để citation — nặng và không cần thiết. Cuốn sách cite
> `packages/vite/src/**`, và bạn đọc trực tiếp phần đó. Cái build ở trên chỉ là một lần kiểm tra cho chắc.

---

## 0.4 Cái fact về browser khiến Vite trở nên cần thiết

Mở một thư mục nháp và tạo đúng một HTML file dùng native modules — không Vite, không bundler:

```html
<!-- raw-esm/index.html -->
<!doctype html>
<script type="module">
  import { createApp } from 'vue'   // a *bare* specifier
  console.log(createApp)
</script>
```

Serve nó bằng bất kỳ static server nào (`npx serve raw-esm`) rồi mở lên. Browser ném ra:

```text
Uncaught TypeError: Failed to resolve module specifier "vue".
Relative references must start with either "/", "./", or "../".
```

Đó là toàn bộ vấn đề gói trong một error. Native ESM loader của browser sẽ vui vẻ fetch
`import './foo.js'` hay `import '/src/main.js'` — đó là các URL. Nhưng `import 'vue'` là một **bare specifier**,
và browser không hề biết `vue` nằm ở đâu. Node giải chuyện này bằng filesystem resolution; browser thì cố ý
không làm vậy.

Giờ đổi import thành một path thật, và nó chạy:

```html
<script type="module">
  import { createApp } from '/node_modules/.vite/deps/vue.js'  // a real URL
</script>
```

> 🧠 **Mental model:** về bản chất, dev server của Vite là **một thứ rewrite `import 'vue'` thành
> `import '/node_modules/.vite/deps/vue.js?v=hash'` on the fly** — và pre-build sẵn file đó để nó tồn tại.
> Plugin import-analysis (Ch 3) làm phần rewrite; optimizer (Ch 5) build ra file. Hai phần ba cuốn sách này
> là phần khai triển của đúng một câu đó.

```text
  what you write            what the browser needs        who fixes it
  ───────────────           ────────────────────────      ─────────────
  import 'vue'        ──►    import '/…/.vite/deps/vue.js'  import-analysis (Ch 3)
  import './App.vue'  ──►    import './App.vue?t=…' + a     transformRequest (Ch 3)
                            response the browser can run    + plugins (Ch 2)
  (the vue.js file)   ──►    must actually exist on disk     optimizer (Ch 5)
```

---

## 0.5 Ôn TypeScript — hai shape bạn sẽ đọc ở khắp nơi

Bạn không cần trò type-level cao siêu cho cuốn sách này (Vite dựa vào conditional types ít hơn nhiều so với,
ví dụ, Hono). Bạn cần thành thạo đúng hai object shape, vì chúng lặp lại trên gần như mọi trang.

**The plugin.** Một Vite plugin là một object với các *hook* optional. Type `Plugin` của Vite extends type
plugin của Rolldown (`packages/vite/src/node/plugin.ts:101`), rồi thêm các hook riêng của Vite như `transform`,
`configResolved`, `configureServer`, và `applyToEnvironment`:

```ts
export interface Plugin<A = any> extends RolldownPlugin<A> { /* … vite extras … */ }
```

Bạn sẽ đọc hàng trăm cái như thế. Ba hook quan trọng nhất cho dev server là bộ ba universal tương thích
Rollup:

```ts
const myPlugin = {
  name: 'demo',
  resolveId(id, importer) { /* turn a specifier into an id (or null) */ },
  load(id)                { /* turn an id into source code (or null)   */ },
  transform(code, id)     { /* rewrite source code (or return null)    */ },
}
```

`resolveId → load → transform` là xương sống của Chapter 3. Thuộc lòng cái thứ tự này.

**The config.** File `vite.config.ts` của bạn export ra một `InlineConfig`. Vite normalize nó thành một
`ResolvedConfig` đã resolve đầy đủ (Ch 2). Khác biệt là quan trọng: user config thì thưa và đầy kiểu "có thể
là một function, có thể là một string"; resolved config thì dày và đoán được. Khi source code đọc `config.root`
hay `config.plugins`, nó đang đọc cái shape *đã resolve*.

> 💡 **Tip:** khi bạn mở một Vite source file và thấy `config: ResolvedConfig`, đó là object sau `resolveConfig`
> — defaults đã điền, plugins đã sắp thứ tự, paths đã absolute. Khi bạn thấy `InlineConfig`, đó là raw user
> input. Phép biến đổi giữa hai bên là `resolveConfig` (`config.ts:1379`), tiết mục chính của Chapter 2.

---

## 0.6 Lab 0b — a real Vite project to poke at

Cuốn sách kèm sẵn một artifact tối giản ở `labs/vite-hello/`. Tạo nó (hoặc copy từ đó) rồi chạy:

```bash
pnpm create vite@latest vite-hello -- --template vanilla-ts
cd vite-hello && pnpm install
pnpm dev                       # vite dev server — note the startup time
```

Mở URL được in ra, rồi mở tab **Network** trong browser devtools và reload. Bạn sẽ thấy một thứ rất lộ:
browser fetch `main.ts`, rồi `counter.ts`, rồi `style.css`, rồi một request tới thứ gì đó dưới
`/node_modules/.vite/deps/`. **Mỗi module là một request riêng.** Chẳng có gì được bundle cả.

> 🧪 **Record in `labs/lab0-build.md`:** thời gian startup của dev server và vài module URL đầu tiên từ tab
> Network. Expected: startup dưới một giây kể cả cold start, và bạn thấy từng module `.ts` được fetch tách
> riêng — chính là cái native-ESM dev server từ §0.4, đang chạy trực tiếp. Cứ để tab đó mở; Chapter 3 sẽ
> giải thích từng cái request đó.

---

## 0.7 Checkpoint

1. Repo đã pin đòi hỏi version Node và package-manager nào, và điều đó được khai báo ở đâu?
2. Trong một câu, *bare specifier* là gì và vì sao một browser thuần từ chối nó?
3. Kể tên hai bundler mà Vite v8 ship kèm và việc riêng của mỗi cái.
4. Đọc thuộc lòng thứ tự hook `resolveId → load → transform`. Cái nào tạo ra source text?
5. Khác biệt giữa `InlineConfig` và `ResolvedConfig` là gì, và function nào chuyển cái này thành cái kia?

> Nếu câu #2 còn mờ, đọc lại §0.4 — nó là hạt giống của cả cuốn sách. Nếu #3 hoặc #5 còn mờ, bạn sẽ gặp lại
> cả hai lần lượt ở Chapter 5 và Chapter 2; ghi chú lại rồi đi tiếp.

---

## 🔌 Connect to your past (mang / temlet)

Bạn đã thấm vấn đề của §0.4 mà chưa gọi tên nó. Trong **temlet**, khi bạn rời Next.js, *một cái gì đó* phải
tiếp tục biến `import` của một component thành thứ mà browser hay một Tauri webview có thể load — Next làm
điều đó một cách vô hình bằng compiler riêng của nó; dưới Tauri, cái "một cái gì đó" ấy chính là Vite. Trong
**mang**, lý do cái command-K shell của bạn boot tức thì trong dev — kể cả khi đã đăng ký cả tá micro-app —
chính xác là vì Vite *không bundle chúng* để khởi động: nó serve từng module theo yêu cầu và chỉ động tới
những module mà view hiện tại thực sự import. Cái "instant dev server" mà bạn vẫn tận hưởng không phải là một
tối ưu tốc độ gắn thêm lên một bundler; nó là một *kiến trúc khác* mà phần còn lại của cuốn sách sẽ tháo tung
ra. Đến cuối sách bạn sẽ nhìn được cold-start trace của mang và nói chính xác request nào chạm vào
`transformRequest` và request nào chạm vào cache deps đã pre-bundle.

**Next:** [Chapter 1 — Mental Model & Repo Map →](01-mental-model-and-repo-map.md)
