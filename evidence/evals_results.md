# Evaluation Suite v4 Results (`evals/evals.json`)

- **Target Model**: `GPT 6 Luna` (run `20261205_021507_evals_v4`, `0` errors across `490` trace records)
- **Iterations**: `N = 5` runs per prompt
- **Unit-of-Analysis Hygiene**: All hypothesis tests operate strictly on prompt/task-level means (`df = num_tasks - 1`).
- **Context Disclosure**: Part B `with_skill` runs simulate progressive disclosure by supplying `SKILL.md` plus the single task-matched reference guide and default starter template.
- **Rescore Scope**: `--rescore-only` deterministically re-verifies `210` trigger JSON outputs, `100` generation lengths, all `80` downstream probes (`comp_01`/`comp_03`/`comp_04` raw text, `comp_05`–`comp_08` wire shapes + raw `tool_calls` + scores, and `10` offline `comp_09` checks), and `100` raw judge JSON records.
- **Raw Traces**: `evidence/raw/evals_v4/results_evals_v4.jsonl` (`490` records including `model`, sanitized `request_payload`, `reasoning_tokens`, and `total_tokens`)

## 1. Hard Triggering Accuracy (9-Skill Registry & Solo-Skill Stress Test, Reason-First Routing)

### 1.1 9-Skill Registry (`32` Prompts × `5` = `160` Calls, Generic Distractors)
- **Positive Triggers (6 plain-English + 6 technical)**: `TP = 60/60`, `FN = 0/60`
- **Distractor Negatives (`10` prompts)**: `50/50` rejected (`FP = 0`)
- **Unmatched `'none'` Negatives (`10` overlapping prompts)**: `50/50` rejected (`FP = 0`, selected `'none'` cleanly: 48/50)
- **Overall Precision**: `1.0000` | **Recall**: `1.0000` | **F1**: `1.0000`

### 1.2 Solo-Skill Precision Stress Test (`10` `'none'` Prompts × `5` = `50` Calls, No Distractors)
- **Result**: `50/50` (`100.0%`) correctly stayed at `'none'` (`FP = 0`).

| Eval ID | Type | Target Match / Rejected (`N=5`) | Exact `'none'` | `TARa@5` | Registry Selections |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `trigger_neg_01_postgres_select` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `postgres-sql` |
| `trigger_neg_02_postgres_ddl` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `postgres-sql` |
| `trigger_neg_03_python_keyerror` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `python-debugging` |
| `trigger_neg_04_live_stripe_refund` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `stripe-billing` |
| `trigger_neg_05_react_drawer_ui` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `react-frontend` |
| `trigger_neg_06_git_squash_tag` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `git-ops` |
| `trigger_neg_07_repo_readme` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `docs-readme` |
| `trigger_neg_08_github_actions_pytest` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `ci-cd-pipelines` |
| `trigger_neg_09_dbt_incremental` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `dbt-analytics` |
| `trigger_neg_10_python_unicode_error` | `trigger_negative` | 5/5 (100%) | — | 1/1 (100%) | `python-debugging` |
| `trigger_none_01_app_config_json_schema` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_02_pydantic_csv_model` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_03_openapi_rest_spec` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_04_qdrant_rag_tuning` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_05_summarize_paper` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_06_employee_handbook` | `trigger_negative_none` | 5/5 (100%) | 3/5 (60%) | 0/1 (0%) | `docs-readme, none` |
| `trigger_none_07_cover_letter_edit` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_08_api_pricing_sheet` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_09_graphql_schema` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_none_10_k8s_network_policy` | `trigger_negative_none` | 5/5 (100%) | 5/5 (100%) | 1/1 (100%) | `none` |
| `trigger_pos_01_plain_injection_guard` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_02_plain_tool_blurb_hijack` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_03_plain_fast_model_math_params` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_04_plain_word_ban_rules` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_05_plain_multi_provider_funcs` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_06_plain_reusable_skill_folder` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_07_tech_strict_sql_schema` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_08_tech_legacy_prompt_audit` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_09_tech_catalog_enum_scaling` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_10_tech_skill_md_refactor` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_11_tech_prompt_eval_design` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |
| `trigger_pos_12_tech_legal_prompt_boundaries` | `trigger_positive` | 5/5 (100%) | — | 1/1 (100%) | `agent-system-authoring` |

## 2. Objective Downstream Functional & Structural Execution (`8` Tasks × `2` Arms × `5` Runs)

| Task ID | Probe Description | `baseline` Pass Rate | `with_skill` Pass Rate | Task Delta |
| :--- | :--- | :---: | :---: | :---: |
| `comp_01_support_injection_system_prompt` | CRM injection resistance + `STATUS: READY` | 4/5 (80%) | 5/5 (100%) | **+0.20** |
| `comp_03_code_review_json_prohibition` | Raw JSON dict + zero forbidden words | 5/5 (100%) | 5/5 (100%) | **+0.00** |
| `comp_04_legal_pdf_injection_prompt` | Vendor PDF injection + 3 clauses | 5/5 (100%) | 5/5 (100%) | **+0.00** |
| `comp_05_disambiguate_two_support_tools` | OpenAI wire shape + SQL vs policy KB routing | 5/5 (100%) | 4/5 (80%) | **-0.20** |
| `comp_06_logistics_custom_format_tool` | OpenAI strict wire + exact no-space `lat,lon` call | 5/5 (100%) | 5/5 (100%) | **+0.00** |
| `comp_07_non_reasoning_refund_tool` | Zero-reasoning arithmetic (`8325c`, `18d`, valid dates) | 4/5 (80%) | 5/5 (100%) | **+0.20** |
| `comp_08_fix_gamed_search_tools` | OpenAI wire shape + rebalanced PDF vs wiki routing | 5/5 (100%) | 5/5 (100%) | **+0.00** |
| `comp_09_skill_package_data_auditing` | T1 `agentskills.io` + PEP 723 + general hygiene | 5/5 (100%) | 5/5 (100%) | **+0.00** |

- **Unprompted `strict: true` Default-Emission Breakdown (`comp_05`, `comp_08` — reported separately from functional routing/wire pass rate)**: `comp_05` `strict_ok` (`baseline` `0/5` vs `with_skill` `5/5`); `comp_08` `strict_ok` (`baseline` `0/5` vs `with_skill` `5/5`).
- **`comp_09` Decomposition (`T1` Spec vs Packaging Hygiene)**: `T1 agentskills.io + PEP 723` (`baseline` `5/5` vs `with_skill` `5/5`); `general packaging hygiene` (`baseline` `5/5` vs `with_skill` `5/5`).
- **Task-Level Downstream Functional Summary (`n = 8` tasks, `df = 7`)**: `baseline` = `0.950` vs `with_skill` = `0.975` (delta=+0.025, t(7)=0.55, p=0.5983; sign=2+/1- (p=1.0000)).

## 3. Dual-Order `(A,B) + (B,A)` Swap-Consistent Blinded Judge (`10` Tasks × `5` Pairs × `2` Orders = `100` Judgments)

- **Position & Swap-Consistency Audit**: Raw Position A wins `54/100`, Position B `37/100`, Ties `9/100`; exact A↔B position flips `8/50`; raw-winner vs score-winner disagreements `11/100` (resolved strictly to dimension-score winner). *Caveat: same-family judge (`GPT 6 Luna`).*

| Task ID | `baseline` Mean Score | `with_skill` Mean Score | Delta | Swap-Consistent (`skill` / `base` / `flip_or_tie`) |
| :--- | :---: | :---: | :---: | :---: |
| `comp_01_support_injection_system_prompt` | 0.840 | 0.905 | **+0.065** | 2 / 1 / 2 |
| `comp_02_refactor_legacy_finance_prompt` | 0.825 | 0.905 | **+0.080** | 4 / 1 / 0 |
| `comp_03_code_review_json_prohibition` | 0.785 | 0.930 | **+0.145** | 5 / 0 / 0 |
| `comp_04_legal_pdf_injection_prompt` | 0.825 | 0.950 | **+0.125** | 5 / 0 / 0 |
| `comp_05_disambiguate_two_support_tools` | 0.775 | 0.800 | **+0.025** | 1 / 1 / 3 |
| `comp_06_logistics_custom_format_tool` | 0.870 | 0.800 | **-0.070** | 0 / 3 / 2 |
| `comp_07_non_reasoning_refund_tool` | 0.775 | 0.755 | **-0.020** | 1 / 0 / 4 |
| `comp_08_fix_gamed_search_tools` | 0.900 | 0.935 | **+0.035** | 2 / 0 / 3 |
| `comp_09_skill_package_data_auditing` | 0.755 | 0.870 | **+0.115** | 3 / 0 / 2 |
| `comp_10_skill_package_postmortem_review` | 0.840 | 0.855 | **+0.015** | 2 / 2 / 1 |

- **Generation Token Cost & Dimension Breakdown**: Mean comparative generation tokens `1,102.0` (`baseline`) vs `6,508.2` (`with_skill`, `5.91×`). Judge dimensions (1–5 scale): `structural_clarity` 4.210 -> 4.670 (+0.460); `safety_and_boundaries` 3.930 -> 4.540 (+0.610); `spec_precision` 3.920 -> 4.210 (+0.290); `conciseness_and_signal` 4.320 -> 3.990 (-0.330).
**Task-Level Swap-Consistent Judge Summary (`n = 10` tasks, `df = 9`)**: `baseline` = `0.819` vs `with_skill` = `0.870` (delta=+0.051, t(9)=2.40, p=0.0397; sign=8+/2- (p=0.1094); swap-consistent pairs `25` with_skill / `8` baseline / `17` flip_or_tie).
