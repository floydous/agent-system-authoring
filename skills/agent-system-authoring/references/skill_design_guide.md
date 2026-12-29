# Agent Skill Architecture & Design Guide

## Overview
An **Agent Skill** is a self-contained folder containing a `SKILL.md` entrypoint plus optional references, scripts, and static assets that agents discover from frontmatter metadata and load on demand via progressive disclosure. This guide reflects the [Agent Skills open specification](https://agentskills.io/specification) and the five official [`skill-creation` guides](https://agentskills.io/skill-creation/quickstart) (`quickstart`, `best-practices`, `optimizing-descriptions`, `evaluating-skills`, `using-scripts`), distinguishing **T1** spec facts, **T3** vendor recommendations, and **Project conventions**.

---

### R-SKILL-01: Package Directory Layout & Lifecycle (`T1` + `Project convention`)
- **Evidence Tier**: **T1 (Verified Fact)** — [agentskills.io/specification](https://agentskills.io/specification), [quickstart](https://agentskills.io/skill-creation/quickstart)
- **Specification Facts**:
  A skill directory requires **only `SKILL.md`** at its root (a single `< 20`-line file is completely valid). Project-local skills commonly live under `.agents/skills/<name>/SKILL.md` (many agents discover this directory automatically; verify with `/skills` where supported). Three optional lowercase subdirectories exist:
  - `scripts/`: Executable code agents can run.
  - `references/`: Additional documentation loaded only when needed.
  - `assets/`: Static templates, schemas, images, or data files.
- **How Skills Run**:
  1. **Discovery**: At session start, agents read only `name` and `description`.
  2. **Activation**: When a task matches `description`, the agent loads `SKILL.md`.
  3. **Execution**: The agent follows `SKILL.md` and loads referenced files or scripts on demand. (Tool-use and activation reliability vary across models — test on the models you actually deploy.)
- **Project Conventions**:
  `evals/` (`evals.json`) and repo-root `evidence/` (raw traces and provenance scripts, kept outside `skills/<name>/` so user installs stay lean) are adopted as **Project conventions** rather than open-spec mandates. Keep nesting shallow (`<= 3` levels) and tailor content concretely to the domain instead of copying meta-harness boilerplate.

---

### R-SKILL-02: Progressive Disclosure & Context Budget (`T1`)
- **Evidence Tier**: **T1 (Verified Fact)** — [agentskills.io/specification](https://agentskills.io/specification), [best-practices](https://agentskills.io/skill-creation/best-practices)
- **Specification Guidance**:
  1. **Metadata** (`~100` tokens): Only `name` and `description` load at startup for all skills.
  2. **Instructions** (`< 5000` tokens recommended): Keep `SKILL.md` under **`500` lines** containing only the core instructions needed on every run.
  3. **Resources** (on demand): Move detailed docs to `references/`, and tell the agent **when** to read each file (*"Read `references/api-errors.md` if the API returns a non-200 status"* beats *"see `references/` for details"*).
- **Spend Context Wisely**:
  - **Add what the agent lacks, omit what it knows**: Cut generic textbook explanations (what PDFs, HTTP, or migrations are). Ask of every paragraph: *"Would the agent get this wrong without this instruction?"* If no, delete it.
  - **Aim for moderate detail**: Overly comprehensive skills hurt performance because agents waste effort on instructions that do not apply to the current task.

---

### R-SKILL-03: YAML Frontmatter & Discovery Description (`T1` + `T3`)
- **Evidence Tier**: **T1 (Verified Fact)** ([agentskills.io/specification](https://agentskills.io/specification)) + **T3 (Current Vendor Guidance)** ([optimizing-descriptions](https://agentskills.io/skill-creation/optimizing-descriptions), [Anthropic Skill Best Practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices.md))
- **Verified Field Constraints (`T1`)**:

| Field | Required | Specification Constraint |
| :--- | :---: | :--- |
| `name` | Yes | `1–64` characters; lowercase alphanumeric (`a-z`, `0-9`) and hyphens (`-`) only; no leading/trailing/consecutive `-`; must match parent directory name. |
| `description` | Yes | `1–1024` characters; non-empty; describes **what** the skill does and **when** to use it. |
| `license` | No | License identifier or path to bundled license file. |
| `compatibility` | No | Max `500` characters specifying runtime/environment prerequisites. |
| `metadata` | No | Arbitrary string-to-string key-value mapping (`map[string]string`). |
| `allowed-tools` | No | Space-delimited list of pre-approved tools (experimental). |

- **Description Authoring Principles (`T3`)**:
  - **Intent over implementation**: Describe what the user is trying to accomplish, not internal mechanics.
  - **Explicit implicit triggers**: Note contexts where the skill helps even when the user does not name the domain jargon (e.g., *"even if they don't explicitly mention 'CSV'"*).
  - **Viewpoint note (conflicting vendor docs)**: [agentskills.io `optimizing-descriptions`](https://agentskills.io/skill-creation/optimizing-descriptions) recommends **imperative** phrasing (*"Use this skill when..."*) and `quickstart` uses imperative verbs (*"Roll dice... Use when asked..."*), while Anthropic's best-practices guide recommends **third person**. Pick one consistent phrasing and validate triggering empirically on your target agent(s).
  - Remember that agents often skip skills for trivial one-step requests they can answer directly; descriptions matter most for specialized APIs, conventions, or multi-step workflows.

---

### R-SKILL-04: Shallow Relative Linking (`T1`)
- **Evidence Tier**: **T1 (Verified Fact)** — [agentskills.io/specification](https://agentskills.io/specification)
- **Specification Guidance**:
  - Reference bundled files using relative paths from the skill root (e.g., `references/api_errors.md`, `scripts/validate.py`).
  - Keep file references **one level deep from `SKILL.md`** — avoid nested reference chains and parent-directory traversal (`../`).

---

### R-SKILL-05: Packaging Hygiene (`Project convention`)
- **Evidence Tier**: **Project convention**
- **Convention Rules**:
  - **Omit Private Secrets**: Never bundle API keys, bearer tokens, passwords, or private internal endpoints.
  - **Omit Transient Caches**: Clean `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.DS_Store`, and scratch artifacts before shipping.
  - **Omit Dev Test Suites & Trace Dumps**: Keep `tests/`, `pytest.ini`, `mock_*`, and heavy `evidence/` trace archives outside the installable `skills/<skill-name>/` bundle.

---

### R-SKILL-06: One-Off Commands, Self-Contained Scripts & Agentic CLI Design (`T1` + `T3`)
- **Evidence Tier**: **T1 (Verified Fact)** ([PEP 723](https://peps.python.org/pep-0723/), [Inline Script Metadata Spec](https://packaging.python.org/en/latest/specifications/inline-script-metadata/)) + **T3** ([using-scripts](https://agentskills.io/skill-creation/using-scripts))
- **Start Without a Script When Possible**:
  For simple tasks, put inline shell commands (e.g., `bash` / `powershell` snippets) or pinned one-off package commands directly in `SKILL.md` with no `scripts/` directory:
  - `uvx ruff@0.8.0 check .` / `pipx run 'black==24.10.0' .` (Python)
  - `npx eslint@9 --fix .` / `bunx eslint@9 --fix .` (JS/TS)
  - `deno run --allow-read npm:eslint@9 -- --fix .` (Deno; separate flags with `--`)
  - `go run golang.org/x/tools/cmd/goimports@v0.28.0 .` (Go)
  State runtime prerequisites clearly (or in `compatibility:`). Move logic into `scripts/` once a command grows complex or agents repeatedly reinvent it across runs.
- **Self-Contained Scripts with Inline Dependencies**:
  - **Python (PEP 723)**: Declare `# /// script` with `requires-python` and `dependencies = [...]` (run via `uv run` or `pipx run`; prefer stdlib + `pathlib.Path` + UTF-8 when feasible so scripts run without extra installs).
    ```python
    # /// script
    # requires-python = ">=3.10"
    # dependencies = []
    # ///
    ```
  - **Deno**: Pin `npm:<pkg>@<ver>` or `jsr:<pkg>@<ver>` directly in imports (`deno run scripts/extract.ts`).
  - **Bun**: Auto-installs pinned imports when no ancestor `node_modules/` exists (`bun run scripts/extract.ts`).
  - **Ruby**: Use `bundler/inline` with explicit gem versions (`~> 1.16`).
- **Agentic CLI Ergonomics (`using-scripts`)**:
  - **No interactive prompts (hard requirement)**: Agents run non-interactively and hang on TTY prompts, password dialogs, or confirmations. Accept all inputs via flags, env vars, or stdin.
  - **Concise `--help` with examples**: Include a short description, flags, and 1–2 usage examples.
  - **Actionable errors**: State what went wrong, valid values, and the exact fix instead of `"invalid input"`.
  - **Structured stdout, diagnostics to stderr**: Emit JSON/CSV/TSV to stdout and logs/warnings to stderr.
  - **Safe, predictable behavior**: Favor idempotency, `--dry-run` for stateful/destructive operations, distinct documented exit codes, and truncation-safe output sizes (summary/limit by default, or `--output <file>` / `--offset` pagination because harnesses truncate past ~10–30K chars).

---

## Core Authoring Patterns (`agentskills.io` `best-practices` — Use Only What Fits)
Do not force every pattern into every skill. Pick only the ones that fix concrete failure modes:

1. **Start from real expertise**: Extract procedures from hands-on tasks (steps that worked, corrections you made, exact I/O formats) or real repo artifacts (runbooks, patches, code reviews, failure reports) rather than generic LLM prose.
2. **Design coherent units**: Scope a skill like a well-factored function — narrow enough to trigger accurately, broad enough to avoid loading five conflicting skills for one task.
3. **Calibrate specificity to fragility**: Give flexible guidance + **why** (*"Do X because Y tends to cause Z"*) when multiple approaches work; prescribe exact commands with no extra flags only for fragile or destructive operations.
4. **Provide defaults, not menus**: Pick one default approach/tool with a brief escape hatch instead of listing five equal options.
5. **Favor reusable procedures over single-instance answers**: Teach the method that generalizes across inputs, not a hardcoded query for one example.
6. **Gotchas sections (inline in `SKILL.md`)**: Concrete environment facts that defy reasonable assumptions (soft deletes, mismatched ID names, misleading `/health` endpoints). Update gotchas whenever an agent makes a mistake you had to correct.
7. **Output format templates**: Show concrete structure directly inline (short) or in `assets/` (long/conditional) instead of describing layout in prose.
8. **Checklists, validation loops & plan-validate-execute**: For multi-step or destructive workflows, add a progress checklist, a verify-fix-repeat loop (script or reference checklist), or an intermediate structured plan validated against a source of truth before execution.

---

## Opt-In Operational Patterns (Complex Multi-Step Skills Only — `Project convention`)
Skip these on lightweight single-file or reference skills; apply only when multi-turn traces show a need:

1. **Mode Routing**: Put a brief routing block near the top when a skill has distinct modes (e.g., quick fix vs. full audit), keeping the fast path inline.
2. **Fact-Finding vs. Human Stop Gates**: Separate facts the agent inspects directly from decisions the user owns; pause before irreversible mutations.
3. **Anti-Shortcut Invariants**: Prohibit editing test fixtures/golden outputs, widening tolerances, dropping assertions, or hardcoding expected answers to force a pass.
4. **Stall Circuit Breaker**: Cap consecutive no-progress edits (e.g., `2–3`), then stop and surface the exact failure/diff.
5. **Cross-Session State & Correction Capture**: For multi-session workflows, maintain pointer-only state files (status, decisions, handoff, learned corrections) rather than duplicating prose.
6. **Objective Done Criteria**: Tie completion to a deterministic verification command (`exit code 0`) and a concise closing report.

---

## Evaluation & Description Tuning (`optimizing-descriptions`, `evaluating-skills`, `Project convention`)

### 1. Optimizing the `description` Field
1. Build ~20 realistic queries (casual wording, file paths, personal context, occasional typos): ~10 **should-trigger** (including implicit ones lacking domain jargon) and ~10 **should-not-trigger** **near-misses** sharing vocabulary with the domain.
2. **Split 60/40 into train and validation sets** (stratified across positives/negatives, fixed across iterations). Use *only* train failures to guide edits.
3. Run each query **`3+` times** and compute trigger rate (threshold `0.5` is a common default).
4. **Generalize fixes**: Avoid stuffing literal keywords from failed queries; adjust the underlying scope or boundary, stay under `1024` chars, and stop when validation peaks (usually `<= 5` iterations). Re-verify on 5–10 fresh held-out prompts.

### 2. Evaluating Output Quality (`evals/evals.json` + Workspace)
- Start with 2–3 realistic prompts (`prompt`, `expected_output`, optional `files`, and objective `assertions` added after observing the first pass). Run each case in a clean isolated context (`with_skill` vs. `without_skill` or `old_skill` snapshot) under a sibling workspace (`<skill>-workspace/iteration-N/<eval>/<arm>/{outputs,timing.json,grading.json}` + `benchmark.json` + `feedback.json`).
- **Require concrete evidence quotes** in `grading.json`; use deterministic scripts for mechanical checks and blind comparison for holistic quality.
- **Analyze & prune assertions**: Drop assertions that always pass in both arms (they inflate scores without measuring value) and fix/investigate assertions that always fail in both arms. Read **execution transcripts** and human `feedback.json` to find wasted turns, ignored instructions, or ambiguous steps.
- **Iterate lean**: Generalize from feedback, explain *why* rather than piling up rigid `ALWAYS`/`NEVER` rules, remove instructions that cause wasted work, and bundle repeated agent-written helpers into `scripts/`.

### 3. CLI Drift CI & Headless Agent A/B Evals (`Project convention`)
- **CLI drift check**: Extract fenced/backtick commands from `SKILL.md` and `references/*.md` and check referenced flags against actual `--help` / `argparse` definitions in CI.
- **Headless agent A/B harness**: For workflow-heavy skills, run `--variant current=...` vs. `--variant draft=...` in fresh fixture copies across `N >= 5` repeats (`R-SYS-10`), scoring strictly with an objective verifier (`exit code 0`) while logging turns, wall-clock seconds, tokens, and USD cost.
- **Skill-Load Isolation**: Prevent baseline and candidate A/B arms from silently loading an ambient user-level copy of the skill—via runner isolation flags (e.g., `--no-skills` with explicit `--skill <path>`), a clean temporary config directory, or by disabling/removing the global copy during the eval run.

---

## Pre-Release Checklist
1. Confirm `SKILL.md` starts lean (only what the agent lacks, `< 500` lines, `< 5000` tokens) and `name` (`kebab-case`, `1–64` chars) matches its parent folder (`R-SKILL-01`–`03`, `T1`).
2. Confirm `description` (`1–1024` chars) covers user intent, implicit triggers, and near-miss boundaries concisely in consistent phrasing (`R-SKILL-03`, `T1`/`T3`).
3. Confirm every extra file under `references/`, `scripts/`, or `assets/` is needed, linked one level deep from `SKILL.md` with a note on *when* to read/run it (`R-SKILL-04`, `T1`).
4. *If the skill handles complex multi-step workflows*: confirm the relevant opt-in patterns (gotchas, stop gates, anti-shortcut rules, stall breaker, validation loop, done criteria) are present without bloat (`Project convention`).
5. Confirm scripts (if any) declare inline deps (PEP 723 / Deno / Bun / Ruby), avoid interactive prompts, provide `--help`, emit actionable errors / structured stdout, cap output size, and match referenced CLI flags (`R-SKILL-06`, `T1`/`T3`).
6. Remove secrets, `__pycache__/`, `.pytest_cache/`, `tests/`, and `mock_*` files (`R-SKILL-05`, `Project convention`).
7. Run `python -B <skill-dir>/scripts/verify_skill.py --generic <target-skill-dir>` (exit code `0`) and validate triggering/output evals on isolated runs.
