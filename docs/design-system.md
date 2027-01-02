# IAlocal Design System

**Version:** 1.0.0  
**Scope:** all first-party HTML pages and CSS in this repository.  
**Baseline:** `main` at `0b56d8da9d27967e60ffb32d8672d219eb305d8f` before this change.

## Visual identity

IAlocal uses a compact, neutral dark interface with restrained glass surfaces. The visual system is designed for dense technical workspaces: information hierarchy and operational clarity take precedence over decoration.

- **Canvas:** near-black charcoal.
- **Surfaces:** layered graphite, with small luminance steps between base, raised and hover surfaces.
- **Typography:** white and silver neutrals, secondary gray and dim metadata.
- **Borders:** thin neutral lines; stronger borders only for focus, selection and important boundaries.
- **Primary actions:** neutral light surface with dark text. No persistent brand hue for ordinary primary buttons.
- **Glass:** limited to navigation, overlays and floating panels; use low-opacity white, a subtle border and a modest blur. `--ui-glass-panel` is reserved for translucent floating cards such as the download dock. Dense tables, editors and technical panels remain solid.
- **Geometry:** 4/6/8/12/16 px radius scale; pill radius only for explicitly pill-shaped controls.
- **Spacing:** 4 px base scale, with 8/12/16/20/24/32/40 px steps.
- **Typography:** local/system sans-serif stack based on Geist with system fallbacks; monospace stack for code and telemetry values. No mandatory remote font request.
- **Motion:** 140/200/240 ms timing tokens. Animate only required properties; respect reduced motion.

## Canonical palette

The only source of shared palette and geometry tokens is `assets/design-tokens.css`.

| Role | Token | Value |
|---|---|---|
| Main canvas | `--ui-canvas` | `#080808` |
| Sidebar | `--ui-sidebar` | `#0c0c0c` |
| Surface | `--ui-surface` | `#111111` |
| Raised surface | `--ui-surface-raised` | `#151515` |
| Main text | `--ui-text` | `#f4f4f4` |
| Secondary text | `--ui-text-secondary` | `#999999` |
| Dim text | `--ui-text-dim` | `#686868` |
| Border | `--ui-border` | `#2b2b2b` |
| Subtle border | `--ui-border-subtle` | `#202020` |
| Neutral interaction | `--ui-accent` | `#dce2e8` |
| Focus | `--ui-focus` | `#c3cbd3` |
| Success / warning / danger | `--ui-status-*` | semantic tokens |
| Resource telemetry | `--ui-resource-*` | semantic channel tokens |

Component styles must consume semantic tokens whenever a token exists. Do not create another `:root` palette or reintroduce isolated brand accents for page-level controls.

## Responsibility and loading order

1. `assets/design-tokens.css` owns global palette, type, geometry, spacing, glass and motion tokens.
2. `assets/app.css` imports the token file first and owns only the shared shell, navigation, base typography, controls and generic components.
3. Feature stylesheets own only the feature they name and are linked only by the pages that use them: `assets/styles/` (`chat.css`, `store.css`, `models.css`, `library.css`, `resource-monitor.css`), `home.css`, `agents-responsive.css`, `chat-file-cards.css`, `codehub.css`, `engine.css`, `image-studio.css`, `settings.css`, `storage.css`, and the avatar styles. See `docs/architecture/frontend.md`.
4. Feature stylesheets must scope page-level selectors to `body[data-page="..."]` where practical. Every first-party page must provide a unique `data-page` value.
5. Do not place stylesheet blocks inside page HTML. Keep styles in versioned, local CSS files and link them from the page.
6. Avoid cross-feature selectors, duplicated ownership and append-only overrides. When a component is shared, its base belongs in `app.css` or a clearly named shared component stylesheet; feature-specific files may only provide deliberate variants.

## Semantic color exceptions

Color is retained when it encodes domain information rather than visual branding:

- **Operational states:** success (green), warning (amber), danger (red) and neutral/unknown use `--ui-status-*`. Pair color with text/icon; never rely on color alone.
- **Thinking mode:** the active Think control retains its blue identity through `--ui-mode-thinking*`, because blue distinguishes that explicit interaction mode from the neutral idle state. Focus still uses the shared neutral focus token.
- **Hardware telemetry:** CPU, GPU, memory and temperature each retain separate `--ui-resource-*` channel colors so charts and legends remain distinguishable.
- **Model compatibility:** green/yellow/red/unknown map to the canonical status tokens.
- **Provider and model identity:** provider-specific marks and brand colors remain attached to their named provider/model cards; the default card accent is neutral.
- **Storage visualization:** partition, directory, file, free-space and unknown categories may use separate restrained data colors because their hues encode map categories. Focus rings, disk controls and general surfaces remain neutral.
- **Homepage display title:** the existing local Orbitron face remains scoped to the homepage title only; application body text and controls use the canonical sans stack. The dark hero scrim remains local to the photographic hero to preserve text legibility.
- **Engine graph:** selected/focused nodes use the neutral focus accent; status/availability still uses semantic status colors.

Exceptions must be tied to actual data or an approved asset. A new page should not invent its own accent palette.

## Page inventory

The current first-party surface contains 16 pages:

`index.html`, `agents`, `chat`, `codehub`, `engine`, `executors`, `hardware`, `image-studio`, `library`, `model`, `models`, `overview`, `setup`, `software`, `storage`, and `store`.

All pages use `app.css`, so they receive the same token layer and shell foundations. Page-specific sheets load after it. Image Studio's formerly inline CSS is now in `assets/image-studio.css`.

## Change and validation contract

Run:

```bash
node tests/design-system.test.cjs
```

The contract test checks required tokens, the import order, all 16 page scopes, shared stylesheet use, local stylesheet paths, absence of inline stylesheet blocks, and key page-specific palette invariants.

The web-quality workflow also runs the IA Roadmap static validator and Chromium coverage. Those checks are not a substitute for a complete visual matrix. Before declaring visual conformance, compare actual screenshots at 320, 375, 480, 576, 768, 992, 1200 and 1440 CSS px, plus 200% zoom, and inspect focus, contrast, reduced motion and overflow. Do not claim WCAG conformance from token values alone.

## Current boundary

This standardization consolidates identity and ownership without redesigning the product areas. The legacy feature blocks that used to live in `app.css` were extracted to their feature stylesheets; the extraction preserved every selector and was checked by comparing computed styles on all 16 pages. It does not claim that every legacy color literal in data visualizations is a defect, nor that every one of the 16 pages has completed a manual visual inspection. Any remaining visual mismatch discovered by browser comparison should be handled as a separate, scoped correction with evidence.
