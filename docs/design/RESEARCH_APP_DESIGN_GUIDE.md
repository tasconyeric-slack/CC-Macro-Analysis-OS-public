# Research App Design Guide

**Version:** 1.0 — Proposed migration specification, 2026-12-16
**Scope:** CC Macro and Living Thesis
**Parent:** `PORTFOLIO_DESIGN_GUIDE.md` v2.0 — Intellectual Minimalism
**Positioning:** Editorial Research × Institutional Workspace × Precision Interface

## 1. Design authority and scope

- Shared visual foundations inherit the portfolio guide. This document overrides its presentation-oriented layout, typography scale and motion rules for research applications.
- Product strategy, data semantics, permissions, provenance and functional contracts remain authoritative. Visual migration must not change them.
- CC Macro: retire Masonry Red as the active visual system after approval. Preserve its historical documents and update `docs/design/README.md` to declare the new authority; do not erase the historical system.
- Living Thesis: identify the actual production source repository and deployment branch before changes. `LivingThesis_Public` explicitly describes itself as a separate snapshot, not the live deployment source.
- Copy the parent guide and shared token definitions into each repository. Do not build a shared package, cross-repository dependency or new design infrastructure for this migration.

## 2. Product identities

| Site | Role | Primary design references |
|---|---|---|
| Portfolio | Editorial portfolio | Existing byliyz.com; Anthropic, Stripe Press |
| CC Macro | Research publication and macro monitoring | AQR, Our World in Data, Financial Times editorial hierarchy |
| Living Thesis | Investment thesis and evidence workspace | Linear, Git Diff, institutional research tools |

Keep independent product names and wordmarks. Use a discreet `A project by liyz.` link in the footer or About area. Do not add a new suite navigation bar or require users to return to the portfolio to use either product.

## 3. Shared tokens

Use the portfolio's warm palette rather than inventing a new visual theme. The following CSS is a proposed canonical foundation; map existing aliases to it instead of maintaining contradictory active values.

```css
:root {
  --paper: #f6f4ef;
  --surface: #fdfcf9;
  --surface-soft: #eeeae2;
  --media-paper: #ffffff;
  --ink: #1c2328;
  --muted: #535d65;
  --accent: #295d78;
  --accent-strong: #1e4a61;
  --accent-wash: #ecf0ef;
  --line: #dcd8ce;
  --line-strong: #c3c9c8;
  --control-line: #7b858a;
  --panel: #1a2a33;
  --panel-ink: #eef3f2;
  --panel-muted: #a9bbc2;
  --panel-line: #3a5462;
  --panel-accent: #8cc4d2;
  --butter: #f2c14e;
  --dusty: #5b8bb2;
  /* Research semantic colors; map to existing domain states. */
  --signal-pos: #1f5c45;
  --signal-pos-wash: #e8f2ee;
  --signal-neg: #9e352b;
  --signal-neg-wash: #f7e9e7;
  --signal-warn: #8a6116;
  --signal-warn-wash: #f7f0df;
  --signal-neutral: #535d65;
  --signal-neutral-wash: #eeeae2;
  --radius-sm: 4px;
  --radius-md: 10px;
  --radius-lg: 16px;
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-6: 24px;
  --space-8: 32px;
  --space-12: 48px;
  --space-16: 64px;
  --font-display: "Bricolage Grotesque Variable", "Inter", system-ui,
    "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
  --font-body: "Manrope Variable", "Inter", system-ui,
    "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, Consolas, monospace;
  --duration-fast: 120ms;
  --duration-normal: 180ms;
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1);
}
```

Confirm existing font family names and licensed local files before wiring tokens. Prefer self-hosted Latin subsets and existing system CJK fonts; do not introduce external font dependencies against project policy. These are proposed colors, not a tested accessibility certificate. Check actual foreground/background pairings and focus visibility during implementation.

## 4. Typography and density

| Role | CC Macro | Living Thesis |
|---|---|---|
| Main title | 32–44px editorial; 26–32px data pages | 24–32px |
| Section title | 22–28px | 18–22px |
| Body | 15–17px | 14–16px |
| Metadata | 12–13px | 12–13px |
| Navigation | 56–64px high | 52–56px high |
| Major section spacing | 32–64px | 16–32px |

Use display font selectively, body font for prose and controls, mono for standalone metric values, timestamps, IDs, technical metadata and aligned quantitative fields. Enable `font-variant-numeric: tabular-nums` for numeric columns; right-align comparable values and preserve units and precision. Inline prose numbers may use the body font. Chinese text uses zero tracking, no uppercase transforms, and comfortable line height. Long reports use approximately 66ch English measure, adjusted for CJK readability.

## 5. Layout and interaction

- Prefer open canvas, aligned columns, section rules and ledger rows over repeated boxed cards. Use 1px hairlines and occasional 1.5px section rules.
- 4px ordinary controls; 10px bounded modules; 16px only for large previews or dialogs. Avoid nested cards and decorative pill tags. Use boundaries where interaction, grouping or focus actually requires them.
- Flat surfaces by default. Modal elevation only as needed. Avoid decorative gradients, glass, glow, AI illustrations and ornamental icons.
- Accent blue is for primary actions, links, selection and meaningful chart series. Keep one dominant primary action per task region, not an arbitrary limit that hides required controls.
- Reuse visible focus rings, keyboard support, responsive controls and effective touch targets. Hover may use a 2px inset accent marker plus light wash without shifting layout.
- Status labels always include text (and optionally icon); color is supplementary. Preserve neutral/not assessed, pending, mixed and all existing distinctions. Do not equate lack of confirmation with falsification. Market return conventions remain explicit and independent.
- Use blue/gray for chart series by default; extend distinguishable series colors when comparison requires them. Never color a positive numerical change as a favorable economic outcome automatically. Retain units, time range, as-of date, source, and missing-data treatment.
- Static reading pages may use subtle editorial motion and optional progress indicators. Data filters, tabs, evidence review and workspace changes render immediately, with 120–180ms control feedback. No scroll-triggered opacity hiding in tools. Honor reduced motion.

## 6. CC Macro — editorial research and monitoring

Keep the existing research/data/news/navigation routes, deep links, data refresh logic and signed-vs-draft boundaries. Resolve any discrepancy between historical navigation design and current live product by preserving current behavior in this visual-only task.

Homepage hierarchy:
1. Compact masthead and latest data context.
2. Current approved macro judgment, with thesis question, concise conclusion, confidence and analyst probability explicitly labeled, evidence as-of date, and separate latest-data timestamp. Do not reclassify subjective probability as model probability.
3. Latest headline indicators in one aligned strip (value, unit, period, revision/change where actually provided, source).
4. Recent developments in a compact chronological or existing-ranked ledger. Keep existing sorting semantics; show meaningful links to underlying data.
5. Hypothesis status and key supporting/contrary evidence, with full research and data links.

The signed judgment must never be silently replaced by a newly generated draft. Consolidate duplicate visual summaries without deleting substantive research, source or provenance records. Deep technical lineage can be progressively disclosed with accessible controls. Do not create new calculations, judgments, indicators or charts just to fill visual space.

Data pages: real chart as focal point, meaningful filters, transparent source/definition, accessible table or equivalent existing fallback. Report pages: editorial typography, restrained chapter rules, readable text width and evidence near claims. News: compact rows rather than oversized standalone cards. Keep light theme behavior and any existing explicit theme contract.

## 7. Living Thesis — evidence and decision workspace

Preserve existing public baseline, historical replay, synthetic demo and anonymous/authenticated workspace boundaries. Do not add simulated evidence to the public baseline. Keep model proposals distinct from analyst-approved thesis state.

Prioritize: current thesis and version → affected driver/falsifier → evidence and source → proposed delta → existing human decision actions → version history.

Use an aligned driver/falsifier list and an evidence inspector or expandable detail area if compatible with current navigation and interactions. On desktop, a split view may improve comparison; on mobile, use stacked views or existing detail navigation. Do not mandate a three-pane layout, sidebar, evidence tree or new feature where the current data and workflows do not support it.

For existing proposed changes, borrow Git Diff's before/after hierarchy: changed fields first, clearly identified untouched fields where relevant, preserved source links, and visible unresolved/approved states. Review, accept, edit, reject or unresolved actions must reflect actual existing behavior and permissions. Do not imply that a proposal automatically changes the thesis.

## 8. Agent execution and acceptance

1. Inspect actual source, project constraints and live pages. Record one desktop and mobile before-state for each project.
2. Migrate shared tokens, typography, controls and navigation first. Implement one real representative page per project: CC Macro homepage and Living Thesis primary thesis/evidence workflow. Use existing data, not fabricated demo content.
3. Extend the same patterns across existing routes, without adding dependencies, backend features, routes or data schema changes unless separately authorized.
4. Run one targeted verification pass: build, 390/768/1440px representative layouts, Chinese/English, keyboard/focus/reduced motion, data source links and chart filters (CC Macro), baseline/replay/demo and existing review flows (Living Thesis). Use fixtures for mutating flows; no paid model calls, production writes, or permission changes for visual QA.
5. Deliver independent PRs and preview deployments, representative before/after screenshots, concise change notes and any remaining blockers. No production merge before the requested visual acceptance. Do not run repeated audits or build design-system infrastructure.

**Acceptance:** visibly less generic than the existing layout; clear family resemblance to the portfolio; actual research conclusion and data accessible quickly; no regression in core features, semantic distinctions, source links or access boundaries.

## References

- `PORTFOLIO_DESIGN_GUIDE.md` v2.0 (parent); `DESIGN-pinterest.md` (historical reference).
- https://www.byliyz.com/
- https://ccmacro.byliyz.com/zh/
- https://livingthesis.byliyz.com/
- https://github.com/tasconyeric-slack/CC-Macro-Analysis-OS-public/blob/main/docs/design/README.md
- https://github.com/tasconyeric-slack/LivingThesis_Public/blob/main/README.md

This specification is a proposed design decision, not a deployed implementation. Live Living Thesis rendering was unavailable during review; validate its exact page layout from the production source and preview before applying structural changes.
