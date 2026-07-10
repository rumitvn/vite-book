# Chapter 8 — Capstone: Write a Plugin & Stay Current

> **Goal:** Ghép tất cả lại. Viết một Vite plugin thật với một **virtual module** — tận dụng `resolveId`,
> `load`, và `transform` từ Chapter 2 cùng dev pipeline từ Chapter 3 — rồi học cách tự đọc hiểu một Vite PR
> đã merge mà không cần trợ giúp, và re-sync lại các citation của cuốn sách này sau khi bạn re-pin sang một
> tag mới hơn. Grounded trên `vitejs/vite` tại **`v8.0.16`** (`f94df87`).

---

## 8.1 Vì sao quan trọng

Bạn đã đọc kỹ cỗ máy; giờ hãy dựng một thứ cắm vào nó. Một plugin chính là bằng chứng cho thấy bạn hiểu
plugin container (Ch 2) và transform pipeline (Ch 3) — và virtual-module là dạng plugin hữu dụng nhất,
đúng cái dạng đứng sau `vite/client`, env injection, và cả tá plugin trong hệ sinh thái. Rồi hai kỹ năng
sẽ giữ cho kiến thức của bạn khỏi mục nát: đọc *các thay đổi* của source (PR), và re-pin lại cuốn sách khi
Vite đổi — mà nó đổi rất nhanh trên nhánh v8.

---

## 8.2 Interface `Plugin`, một lần nữa

Mọi thứ bạn sắp viết đều tuân theo `Plugin` (`packages/vite/src/node/plugin.ts:101`), interface này extend
plugin type của Rolldown rồi thêm các hook của Vite. Bốn hook bạn đã gặp gánh gần như toàn bộ plugin thực tế:

| Hook | Strategy (§2.4) | Việc nó làm |
|------|-----------------|-----|
| `resolveId(id, importer)` | first-wins | nhận một specifier, trả về một id (hoặc `null`) |
| `load(id)` | first-wins | tạo source cho một id bạn đã nhận (hoặc `null`) |
| `transform(code, id)` | fold | rewrite source mà bạn không nhất thiết đã nhận |
| `configResolved(config)` | — | bắt lấy `ResolvedConfig` (Ch 2) cho các hook sau |

Thêm `enforce: 'pre' | 'post'` để điều khiển bạn chèn vào chỗ nào trong pipeline (§2.3), và `applyToEnvironment`
để opt in/out theo từng environment (§7.5).

---

## 8.3 Capstone plugin — một virtual module

Một *virtual module* là một module không có file nào trên disk — plugin của bạn tự bịa ra cả id lẫn nội dung
của nó. Quy ước (mà bạn có thể tự kiểm chứng với bất kỳ plugin built-in nào): một id public như
`virtual:build-info`, resolve thành một internal id có tiền tố `\0` để không plugin nào khác hay filesystem
đụng vào nó.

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

Nối dây nó lại và import virtual module đó từ app của bạn:

```ts
// vite.config.ts
import { buildInfo } from './plugins/build-info'
export default { plugins: [buildInfo()] }

// src/main.ts
import { buildMode, builtAt } from 'virtual:build-info'
console.log(buildMode, builtAt)
```

Lần theo chuyện gì xảy ra, đối chiếu với Chapter 3: browser request cái URL đã được rewrite cho
`virtual:build-info`; `transformRequest` → `resolveId` trả về `\0`-id của bạn (nên filesystem fallback trong
`loadAndTransform`, `transformRequest.ts:284`, bị bỏ qua); `load` trả về source bạn đã tạo; `import-analysis`
(§3.5) xử lý nó như bất kỳ module nào khác rồi bỏ vào graph. Bạn vừa chèn một node vào graph của dev server
mà node đó không tương ứng với file nào. Đó là toàn bộ pattern.

> 💡 **Tip:** tiền tố `\0` (null byte) là quy ước của Rollup/Rolldown, mang nghĩa "internal id — đừng resolve
> ra file, đừng lộ trong sourcemap." Transform middleware thậm chí có một chỗ swap placeholder cho nó
> (`server/middlewares/transform.ts` `unwrapId`), vì một `\0` không sống sót qua một URL được. Dùng nó cho
> mọi virtual id.

---

## 8.4 Lab 8a — dựng plugin, xem nó resolve

```bash
cd labs/vite-hello
# add plugins/build-info.ts (above), wire it in vite.config.ts, import it in main.ts
DEBUG=vite:resolve,vite:load pnpm dev
# load the page, watch the terminal, then run: pnpm build
```

> 🧪 **Record in `labs/lab8-capstone.md`:** các dòng `vite:resolve`/`vite:load` cho `virtual:build-info`,
> và giá trị `buildMode` mà console log ra ở dev so với sau `pnpm build && pnpm preview`. Kỳ vọng: ở dev,
> `buildMode === 'development'`; trong một bundle đã build+preview, `'production'` — chứng minh hook
> `configResolved` của bạn đã thấy command lật cờ từ §6.2, và cùng một plugin đó chạy ở cả dev server lẫn
> Rolldown build. Bạn đã tận dụng Ch 2, 3, và 6 chỉ trong mười lăm dòng.

---

## 8.5 Đọc một PR thật mà không cần trợ giúp

Bài kiểm tra literacy cuối cùng: mở một Vite PR đã merge và hiểu nó mà không cần ai giúp. Một phương pháp
lặp lại được:

```bash
# from the vite clone
gh pr list --repo vitejs/vite --state merged --limit 20
gh pr view <number> --repo vitejs/vite          # title, description, discussion
gh pr diff <number> --repo vitejs/vite          # the actual change
```

Với mỗi PR, trả lời bốn câu hỏi, ánh xạ nó ngược lại về cuốn sách này:

1. **Layer nào?** Server, plugin container, module graph, optimizer, build, environments? (Bản đồ ở Ch 1.)
2. **File nào?** Chúng có khớp citation của một chapter không? Mở chúng trong clone.
3. **Invariant nào đã đổi?** Một cache key mới, một hook order mới, một environment field mới?
4. **Bạn có đoán được cách fix không?** Với những gì bạn biết, thay đổi đó có "hiển nhiên khi nhìn lại" không?

> 🔎 Những PR đầu tiên nên đọc là những cái đụng vào các file bạn giờ đã nắm cứng: `server/transformRequest.ts`,
> `plugins/importAnalysis.ts`, `server/hmr.ts`, hay bất cứ gì dưới `optimizer/`. Bạn sẽ thấy diff dễ đọc vì
> bạn đã đọc phần code xung quanh rồi.

---

## 8.6 Giữ cho cập nhật: re-pin lại cuốn sách

Vite v8 chạy nhanh, còn Rolldown nhanh hơn. Khi bạn re-pin, **line number sẽ trôi** và API có thể dịch chuyển.
Quy trình re-sync:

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

> ⚠️ **Watch for architectural drift, not just line drift.** Giữa các lần pin, kiểm tra cụ thể ba thứ,
> vì chúng là biên giới của v8: (a) bundler vẫn còn là Rolldown, và ở version nào (`packages/vite/package.json`)?
> (b) optimizer vẫn scan bằng esbuild và bundle bằng Rolldown (§5.2)? (c) `ssrLoadModule` đã migrate xong
> lên module runner chưa (§7.4)? Nếu bất kỳ cái nào trong số đó đã dịch chuyển, chapter bị ảnh hưởng cần
> nhiều hơn là chỉ bump line-number — hãy đọc lại phần source liên quan.

> 🧪 **Record in `labs/lab8-capstone.md`:** tag stable mới nhất tại thời điểm bạn đọc dòng này, và liệu ba
> invariant ở §8.6 có còn đúng không. Ghi chú đó chính là changelog cá nhân của bạn đối chiếu với cuốn sách.

---

## 8.7 Checkpoint

1. Kể tên bốn plugin hook bạn đã dùng trong capstone và strategy (first-wins hay fold) của mỗi cái.
2. Vì sao một virtual module resolve thành một id có tiền tố `\0`, và thiếu nó thì cái gì sẽ hỏng?
3. Lần theo một request cho `virtual:build-info` qua `transformRequest` — bước nào bị bỏ qua, và vì sao?
4. Đưa ra bốn câu hỏi bạn tự hỏi khi đọc một Vite PR, và artifact ở Chapter 1 bạn sẽ tra cứu đầu tiên.
5. Liệt kê ba architectural invariant cần kiểm tra lại khi re-pin, và vì sao mỗi cái là biên giới của v8.

> Nếu câu #3 còn lung lay, đọc lại phần trace ở §8.3 song song với §3.3 — virtual module là bài tập sạch sẽ
> nhất có thể của pipeline. Bạn đã đọc hết cuốn sách; thứ tiếp theo cần đọc chính là source.

---

## 🔌 Connect to your past (mang / temlet)

Bạn bước vào với khả năng *dùng* Vite; bạn rời đi với khả năng *mở rộng* và *lý giải* về nó. Với **mang**,
virtual-module là thứ dùng được ngay: một module `virtual:registered-apps` mà plugin của bạn sinh ra từ
registry của các micro-app nghĩa là command-K shell của bạn import danh sách app từ một module không tồn tại
trên disk — được sinh lại khi có thay đổi, hot-reload, type-safe. Đó là một kiến trúc sạch hơn nhiều so với
một file generated mà bạn phải giữ đồng bộ bằng tay. Với **temlet**, kỹ năng đọc PR chính là thứ giữ cho
Tauri frontend toolchain khỏi lại trở thành một hộp đen: khi một bản upgrade Vite đổi build output, bạn có
thể đọc PR, ánh xạ nó về một chapter, và biết được `dist/` của mình có đổi hay không. Còn quy trình re-pin
là thói quen giữ cho tất cả những điều này vẫn đúng một năm nữa kể từ giờ. Bài học sâu nhất là cái vượt ra
ngoài Vite: *bạn đọc được bất kỳ tool nào từ source của nó nếu bạn biết các layer, hot path, và các đường
nối (seam) của nó* — đúng là cái tám chapter vừa rồi đã trao cho bạn về Vite.

---

*You've reached the end. Re-read anything shaky against the source, do the labs you skipped, and then go
read a PR. A RumitX publication · [rumitx.com](https://rumitx.com)*
