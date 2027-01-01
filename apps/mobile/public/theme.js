// Loaded by index.html before the first paint; src/lib/theme.ts takes over when the app starts.
try {
  if (localStorage.getItem('homevolve.theme') === 'dark') {
    document.documentElement.dataset.theme = 'dark';
    document.querySelector('meta[name="theme-color"]').content = '#0f1a24';
  }
} catch (e) {
  /* storage is blocked: the light theme stays */
}
