# Agent Instructions

**Before starting a task, read §0 and §20 of `docs/PRODUCT_STRATEGY.md` and follow the Agent Operating Contract. For ExecPlans and scope decisions, also read §14 and §15.2. Consult the sections relevant to the affected feature, release or gate. Read the full strategy for roadmap changes or unresolved conflicts.**

- `docs/PRODUCT_STRATEGY.md` is the roadmap authority. Where it conflicts with any other doc (implementation reports, specs, ExecPlans), it wins.
- Start every ExecPlan by stating the Phase/Gate it advances and answering the Prioritization Rule questions (§15.2). If fewer than 2 answers are "yes", write a Deferred note instead of code.
- Check §0 Current Focus first; it is updated by the Owner only.
- Do not edit `docs/PRODUCT_STRATEGY.md`; propose changes in the PR description.
- Research First, Visualization Second, Design Third. Pause standalone design exploration. Follow the current baseline in docs/design/README.md and reuse site/static/research-desk.css over style.css. Preserve research and data when adapting archived visual rules.
- Commits: work on a `claude/<topic>` branch and open a PR into `main` (cloud sessions must not receive the workstation signing key; the verified-checkpoint workflow handles eligible previews after its change reaches main). Never push unsigned commits to `main`, rebase-merge or force-push. Check deploy readiness with `python scripts/check_commit_verified.py [REF]`; on failure report and stop. Full rules: `AGENTS.md` and `docs/ops/codex-verified-previews.md`.
