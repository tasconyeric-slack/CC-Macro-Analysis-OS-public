# ExecPlan — CC Macro Intellectual Minimalism Research Edition

**Date:** 2026-12-16
**Branch:** `codex/intellectual-minimalism-redesign`

## 1. Strategic Alignment (`PRODUCT_STRATEGY.md` §0, §14, §15.2, §20)

- **Phase & Gate Advanced:** Advances **§0 Current Focus** (*Research-First MVP — China Macro Weekly / Monthly + research evidence loop*, research-first front-stage hierarchy) and **§13 / §18.6–18.7** (demonstrable public narrative where an external researcher grasps the macro question, current judgment, supporting/contrary evidence, and AI/deterministic boundaries within three minutes).
- **§15.2 Prioritization Rule Evaluation:**
  1. *Does it significantly improve users' ability to understand What Changed and Why?* **Yes.** Eliminates consumer card clutter and duplicate thesis blocks on Overview; leads directly with the core macro research question, signed judgment, aligned headline indicator strip, and recent developments ledger.
  2. *Does it produce new live proof, user results, or evaluation data points?* **No.** Pure visual and editorial hierarchy upgrade; all live runs, preregistrations, and evaluation data remain untouched.
  3. *Is AI truly necessary here, or is deterministic code more appropriate?* **Deterministic code.** Implemented entirely via deterministic Jinja2 templates, self-hosted fonts, static CSS tokens, and progressive enhancement JS with zero runtime AI or external network dependencies.
  4. *Does it come from an observed failure in replay, live, or user testing?* **Yes.** Directly resolves Owner-identified consumer card fatigue, visual homogenization, and weak research hierarchy in the Masonry Red deployment (`ccmacro.byliyz.com/zh/`).
  5. *If deferred for two weeks, would it materially weaken the current job-search / portfolio deliverable?* **Yes.** Harmonizes CC Macro with the `byliyz.com` portfolio visual language (*Intellectual Minimalism*) so institutional and AI product reviewers experience a cohesive, high-trust research platform.

*(3 affirmative/aligned answers ≥ 2 threshold; authorized to execute.)*

## 2. Scope & Non-negotiable Boundaries

- **Visual & Editorial Upgrade Only:** Retires Masonry Red (`#6b1d2f`, `16px/32px/9999px` consumer cards and pills) in favor of Intellectual Minimalism (`#f6f4ef` warm paper, `#1c2328` ink, `#295d78` deep research blue, `4px/10px` precision radii, `1px` Hairline Ledger rows).
- **Preserved Invariants:** Zero changes to `research/cases/cn-nominal/preregistered/`, `updates/`, `refreshes/`, `eval/`, `data/`, Python calculation logic, `mechanical_delta`, URL routes, deep links, bilingual parity, or public/private boundaries. Historical design specs in `docs/design/masonry-red/` and `docs/design/v2/` are preserved intact.

## 3. Execution Slices

1. **Foundation & Design Authority:** Self-hosted Latin WOFF2 fonts (`Bricolage Grotesque Variable`, `Manrope Variable`, `IBM Plex Mono`), canonical token layer in `site/static/style.css`, updated `docs/design/` authority hierarchy, and editorial masthead/footer in `site/templates/base.html`.
2. **Overview & Editorial Flows:** Research-first asymmetric Overview (`index.html`), FT-inspired Hairline Ledger for News (`news*.html`) and Daily Desk (`daily.html`), and clean editorial index for Research (`research.html`).
3. **Data, Reports & Evidence Flows:** OWID-inspired chart frames and compact numeric strips (`data.html`, `data-category.html`, `prices.html`, `charts.html`), 66ch publication reading views with chapter rules and progress/TOC (`memo.html`, `research-edition.html`, `method.html`, `japanification*.html`, `library.html`), and traceable ledger layouts for `evidence.html`, `updates.html`, and `policy.html`.
4. **Verification & Delivery:** `pytest -q`, `cnmacro check --public`, `check_secrets.py`, `site/build.py`, multi-viewport (`390 / 768 / 1440px`) bilingual Playwright verification, before/after visual comparison, PR creation, and Vercel Preview verification.
