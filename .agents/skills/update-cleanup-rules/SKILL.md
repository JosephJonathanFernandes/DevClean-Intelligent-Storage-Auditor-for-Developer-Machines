---
name: update-cleanup-rules
description: Change recommendation rules or cleanup policies in DevClean. Use when adjusting risk, scoring, rollback strategy, or which findings a policy allows.
---

# Update Cleanup Rules

Relevant files:
- `src/devclean/application/cleanup/recommendation_rules.py` - rule classes and `ALL_RULES`
- `src/devclean/application/cleanup/recommendation_engine.py` - matching, scoring, context modifiers
- `src/devclean/application/cleanup/planner.py` - policy filtering into a `CleanupPlan`
- `src/devclean/domain/entities/cleanup_policy.py` - `ConservativePolicy`, `BalancedPolicy`, `AggressivePolicy`
- `src/devclean/domain/enums/{risk_level,cleanup}.py` - risk and rollback enums

## Steps

1. Identify the rule that applies to the item category (`rule.applies(item)` returns the first match; `DefaultRule` is the fallback).
2. Implement or edit a `BaseRecommendationRule` subclass:
   - `applies`, `recommend`, and inherit `score`/`reason` unless you have a reason to override.
   - Keep `score` breakdown keys stable (`size`, `safety`, `confidence`, `rollback`, `disk_pressure`); the CLI and tests read them.
   - Be explicit in `safety_reason` and `rollback_notes`; users act on this text.
3. If a policy should include a new risk level, change `CleanupPolicy` in `cleanup_policy.py`, not the planner.
4. Add or update tests:
   - `tests/unit/application/test_recommendation_engine.py`
   - `tests/unit/application/test_planner.py`
   - `tests/unit/application/test_explainability.py`
5. Check the user-facing explanation: `devclean explain <category>`.
6. Refresh intended snapshots only:
   `pytest tests/integration/test_scan_use_case.py tests/unit/presentation/test_presenter.py --snapshot-update`
   then run `pytest`.
7. Run the full gates (see `run-quality-gates`).

## Invariants

- Higher risk must never become more permissive by accident.
- A recommendation that deletes data needs an honest rollback strategy (`NO_ROLLBACK_AVAILABLE` when true).
- Keep `ALL_RULES` typed as `list[RecommendationRule]`.
