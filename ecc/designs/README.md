# Saved website designs

Each folder is a complete copy of the design files from `ecc/web/`. To switch back to one, copy its files into `ecc/web/` and redeploy:

    cp ecc/designs/<name>/* ecc/web/ && cd ecc/web && npx -y vercel@65.8.0 deploy --prod --yes

- `research-journal/` (31 Oct 2026): warm paper, serif headlines, thin rules, one ink-blue accent. Saved.
- `modern-fintech/` (31 Oct 2026): cool light background, indigo gradients, rounded cards, key-number tiles above the chart. Saved.
- `almanac/` (31 Oct 2026): Hallmark redesign, Almanac theme. Slate paper, blue-black ink, one chart magenta, Hanken Grotesk / Newsreader / IBM Plex Mono. Live chart in the hero, motion on the charts, sections and tabs. Saved. Copy all files, including tokens.css, base.css and hero.js.
- `almanac-dark/` (31 Oct 2026): the Almanac redesign made darker with more colour (magenta, teal, coral, amber), a price ticker, hero autoplay, count-ups, row staggers and a chart sweep. Saved.
- `console/` (31 Oct 2026): the owner's clone (github.com/Artha1221/artha-site-clone), Hallmark Console theme. Host Grotesk and Atkinson Hyperlegible Mono (self-hosted), graphite with amber and cool blue, ticker, reading panel, per-sector research sections. Live now.
