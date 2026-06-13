// vite-hello — the runnable artifact for the Vite Internals Handbook labs.
//
// Run it:    pnpm install && pnpm dev    (serves http://localhost:5173)
// Watch it:  DEBUG=vite:resolve,vite:load,vite:transform,vite:cache pnpm dev
//
// This single entry exercises every layer you read about:
//   - a RELATIVE import → rewritten to a served URL      (Ch 3, §3.5)
//   - a BARE import (lodash-es) → pre-bundled + rewritten (Ch 5, §3.5)
//   - a CSS import → its own module + 304 path            (Ch 3, §3.6)
//   - import.meta.hot acceptance → an HMR boundary        (Ch 4)
import './style.css'
import { setupCounter } from './counter'
// A bare specifier: the optimizer pre-bundles this (Ch 5), import-analysis
// rewrites it to /node_modules/.vite/deps/lodash-es.js?v=<hash> (§3.5).
// (Used lightly so the lab in Ch 5 has a real dep to optimize.)
import { capitalize } from 'lodash-es'

document.querySelector<HTMLHeadingElement>('h1')!.textContent = capitalize('vite from the source')
setupCounter(document.querySelector<HTMLButtonElement>('#counter')!)
