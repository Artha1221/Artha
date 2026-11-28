(() => {
  const key = 'artha-research-theme';
  const root = document.documentElement;
  let preference;
  try {
    preference = localStorage.getItem(key);
  } catch {
    // Theme selection still works for the current page.
  }
  const apply = (mode) => {
    const next = mode === 'light' ? 'light' : 'dark';
    root.dataset.researchTheme = next;
    document.querySelectorAll('[data-theme-opt]').forEach((btn) => {
      btn.setAttribute('aria-pressed', String(btn.dataset.themeOpt === next));
    });
  };
  apply(preference === 'light' ? 'light' : 'dark');

  document.addEventListener('DOMContentLoaded', () => {
    const bar = document.querySelector('.research-theme-bar');
    if (bar) {
      bar.hidden = false;
      apply(root.dataset.researchTheme);
      bar.addEventListener('click', (event) => {
        const btn = event.target.closest('[data-theme-opt]');
        if (!btn) return;
        apply(btn.dataset.themeOpt);
        try {
          localStorage.setItem(key, root.dataset.researchTheme);
        } catch {
          // Keep current session theme if storage is blocked.
        }
        document.dispatchEvent(new Event('research-theme-change'));
      });
    }
  });
})();
