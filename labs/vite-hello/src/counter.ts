// A local module imported by main.ts (Ch 1 trace, Ch 3 pipeline).
//
// In Chapter 4's HMR lab you add the import.meta.hot.accept() block below and
// watch this module hot-swap (a boundary) instead of forcing a full reload.
export function setupCounter(element: HTMLButtonElement): void {
  let counter = 0
  const setCounter = (count: number) => {
    counter = count
    element.textContent = `count is ${counter}`
  }
  element.addEventListener('click', () => setCounter(counter + 1))
  setCounter(0)
}

// --- Chapter 4 lab: uncomment to make this module a self-accepting HMR boundary ---
// if (import.meta.hot) {
//   import.meta.hot.accept(() => console.log('[hmr] counter self-accepted'))
// }
