# Agent instructions

## Start here

Read this file, [HANDOFF.md](HANDOFF.md), [ARCHITECTURE.md](ARCHITECTURE.md), then [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) and the assigned file under `docs/development/`. Inspect existing code and worktree changes before editing. User instructions determine the authorized scope. Consult the handoff for the next pass; do not automatically reopen a historical gap when the user explicitly assigns another pass.

The original `STEAM_RECOMMENDER_DEVELOPMENT_PLAN.md` now redirects to the canonical documents. Its archived content is historical evidence, not active instructions. Do not follow the obsolete first-agent assignment in that archive.

## Environment and working tree

- Python 3.11+; use the existing `steam_recommender` conda environment.
- Existing branch is `dev-pass1`; preserve it unless the user requests another branch.
- Inspect `git status` before edits. The current tree contains substantial uncommitted work across prior passes. Preserve it; do not reset or discard unrelated changes.
- Install from `pyproject.toml` with `pip install -e ".[dev]"` when needed. Do not silently change global environments.
- Never commit raw data, user-level previews/splits, secrets, or large generated artifacts. Keep credentials in environment variables. Track synthetic fixtures and aggregate reports only.

## Coding standards

- Use the `src/steam_recommender/` package for reusable logic and thin `scripts/` entry points. Inspect existing helpers before adding duplicates.
- Use modern Python typing and clear, small interfaces. Preserve established interfaces where possible.
- Ruff configuration in `pyproject.toml` is authoritative: Python 3.11 target, 100-character lines, E/F/I/UP/B rules.
- Keep dependencies explicit and justify additions. Do not introduce distributed infrastructure without measured need.
- Put configurable experiment settings in YAML; use existing configuration/path/logging helpers.
- Keep production logic out of notebooks. Notebooks communicate analysis and call reusable code.
- Add meaningful tests for changed behavior, including hand-computed numerical cases and artifact roundtrips where relevant. Run targeted checks and the required suite; record actual outcomes.

## Data and evaluation invariants

- Keep raw CSVs and source README unchanged. Preserve identifiers as opaque strings where required; never infer SteamID compatibility from numeric appearance.
- Reuse `audited_ownership_source()` for real source normalization; do not duplicate or silently change quality rules.
- Lifetime minutes >0 is positive engagement. Zero-playtime ownership is weak evidence, never an explicit negative. Unobserved pairs are unknown.
- Recent zeros include source defaults, and recent windows belong to scrape time. Do not invent timestamps or temporal order.
- Fit models/features/support only on training data. Do not use full-audit totals, held-out playtime, or test feedback.
- Preserve the fixed split/catalog, macro metric definitions and unreachable-target denominators for model comparisons. Select parameters on validation, then report test.
- Benchmark exclusions use training ownership, including unplayed games. Deployment exclusions use the complete known library. Keep those modes explicit.
- Preserve deterministic seeds, tie-breaking, provenance and artifact hashes. Compare each improvement against the established baseline under the same protocol.

## Required checks and handoff

In the activated environment, from the repository root:

```bash
python -m pytest -q
python -m ruff check .
git diff --check
```

Run the pass-specific benchmark/checks as required. For documentation-only edits, verify local links, roadmap completeness and factual consistency; model reruns are unnecessary.

Before handoff, update `docs/development/pass_XX.md`, roadmap status, and `HANDOFF.md`. Record completed work, files, actual check results, decisions, assumptions, known issues, unresolved questions, and the next concrete task. Preserve detailed prior evidence in pass records instead of growing the current handoff indefinitely. Do not claim completion for unmet acceptance criteria. Keep the separate Pass 1 canonical-table gap explicit until it is actually resolved.
