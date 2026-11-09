(() => {
  const key = 'artha-research-theme';
  const root = document.documentElement;
  let preference;
  try {
    preference = localStorage.getItem(key);
  } catch {
    // Theme selection still works for the current page.
  }
  root.dataset.researchTheme = preference === 'light' ? 'light' : 'dark';

  document.addEventListener('DOMContentLoaded', () => {
    const select = document.querySelector('.research-theme');
    select.value = root.dataset.researchTheme;
    select.hidden = false;
    select.addEventListener('change', () => {
      root.dataset.researchTheme = select.value;
      try {
        localStorage.setItem(key, select.value);
      } catch {
        // Keep the current page in the chosen theme.
      }
      document.dispatchEvent(new Event('research-theme-change'));
    });
  });
})();
