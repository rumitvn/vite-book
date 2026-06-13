import { defineConfig } from 'vite'

// The artifact's config. Chapters add to `plugins` here:
//   - Ch 2 (§2.5): a spy plugin to watch pre/normal/post transform order.
//   - Ch 8 (§8.3): the buildInfo() virtual-module plugin from ./plugins/build-info.ts.
//
// Enable the manifest for Chapter 6's lab (§6.5):
//   build: { manifest: true }
export default defineConfig({
  // plugins: [],
})
