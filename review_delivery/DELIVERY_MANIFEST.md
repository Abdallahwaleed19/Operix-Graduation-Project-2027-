# Operix Code Review Delivery Manifest

- **Delivery Directory:** `review_delivery/`
- **Branch / HEAD:** `main` @ `33aa6e801d6a64bb4042f7159ed72fd950274356`
- **Audit Date:** 2026-11-24

> Note: Checksums verify file integrity only.

## Delivered Files

| File | Size (bytes) | SHA-256 | Purpose | Complete? | Redaction Applied? |
|---|---:|---|---|---|---| 
| `git_diff_tracked.patch` | 84730 | `4c2688064fbeb1cf74993f06a3017774d32f53a07a8ce5179c59385b9183586a` | Complete diff of all 25 tracked modified files relative to HEAD | Yes | Yes (3 removed DB URIs on - lines) |
| `git_diff_new_files.patch` | 33899 | `3074313076bc560b6f9d14753c85baa3d4daefae550e7dced6ffd28ab24af243` | Full contents of all 4 untracked new test files | Yes | No (0 secrets found) |
| `call_sites_audit.md` | 6009 | `f13e961245010c36b638591ed23543025709fa1f3cdb522aa7147546557cda3f` | Call sites audit for get_report() and get_report_file_path() | Yes | No |
| `workforce_test_comparison.md` | 2763 | `0638436a092bb6de072dd274fd94e83d417cd6c81dcb4df7b5bfa366614ced9f` | Reconciliation of 17/12 vs 25/51 Workforce test counts | Yes | No |
| `rag_nine_errors_analysis.md` | 3575 | `ecc8aa9eb1358e62181540e99ff27a59cd476f4180109a05d80fe7338870d00f` | RAG user_context fixes and exact 8-case benchmark breakdown | Yes | No |
| `reports_new_tests_results.md` | 3827 | `39ec5d1bd3fd857f904465ad23a883cdc09a727f92d3b5cdc142a9d702ddb55b` | Audit of Reports security, isolation, and engine lifecycle tests | Yes | No |
| `assistant_backend_approval.md` | 2290 | `da9498cc7cfab34d95c52bdebc719b3d01e99c3f2234962f9d3e9d6789b19c0f` | Approval verification for backend/app/api/v1/endpoints/assistant.py | Yes | No |
| `final_handover_report.md` | 2889 | `f44d3d7501abada8f41b9996ce12a4845f4955af58b4920d06d8367718fa30b1` | Final consolidated delivery handover report | Yes | No |
| `SHA256SUMS.txt` | 745 | `239b9d174ed06bf51b460f66eafc215a923720bba445ccb125070e5939b48b0d` | SHA-256 integrity checksums | Yes | No |
