# Chapter 4 — HMR: Boundary Propagation & `import.meta.hot`

> **Goal:** Hiểu một file vừa save biến thành hot update thay vì full reload như thế nào. Ta lần theo đường đi
> từ file watcher qua `handleHMRUpdate` → `updateModules` → `propagateUpdate` (cú duyệt importer đi tìm một
> *accepting boundary*), qua WebSocket channel mang update đi, rồi tới `import.meta.hot` API phía client thực
> sự áp update đó. Grounded in `vitejs/vite` at **`v8.0.16`** (`f94df87`).

---

## 4.1 Vì sao quan trọng

HMR là tính năng bạn cảm nhận nhiều nhất mà lại hiểu ít nhất. Bạn save một file; component cập nhật mà state
vẫn còn nguyên; bạn không mất vị trí scroll hay cái form đang điền dở. Khi nó chạy đúng thì nó vô hình; khi nó
hỏng (một cú full reload, một module cũ mèm) thì bạn chẳng biết vì sao. Cơ chế bên trong là một cú duyệt graph
chính xác trên module graph ở Chương 3, và một khi đọc được nó, câu hỏi "sao cái edit đó lại reload cả trang?"
trở thành một câu hỏi có *đáp án tra được* thay vì chỉ nhún vai.

Tất cả gói gọn trong một ý: **một update lan ngược lên chuỗi importer cho tới khi gặp một module đã nói "tôi
xử lý được thay đổi ở dependency của mình." Module đó là boundary. Nếu cú duyệt leo tới một module không có
importer nào và cũng không accept gì, thì không có boundary — và Vite rơi về full reload.**

---

## 4.2 The trigger: một file vừa đổi

Vite theo dõi các file source của bạn (chokidar). Khi một file đổi, watcher gọi `handleHMRUpdate`
(`packages/vite/src/node/server/hmr.ts:380`):

```ts
export async function handleHMRUpdate(
  type: 'create' | 'delete' | 'update',
  file: string,
  server: ViteDevServer,
): Promise<void>
```

Nó tra xem file đó sinh ra (những) module node nào (một file có thể map ra nhiều — nhớ lại `fileToModulesMap`
ở §3.4), chạy các plugin hook `handleHotUpdate`/`hotUpdate` nếu có để tuỳ biến tập module đó, rồi bàn giao
cho `updateModules` (`hmr.ts:642`) lo phần việc thật:

```ts
export function updateModules(
  environment: DevEnvironment,
  file: string,
  modules: EnvironmentModuleNode[],
  timestamp: number,
  // …
)
```

`updateModules` làm ba việc: **invalidate** từng module đã đổi (xoá `transformResult` của nó để request kế
tiếp phải re-transform — §3.6), **compute boundaries** bằng cách gọi `propagateUpdate` cho mỗi module, rồi
hoặc gửi một danh sách message `update` qua WebSocket, hoặc — nếu có module nào đâm vào ngõ cụt — gửi đúng một
message `full-reload`.

---

## 4.3 `propagateUpdate`: cú duyệt importer

Đây là trái tim của HMR (`hmr.ts:768`). Cho một node vừa đổi, duyệt *ngược lên* qua các `importers` của nó để
tìm một boundary. Hãy đọc nó như một cú tìm kiếm đệ quy với bốn điều kiện thoát:

```ts
function propagateUpdate(node, traversedModules, boundaries, currentChain): HasDeadEnd {
  // (a) the module accepts its own updates → it IS the boundary
  if (node.isSelfAccepting) { boundaries.push({ boundary: node, acceptedVia: node }); return false }

  // (b) no importers and doesn't accept → dead end → caller must full-reload
  if (!node.acceptedHmrExports && !node.importers.size) { return true }

  // (c) walk each importer
  for (const importer of node.importers) {
    if (importer.acceptedHmrDeps.has(node)) {        // importer accepts THIS dep → boundary
      boundaries.push({ boundary: importer, acceptedVia: node }); continue
    }
    // (d) otherwise recurse up; if any branch dead-ends, the whole update dead-ends
    if (propagateUpdate(importer, traversedModules, boundaries, …)) return true
  }
  return false
}
```

Bốn trường hợp (diễn giải lại từ source — `hmr.ts:791`, `:816`, `:824`, `:847`):

| Case | Source line | Meaning | Result |
|------|-------------|---------|--------|
| (a) self-accepting | `hmr.ts:791` | module vừa đổi đã gọi `import.meta.hot.accept()` | nó là boundary; dừng |
| (b) no importers, no accept | `hmr.ts:816` | đỉnh chuỗi, không ai xử lý | **dead end → full reload** |
| (c) importer accepts this dep | `hmr.ts:824` | một parent đã gọi `accept(['./dep'], …)` | parent là boundary; dừng nhánh này |
| (d) keep climbing | `hmr.ts:847` | ở đây không ai accept; thử các importer của họ | recurse |

```text
   edit counter.ts
        │ propagateUpdate walks UP the importers
        ▼
   counter.ts ──importer──► main.ts ──importer──► (entry, no importers)
        │                      │                        │
   self-accept?            accepts './counter'?     no accept + no importers
     no                       maybe                      → DEAD END
        └─ climb ──────────────┘                         → full-reload
                if main.ts accepted ./counter → main.ts is the boundary,
                send { type:'update', path:/src/main.ts, acceptedPath:/src/counter.ts }
```

> 🧠 **Mental model:** HMR là một **cú đi tìm người lớn chịu trách nhiệm**. Module vừa đổi hỏi "tôi tự lo được
> cái này không?" (self-accept). Nếu không, nó hỏi từng parent "anh có accept thay đổi ở tôi không?" Nếu có một
> parent chịu, thì *chính* parent đó là boundary và chỉ mình nó re-run. Nếu cú tìm kiếm leo hết đường lên tới
> một module không có importer nào và chẳng ai accept, thì trong phòng không có người lớn — full reload. Đó là
> lý do một leaf component có `accept()` thì hot-swap được, còn sửa một shared util không có accept handler thì
> reload cả trang.

---

## 4.4 The channel and the client

Khi `updateModules` đã có các boundary, nó serialize chúng rồi đẩy xuống **WebSocket** do
`createWebSocketServer` tạo ra (`packages/vite/src/node/server/ws.ts:118`). Message có cấu trúc rõ ràng — với
một hot update thì đại khái là `{ type: 'update', updates: [{ type: 'js-update', path, acceptedPath, timestamp }] }`;
với một ngõ cụt thì là `{ type: 'full-reload' }`.

Phía browser, client được inject vào app của bạn (`packages/vite/src/client/client.ts`) chạy một
`HMRClient` (`packages/vite/src/shared/hmr.ts:170`), lắng nghe các message này. Khi một `js-update` tới, nó
re-import module `acceptedPath` (kèm một `?t=<timestamp>` mới để browser fetch phiên bản mới chứ không lấy từ
cache — §3.5) rồi gọi accept callback mà module đã đăng ký.

Chỗ đăng ký đó chính là `import.meta.hot` API, được cài đặt bởi `HMRContext`
(`packages/vite/src/shared/hmr.ts:24`):

```ts
// in your module:
if (import.meta.hot) {
  import.meta.hot.accept((newModule) => {
    // newModule is the freshly-imported version — swap it in, keep state
  })
}
```

`accept()` không kèm dep sẽ set `isSelfAccepting` (case a); `accept(['./dep'], cb)` thêm vào
`acceptedHmrDeps` của importer (case c); `dispose()` cho bạn dọn dẹp side effect trước khi swap; `invalidate()`
cho một module bỏ cuộc và đẩy update lan tiếp lên trên. Mọi field trên module node ở §3.4
(`isSelfAccepting`, `acceptedHmrDeps`, `acceptedHmrExports`) đều được set bởi đúng các lời gọi client này,
rồi ghi lại trong `import-analysis` (§3.5).

> 💡 **Tip:** các framework đã đấu dây `import.meta.hot.accept` sẵn cho bạn — `@vitejs/plugin-react` và plugin
> của Vue inject phần glue self-accepting vào component, đó là lý do *các* component của bạn hot-swap được mà
> bạn không phải viết một lời gọi `accept` nào. Còn khi bạn viết một util `.ts` thuần không có framework plugin,
> nó chẳng có accept handler — nên sửa nó là kích hoạt case (d)→(b) và reload. Sự bất đối xứng đó không phải
> bug; nó chính là cú tìm boundary.

---

## 4.5 Lab 4 — làm cho boundary hiện ra

Với `labs/vite-hello` đang chạy, bạn có thể *tận mắt xem* khác biệt giữa một hot update và một full reload.
Thêm một accept handler tường minh vào một module còn module kia thì không:

```ts
// src/counter.ts — add at the bottom:
if (import.meta.hot) {
  import.meta.hot.accept(() => console.log('[hmr] counter self-accepted'))
}
```

```bash
cd labs/vite-hello
DEBUG=vite:hmr pnpm dev
# 1) edit counter.ts (which now self-accepts) and save — watch the terminal + browser console
# 2) remove the accept block, edit counter.ts again — compare
```

> 🧪 **Record in `labs/lab4-hmr.md`:** log `vite:hmr` và hành vi browser cho cả hai trường hợp. Expected:
> *khi có* accept block, bạn thấy một `update` (log `[hmr] counter self-accepted` chạy, không reload —
> case a); *khi không có* nó, cú duyệt leo lên tới một đỉnh không accept và bạn nhận một `full-reload` (case b).
> Bạn vừa biến cú tìm boundary của `propagateUpdate` thành thứ quan sát được.

---

## 4.6 Checkpoint

1. Kể tên ba hàm trong đường đi HMR phía server, theo thứ tự, và mỗi hàm đóng góp gì.
2. Nêu bốn điều kiện thoát của `propagateUpdate`. Cái nào gây ra full reload?
3. "Accepting boundary" là gì, và hai field nào trên module node có thể đánh dấu một cái?
4. Server gửi gì qua WebSocket cho một hot update so với một ngõ cụt?
5. Vì sao các component của framework hot-swap được mà bạn không viết `import.meta.hot.accept`, còn một util
   thuần lại thường buộc phải reload?

> Nếu câu #2 còn mờ, đọc lại §4.3 và cái bảng — bốn trường hợp đó chính là toàn bộ thuật toán. Nếu câu #5 còn
> mờ, đọc lại tip ở §4.4 cùng với §3.5; các accept handler được ghi lại lúc import-analysis, nên hai chương nối
> nhau ở đó.

---

## 🔌 Connect to your past (mang / temlet)

HMR đúng là cái tính chất **mang** cần, và cũng là cái mà các kiến trúc micro-frontend hay làm hỏng trong lịch
sử: bạn muốn sửa một micro-app rồi hot-swap *đúng mình app đó*, chứ không thổi bay state của shell hay các
view đang mount của các app khác. Cú tìm boundary của `propagateUpdate` chính là cơ chế làm được điều đó — nếu
entry của mỗi micro-app tự self-accept (hoặc shell của bạn đăng ký `accept(['./app-x'])`), thì một edit dừng
lại ngay tại boundary đó và cái command-K shell không bao giờ reload. Nắm được thuật toán, bạn có thể *thiết kế*
hợp đồng micro-app của mình sao cho update luôn cục bộ: cho mỗi app một entry self-accepting là bạn đã biến HMR
của mang từ "cầu cho nó đừng full-reload" thành một tính chất bạn kiểm soát được. Với **temlet** dưới Tauri,
WebSocket channel chạy giữa dev server và webview — khi HMR bỗng dưng full-reload ở đó, giờ bạn biết phải kiểm
tra xem module vừa sửa có boundary nào ở trên nó không, chứ đừng đổ lỗi cho Tauri.

**Next:** [Chapter 5 — Dependency Pre-Bundling (the Optimizer) →](05-dependency-pre-bundling.md)
