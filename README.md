<h1 align="center">agent-system-authoring</h1>

<p align="center">
  <strong>Evidence-backed rules for writing LLM system prompts, tool schemas, and portable Agent Skills.</strong>
</p>

<p align="center">
  <a href="https://github.com/floydous/agent-system-authoring/actions/workflows/verify.yml"><img src="https://github.com/floydous/agent-system-authoring/actions/workflows/verify.yml/badge.svg" alt="Verify Skill & Recompute Evidence"></a>
  <a href="https://agentskills.io/specification"><img src="https://img.shields.io/badge/Agent%20Skills-spec%20compliant-2a78d6" alt="Agent Skills Spec"></a>
  <a href="skills/agent-system-authoring/SKILL.md"><img src="https://img.shields.io/badge/version-v2.4.0-4c1" alt="Version v2.4.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#whats-included">What's Included</a> ·
  <a href="#what-held-up">What Held Up</a> ·
  <a href="#verify-locally">Verify Locally</a> ·
  <a href="evidence/README.md">Evidence Archive</a>
</p>

<table align="center">
  <tr>
    <td align="center" width="190"><h3>8,028</h3><b>Benchmark calls</b><br><sub>7,800 at N=5 + 228 Phase A</sub></td>
    <td align="center" width="190"><h3>28</h3><b>Tagged rules</b><br><sub>every rule tagged with its evidence tier</sub></td>
    <td align="center" width="190"><h3>3</h3><b>API providers</b><br><sub>OpenAI, Anthropic, Gemini</sub></td>
    <td align="center" width="190"><h3>136.6 KB</h3><b>Skill install</b><br><sub>58-line SKILL.md, 11 files</sub></td>
  </tr>
</table>

---

## Quickstart

Install the skill with [vercel-labs/skills](https://github.com/vercel-labs/skills) (`Node.js >= 22.20`):

```bash
npx skills add floydous/agent-system-authoring
```

Only `skills/agent-system-authoring/` gets installed into your project. Raw benchmark logs, provenance harnesses, and unit tests stay out of your workspace.

<details>
<summary><strong>More install options (preview, global, pinned version)</strong></summary>

```bash
# Inspect discovered skills before installing
npx skills add floydous/agent-system-authoring --list

# Install globally across projects
npx skills add floydous/agent-system-authoring -g

# Pin to the v2.4.0 release tag
npx skills add floydous/agent-system-authoring@v2.4.0
```

</details>

## Why this exists

Most prompting advice circulates as folklore. A trick from an older model gets copied into production prompts, and nobody checks whether it still helps or just burns tokens.

This skill gives coding agents a short, tested playbook for authoring system prompts, tool schemas, and portable Agent Skills. Every rule states how we know it works: checked directly against provider API docs, measured across repeated model runs, or labeled clearly as vendor guidance or an open question.

## What's included

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <h4><a href="skills/agent-system-authoring/references/system_instructions_guide.md">System prompts</a></h4>
      <p>Keeping active rule counts small, explicit word bans, clean delimiters, and skipping filler personas.</p>
      <br/>
    </td>
    <td width="50%" valign="top">
      <h4><a href="skills/agent-system-authoring/references/tool_schema_guide.md">Multi-provider tool schemas</a></h4>
      <p>Exact strict-mode JSON shapes for OpenAI, Anthropic, and Gemini, neutral tool descriptions, and parameter format rules.</p>
      <br/>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4><a href="skills/agent-system-authoring/references/skill_design_guide.md">Portable Agent Skills</a></h4>
      <p>Spec-compliant <code>SKILL.md</code> structure, progressive disclosure, one-hop references, PEP 723 scripts, and a standalone linter.</p>
      <br/>
    </td>
    <td width="50%" valign="top">
      <h4><a href="evidence/evidence_ledger.md">Evidence and templates</a></h4>
      <p>All 28 rules with verification tiers, a list of refuted myths, open hypotheses, and ready-to-edit starter templates.</p>
      <br/>
    </td>
  </tr>
</table>

*Starter files:* [SKILL.md](skills/agent-system-authoring/SKILL.md) · [System Prompt Template](skills/agent-system-authoring/assets/templates/system_prompt_template.md) · [Tool Schema Template](skills/agent-system-authoring/assets/templates/tool_schema_template.json) · [Zero-Reasoning Tool Template](skills/agent-system-authoring/assets/templates/tool_schema_zero_reasoning_template.json) · [Debunked Folklore](skills/agent-system-authoring/references/debunked_folklore.md)

## What held up

We ran 8,028 benchmark calls across four model families, plus 490 skill-eval calls and 455 isolated coding-agent sessions across five models. Repeated runs (N = 5 per prompt) are averaged at the prompt level before statistical testing.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="evidence/charts/what_held_up_dark.png">
    <source media="(prefers-color-scheme: light)" srcset="evidence/charts/what_held_up_light.png">
    <img alt="Benchmark summary chart comparing baseline and intervention pass rates, prompt token savings, and thinking token savings across 4 model families" src="evidence/charts/what_held_up_light.png" width="100%">
  </picture>
</p>

**Key takeaways:**
- **Be explicit on formats and bans:** specify exact parameter syntax and units, and name forbidden words directly instead of relying on hints.
- **Keep prompts and tool sets lean:** prune large tool catalogs, keep concurrent rule counts small, and keep tool descriptions factual and neutral.
- **Generalize fixes and keep repo docs portable:** state capability boundaries once on the owning tool instead of copying bug-report queries across tools, and keep `AGENTS.md` free of local sibling repos or one-off chat mix-ups.
- **Match the model mode:** put a `rationale` field first only when pre-output thinking is off, and skip CoT prompts, honorary personas, and `###` tool headers.
- **Use TypeScript in prose prompts:** it matched JSON Schema accuracy at half the prompt tokens (keep JSON Schema for native tool APIs).

### Skill evaluation

Eval Suite v4 ran on `GPT 6 Luna` (`490` calls, same-family blinded judge), and headless `pi v1.6.0` / `v1.10.0` coding-agent evaluations span **455 isolated sessions across 5 models and 4 labs** (`GPT 6 Luna`, `Nemotron 3.5 Super VL 120B`, `Nemotron 3 Ultra 550B`, `Poolside Laguna XS 2.1 33B`, and `Particle-1`; `P = 1` fixed repo fixture per task; full tables in [evals_results.md](evidence/evals_results.md) and [stats_recomputed.md](evidence/stats_recomputed.md)):

| Evaluation | Baseline | With skill | Result and cost |
| :--- | :--- | :--- | :--- |
| **Skill triggering** (9-skill registry + solo stress) | - | 1.000 F1, 50/50 solo | 0 false triggers across 150 negative calls (60/60 positives) |
| **Objective authoring probes** (8 tasks x 5, functional) | 37/40 (92.5%) | **39/40 (97.5%)** | +5.0pp (n.s., p = 0.17; 2+/0- tasks); unprompted strict `2/10 -> 10/10` |
| **Dual-order blinded judge** (10 tasks x 5 pairs) | 0.822 | **0.859** | +0.036 (p = 0.017; 14/2/34 pairs), 6.5x gen tokens |
| **Pi coding agent: `GPT 6 Luna` (`v2.3.0`)** (4 repos x 5, passive `--skill`) | 67.5% (1/20 strict) | **96.5%** (14/20 strict) | +29.0pp (`20/20` `skill_read`; 3/4 tasks `p = 0.0079`, `prompt` 92% ceiling) |
| **Pi coding agent: `GPT 6 Luna` (`v2.4.0`)** (4 repos x 5, passive `--skill`) | 71.5% (0/20 strict) | **90.0%** (7/20 strict) | +18.5pp (`20/20` `skill_read`; `prompt` `90% -> 82%`, `untrusted_data_isolation` `0/5`) |
| **Pi coding agent: `Particle-1` (`v2.4.0`)** (3-arm, 60 runs) | 70.0% (1/20 strict) | **93.5%** invoked (`89.0%` passive) | +23.5pp (tools & skill `100%` `5/5` strict; passive `skill_read` `16/20`) |
| **Pi coding agent: `Nemotron 3.5 Super VL 120B`** (3-arm, 60 runs) | 45.5% (0/20 strict) | **86.5%** invoked (`62.0%` passive) | +41.0pp (`4/4` tasks `p <= 0.0238`; passive `skill_read` `5/20`) |
| **Pi coding agent: `Nemotron 3 Ultra 550B`** (3-arm, 60 runs) | 51.0% (0/20 strict) | **85.5%** invoked (`64.5%` passive) | +34.5pp (`3/4` tasks `p = 0.0079`; `96%` tools; passive `skill_read` `11/20`) |
| **Pi coding agent: `Poolside Laguna XS 2.1 33B`** (3-arm, 60 runs) | 50.0% (0/20 strict) | **71.0%** invoked (`52.5%` passive) | +21.0pp (tools `+26pp`, skill repair `+46pp`; passive `skill_read` `2/20`) |

> [!NOTE]
> Live mechanism benchmarks cover four gateway model families (`GPT 6 Luna`, `Particle-1`, `Nemotron 3.5 Lightning`, and `Ling 3.2 Flash`), and live Pi coding-agent evaluations span `GPT 6 Luna`, `Particle-1`, `Nemotron 3.5 Super VL 120B`, `Nemotron 3 Ultra 550B`, and `Poolside Laguna XS 2.1 33B` (exact slugs and provenance in [source_checks.md](evidence/source_checks.md)). Closed frontier models (`Claude Opus 5.5`, `Claude Fable 5.2`, `Gemini 4 Hydrogen`, `GPT 6.2 Astra`) remain open in [unverified_hypotheses.md](evidence/unverified_hypotheses.md).

<details>
<summary><strong>Evaluation methodology, caveats, and trade-offs</strong></summary>

- **Benchmark call breakdown**: 8,028 calls total = 7,800 calls across Phases B to G and `H-08` (N = 5 repeats across 6 to 16 prompts per suite) plus 228 exploratory N = 1 calls in Phase A.
- **Benchmark caveats**: Parameter descriptions cut reasoning tokens on all 4 models while raising prompt tokens (+30% to +73%) and total tokens on 3 of 4 models. Explicit word bans were tested against unstated affirmative hints (`paired` vs `bare` lexical exclusion p >= 0.33). Phase splitting is derived from `PE-1` rule-density degradation rather than ablated directly as a separate arm. TypeScript vs JSON Schema parity is a 100% ceiling across 3 families; personas and `###` tool headers were measured on 1 model.
- **Eval Suite v4 details (2026-12-05, `GPT 6 Luna`)**: Triggering scored 60/60 positives and 0/150 false triggers (46/50 clean `'none'` on overlapping registry negatives, 50/50 solo). Unprompted `strict: true` emission on `comp_05` and `comp_08` is decoupled from functional routing/wire scoring (`baseline` 37/40 vs `with_skill` 39/40, p = 0.1705, `2+/0-` tasks: `comp_01` `3/5 -> 4/5`, `comp_07` `4/5 -> 5/5`; unprompted `strict_ok` `2/5 -> 5/5` on `comp_05` and `0/5 -> 5/5` on `comp_08`). Softening the clarify bullet eliminated `comp_05` bail-outs (`comp_05` judge jumped to `0.725 -> 0.850`, `+0.125`), while output proportionality lifted `comp_06` to `+0.020` (`0.805 -> 0.825`). Overall dual-order blinded judge scored `0.822 -> 0.859` (`+0.036`, t(9) = 2.93, p = 0.0169; `7+/1-` tasks; swap-consistent pairs `14` skill / `2` baseline / `34` flip-or-tie; `safety_and_boundaries` `3.900 -> 4.500`, `structural_clarity` `4.270 -> 4.620`, `conciseness_and_signal` `4.240 -> 3.970`; generation tokens `1,005 -> 6,558`; same-family `GPT 6 Luna` judge caveat).
- **Pi coding-agent details (455 sessions total across 5 models; 454/455 final records error-free)**: Isolated headless `pi v1.6.0` / `v1.10.0` runs on P = 1 fixed broken repository fixture per task (N = 5 runs/arm; `p = 0.0079` is the smallest possible 5-vs-5 exact permutation p-value (`2/252`), measuring stochastic run variance on that fixture rather than cross-repo generalization).
  - **`GPT 6 Luna` (`v2.3.0` baseline `Section 10.7` + earlier iterations: 175 sessions; 174/175 completed, 1 historical timeout)**: Earlier iterations (135 sessions) covered initial validation (30), Step-3 fixes (10), post-slim (15), Phase 5 (30), initial `v2.1.1` portability (10), and post-audit decontamination (40). In the `v2.3.0` 40-session execution-reliability A/B (`Section 10.7`), matched reference reads reached `19/20` (`20/20` `skill_read`, `0/40` timeouts) and aggregate `with_skill` checks reached `96.5%` (`193/200`, `14/20` strict vs `1/20` baseline): `multi_provider_tools` `48% -> 98%` (`4/5` strict, p = 0.0079, `95k -> 190k` tok), `broken_skill_repair` `60% -> 100%` (`5/5` strict, p = 0.0079, `98s -> 91s`, `189k -> 304k` tok), `prompt_hardening_refactor` `92% -> 92%` (`2/5` strict, `untrusted_data_isolation` `1/5 -> 5/5`, `38k -> 120k` tok), and `artifact_generalization_portability` `70% -> 96%` (`3/5` strict, p = 0.0079, `22k -> 78k` tok, `0` timeouts).
  - **`v2.4.0` evaluations (`Sections 10.11–10.12`, 100 clean `pi v1.10.0` sessions, `0` errors, `0` retries; `R-SYS-03` retired + `agentskills.io` Step 3, run prior to the `metadata.version` bump)**: On `GPT 6 Luna` (`40` sessions), `with_skill` reached `90.0%` (`7/20` strict; `multi_provider_tools` `50% -> 90%`, `broken_skill_repair` `60% -> 92%`, `artifact_generalization_portability` `86% -> 96%` with `no_unsolicited_security_boilerplate` `5/5` in both arms, while `prompt_hardening_refactor` fell `90% -> 82%`, `p = 0.0476`, as `untrusted_data_isolation` dropped `5/5 -> 0/5`). On `Particle-1` (`60` 3-arm sessions), `baseline` `70.0%` (`1/20` strict) rose to `89.0%` passive (`9/20` strict, `16/20` `skill_read`) and `93.5%` invoked (`11/20` strict, `5/5` strict on both `multi_provider_tools` and `broken_skill_repair`, `p = 0.0079`).
  - **Cross-model 3-arm evaluations via NVIDIA NIM (180 sessions: baseline vs passive `--skill` vs explicit `/skill:agent-system-authoring`, `Sections 10.8–10.10`)**: Separates passive `<available_skills>` self-activation from loaded skill-following lift. Passive `skill_read` scaled steeply with model tier (`10%` on `Laguna 33B`, `25%` on `Nemotron 3.5 Super VL 120B`, `55%` on `Nemotron 3 Ultra 550B`, vs `100%` on `GPT 6 Luna`), whereas explicit `/skill:agent-system-authoring` delivered large gains on all three non-OpenAI models: `Nemotron 3.5 Super VL` `45.5% -> 86.5%` (`+41.0pp`, `4/4` tasks `p <= 0.0238`: `20% -> 82%`, `38% -> 96%`, `64% -> 86%`, `60% -> 82%`), `Nemotron 3 Ultra` `51.0% -> 85.5%` (`+34.5pp`, `3/4` tasks `p = 0.0079`: `36% -> 96%` with `3/5` strict, `42% -> 86%`, `70% -> 84%`, `56% -> 76%`), and `Laguna XS 2.1` `50.0% -> 71.0%` (`+21.0pp`: `20% -> 46%` `p = 0.0238`, `42% -> 88%` `p = 0.0079`, `72% -> 78%`, `66% -> 72%`). Initial concurrent NIM sweeps hit 8/60 (`Super VL`), 4/60 (`Laguna`), and 11/60 (`Ultra`) transport/SSE timeouts across all 3 arms, which were retried sequentially (`1` worker) strictly on the `agent_error` criterion to obtain clean `60/60` (`iso=True`, `0` errors) traces.

</details>

<details>
<summary><strong>Evidence tiers (T1 to T5)</strong></summary>

Every rule in [evidence_ledger.md](evidence/evidence_ledger.md) carries one primary verification tag:

| Tier | Meaning |
| :--- | :--- |
| **T1** | Specification or provider API rule checked directly against official docs ([source_checks.md](evidence/source_checks.md)). |
| **T2** | Statistically significant prompt-level effect recomputed offline from bundled traces ([stats_recomputed.md](evidence/stats_recomputed.md)). |
| **T3** | Current official vendor guidance (Anthropic, OpenAI, Google), not measured by our harness. |
| **T4** | Peer-reviewed finding rooted in fixed mechanics (BPE tokenization, constrained decoding, context cost, FP non-determinism). |
| **T5** | Peer-reviewed learned behavior from earlier models; transfer to newer models is plausible but not re-measured. |
| **Methodology / Convention** | Evaluation design principles (`R-SYS-10`) or repo engineering standards (`R-SKILL-05`). |

</details>

<details>
<summary><strong>Full benchmark archive (8,028 benchmark calls + 490 eval calls + 455 real-agent Pi sessions)</strong></summary>

| Suite | Model | Calls | Focus | Full report |
| :--- | :--- | :---: | :--- | :--- |
| **Phase A** | `GPT 6 Luna` | 228 | Initial screening (N = 1) across 7 prompt and schema suites | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase B** | `GPT 6 Luna` | 480 | Equalized delimiters, personas, `rationale` ordering (N = 5) | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase C** | `GPT 6 Luna` | 480 | Counterbalanced tool gaming (`PC-1`) and explicit bans (`PC-2`) | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase D** | `GPT 6 Luna` | 1,030 | Param descriptions, verbosity ceiling, headers, digits, TS vs JSON | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase E** | `GPT 6 Luna` (`high`) | 880 | Rule density (5 to 50), long-context reminders, hard math personas | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **`H-08` Replication** | `Particle-1` | 950 | Cross-model replication of `PC-1`, `PC-2`, `PD-1`, `PD-4`, `PD-5` | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase F Cross-Arch (Nemotron)** | `Nemotron 3.5 Lightning` | 1,190 | Cross-family replication of `PB-6`, `PC-1`, `PC-2`, `PD-1`, `PD-4`, `PE-2` | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase F Cross-Arch (Ling)** | `Ling 3.2 Flash` | 1,510 | Cross-family replication of `PB-6`, `PE-1`, `PC-1`, `PC-2`, `PD-1`, `PD-4`, `PD-5` | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Phase G Stress & Untouched Rules** | `GPT 6 Luna` | 1,280 | Tool catalog scaling (`PG-1`), CoT on reasoning (`PG-2`), conflicting few-shots (`PG-3`), 16-turn memory (`PG-4`), 67k context (`PG-5`) | [stats_recomputed.md](evidence/stats_recomputed.md) |
| **Eval Suite v4** | `GPT 6 Luna` | 490 | 9-skill triggering, solo precision, decoupled probes, dual-order judge (2026-12-05) | [evals_results.md](evidence/evals_results.md) |
| **Pi Real-Agent Evals** | `GPT 6 Luna`, `Particle-1`, `Nemotron 3.5 Super VL`, `Nemotron 3 Ultra`, `Laguna XS 2.1` (`pi v1.6.0` / `v1.10.0`) | 455 sessions | Multi-turn broken-repo repair (`N = 5` x `4` repos, `P = 1`/task): `175` `GPT 6 Luna` iterative A/B sessions + `180` cross-model 3-arm (`baseline` / passive / `/skill`) sessions + `100` `v2.4.0` candidate sessions (`40` Luna + `60` `Particle-1`) | [stats_recomputed.md](evidence/stats_recomputed.md) |

All 7,800 Phase B to G and `H-08` runs, all 490 Eval v4 runs, and 454 of 455 recorded real-agent Pi sessions completed with 0 errors (1 historical post-audit run timed out at 360s; 0 errors across the latest `40` `GPT 6 Luna`, `180` cross-model, and `100` `v2.4.0` candidate records). Narrative synthesis lives in [empirical_results.md](evidence/empirical_results.md).

</details>

## Verify locally

All packaging checks, unit tests, and statistical tables run offline using Python's standard library alone (no API keys or extra packages needed). `recompute_stats.py` and `run_evals.py --rescore-only` verify report aggregation and stored-trace invariants, while `unittest` re-evaluates raw Phase B to G and `H-08` responses against the harness evaluators:

```bash
python -B skills/agent-system-authoring/scripts/verify_skill.py --monorepo skills/agent-system-authoring
python -B skills/agent-system-authoring/scripts/verify_skill.py --generic skills/agent-system-authoring
python -B evidence/recompute_stats.py --check
python -B evidence/run_evals.py --rescore-only --check
python -B -m unittest discover -s tests -v
```

These same checks run automatically on Ubuntu and Windows in [.github/workflows/verify.yml](.github/workflows/verify.yml). Pass `--generic` to `verify_skill.py` to lint any external Agent Skill folder.

## Repository layout

| Path | Contents |
| :--- | :--- |
| [`skills/agent-system-authoring/`](skills/agent-system-authoring/SKILL.md) | Installable skill package: `SKILL.md`, authoring guides, starter templates, eval suite, and stdlib linter. |
| [`evidence/`](evidence/README.md) | Raw JSONL completion traces, provenance harnesses, primary-source check log, and offline stats scripts. |
| [`tests/`](tests/) | Standard-library unit tests covering `verify_skill.py` and evidence utilities. |
| [`.github/workflows/verify.yml`](.github/workflows/verify.yml) | Cross-OS GitHub Actions workflow enforcing skill conformance and stats reproducibility. |

## License

Released under the [MIT License](LICENSE).
