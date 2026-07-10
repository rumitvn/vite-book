# Chapter 5 — Dependency Pre-Bundling (the Optimizer)

> **Goal:** Hiểu đúng một thứ mà Vite *thật sự* bundle trong development, và vì sao. Ta đọc optimizer:
> vì sao `node_modules` của bạn phải được pre-process trước request đầu tiên, cái **esbuild scan** phát
> hiện dependencies, cái **Rolldown bundle** sinh ra các file `deps/` được cache (một thay đổi ở v8), cái
> content hash để validate cache, và cú discovery giữa chừng session thỉnh thoảng gây ra một lần reload.
> Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 5.1 Vì sao quan trọng

Chương 3 đã bán cho bạn ý "Vite không bao giờ bundle trong dev." Đúng — với code *của bạn*. Nhưng nó sai
hoàn toàn với dependencies của bạn — và cái ngoại lệ này là load-bearing. Có hai vấn đề buộc phải làm vậy:

1. **Nhiều dependency vẫn ship CommonJS** (hoặc trộn lẫn). Native ESM loader của trình duyệt không chạy được
   `module.exports`. Phải có thứ gì đó convert CJS → ESM trước khi trình duyệt nhìn thấy nó.
2. **Một dep đơn lẻ có thể nổ ra thành hàng trăm internal module.** `lodash-es` cỡ ~600 file. Serve
   unbundled thì đó là 600 HTTP request cho một `import { debounce }`. Kể cả trên HTTP/2 thì đó vẫn là một
   waterfall phá nát dev startup.

Pre-bundling chữa cả hai: convert mỗi dependency thành một file ESM duy nhất, cache trên disk dưới
`node_modules/.vite/deps/`. Cái import-analysis rewrite ở §3.5 sau đó trỏ `import 'vue'` vào đúng file đó.
Đây là chương giải thích cái URL `/node_modules/.vite/deps/vue.js?v=<hash>` mà bạn đã thấy từ Chương 0.

> 🧠 **Mental model:** optimizer là "bundle phần chán và ổn định (deps) một lần; serve phần thú vị và hay
> đổi (code của bạn) unbundled." Deps hiếm khi đổi và thì rất to; code của bạn đổi liên tục và thì nhỏ. Vite
> bundle đúng cái nửa mà việc bundling đáng công.

---

## 5.2 Chia đôi hai bundler (và một cú gotcha ở v8)

Pre-bundling có hai phase, và ở v8 chúng dùng **hai công cụ khác nhau**:

- **Scan — esbuild.** Một pass nhanh quét qua source của bạn để phát hiện những bare import mà bạn thật sự
  dùng. Được lái bởi `scanImports` (`packages/vite/src/node/optimizer/scan.ts:113`), nó spin up một esbuild
  context và gọi `context.build()` (`scan.ts:161`) thuần túy để crawl imports — nó vứt output đi và chỉ giữ
  lại danh sách các specifier phát hiện được.
- **Bundle — Rolldown.** Các dep phát hiện được sau đó được bundle bởi **Rolldown**, không phải esbuild.
  Optimizer import `rolldown` trực tiếp (`optimizer/index.ts:13`) và chạy nó qua `prepareRolldownOptimizerRun`
  (`optimizer/index.ts:761`) với `rolldownDepPlugin` (`optimizer/index.ts:42`). Cái config field cũ
  `esbuildOptions` giờ đã **deprecated in favor of `rolldownOptions`** (`optimizer/index.ts:102`).

> ⚠️ **Các comment nói dối.** Nhiều comment trong `optimizer/index.ts` vẫn ghi "Perform a fast scan using
> esbuild" và "We prebundle dependencies with esbuild" (`optimizer/index.ts:448`, `:543`). Cái *scan* thì
> vẫn là esbuild; cái *bundle* thì giờ là Rolldown. Đây chính xác là kiểu drift mà bạn học được cách đừng
> tin trong một from-the-source read: khi một comment và các import bất đồng, hãy tin các import. (`grep -n "rolldown"
> optimizer/index.ts` chốt lại chuyện này.)

```text
   your src ──► esbuild scan ──► { 'vue', 'lodash-es', … }   (scan.ts:113)
   (scan.ts)     discovers deps          │
                                         ▼
                         Rolldown bundle each dep        (optimizer/index.ts: prepareRolldownOptimizerRun)
                                         │
                                         ▼
                node_modules/.vite/deps/vue.js  +  _metadata.json (hash)
                                         │
                import-analysis rewrites import 'vue' → /…/.vite/deps/vue.js?v=<hash>  (§3.5)
```

---

## 5.3 Luồng chạy: scan → bundle → cache

`optimizeDeps` (`packages/vite/src/node/optimizer/index.ts:283`) là entry point, chạy một lần lúc server
start. Trình tự:

1. **Discover.** `discoverProjectDependencies` (`optimizer/index.ts:451`) bọc `scanImports` để sinh ra danh
   sách dep ban đầu từ các entry point của bạn.
2. **Bundle.** Mỗi dep phát hiện được trở thành một file ESM đã bundle, ghi vào `node_modules/.vite/deps/`.
3. **Record metadata.** Một `_metadata.json` được ghi kèm bên cạnh, map mỗi dep tới output file của nó và
   cái content hash tổng.

Biến thể lazy `runOptimizeDeps` (`optimizer/index.ts:511`) mới là cái làm chuyện này ăn khớp đẹp với dev
server chạy on-demand: việc bundling có thể được kích hoạt và await chỉ khi thật sự cần, thay vì block
startup một cách vô điều kiện.

> 💡 **Tip:** lần `pnpm dev` đầu tiên sau khi cài một dependency mới sẽ hơi chậm hơn — đó là optimizer đang
> bundle nó. Những lần start sau thì tức thì nhờ cú hash check ở §5.4. Nếu bạn thấy "new dependencies
> optimized" + một page reload trong terminal, đó là §5.5 đang khai hỏa.

---

## 5.4 Cái hash: khi nào cache còn hợp lệ?

Bundle lại mọi dep ở mỗi lần start thì vứt bỏ toàn bộ ý nghĩa. `getDepHash`
(`packages/vite/src/node/optimizer/index.ts:1344`) tính một hash từ những input mà nếu đổi sẽ đổi output —
chủ yếu là **lockfile** và **config** liên quan của bạn:

```ts
function getDepHash(environment: Environment): {
  lockfileHash: string
  configHash: string
  hash: string
}
```

Cái `hash` gộp đó được lưu trong `_metadata.json`. Ở lần start kế tiếp, Vite tính lại nó và so sánh: nếu
khớp, cái cache `deps/` đang có được tái dùng nguyên xi và startup tức thì; nếu khác (bạn thêm một
dependency, bump một version, hay đổi optimizer config), cache đã stale và deps được bundle lại.

Cũng chính cái hash đó là `?v=<hash>` bạn thấy trong các dep URL (§3.5). Vì hash chỉ đổi khi deps đổi, trình
duyệt có thể cache `vue.js?v=8a3f1c2b` với `Cache-Control: immutable` (§3.6) và không bao giờ re-request nó
cho tới khi hash lật.

> 🧠 **Mental model:** cái hash là một **content fingerprint của "cái gì có thể đổi bundle."** Lockfile +
> config vào, một string ra. Nó vừa là cache-validity check (phía server: rebuild hay không) vừa là
> cache-busting key (phía browser: cái `?v=`). Một hash, hai lớp cache — đúng cái mẹo bạn đã thấy với etag ở
> §3.6, áp dụng cho deps.

---

## 5.5 Discovery giữa chừng session: cú reload đáng sợ

Cái scan (§5.2) nhanh nhưng không đầy đủ — nó có thể bỏ sót những dep chỉ xuất hiện sau dynamic import hay
các nhánh code có điều kiện. Nên trong lúc dev, nếu `transformRequest` gặp một bare import mà *không* được
pre-bundle, optimizer phát hiện nó on the fly, bundle nó, và — vì dep graph và do đó cái hash đã đổi — kích
hoạt một **full page reload** để trình duyệt re-fetch mọi thứ theo các hashed URL mới.

Đây là cái message "new dependencies optimized, reloading". Nó hiếm trong một project ổn định và hay gặp
ngay sau khi bạn thêm một import vào một package hoàn toàn mới. Cú reload này chính là cùng đường
`full-reload` từ §4.2 — nhưng do optimizer gây ra, chứ không phải do một HMR boundary bị từ chối.

> 📌 Đây là một trong bốn nguyên nhân invalidation liệt kê trong cái comment lớn ở đầu `transformRequest`
> (`transformRequest.ts:92`): *"A full reload because of pre-bundling newly discovered deps."* Dev server và
> optimizer coupled chặt đúng ngay chỗ này — một dep bị bỏ sót là optimizer thò tay ngược lại vào request
> pipeline và nói "khoan, tôi vừa đổi cả thế giới, làm lại từ đầu."

---

## 5.6 Lab 5 — xem một dep được optimize

Với `labs/vite-hello`, quan sát cache và một cú discovery giữa chừng session:

```bash
cd labs/vite-hello
rm -rf node_modules/.vite          # clear the optimizer cache
DEBUG=vite:deps pnpm dev           # first start re-bundles → watch the log
# then, while the server runs, add `import { debounce } from 'lodash-es'`
# to src/main.ts and use it — watch for "new dependencies optimized"
ls node_modules/.vite/deps         # see the bundled files + _metadata.json
```

> 🧪 **Record in `labs/lab5-optimizer.md`:** nội dung của `node_modules/.vite/deps/` (đặc biệt là hash trong
> `_metadata.json`), và chuyện gì xảy ra trong terminal + browser khi bạn thêm `lodash-es`. Expected: thư
> mục deps chứa một file `.js` đã bundle cho mỗi dependency cộng với `_metadata.json`; thêm một dep hoàn
> toàn mới sẽ kích hoạt "new dependencies optimized" và một full reload (§5.5). Restart server với dep đã có
> sẵn thì startup tức thì — cái hash ở §5.4 khớp.

---

## 5.7 Checkpoint

1. Vì sao Vite pre-bundle dependencies trong khi nó từ chối bundle code của chính bạn? Nêu hai lý do.
2. Ở v8, công cụ nào *scan* và công cụ nào *bundle*? Vì sao đọc các import đáng tin hơn các comment ở đây?
3. `getDepHash` hash cái gì, và cái hash sinh ra làm hai cache job riêng biệt nào?
4. `?v=<hash>` trong một dep URL là gì, và vì sao nó cho phép trình duyệt cache deps dưới dạng `immutable`?
5. Cái gì gây ra cú full reload "new dependencies optimized", và nó liên quan thế nào tới các nguyên nhân
   invalidation của `transformRequest`?

> Nếu câu #2 làm bạn bất ngờ, đó là cú migration Rolldown ở v8 — đọc lại §5.2 và chạy cái `grep`. Nếu câu #3
> còn lung lay, đọc lại §5.4 cùng với §3.6; cái hash và cái etag là cùng một ý tưởng caching ở hai scope.

---

## 🔌 Connect to your past (mang / temlet)

Pre-bundling là đòn bẩy lớn nhất cho dev startup của **mang**. Một micro-app shell kéo vào rất nhiều shared
vendor code (một UI kit, một date lib, một icon set); serve unbundled thì đó là một cơn bão request, nhưng
pre-bundle thì nó co lại còn một nhúm file được cache, `immutable`, dùng chung qua mọi micro-app. Nắm cơ chế
hash, bạn có thể suy luận *khi nào* mang trả cái chi phí re-bundle (bạn bump một shared dep) so với *khi
nào* nó free (lockfile không đổi) — và bạn có thể chặn cú reload giữa chừng session đáng sợ bằng cách đảm
bảo các dep chung của bạn nằm trong entry scan, chứ không giấu sau các dynamic import. Với **temlet**, đây
là phần của toolchain giống nhất với cái Next làm lặng lẽ với vendor chunking của nó — chỉ khác là ở đây bạn
mở được `_metadata.json`, đọc cái hash, và giải thích chính xác vì sao một cold start lại chậm. Bài học tổng
quát — *bundle cái nửa ít đổi, serve cái nửa hay đổi raw* — là một design principle bạn mang được vào bất kỳ
system nào trộn lẫn input đổi-chậm và đổi-nhanh.

**Next:** [Chapter 6 — The Production Build (Rolldown) →](06-production-build-rolldown.md)
