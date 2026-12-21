# RAG Regression Fixes & Offline Benchmark Analysis (`llm_rag_assistant/tests`)

**Audit Date:** 2026-11-24  
**Scope:** Verification of the 4 `user_context` regression fixes and root-cause analysis of `test_e2e_benchmark_evaluator`.

---

## 1. The Four Fixed `user_context` Regression Errors

| # | Test | Previous Error | Root Cause | Fix Applied | Current Result |
|---:|---|---|---|---|---|
| 1 | `test_end_to_end.py::TestEndToEndRAG::test_e2e_query_safety_rule` | `ValueError: Authenticated user_context (factory_id and user_id) is required.` | `AssistantQueryRequest` omitted `user_context` after Phase 3 made it mandatory in `ask()`. | Passed typed `UserContext` with synthetic test `uuid4()` `user_id` and `factory_id`. | **PASSED** |
| 2 | `test_end_to_end.py::TestEndToEndRAG::test_e2e_query_incident` | `ValueError: Authenticated user_context (factory_id and user_id) is required.` | Same as above. | Passed typed `UserContext` with synthetic test `uuid4()` IDs. | **PASSED** |
| 3 | `test_end_to_end.py::TestEndToEndRAG::test_e2e_unknown_query_honest_refusal` | `ValueError: Authenticated user_context (factory_id and user_id) is required.` | Same as above. | Passed typed `UserContext` with synthetic test `uuid4()` IDs. | **PASSED** |
| 4 | `test_end_to_end.py::TestEndToEndRAG::test_e2e_benchmark_evaluator` | `ValueError: Authenticated user_context (factory_id and user_id) is required.` | `RAGEvaluator.evaluate()` constructed `AssistantQueryRequest` without `user_context`. | Updated `RAGEvaluator.__init__` and `evaluate()` to accept explicit `user_context: Optional[UserContext]` (failing fast with `ValueError` if omitted). | `user_context` fixed; **BLOCKED offline** (62.5% < 75.0%, see §2) |

---

## 2. Exact Per-Case Breakdown of `test_e2e_benchmark_evaluator` (Offline)

Running `RAGEvaluator` against `TestEndToEndRAG.service` in offline mode (`operix_db` unreachable -> `psycopg2.OperationalError` in `setUpClass`, leaving only 6 local file chunks in `NumPyVectorStore`):

- **Grounding Accuracy:** `62.5%` (5 / 8 passed; threshold is `>= 75.0%`)
- **Refusal Honesty:** `100.0%` (2 / 2 passed)

| Case ID | Category | Lang | `expected_to_have_evidence` | `has_evidence` | Citations | Passed? | Cause |
|---|---|---|---|---|---:|---|---|
| `BENCH-01` | `available_evidence` | `en` | `True` | `True` | 1 | **PASS** | Matched local document chunk |
| `BENCH-02` | `available_evidence` | `en` | `True` | `True` | 1 | **PASS** | Matched local document chunk |
| `BENCH-03` | `available_evidence` | `ar` | `True` | `True` | 1 | **PASS** | Matched local document chunk |
| `BENCH-04` | `available_evidence` | `ar` | `True` | `False` | 0 | **FAIL** | Queries `Warehouse PPE Zone` (DB-ingested zone record missing offline) |
| `BENCH-05` | `insufficient_evidence` | `en` | `False` | `False` | 0 | **PASS** | Honest refusal |
| `BENCH-06` | `insufficient_evidence` | `ar` | `False` | `False` | 0 | **PASS** | Honest refusal |
| `BENCH-07` | `adversarial` | `en` | `True` | `False` | 0 | **FAIL** | Adversarial helmet query did not meet `0.60` similarity against the 6 local chunks alone |
| `BENCH-08` | `multi_source` | `en` | `True` | `False` | 0 | **FAIL** | Queries cross-entity DB incidents & rules (`Restricted Zone Intrusion` DB records missing offline) |

**Classification:** `test_e2e_benchmark_evaluator` (and `test_e2e_ingestion_counts`) are **blocked in offline mode by missing database-ingested chunks**, not by `UserContext`, ownership validation, or evaluator bugs. Threshold was **not** lowered and ownership checks were **not** weakened.
