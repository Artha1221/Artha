# Artha Design System (`DESIGN.md`)

Authoritative UI reference for `arthaa.xyz`. Every agent (including `gpt-6.3-astra`) **must** follow this system for all frontend pages, widgets, and modals. Legacy beige/cream `tokens.css`/`style.css` surfaces must not be shipped on new or updated pages.

---

## 1. Visual World & Themes

Artha has **two** synchronized visual themes controlled globally by `/research-theme.js` via `document.documentElement.dataset.researchTheme` (`"dark"` default, or `"light"` stored in `localStorage['artha-research-theme']`).

### Obsidian & Liquid Chrome (Default: `dark`)
- **Canvas background (`--ar-bg`)**: `#060709` with top ambient radial wash `radial-gradient(ellipse 84% 44% at 50% -10%, rgba(226, 232, 240, 0.085), transparent 68%)`
- **Primary surface (`--ar-surface`)**: `#0D0F14` (subtle chrome top sheen where elevated: `linear-gradient(180deg, rgba(255, 255, 255, 0.045) 0%, rgba(13, 15, 20, 0.98) 24%, #0B0D12 100%)`)
- **Secondary / control surface (`--ar-surface-2`)**: `#14171F`
- **Sticky glass nav (`--ar-glass`)**: `rgba(10, 12, 16, 0.86)` with `backdrop-filter: blur(14px)`
- **Hairline borders**: `--ar-border: rgba(226, 232, 240, 0.13)`, `--ar-border-strong: rgba(226, 232, 240, 0.28)`
- **Typography ink**: `--ar-ink: #F8FAFC`, `--ar-ink-2: #CBD5E1`, `--ar-muted: #8A95A8`
- **Liquid chrome primary accent**: `#FFFFFF -> #CBD5E1 -> #E2E8F0` metallic highlight fill with `#07080B` ink (`--ar-accent: #E2E8F0`, `--ar-accent-soft: rgba(226, 232, 240, 0.11)`)
- **Status accents**: Signal / Positive `#34D399` (`rgba(52, 211, 153, 0.14)` bg), Warning `#FBBF24`, Negative `#FB7185`

### Light · Ribbon Glass (`light`)
- **Canvas background (`--ar-bg`)**: `#F7F8FA` with `radial-gradient(ellipse 80% 40% at 50% -12%, rgba(13, 148, 136, 0.06), transparent 65%)`
- **Primary surface (`--ar-surface`)**: `#FFFFFF`
- **Secondary / control surface (`--ar-surface-2`)**: `#F2F4F8`
- **Sticky glass nav (`--ar-glass`)**: `rgba(255, 255, 255, 0.90)` with `backdrop-filter: blur(14px)`
- **Hairline borders**: `--ar-border: #E4E7EC`, `--ar-border-strong: #CBD5E1`
- **Typography ink**: `--ar-ink: #101828`, `--ar-ink-2: #344054`, `--ar-muted: #475467` (minimum 4.5:1 contrast)
- **Teal accent**: `--ar-accent: #0F766E` (hover `#115E59`, 5.47:1 AA contrast with `--ar-accent-ink: #FFFFFF`); decorative brand pip/highlight `#0D9488`; `--ar-accent-soft: rgba(13, 148, 136, 0.10)`
- **Status accents**: Positive `#0F766E`, Warning `#B45309`, Negative `#B91C1C`

---

## 2. Typography (Self-Hosted Only)

Fonts live locally under `ecc/web/fonts/` (never load third-party CDNs):
- **Display / Headings (`--font-display`)**: `"Host Grotesk", "Inter", system-ui, sans-serif` — bold `650–760`, tight tracking `-0.025em` to `-0.035em` (never tighter than `-0.04em`), balanced wrapping.
- **UI & Prose (`--font-ui`)**: `"Inter", system-ui, -apple-system, sans-serif` — body measures `60–75ch`, generous line height `1.5–1.65`.
- **Code, Numbers & Endpoints (`--font-mono`)**: `"IBM Plex Mono", ui-monospace, Consolas, monospace` with `font-variant-numeric: tabular-nums`.

---

## 3. Chrome, Layout & Component Rules

1. **Theme Init Before Paint:** Every HTML shell MUST load `<script src="/research-theme.js"></script>` inside `<head>` so switching pages in dark or light mode never flashes white.
2. **Unified Top Navigation Bar & Theme Switcher:**
   - Sticky frosted nav (`1px solid var(--ar-border)` bottom border) with the `Artha.` wordmark + emerald/chrome pip, `#global-nav-search`, main links (`Screener`, `Watchlist`, `API Docs`, `Feedback`), the compact `Light · Ribbon Glass | Obsidian & Chrome` toggle bar (`.research-theme-bar`), and `Sign in` / `My account`.
3. **Single Elevation Discipline:**
   - Use **1px chrome borders** on cards/panels (`border-radius: 14px`) and crisp subtle shadows (`--shadow`). Do NOT combine heavy blur shadows with harsh outline rings, and do NOT put `>1px` colored left/right accent stripes on cards or callouts.
4. **Zero Filler Copy & Zero Filler Labels:**
   - Do **not** put decorative uppercase kicker/eyebrow labels (`.cr-eyebrow`, `.eyebrow`), stacked explanatory subheadings/blurbs directly beneath `<h1>`/`<h2>`/`<h3>`, boilerplate placeholder copy (`"pending"`, `"coming soon"`), or redundant sector/status pills anywhere on the site — let strong `Host Grotesk` headings carry hierarchy cleanly.
   - Sub-lines, badges, and labels are allowed **only** when they carry specific, non-redundant factual data (ticker, exchange, ISO/display date, numeric count, unit) or an interactive control.
   - Use crisp `16px–18px` `stroke="currentColor"` inline SVGs for UI icons (close, copy, feedback, external link), never raw unicode emoji/glyphs as UI icons.
5. **Forms, Tables & Modals:**
   - Inputs/selects/buttons use `8px–9px` radius, `min-height: 40–44px` (`44px+` on mobile touch targets), subtle `--ar-surface-2` background, clear `:focus-visible` ring, and `16px` font-size on narrow screens (`<=48rem`) to prevent iOS auto-zoom.
   - Tables live inside `.table-wrap` (`overflow-x: auto`, `border: 1px solid var(--ar-border)`, `border-radius: 12px`), `1px` bottom seams, monospace columns for routes/counts/numbers.
   - Code blocks use `--ar-bg` / `--ar-surface-2` contrast containers with clean header bar + Copy button.
6. **Responsive Mobile Parity (`320px`, `390px`, `1280px`):**
   - Multi-column grids collapse cleanly to `1fr` below `860px`; zero horizontal page overflow (`scrollWidth <= innerWidth`).
