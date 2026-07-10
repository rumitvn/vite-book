#!/usr/bin/env python3
"""Per-book configuration for the Vite Internals Handbook.

This is the ONLY file that differs between RumitX books. engine.py next to it is
byte-identical everywhere.

Register note (see learning/CLAUDE.md): chapter titles stay in English in both
locales — they name the technology, they match each chapter's H1, and the reader
meets them in the source. Vietnamese carries the prose: descriptions, hero copy,
and UI chrome.
"""

REPO_URL = "https://github.com/rumitvn/vite-book"   # the book's own repo (labs/ blob links)
UPSTREAM = "https://github.com/vitejs/vite"          # the project we study
UPSTREAM_NAME = "vitejs/vite"
PINNED = "v8.0.16"                                   # pinned tag (commit f94df87)
UPSTREAM_PINNED = UPSTREAM + "/tree/" + PINNED

# code-fence languages this book uses beyond the engine's defaults
LANG_LABEL_EXTRA = {
    "rust": "Rust", "rs": "Rust", "toml": "TOML", "jsonc": "jsonc",
    "ts": "TypeScript", "typescript": "TypeScript", "tsx": "TSX",
    "sql": "SQL", "tcl": "Tcl", "make": "Makefile", "y": "Lemon",
}

# (number, stem, flag, {locale: (title, description)})
CHAPTERS = [
    ("00", "00-environment-and-esm-refresher", "Foundation", {
        "en": ("Environment & TS / ESM / Native-Module Refresher",
               "Get a green build of Vite from source with pnpm, and refresh the two pillars Vite stands on — native ESM in the browser (and why bare imports break it) and the TypeScript types that shape the plugin and config API."),
        "vi": ("Environment & TS / ESM / Native-Module Refresher",
               "Dựng một bản build Vite chạy xanh từ source bằng pnpm, rồi ôn lại hai trụ cột mà Vite đứng trên đó — native ESM trong browser (và vì sao bare import làm nó vỡ) cùng các kiểu TypeScript định hình plugin và config API."),
    }),
    ("01", "01-mental-model-and-repo-map", "Foundation", {
        "en": ("Mental Model & Repo Map",
               "Vite's defining split — a native-ESM dev server vs a Rolldown production bundle — the layer model from CLI down to the module graph, and a real end-to-end trace of one browser request for `/src/main.ts`."),
        "vi": ("Mental Model & Repo Map",
               "Điểm chia đôi làm nên Vite — một dev server native-ESM đối lại một production bundle bằng Rolldown — mô hình phân tầng từ CLI xuống tới module graph, và một trace thật từ đầu đến cuối của một request browser cho `/src/main.ts`."),
    }),
    ("02", "02-config-and-the-plugin-container", "Core", {
        "en": ("Config Resolution & the Plugin Container",
               "How `resolveConfig` turns your `vite.config.ts` into a `ResolvedConfig`, how plugins are ordered (pre/normal/post), and the Rollup-compatible, environment-aware plugin container that Chapter 3 runs on."),
        "vi": ("Config Resolution & the Plugin Container",
               "Cách `resolveConfig` biến `vite.config.ts` của bạn thành một `ResolvedConfig`, cách plugin được sắp thứ tự (pre/normal/post), và cái plugin container tương thích Rollup, biết tới environment mà Chapter 3 chạy trên đó."),
    }),
    ("03", "03-the-dev-server-and-module-graph", "★ Flagship", {
        "en": ("The Dev Server, Module Graph & Transform Pipeline",
               "Vite's central abstraction: serve every module on demand. The `transformRequest` pipeline (resolveId → load → transform), the `EnvironmentModuleGraph`, the import-analysis rewrite, and the transform cache — in four case studies."),
        "vi": ("The Dev Server, Module Graph & Transform Pipeline",
               "Lớp trừu tượng trung tâm của Vite: phục vụ mọi module theo yêu cầu. Pipeline `transformRequest` (resolveId → load → transform), `EnvironmentModuleGraph`, bước rewrite import-analysis, và transform cache — qua bốn case study."),
    }),
    ("04", "04-hmr", "Core", {
        "en": ("HMR: Boundary Propagation & import.meta.hot",
               "How a saved file becomes a hot update without a full reload: the file watcher, `propagateUpdate` walking importers to find HMR boundaries, the WebSocket channel, and the `import.meta.hot` client API."),
        "vi": ("HMR: Boundary Propagation & import.meta.hot",
               "Cách một file vừa lưu trở thành một hot update mà không cần reload toàn trang: file watcher, `propagateUpdate` đi ngược các importer để tìm HMR boundary, kênh WebSocket, và client API `import.meta.hot`."),
    }),
    ("05", "05-dependency-pre-bundling", "Core", {
        "en": ("Dependency Pre-Bundling (the Optimizer)",
               "Why Vite pre-bundles your dependencies with esbuild: the dependency scanner, the esbuild bundling pass, the content hash that validates the cache, and on-the-fly discovery of new deps during dev."),
        "vi": ("Dependency Pre-Bundling (the Optimizer)",
               "Vì sao Vite pre-bundle các dependency của bạn bằng esbuild: dependency scanner, lượt bundle bằng esbuild, content hash dùng để xác thực cache, và việc phát hiện dep mới ngay trong lúc dev."),
    }),
    ("06", "06-production-build-rolldown", "Application", {
        "en": ("The Production Build (Rolldown)",
               "One command, an optimized bundle: how Vite drives Rolldown (its Rust-based bundler), maps plugins across the dev/build seam, splits chunks, and emits the manifest your server reads."),
        "vi": ("The Production Build (Rolldown)",
               "Một câu lệnh, một bundle đã tối ưu: cách Vite điều khiển Rolldown (bundler viết bằng Rust của nó), ánh xạ plugin qua ranh giới dev/build, chia chunk, và phát ra manifest mà server của bạn đọc."),
    }),
    ("07", "07-ssr-and-environments", "Application", {
        "en": ("SSR, the Module Runner & the Environment API",
               "Running your code on the server: `ssrTransform`, the module runner, and Vite's Environment API that generalizes “client vs server” into first-class, per-environment pipelines — the web→native seam."),
        "vi": ("SSR, the Module Runner & the Environment API",
               "Chạy code của bạn trên server: `ssrTransform`, module runner, và Environment API của Vite tổng quát hoá “client vs server” thành các pipeline hạng nhất theo từng environment — chính là ranh giới web→native."),
    }),
    ("08", "08-capstone-plugin-and-staying-current", "Mastery", {
        "en": ("Capstone: Write a Plugin & Stay Current",
               "Write a custom plugin with a virtual module, read a real merged Vite PR unaided, and re-sync the book's citations after you re-pin to a newer tag."),
        "vi": ("Capstone: Write a Plugin & Stay Current",
               "Viết một plugin của riêng bạn với một virtual module, tự đọc một PR Vite đã merge mà không cần trợ giúp, và đồng bộ lại các trích dẫn của sách sau khi bạn re-pin sang một tag mới hơn."),
    }),
]

_UI_EN = {
    "chapters": "Chapters", "reference": "Reference", "glossary": "Glossary & Index",
    "glossary_short": "Glossary", "repo": "GitHub repo", "on_this_page": "On this page",
    "previous": "← Previous", "next": "Next →", "home": "Handbook", "chapter": "Chapter",
    "read_chapter": "Read chapter →", "pinned": "pinned", "single_file": "single file",
    "grounded_in": "grounded in",
    "a_publication": 'A <a href="https://rumitx.com" target="_blank" rel="noopener">RumitX</a> '
                     'publication · Edge AI, human-centric design',
}
_UI_VI = {
    "chapters": "Chương", "reference": "Tham khảo", "glossary": "Glossary & Index",
    "glossary_short": "Glossary", "repo": "GitHub repo", "on_this_page": "Trong trang này",
    "previous": "← Trước", "next": "Tiếp →", "home": "Handbook", "chapter": "Chương",
    "read_chapter": "Đọc chương →", "pinned": "pinned", "single_file": "một file",
    "grounded_in": "neo vào",
    "a_publication": 'Một ấn phẩm của <a href="https://rumitx.com" target="_blank" rel="noopener">RumitX</a> '
                     '· Edge AI, human-centric design',
}

COPY = {
    "en": {
        "brand": "Vite Internals Handbook",
        "landing_title": "Vite Internals Handbook · Vite v8.0.16 from the source",
        "meta_description": "A from-the-source handbook on Vite internals — the native-ESM dev server "
                            "and its on-demand transform pipeline, the module graph, HMR, dependency "
                            "pre-bundling with esbuild, the Rolldown production build, and the "
                            "Environment API.",
        "kicker": "● Vite v8.0.16 · TypeScript · from the source",
        "h1": "Understand the dev server,<br>not just run it.",
        "sub": "A from-the-source handbook that turns <code>vitejs/vite</code> into something you "
               "genuinely understand — the <b>native-ESM dev server</b> and its on-demand transform "
               "pipeline, the <code>module graph</code>, hot module replacement, dependency "
               "pre-bundling, the <b>Rolldown</b> production build, and the Environment API. Hands-on, "
               "source-grounded, run live with <code>pnpm</code>.",
        "chips": ["9 chapters · 1 flagship", f"pinned <b>{PINNED}</b>",
                  "labs you run with <b>pnpm &amp; Vite</b>",
                  "bridges <b>Next.js · Tauri · micro-frontends</b>"],
        "cta_start": "Start with Chapter 0 →",
        "cta_flagship": "Jump to the flagship ★",
        "label_curriculum": "The curriculum — depth weighted toward the dev server",
        "label_howto": "How to use this book",
        "how_to_use": [
            {"kicker": "METHOD", "h3": "Read with the source open",
             "p": f"Every chapter cites exact <code>file:line</code> locations in a local clone pinned "
                  f"to {PINNED}. Keep <code>../vite</code> open beside each page. Each chapter ends "
                  f"with checkpoint questions and a “Connect to your past” sidebar tying Vite back to "
                  f"your <b>mang</b> micro-app shell and your <b>temlet</b> Next.js→Tauri / web→native "
                  f"work."},
            {"kicker": "SHAPE", "h3": "Why → model → source → lab",
             "p": "Concept, then a mental model + diagram, then a guided source read, then a hands-on "
                  "lab you run with <code>pnpm</code> and a stated expected result."},
        ],
        "footer_note": "",
        "handbook_sub": f"The complete book in one file — the native-ESM dev server, the transform "
                        f"pipeline and module graph, HMR, dependency pre-bundling, the Rolldown "
                        f"production build, and the Environment API. Grounded in "
                        f"<code>{UPSTREAM_NAME}</code> @ <code>{PINNED}</code>. Use the rail to jump; "
                        f"press the printer icon to save as PDF.",
        "ui": _UI_EN,
    },
    "vi": {
        "brand": "Vite Internals Handbook",
        "landing_title": "Vite Internals Handbook · Đọc Vite v8.0.16 từ source",
        "meta_description": "Cuốn sách đọc thẳng từ source về internals của Vite — dev server "
                            "native-ESM cùng transform pipeline theo yêu cầu, module graph, HMR, "
                            "dependency pre-bundling bằng esbuild, production build bằng Rolldown, "
                            "và Environment API.",
        "kicker": "● Vite v8.0.16 · TypeScript · đọc từ source",
        "h1": "Hiểu cái dev server,<br>không chỉ chạy nó.",
        "sub": "Một cuốn sách đọc thẳng từ source, biến <code>vitejs/vite</code> thành thứ bạn thực sự "
               "hiểu — <b>dev server native-ESM</b> cùng transform pipeline theo yêu cầu của nó, "
               "<code>module graph</code>, hot module replacement, dependency pre-bundling, production "
               "build bằng <b>Rolldown</b>, và Environment API. Thực hành, neo vào source, chạy trực "
               "tiếp với <code>pnpm</code>.",
        "chips": ["9 chương · 1 flagship", f"pinned <b>{PINNED}</b>",
                  "lab bạn chạy với <b>pnpm &amp; Vite</b>",
                  "bắc cầu <b>Next.js · Tauri · micro-frontends</b>"],
        "cta_start": "Bắt đầu từ Chương 0 →",
        "cta_flagship": "Nhảy tới chương flagship ★",
        "label_curriculum": "Lộ trình — chiều sâu dồn vào dev server",
        "label_howto": "Dùng cuốn sách này thế nào",
        "how_to_use": [
            {"kicker": "PHƯƠNG PHÁP", "h3": "Đọc với source mở sẵn bên cạnh",
             "p": f"Mỗi chương trích dẫn chính xác vị trí <code>file:line</code> trong một bản clone "
                  f"local đã pin ở {PINNED}. Hãy mở <code>../vite</code> bên cạnh từng trang. Cuối mỗi "
                  f"chương là các câu hỏi checkpoint và một sidebar “Connect to your past” nối Vite trở "
                  f"lại với <b>mang</b> micro-app shell và công việc <b>temlet</b> Next.js→Tauri / "
                  f"web→native của bạn."},
            {"kicker": "CẤU TRÚC", "h3": "Vì sao → mental model → source → lab",
             "p": "Khái niệm trước, rồi tới mental model kèm diagram, rồi một lượt đọc source có dẫn "
                  "đường, rồi một lab bạn tự chạy với <code>pnpm</code> và một kết quả mong đợi được "
                  "nói rõ."},
        ],
        "footer_note": "",
        "handbook_sub": f"Trọn cuốn sách trong một file — dev server native-ESM, transform pipeline và "
                        f"module graph, HMR, dependency pre-bundling, production build bằng Rolldown, "
                        f"và Environment API. Neo vào <code>{UPSTREAM_NAME}</code> @ <code>{PINNED}</code>. "
                        f"Dùng thanh rail để nhảy chương; bấm icon máy in để lưu PDF.",
        "ui": _UI_VI,
    },
}
