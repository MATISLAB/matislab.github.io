# MATIS Lab Website — Content Templates

Use these templates when adding new **Compact Models** or **Simulation Guides** to `matislab.github.io`.

## 1. Adding a Compact Model (`/models/<slug>`)
1. Copy `templates/model-template.mdx` to `src/content/models/<your-model-slug>.mdx`.
2. Update the frontmatter:
   - `modelId`: e.g. `MATIS-MODEL-03`
   - `title` & `deviceType`: device/model name and stack (e.g. `TiN / Hf₀.₅Zr₀.₅O₂ / Si FeFET`)
   - `deviceClass`: `"Filamentary RRAM"`, `"Diffusive Memristor"`, or `"2D Material"`
   - `simulator`: subset of `["Verilog-A", "NGSPICE", "Keysight ADS", "Python"]`
   - `parameters`: list of `{ symbol, name, defaultValue, units }`
   - `codeSnippets`: Verilog-A (`.va`) and testbench (`.cir`) code tabs
   - `source`: repository or citation URL (required by `check-content`)
3. Optionally place the raw `.va` file in `model files/`.
4. Verify with `npm run check && npm run build` — Astro automatically adds the model to `/models`, `/models/<your-model-slug>`, search (`⌘K`), and `sitemap-index.xml`.

## 2. Adding a Simulation Guide (`/resources/<slug>`)
1. Copy `templates/guide-template.mdx` to `src/content/resources/<guide-slug>.mdx`.
2. Update `code` (e.g. `G-03`), `order`, `title`, `category`, `updated`, `summary`, and `source`.
3. Write the guide body in Markdown with fenced code blocks (`bash`, `spice`, `veriloga`).
4. Verify with `npm run check && npm run build` — Astro automatically adds it to `/resources`, `/resources/<guide-slug>`, and search (`⌘K`).
