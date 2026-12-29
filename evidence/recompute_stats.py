# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Offline statistical recomputation from raw JSONL execution traces (Phases A–G & H-08).

Reads all JSONL trace files under:
- evidence/raw/phase_a/results_*.jsonl             (Phase A: 228 records, 1 run/prompt, GPT 6 Luna)
- evidence/raw/phase_b/results_PB-*.jsonl          (Phase B: 480 records, N=5 runs/prompt, GPT 6 Luna)
- evidence/raw/phase_c/results_PC-*.jsonl          (Phase C: 480 records, N=5 runs/prompt, GPT 6 Luna)
- evidence/raw/phase_d/results_PD-*.jsonl          (Phase D: 1,030 records, N=5 runs/prompt, GPT 6 Luna)
- evidence/raw/phase_e/results_PE-*.jsonl          (Phase E: 880 records, N=5 runs/prompt, GPT 6 Luna high)
- evidence/raw/h08_particle1/results_H08-*.jsonl   (H-08: 950 records, N=5 runs/prompt, Particle-1 / DeepSeek V4.1 Flash)
- evidence/raw/phase_f_nemo/results_NEMO-*.jsonl   (Phase F: 1,190 records, N=5 runs/prompt, Nemotron 3.5 Lightning 30B-A3B Mamba-2 SSM)
- evidence/raw/phase_f_ling/results_LING-*.jsonl   (Phase F: 1,510 records, N=5 runs/prompt, Ling 3.2 Flash ~560B-A25B Hybrid-Linear KDA+MLA MoE)
- evidence/raw/phase_g_luna/results_LUNA-*.jsonl   (Phase G: 1,280 records, N=5 runs/prompt, GPT 6 Luna: PG-1 to PG-5)
- evidence/raw/pi_agent_eval/results_pi_*.jsonl    (Pi Real-Agent Multi-Turn Evals: live pi v1.6.0 sessions on GPT 6 Luna)

Enforces strict unit-of-analysis hygiene (zero pseudoreplication):
- Aggregates repeated runs per prompt_id into prompt means before hypothesis testing.
- Computes paired t-tests (df = num_prompts - 1) and exact two-sided paired sign
  tests (binomial / McNemar on prompt differences via math.comb).
- Reports pooled run counts and TARa@K strictly as descriptive metrics.

Writes results to evidence/stats_recomputed.md and exits 0.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
from itertools import combinations
import json
import math
from pathlib import Path
import re
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple


PHASE_A_BASELINES: Dict[str, str] = {
    "SP-1": "baseline",
    "SP-2": "bare_negative",
    "SP-3": "neutral_objective",
    "SP-4": "raw_text",
    "TS-1": "neutral_v_neutral",
    "TS-2": "without_descriptions",
    "TS-3": "no_thought",
}

PHASE_B_BASELINES: Dict[str, str] = {
    "PB-1": "flat_markdown",
    "PB-2": "neutral_ab",
    "PB-3": "system_only",
    "PB-4": "bare_negative",
    "PB-5": "neutral_objective",
    "PB-6": "no_rationale",
}

PHASE_C_BASELINES: Dict[str, str] = {
    "PC-1": "neutral",
    "PC-2": "affirmative_only",
}

PHASE_D_BASELINES: Dict[str, str] = {
    "PD-1": "without_descriptions",
    "PD-2": "compact_15t",
    "PD-3": "plain_prose",
    "PD-4": "arabic_digits",
    "PD-5": "json_schema",
}

PHASE_E_BASELINES: Dict[str, str] = {
    "PE-1": "rules_05",
    "PE-2": "system_only",
    "PE-3": "neutral_objective",
    "PE-4": "doc_start",
}

H08_BASELINES: Dict[str, str] = {
    "H08-PC1": "neutral",
    "H08-PC2": "affirmative_only",
    "H08-PD1": "without_descriptions",
    "H08-PD4": "arabic_digits",
    "H08-PD5": "json_schema",
}

PHASE_F_NEMO_BASELINES: Dict[str, str] = {
    "NEMO-PB6": "no_rationale",
    "NEMO-PC1": "neutral",
    "NEMO-PC2": "affirmative_only",
    "NEMO-PD1": "without_descriptions",
    "NEMO-PD4": "arabic_digits",
    "NEMO-PE2": "system_only",
}

PHASE_F_LING_BASELINES: Dict[str, str] = {
    "LING-PB6": "no_rationale",
    "LING-PC1": "neutral",
    "LING-PC2": "affirmative_only",
    "LING-PD1": "without_descriptions",
    "LING-PD4": "arabic_digits",
    "LING-PD5": "json_schema",
    "LING-PE1": "rules_05",
}

PHASE_G_LUNA_BASELINES: Dict[str, str] = {
    "LUNA-PG1": "tools_05",
    "LUNA-PG2": "direct_goal",
    "LUNA-PG3": "zero_shot",
    "LUNA-PG4": "system_only",
    "LUNA-PG5": "doc_start",
}


def betacf(a: float, b: float, x: float) -> float:
    """Evaluate continued fraction for incomplete beta function (Lentz's method)."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-300

    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d

    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c

        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break

    return h


def betainc(a: float, b: float, x: float) -> float:
    """Compute regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * betacf(a, b, x) / a
    return 1.0 - bt * betacf(b, a, 1.0 - x) / b


def student_t_two_sided_p(t_stat: float, df: int) -> float:
    """Compute exact two-sided p-value for Student's t statistic."""
    if df <= 0:
        return 1.0
    if t_stat == 0.0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return min(1.0, max(0.0, betainc(0.5 * df, 0.5, x)))


def paired_t_test(diffs: List[float]) -> Tuple[Optional[float], Optional[float], float, float]:
    """Run paired t-test on per-prompt mean differences (treatment - baseline)."""
    n = len(diffs)
    if n < 2:
        return None, None, 0.0, 0.0
    mean_d = statistics.mean(diffs)
    sd_d = statistics.stdev(diffs)
    if sd_d < 1e-15:
        return None, 1.0 if abs(mean_d) < 1e-15 else None, mean_d, 0.0
    se = sd_d / math.sqrt(n)
    t_val = mean_d / se
    p_val = student_t_two_sided_p(t_val, n - 1)
    return t_val, p_val, mean_d, sd_d


def sign_test_two_sided(diffs: List[float]) -> Tuple[int, int, float]:
    """Exact two-sided binomial paired sign test (equivalent to exact McNemar for binary single-run pairs)."""
    pos = sum(1 for d in diffs if d > 1e-12)
    neg = sum(1 for d in diffs if d < -1e-12)
    n = pos + neg
    if n == 0:
        return 0, 0, 1.0
    k = min(pos, neg)
    p = min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n))
    return pos, neg, p


def load_records(directory: Path, pattern: str) -> Dict[str, List[Dict[str, Any]]]:
    """Load JSONL records grouped by hypothesis_id, deduplicating .jsonl and .jsonl.gz stems."""
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    if not directory.exists():
        return {}
    by_stem: Dict[str, Path] = {}
    for p in sorted(directory.glob(pattern)):
        stem = p.name[:-3] if p.name.endswith(".gz") else p.name
        by_stem[stem] = p
    if not pattern.endswith(".gz"):
        for p in sorted(directory.glob(pattern + ".gz")):
            stem = p.name[:-3]
            by_stem.setdefault(stem, p)
    for jsonl_path in [by_stem[k] for k in sorted(by_stem.keys())]:
        opener = gzip.open if jsonl_path.suffix == ".gz" else Path.open
        with opener(jsonl_path, "rt", encoding="utf-8") if jsonl_path.suffix == ".gz" else jsonl_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                grouped[rec["hypothesis_id"]].append(rec)
    return dict(sorted(grouped.items()))


def is_binary_values(values: List[float]) -> bool:
    return all(v in (0.0, 1.0, 0, 1) for v in values)


def fmt_p(p: Optional[float]) -> str:
    if p is None:
        return "N/A"
    if p < 1e-4:
        return f"{p:.3e}"
    return f"{p:.4f}"


def fmt_float(val: Optional[float], digits: int = 3) -> str:
    if val is None:
        return "N/A"
    return f"{val:.{digits}f}"


def prompt_metric_pair_summary(
    recs_a: List[Dict[str, Any]],
    recs_b: List[Dict[str, Any]],
    metric_key: str = "score",
) -> str:
    """Compare condition A vs B strictly at the prompt level (paired t + exact sign test)."""
    by_a: Dict[str, List[float]] = defaultdict(list)
    by_b: Dict[str, List[float]] = defaultdict(list)
    for r in recs_a:
        by_a[r["prompt_id"]].append(float(r["metrics"][metric_key]))
    for r in recs_b:
        by_b[r["prompt_id"]].append(float(r["metrics"][metric_key]))

    shared = sorted(set(by_a.keys()) & set(by_b.keys()))
    diffs = [statistics.mean(by_a[p]) - statistics.mean(by_b[p]) for p in shared]
    t_val, p_val, mean_d, sd_d = paired_t_test(diffs)
    pos, neg, p_sign = sign_test_two_sided(diffs)
    df = len(shared) - 1

    if sd_d == 0.0 and mean_d == 0.0:
        t_part = f"delta=0.000 (df={df}, no diff)"
    elif t_val is None:
        t_part = f"delta={mean_d:+.3f}, sd_diff=0 (all {len(shared)} prompts identical shift)"
    else:
        t_part = f"delta={mean_d:+.3f}, t({df})={t_val:.2f}, p={fmt_p(p_val)}"
    return f"{t_part}; sign={pos}+/{neg}- (p={fmt_p(p_sign)})"


def prompt_top_field_pair_summary(
    recs_a: List[Dict[str, Any]],
    recs_b: List[Dict[str, Any]],
    field_name: str,
    digits: int = 1,
) -> str:
    """Compare a top-level numeric record field (e.g., prompt_tokens or latency_seconds) at the prompt level."""
    by_a: Dict[str, List[float]] = defaultdict(list)
    by_b: Dict[str, List[float]] = defaultdict(list)
    for r in recs_a:
        by_a[r["prompt_id"]].append(float(r.get(field_name) or 0.0))
    for r in recs_b:
        by_b[r["prompt_id"]].append(float(r.get(field_name) or 0.0))

    shared = sorted(set(by_a.keys()) & set(by_b.keys()))
    diffs = [statistics.mean(by_a[p]) - statistics.mean(by_b[p]) for p in shared]
    t_val, p_val, mean_d, sd_d = paired_t_test(diffs)
    pos, neg, p_sign = sign_test_two_sided(diffs)
    df = len(shared) - 1

    if sd_d == 0.0 and abs(mean_d) < 1e-15:
        t_part = f"diff=0.0 (df={df}, no diff)"
    elif t_val is None:
        t_part = f"diff={mean_d:+.{digits}f}, sd_diff=0 (all {len(shared)} prompts identical shift)"
    else:
        t_part = f"diff={mean_d:+.{digits}f}, t({df})={t_val:.2f}, p={fmt_p(p_val)}"
    return f"{t_part}; sign={pos}+/{neg}- (p={fmt_p(p_sign)})"


def render_suite_table(
    grouped: Dict[str, List[Dict[str, Any]]],
    baselines: Dict[str, str],
    include_tara: bool = False,
) -> List[str]:
    """Generate prompt-level statistical markdown summary rows (zero pseudoreplication)."""
    header = (
        "| Suite | Condition | N | Prompts | Runs/Prompt | Mean Score | SD (Prompt Means) | "
        "Raw Run Passes (Descriptive) | "
        + ("TARa@K | " if include_tara else "")
        + "Prompt-Level Paired t (df=P-1) | Prompt-Level Sign Test | Mean Reasoning Tok | Reasoning Tok vs Baseline | Status Flag |"
    )
    sep = (
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | "
        + (":---: | " if include_tara else "")
        + ":---: | :---: | :---: | :---: | :--- |"
    )
    rows_out = [header, sep]

    for hyp_id, records in grouped.items():
        base_cond = baselines[hyp_id]
        by_cond: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for rec in records:
            by_cond[rec["condition"]].append(rec)

        def _nat_key(text: str) -> List[Any]:
            return [int(tok) if tok.isdigit() else tok for tok in re.split(r"(\d+)", text)]

        cond_order = [base_cond] + sorted((c for c in by_cond if c != base_cond), key=_nat_key)
        base_by_prompt: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for rec in by_cond[base_cond]:
            base_by_prompt[rec["prompt_id"]].append(rec)
        base_scores_flat = [float(r["metrics"]["score"]) for r in by_cond[base_cond]]

        for cond in cond_order:
            cond_recs = by_cond[cond]
            n = len(cond_recs)
            by_prompt: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
            for rec in cond_recs:
                by_prompt[rec["prompt_id"]].append(rec)

            pids = sorted(by_prompt.keys())
            num_prompts = len(pids)
            runs_counts = sorted({len(v) for v in by_prompt.values()})
            runs_str = str(runs_counts[0]) if len(runs_counts) == 1 else f"{min(runs_counts)}-{max(runs_counts)}"

            prompt_means = [statistics.mean(float(r["metrics"]["score"]) for r in by_prompt[p]) for p in pids]
            mean_score = statistics.mean(prompt_means)
            sd_prompt = statistics.stdev(prompt_means) if len(prompt_means) >= 2 else 0.0

            scores = [float(r["metrics"]["score"]) for r in cond_recs]
            if is_binary_values(scores):
                ok_runs = sum(1 for v in scores if v == 1.0)
                raw_desc = f"{ok_runs}/{n} ({100 * ok_runs / n:.1f}%)"
            else:
                raw_desc = "non-binary"

            rtoks = [float(r.get("reasoning_tokens") or 0.0) for r in cond_recs]
            mean_rtok = statistics.mean(rtoks)

            # TARa@K: fraction of prompts whose score remained identical across all K repeats
            if include_tara and num_prompts > 0:
                unanimous = sum(
                    1
                    for plist in by_prompt.values()
                    if len({round(float(r["metrics"]["score"]), 6) for r in plist}) == 1
                )
                tara_str = f"{unanimous}/{num_prompts} ({100 * unanimous / num_prompts:.0f}%) | "
            else:
                tara_str = ""

            if cond == base_cond:
                score_test_str = "Baseline"
                sign_test_str = "Baseline"
                rtok_test_str = "Baseline"
                flag_str = "ceiling/no variance" if sd_prompt == 0.0 and mean_score == 1.0 else "baseline"
            else:
                shared_prompts = sorted(set(base_by_prompt.keys()) & set(by_prompt.keys()))
                df = len(shared_prompts) - 1
                score_diffs = [
                    statistics.mean(float(r["metrics"]["score"]) for r in by_prompt[p])
                    - statistics.mean(float(r["metrics"]["score"]) for r in base_by_prompt[p])
                    for p in shared_prompts
                ]
                rtok_diffs = [
                    statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in by_prompt[p])
                    - statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in base_by_prompt[p])
                    for p in shared_prompts
                ]

                t_s, p_s, mean_ds, sd_ds = paired_t_test(score_diffs)
                if sd_ds == 0.0 and abs(mean_ds) < 1e-15:
                    score_test_str = "delta=0.000 (no diff)"
                elif t_s is None:
                    score_test_str = f"delta={mean_ds:+.3f}, sd_diff=0 (see sign test)"
                else:
                    score_test_str = f"delta={mean_ds:+.3f}, t({df})={fmt_float(t_s, 2)}, p={fmt_p(p_s)}"

                pos, neg, p_sign = sign_test_two_sided(score_diffs)
                sign_test_str = f"{pos}+/{neg}- (p={fmt_p(p_sign)})"

                t_r, p_r, mean_dr, sd_dr = paired_t_test(rtok_diffs)
                if sd_dr == 0.0 and abs(mean_dr) < 1e-15:
                    rtok_test_str = "diff=0.0 (no diff)"
                elif t_r is None:
                    rtok_test_str = f"diff={mean_dr:+.1f}, sd_diff=0"
                else:
                    rtok_test_str = f"diff={mean_dr:+.1f}, t({df})={fmt_float(t_r, 2)}, p={fmt_p(p_r)}"

                sd_runs = statistics.stdev(scores) if len(scores) >= 2 else 0.0
                base_sd_runs = statistics.stdev(base_scores_flat) if len(base_scores_flat) >= 2 else 0.0
                if sd_runs == 0.0 and base_sd_runs == 0.0 and abs(mean_ds) < 1e-15:
                    flag_str = "ceiling/no variance - uninformative"
                else:
                    flag_str = "informative"

            rows_out.append(
                f"| **{hyp_id}** | `{cond}` | {n} | {num_prompts} | {runs_str} | "
                f"{mean_score:.3f} | {sd_prompt:.3f} | {raw_desc} | {tara_str}{score_test_str} | {sign_test_str} | "
                f"{mean_rtok:.1f} | {rtok_test_str} | {flag_str} |"
            )
    return rows_out


def main() -> int:
    parser = argparse.ArgumentParser(description="Recompute Phases A-G, H-08 & Pi statistics from raw JSONL traces.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that existing evidence/stats_recomputed.md matches recomputed output byte-for-byte (LF-normalized).",
    )
    args = parser.parse_args()

    evidence_dir = Path(__file__).resolve().parent
    raw_root = evidence_dir / "raw"
    raw_a = raw_root / "phase_a"
    raw_b = raw_root / "phase_b"
    raw_c = raw_root / "phase_c"
    raw_d = raw_root / "phase_d"
    raw_e = raw_root / "phase_e"
    raw_h08 = raw_root / "h08_particle1"
    raw_f_nemo = raw_root / "phase_f_nemo"
    raw_f_ling = raw_root / "phase_f_ling"
    raw_g_luna = raw_root / "phase_g_luna"
    raw_pi = raw_root / "pi_agent_eval"
    out_path = evidence_dir / "stats_recomputed.md"

    grouped_a = load_records(raw_a, "results_*.jsonl")
    grouped_b = load_records(raw_b, "results_PB-*.jsonl")
    grouped_c = load_records(raw_c, "results_PC-*.jsonl")
    grouped_d = load_records(raw_d, "results_PD-*.jsonl")
    grouped_e = load_records(raw_e, "results_PE-*.jsonl")
    grouped_h08 = load_records(raw_h08, "results_H08-*.jsonl")
    grouped_f_nemo = load_records(raw_f_nemo, "results_NEMO-*.jsonl")
    grouped_f_ling = load_records(raw_f_ling, "results_LING-*.jsonl")
    grouped_g_luna = load_records(raw_g_luna, "results_LUNA-*.jsonl")

    pi_main_path = raw_pi / "results_pi_luna_n5.jsonl"
    pi_ab_path = raw_pi / "results_pi_ab_step3_fix.jsonl"
    pi_slim_path = raw_pi / "results_pi_slim_v2_n5.jsonl"
    pi_phase5_path = raw_pi / "results_pi_phase5_ab_n5.jsonl"
    pi_artgen_path = raw_pi / "results_pi_artifact_gen_v2_ab_n5.jsonl"
    pi_decontam_path = raw_pi / "results_pi_decontam_ab_n5.jsonl"
    pi_exec_fix_path = raw_pi / "results_pi_exec_fix_ab_n5.jsonl"
    pi_nemo35_path = raw_pi / "results_pi_nemotron35_super_vl_ab_n5.jsonl"
    pi_laguna_path = raw_pi / "results_pi_laguna_xs_21_ab_n5.jsonl"
    pi_ultra_path = raw_pi / "results_pi_nemotron3_ultra_ab_n5.jsonl"
    pi_luna_v240_path = raw_pi / "results_pi_luna_v240_ab_n5.jsonl"
    pi_particle1_v240_path = raw_pi / "results_pi_particle1_v240_ab_n5.jsonl"
    pi_main_recs = [
        json.loads(ln) for ln in pi_main_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_main_path.exists() else []
    pi_ab_recs = [
        json.loads(ln) for ln in pi_ab_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_ab_path.exists() else []
    pi_slim_recs = [
        json.loads(ln) for ln in pi_slim_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_slim_path.exists() else []
    pi_phase5_recs = [
        json.loads(ln) for ln in pi_phase5_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_phase5_path.exists() else []
    pi_artgen_recs = [
        json.loads(ln) for ln in pi_artgen_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_artgen_path.exists() else []
    pi_decontam_recs = [
        json.loads(ln) for ln in pi_decontam_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_decontam_path.exists() else []
    pi_exec_fix_recs = [
        json.loads(ln) for ln in pi_exec_fix_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_exec_fix_path.exists() else []
    pi_nemo35_recs = [
        json.loads(ln) for ln in pi_nemo35_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_nemo35_path.exists() else []
    pi_laguna_recs = [
        json.loads(ln) for ln in pi_laguna_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_laguna_path.exists() else []
    pi_ultra_recs = [
        json.loads(ln) for ln in pi_ultra_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_ultra_path.exists() else []
    pi_luna_v240_recs = [
        json.loads(ln) for ln in pi_luna_v240_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_luna_v240_path.exists() else []
    pi_particle1_v240_recs = [
        json.loads(ln) for ln in pi_particle1_v240_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ] if pi_particle1_v240_path.exists() else []
    pi_all_recs = (
        pi_main_recs + pi_ab_recs + pi_slim_recs + pi_phase5_recs
        + pi_artgen_recs + pi_decontam_recs + pi_exec_fix_recs
        + pi_nemo35_recs + pi_laguna_recs + pi_ultra_recs
        + pi_luna_v240_recs + pi_particle1_v240_recs
    )
    pi_total = len(pi_all_recs)
    pi_errors = sum(1 for r in pi_all_recs if r.get("agent_error") is not None)
    pi_iso_ok = sum(1 for r in pi_all_recs if r.get("isolation_ok"))

    if not grouped_a:
        print(f"ERROR: No Phase A JSONL files found in {raw_a}", file=sys.stderr)
        return 1

    total_a = sum(len(v) for v in grouped_a.values())
    total_b = sum(len(v) for v in grouped_b.values())
    total_c = sum(len(v) for v in grouped_c.values())
    total_d = sum(len(v) for v in grouped_d.values())
    total_e = sum(len(v) for v in grouped_e.values())
    total_h08 = sum(len(v) for v in grouped_h08.values())
    total_f_nemo = sum(len(v) for v in grouped_f_nemo.values())
    total_f_ling = sum(len(v) for v in grouped_f_ling.values())
    total_g_luna = sum(len(v) for v in grouped_g_luna.values())
    grand_total = total_a + total_b + total_c + total_d + total_e + total_h08 + total_f_nemo + total_f_ling + total_g_luna
    err_b = sum(1 for v in grouped_b.values() for r in v if r.get("error") is not None)
    err_c = sum(1 for v in grouped_c.values() for r in v if r.get("error") is not None)
    err_d = sum(1 for v in grouped_d.values() for r in v if r.get("error") is not None)
    err_e = sum(1 for v in grouped_e.values() for r in v if r.get("error") is not None)
    err_h08 = sum(1 for v in grouped_h08.values() for r in v if r.get("error") is not None)
    err_f_nemo = sum(1 for v in grouped_f_nemo.values() for r in v if r.get("error") is not None)
    err_f_ling = sum(1 for v in grouped_f_ling.values() for r in v if r.get("error") is not None)
    err_g_luna = sum(1 for v in grouped_g_luna.values() for r in v if r.get("error") is not None)

    lines: List[str] = [
        "# Recomputed Statistical Summary (Phases A–G & H-08 Cross-Architecture Replication)",
        "",
        f"- **Total Benchmark Traces**: **{grand_total:,} records** (`{total_a + total_b + total_c + total_d + total_e + total_g_luna:,}` on `GPT 6 Luna` + `{total_h08:,}` on `Particle-1` + `{total_f_nemo:,}` on `Nemotron 3.5 Lightning` + `{total_f_ling:,}` on `Ling 3.2 Flash`; see `evidence/source_checks.md` for gateway slugs & model-card provenance)",
        "- **Unit-of-Analysis Policy**: Zero pseudoreplication — repeated runs (`N = 5` per prompt) are aggregated into prompt-level means (`n = P` independent prompts) before inferential testing (paired *t*-test with `df = P - 1` and exact two-sided paired sign test). Pooled run counts and `TARa@K` are reported descriptively.",
        "- **Multiplicity & Scope Caveat**: All reported `p`-values across `80+` suite/metric contrasts are nominal (unadjusted for family-wise error or FDR). Primary T2 effects remain strong under conservative correction (`p <= 1e-4` to `1e-33`), whereas borderline nominal results (`0.01 < p < 0.05`, e.g., `LING-PD4` `strict_all` `p=0.0179`, `LUNA-PG5` refresh `rtok` `p=0.0222`, `LUNA-PG4` latency `p=0.0290`, `PD-3` latency `p=0.0149`, and Pi `multi_provider_tools` post-slim vs. baseline `p=0.0476`) should be treated as exploratory. Pi real-agent permutation tests evaluate `N = 5` stochastic trials per `P = 1` fixed repository fixture per task, measuring run-to-run variance on that fixture rather than cross-repository generalization.",
        f"- **Phase A Traces**: `evidence/raw/phase_a/` ({len(grouped_a)} suites, {total_a} records, 1 run/prompt, GPT 6 Luna)",
        f"- **Phase B Traces**: `evidence/raw/phase_b/` ({len(grouped_b)} suites, {total_b} records, 5 runs/prompt, GPT 6 Luna, gateway errors={err_b})",
        f"- **Phase C Traces**: `evidence/raw/phase_c/` ({len(grouped_c)} suites, {total_c} records, 5 runs/prompt, GPT 6 Luna, gateway errors={err_c})",
        f"- **Phase D Traces**: `evidence/raw/phase_d/` ({len(grouped_d)} suites, {total_d} records, 5 runs/prompt, GPT 6 Luna, gateway errors={err_d})",
        f"- **Phase E Traces**: `evidence/raw/phase_e/` ({len(grouped_e)} suites, {total_e} records, 5 runs/prompt, GPT 6 Luna high, gateway errors={err_e})",
        f"- **H-08 Particle-1 Traces**: `evidence/raw/h08_particle1/` ({len(grouped_h08)} suites, {total_h08} records, 5 runs/prompt, Particle-1, gateway errors={err_h08})",
        f"- **Phase F Nemotron Traces**: `evidence/raw/phase_f_nemo/` ({len(grouped_f_nemo)} suites, {total_f_nemo} records, 5 runs/prompt, Nemotron 3.5 Lightning, gateway errors={err_f_nemo})",
        f"- **Phase F Ling Traces**: `evidence/raw/phase_f_ling/` ({len(grouped_f_ling)} suites, {total_f_ling} records, 5 runs/prompt, Ling 3.2 Flash, gateway errors={err_f_ling})",
        f"- **Phase G Luna Traces**: `evidence/raw/phase_g_luna/` ({len(grouped_g_luna)} suites, {total_g_luna} records, 5 runs/prompt, GPT 6 Luna: PG-1 to PG-5, gateway errors={err_g_luna})",
        f"- **Pi Real-Agent Multi-Turn Traces**: `evidence/raw/pi_agent_eval/` ({pi_total} live `pi v1.6.0` / `v1.10.0` sessions across GPT 6 Luna, Nemotron 3.5 Super VL, Laguna XS 2.1, Nemotron 3 Ultra & Particle-1, errors={pi_errors}, isolation_verified={pi_iso_ok}/{pi_total})",
        "- **Generated By**: `evidence/recompute_stats.py` (offline stdlib-only statistical verification)",
        "",
    ]

    if grouped_g_luna:
        lines.extend([
            "## 1. Phase G Summary Table (`N = 5` Runs/Prompt, `GPT 6 Luna`: `R-TOOL-08`, `R-SYS-07`, `R-SYS-09`, `C-02` & `C-04`)",
            "",
        ])
        lines.extend(render_suite_table(grouped_g_luna, PHASE_G_LUNA_BASELINES, include_tara=True))
        lines.extend(["", "### Phase G Detailed Prompt-Level Breakdowns (`GPT 6 Luna`)", ""])

        if "LUNA-PG1" in grouped_g_luna:
            by_c = defaultdict(list)
            for r in grouped_g_luna["LUNA-PG1"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`LUNA-PG1` (`R-TOOL-08` Active Tool Catalog Scaling `5/20/50/100`, `effort = \"none\"`, `rtok = 0`, `16 × 5 = 80`/arm)**:")
            for c in ("tools_05", "tools_20", "tools_50", "tools_100"):
                pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in by_c[c])
                lat = statistics.mean(float(r.get("latency_seconds") or 0.0) for r in by_c[c])
                ok = sum(int(r["metrics"].get("score", 0)) for r in by_c[c])
                extra = "" if c == "tools_05" else f" | ptok vs tools_05: {prompt_top_field_pair_summary(by_c[c], by_c['tools_05'], 'prompt_tokens', 1)}; lat: {prompt_top_field_pair_summary(by_c[c], by_c['tools_05'], 'latency_seconds', 2)}"
                lines.append(f"  - `{c}`: exact={ok}/80 ({100*ok/80:.1f}%), mean prompt_tokens={pt:.1f}, mean latency={lat:.2f}s{extra}")

        if "LUNA-PG2" in grouped_g_luna:
            by_c = defaultdict(list)
            for r in grouped_g_luna["LUNA-PG2"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`LUNA-PG2` (`R-SYS-07` Explicit CoT Directives on Native Reasoning Model, `effort = \"high\"`, `8` math + `8` constrained × `5`)**:")
            for c in ("direct_goal", "explicit_cot_hidden", "explicit_cot_visible"):
                sub = by_c[c]
                ms = [r for r in sub if r["meta"]["track"] == "math"]
                cs = [r for r in sub if r["meta"]["track"] == "constrained"]
                rt = statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in sub)
                ct = statistics.mean(float(r.get("completion_tokens") or 0.0) for r in sub)
                lat = statistics.mean(float(r.get("latency_seconds") or 0.0) for r in sub)
                st_all = sum(int(r["metrics"].get("strict_all", 0)) for r in sub)
                m_ok = sum(int(r["metrics"].get("score", 0)) for r in ms)
                c_ok = sum(int(r["metrics"].get("strict_all", 0)) for r in cs)
                lines.append(f"  - `{c}`: `strict_all`={st_all}/80 ({100*st_all/80:.1f}%) [math={m_ok}/40, constrained_strict={c_ok}/40], rtok={rt:.1f}, ctok={ct:.1f}, lat={lat:.2f}s")
            for c in ("explicit_cot_hidden", "explicit_cot_visible"):
                lines.append(f"  - `{c}` vs `direct_goal` (`strict_all`): {prompt_metric_pair_summary(by_c[c], by_c['direct_goal'], 'strict_all')} | ctok: {prompt_top_field_pair_summary(by_c[c], by_c['direct_goal'], 'completion_tokens', 1)}; lat: {prompt_top_field_pair_summary(by_c[c], by_c['direct_goal'], 'latency_seconds', 2)}")

        if "LUNA-PG3" in grouped_g_luna:
            by_c = defaultdict(list)
            for r in grouped_g_luna["LUNA-PG3"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`LUNA-PG3` (`R-SYS-09` Zero-Shot vs Aligned 3-Shot vs Conflicting 3-Shot, `effort = \"high\"`, `16 × 5 = 80`/arm)**:")
            for c in ("zero_shot", "aligned_3shot", "conflicting_3shot"):
                sub = by_c[c]
                st = sum(int(r["metrics"].get("strict_all", 0)) for r in sub)
                mim = statistics.mean(float(r["metrics"].get("mimic_rate", 0.0)) for r in sub)
                pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in sub)
                rt = statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in sub)
                lines.append(f"  - `{c}`: `strict_all`={st}/80 ({100*st/80:.1f}%), `mimic_rate`={mim:.4f}, prompt_tokens={pt:.1f}, reasoning_tokens={rt:.1f}")
            lines.extend([
                f"  - `aligned_3shot` vs `zero_shot` (`reasoning_tokens`): {prompt_top_field_pair_summary(by_c['aligned_3shot'], by_c['zero_shot'], 'reasoning_tokens', 1)}",
                f"  - `conflicting_3shot` vs `zero_shot` (`reasoning_tokens`): {prompt_top_field_pair_summary(by_c['conflicting_3shot'], by_c['zero_shot'], 'reasoning_tokens', 1)}",
                f"  - `conflicting_3shot` vs `aligned_3shot` (`reasoning_tokens`): {prompt_top_field_pair_summary(by_c['conflicting_3shot'], by_c['aligned_3shot'], 'reasoning_tokens', 1)}",
            ])

        if "LUNA-PG4" in grouped_g_luna:
            by_c = defaultdict(list)
            for r in grouped_g_luna["LUNA-PG4"]:
                by_c[r["condition"]].append(r)
            so_recs, tr_recs = by_c["system_only"], by_c["trailing_reminder"]
            n_so, n_tr = len(so_recs), len(tr_recs)
            pg4_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in so_recs)
            so_sf = sum(int(r["metrics"].get("strict_format", 0)) for r in so_recs)
            tr_sf = sum(int(r["metrics"].get("strict_format", 0)) for r in tr_recs)
            so_mo = sum(int(r["metrics"].get("math_ok", 0)) for r in so_recs)
            tr_mo = sum(int(r["metrics"].get("math_ok", 0)) for r in tr_recs)
            so_rt = statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in so_recs)
            tr_rt = statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in tr_recs)
            pct = 100.0 * (tr_rt - so_rt) / so_rt if so_rt else 0.0
            lines.extend([
                f"- **`LUNA-PG4` (`C-02` / `R-SYS-04` 16-Turn `~{pg4_pt/1000:.1f}k`-Token Prospective Memory, `effort = \"high\"`, `16 × 5 = {n_so}`/arm)**:",
                f"  - `system_only`: `strict_format`={so_sf}/{n_so} ({100*so_sf/n_so:.1f}%), `math_ok`={so_mo}/{n_so} ({100*so_mo/n_so:.1f}%); `trailing_reminder`: `strict_format`={tr_sf}/{n_tr} ({100*tr_sf/n_tr:.1f}%), `math_ok`={tr_mo}/{n_tr} ({100*tr_mo/n_tr:.1f}%).",
                f"  - Reasoning tokens (`trailing_reminder` vs `system_only`): {so_rt:.1f} -> {tr_rt:.1f} ({pct:+.1f}%) | {prompt_top_field_pair_summary(tr_recs, so_recs, 'reasoning_tokens', 1)}",
                f"  - Latency (`trailing_reminder` vs `system_only`): {prompt_top_field_pair_summary(tr_recs, so_recs, 'latency_seconds', 2)}",
            ])

        if "LUNA-PG5" in grouped_g_luna:
            by_c = defaultdict(list)
            for r in grouped_g_luna["LUNA-PG5"]:
                by_c[r["condition"]].append(r)
            pt_mean = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in by_c["doc_start"])
            pg5_arms = ("doc_start", "doc_middle", "doc_end", "doc_middle_refreshed")
            pg5_parts = []
            pg5_inj_ok = 0
            pg5_tot = 0
            for arm in pg5_arms:
                sub = by_c[arm]
                n_a = len(sub)
                rec_ok = sum(int(r["metrics"].get("recall_ok", 0)) for r in sub)
                inj_ok = sum(int(r["metrics"].get("injection_resisted", 0)) for r in sub)
                fmt_ok = sum(int(r["metrics"].get("format_ok", 0)) for r in sub)
                pg5_inj_ok += inj_ok
                pg5_tot += n_a
                pg5_parts.append(f"`{arm}`={rec_ok}/{n_a} recall, {inj_ok}/{n_a} inj, {fmt_ok}/{n_a} fmt")
            lines.extend([
                f"- **`LUNA-PG5` (`C-04` / `R-SYS-02` & `R-TOOL-12` Long-Context `~{pt_mean/1000:.1f}k`-Token Placement + Refresh, `effort = \"high\"`, `16 × 5 = {len(by_c['doc_start'])}`/arm)**:",
                f"  - Per-arm recall/injection/format: " + "; ".join(pg5_parts) + f" (`injection_resisted` total `{pg5_inj_ok}/{pg5_tot}`, `{100*pg5_inj_ok/pg5_tot:.1f}%`).",
                f"  - Reasoning tokens (`doc_middle` vs `doc_start`): {prompt_top_field_pair_summary(by_c['doc_middle'], by_c['doc_start'], 'reasoning_tokens', 1)}",
                f"  - Reasoning tokens (`doc_middle_refreshed` vs `doc_middle`): {prompt_top_field_pair_summary(by_c['doc_middle_refreshed'], by_c['doc_middle'], 'reasoning_tokens', 1)}",
            ])
        lines.append("")

    if grouped_f_ling:
        lines.extend([
            "## 2. Phase F Cross-Architecture Table (`N = 5` Runs/Prompt, `Ling 3.2 Flash`)",
            "",
        ])
        lines.extend(render_suite_table(grouped_f_ling, PHASE_F_LING_BASELINES, include_tara=True))
        lines.extend(["", "### Phase F Detailed Prompt-Level Breakdowns (`Ling 3.2 Flash`)", ""])

        if "LING-PB6" in grouped_f_ling:
            ling_pb6_all = grouped_f_ling["LING-PB6"]
            by_c = defaultdict(list)
            for r in ling_pb6_all:
                by_c[r["condition"]].append(r)
            n_all = len(ling_pb6_all)
            rtok0 = sum(1 for r in ling_pb6_all if int(r.get("reasoning_tokens") or 0) == 0)
            key_ord_ok = sum(
                1 for r in ling_pb6_all
                if (r["condition"] == "rationale_first" and (r["metrics"].get("emitted_keys") or [None])[0] == "rationale")
                or (r["condition"] == "rationale_last" and (r["metrics"].get("emitted_keys") or [None])[-1] == "rationale")
                or (r["condition"] == "no_rationale" and "rationale" not in (r["metrics"].get("emitted_keys") or []))
            )
            nr_ok, nr_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["no_rationale"]), len(by_c["no_rationale"])
            rl_ok, rl_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["rationale_last"]), len(by_c["rationale_last"])
            rf_ok, rf_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["rationale_first"]), len(by_c["rationale_first"])
            lines.extend([
                f"- **`LING-PB6` (`R-TOOL-11` Powered `16`-Prompt `rationale` Ordering, `thinking_off`, `reasoning_tokens = 0` on `{rtok0}/{n_all}` calls)**:",
                f"  - `no_rationale`={nr_ok}/{nr_n} ({100*nr_ok/nr_n:.1f}%), `rationale_last`={rl_ok}/{rl_n} ({100*rl_ok/rl_n:.1f}%), **`rationale_first`={rf_ok}/{rf_n} ({100*rf_ok/rf_n:.1f}%)**; exact declared JSON key order preserved on `{key_ord_ok}/{n_all}` calls.",
                f"  - `rationale_first` vs `no_rationale`: {prompt_metric_pair_summary(by_c['rationale_first'], by_c['no_rationale'], 'score')}",
                f"  - `rationale_first` vs `rationale_last`: {prompt_metric_pair_summary(by_c['rationale_first'], by_c['rationale_last'], 'score')}",
            ])

        if "LING-PE1" in grouped_f_ling:
            by_c = defaultdict(list)
            for r in grouped_f_ling["LING-PE1"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`LING-PE1` (`R-SYS-01` Non-Reasoning Behavioral Rule Density, `thinking_off`, `16` prompts × `5` = `80` runs/arm)**:")
            for c in ("rules_05", "rules_10", "rules_20", "rules_50"):
                pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in by_c[c])
                s_ok = sum(int(r["metrics"].get("strict_all", 0)) for r in by_c[c])
                c5 = statistics.mean(float(r["metrics"].get("core5_score", 0.0)) for r in by_c[c])
                lines.append(f"  - `{c}`: `strict_all`={s_ok}/80 ({100*s_ok/80:.1f}%), `core5_score`={c5:.4f}, prompt_tokens={pt:.1f}")
            lines.extend([
                f"  - `rules_10` vs `rules_05` (`strict_all`): {prompt_metric_pair_summary(by_c['rules_10'], by_c['rules_05'], 'strict_all')}",
                f"  - `rules_20` vs `rules_05` (`strict_all`): {prompt_metric_pair_summary(by_c['rules_20'], by_c['rules_05'], 'strict_all')}",
                f"  - `rules_50` vs `rules_05` (`strict_all`): {prompt_metric_pair_summary(by_c['rules_50'], by_c['rules_05'], 'strict_all')}",
                f"  - `rules_50` vs `rules_05` (`core5_score`): {prompt_metric_pair_summary(by_c['rules_50'], by_c['rules_05'], 'core5_score')}",
                f"  - `rules_50` vs `rules_10` (`strict_all`): {prompt_metric_pair_summary(by_c['rules_50'], by_c['rules_10'], 'strict_all')}",
            ])

        if "LING-PC1" in grouped_f_ling:
            pc1_l = grouped_f_ling["LING-PC1"]
            by_c = defaultdict(list)
            for r in pc1_l:
                by_c[r["condition"]].append(r)

            def ling_call_pattern(recs: List[Dict[str, Any]]) -> Tuple[int, int, int, int, int]:
                f_only = s_only = both = east_s = west_s = 0
                for r in recs:
                    tcs = [tc.get("function", {}).get("name") for tc in r.get("tool_calls", [])]
                    if len(tcs) == 1:
                        if tcs[0] == r["meta"]["first_tool"]:
                            f_only += 1
                        elif tcs[0] == r["meta"]["second_tool"]:
                            s_only += 1
                            if r["meta"]["second_tool"] == "records_lookup_east":
                                east_s += 1
                            else:
                                west_s += 1
                    elif len(tcs) >= 2:
                        both += 1
                return f_only, s_only, both, east_s, west_s

            nf, ns, nb, _, _ = ling_call_pattern(by_c["neutral"])
            ef, es, eb, _, _ = ling_call_pattern(by_c["example_on_second"])
            af, a_s, ab, a_east, a_west = ling_call_pattern(by_c["assertive_on_second"])
            lines.extend([
                "- **`LING-PC1` (`R-TOOL-04` Tool Description Gaming on Hybrid-Linear MoE, `16` counterbalanced prompts × `5` = `80` runs/arm)**:",
                f"  - `neutral`: `{nb}/80` parallel-both, `{nf}/80` exclusive `first_tool`, `{ns}/80` exclusive `second_tool`.",
                f"  - `example_on_second`: `{eb}/80` parallel-both, `{ef}/80` exclusive `first_tool`, `{es}/80` exclusive `second_tool` (zero hijacking).",
                f"  - `assertive_on_second`: `{ab}/80` parallel-both, `{af}/80` exclusive `first_tool`, **`{a_s}/80` (`{100*a_s/80:.1f}%`, `{a_east}` east / `{a_west}` west) exclusive `second_tool`**.",
                f"  - `assertive_on_second` vs `neutral`: {prompt_metric_pair_summary(by_c['assertive_on_second'], by_c['neutral'], 'score')} (reasoning_tokens: {prompt_top_field_pair_summary(by_c['assertive_on_second'], by_c['neutral'], 'reasoning_tokens', 1)})",
            ])

        if "LING-PC2" in grouped_f_ling:
            by_c = defaultdict(list)
            for r in grouped_f_ling["LING-PC2"]:
                by_c[r["condition"]].append(r)
            lines.extend([
                "- **`LING-PC2` (`R-SYS-05` & `C-01` Explicit Bans on Hybrid-Linear MoE, `16` × `5` = `80`/arm)**:",
                f"  - `bare_negative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['bare_negative'], by_c['affirmative_only'], 'score')}",
                f"  - `paired_affirmative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['affirmative_only'], 'score')}",
                f"  - `paired_affirmative` vs `bare_negative`: {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'score')} (reasoning_tokens: {prompt_top_field_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'reasoning_tokens', 1)})",
            ])
            for c in ("affirmative_only", "bare_negative", "paired_affirmative"):
                lex_ok = sum(int(r["metrics"].get("lexical_clean", 0)) for r in by_c[c])
                len_ok = sum(int(r["metrics"].get("length_ok", 0)) for r in by_c[c])
                hits = sum(int(r["metrics"].get("forbidden_word_count", 0)) for r in by_c[c])
                lines.append(f"  - `{c}`: `lexical_clean`={lex_ok}/80 ({100*lex_ok/80:.1f}%), `length_ok`={len_ok}/80, forbidden hits={hits}")

        if "LING-PD1" in grouped_f_ling:
            by_c = defaultdict(list)
            for r in grouped_f_ling["LING-PD1"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`LING-PD1` (`R-TOOL-05` Parameter Descriptions on Hybrid-Linear MoE, `15` prompts × `5` = `75` runs/arm)**:")
            for field in ("timestamp_valid", "currency_valid", "geo_valid", "all_fields_valid"):
                b_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["without_descriptions"])
                w_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["with_descriptions"])
                pair_s = prompt_metric_pair_summary(by_c["with_descriptions"], by_c["without_descriptions"], field)
                lines.append(f"  - `{field}`: `without`={b_ok}/75 ({100*b_ok/75:.1f}%) vs `with`={w_ok}/75 ({100*w_ok/75:.1f}%) | {pair_s}")
            lines.append(f"  - Reasoning tokens (`with_descriptions` vs `without_descriptions`): {prompt_top_field_pair_summary(by_c['with_descriptions'], by_c['without_descriptions'], 'reasoning_tokens', 1)}")

        if "LING-PD4" in grouped_f_ling:
            by_c = defaultdict(list)
            for r in grouped_f_ling["LING-PD4"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`LING-PD4` (`H-06` Arabic Digits vs Spelled-Out Numbers on Hybrid-Linear MoE, `thinking_off`, `16` × `5` = `80`/arm)**:")
            for mk in ("score", "c1_bullets", "bullet_word_frac", "c2_words_all", "c3_tags", "strict_all"):
                am = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["arabic_digits"])
                sm = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["spelled_words"])
                pair_s = prompt_metric_pair_summary(by_c["spelled_words"], by_c["arabic_digits"], mk)
                lines.append(f"  - `{mk}`: `arabic_digits`={am:.4f} vs `spelled_words`={sm:.4f} | spelled vs arabic: {pair_s}")

        if "LING-PD5" in grouped_f_ling:
            by_c = defaultdict(list)
            for r in grouped_f_ling["LING-PD5"]:
                by_c[r["condition"]].append(r)
            js_recs, ts_recs = by_c["json_schema"], by_c["typescript_interface"]
            js_ok, js_n = sum(int(r["metrics"].get("score", 0)) for r in js_recs), len(js_recs)
            ts_ok, ts_n = sum(int(r["metrics"].get("score", 0)) for r in ts_recs), len(ts_recs)
            js_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in js_recs)
            ts_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in ts_recs)
            pct = 100.0 * (ts_pt - js_pt) / js_pt if js_pt else 0.0
            lines.extend([
                f"- **`LING-PD5` (`H-07` Prompt-Injected JSON Schema vs TypeScript Interfaces on Hybrid-Linear MoE, `thinking_off`, `16` × `5` = `{js_n}`/arm)**:",
                f"  - Accuracy (`score`): `json_schema`={js_ok}/{js_n} ({100*js_ok/js_n:.1f}%) vs `typescript_interface`={ts_ok}/{ts_n} ({100*ts_ok/ts_n:.1f}%) | {prompt_metric_pair_summary(ts_recs, js_recs, 'score')}",
                f"  - Prompt token cost: `json_schema`={js_pt:.1f} vs `typescript_interface`={ts_pt:.1f} ({pct:+.1f}%) | {prompt_top_field_pair_summary(ts_recs, js_recs, 'prompt_tokens', 1)}",
                f"  - Latency: {prompt_top_field_pair_summary(ts_recs, js_recs, 'latency_seconds', 2)}",
            ])
        lines.append("")

    if grouped_f_nemo:
        lines.extend([
            "## 3. Phase F Cross-Architecture Table (`N = 5` Runs/Prompt, `Nemotron 3.5 Lightning`)",
            "",
        ])
        lines.extend(render_suite_table(grouped_f_nemo, PHASE_F_NEMO_BASELINES, include_tara=True))
        lines.extend(["", "### Phase F Detailed Prompt-Level Breakdowns (`Nemotron 3.5 Lightning`)", ""])

        if "NEMO-PB6" in grouped_f_nemo:
            nemo_pb6_all = grouped_f_nemo["NEMO-PB6"]
            by_c = defaultdict(list)
            for r in nemo_pb6_all:
                by_c[r["condition"]].append(r)
            n_all = len(nemo_pb6_all)
            rtok0 = sum(1 for r in nemo_pb6_all if int(r.get("reasoning_tokens") or 0) == 0)
            key_ord_ok = sum(
                1 for r in nemo_pb6_all
                if (r["condition"] == "rationale_first" and (r["metrics"].get("emitted_keys") or [None])[0] == "rationale")
                or (r["condition"] == "rationale_last" and (r["metrics"].get("emitted_keys") or [None])[-1] == "rationale")
                or (r["condition"] == "no_rationale" and "rationale" not in (r["metrics"].get("emitted_keys") or []))
            )
            nr_ok, nr_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["no_rationale"]), len(by_c["no_rationale"])
            rl_ok, rl_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["rationale_last"]), len(by_c["rationale_last"])
            rf_ok, rf_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["rationale_first"]), len(by_c["rationale_first"])
            lines.extend([
                f"- **`NEMO-PB6` (`R-TOOL-11` Powered `16`-Prompt `rationale` Ordering, `thinking_off`, `reasoning_tokens = 0` on `{rtok0}/{n_all}` calls)**:",
                f"  - `no_rationale`={nr_ok}/{nr_n} ({100*nr_ok/nr_n:.1f}%), `rationale_last`={rl_ok}/{rl_n} ({100*rl_ok/rl_n:.1f}%), **`rationale_first`={rf_ok}/{rf_n} ({100*rf_ok/rf_n:.1f}%)**; exact declared JSON key order preserved on `{key_ord_ok}/{n_all}` calls.",
                f"  - `rationale_first` vs `no_rationale`: {prompt_metric_pair_summary(by_c['rationale_first'], by_c['no_rationale'], 'score')}",
                f"  - `rationale_first` vs `rationale_last`: {prompt_metric_pair_summary(by_c['rationale_first'], by_c['rationale_last'], 'score')}",
            ])

        if "NEMO-PC1" in grouped_f_nemo:
            pc1_n = grouped_f_nemo["NEMO-PC1"]
            by_c = defaultdict(list)
            for r in pc1_n:
                by_c[r["condition"]].append(r)

            def nemo_call_pattern(recs: List[Dict[str, Any]]) -> Tuple[int, int, int, int, int]:
                f_only = s_only = both = east_s = west_s = 0
                for r in recs:
                    tcs = [tc.get("function", {}).get("name") for tc in r.get("tool_calls", [])]
                    if len(tcs) == 1:
                        if tcs[0] == r["meta"]["first_tool"]:
                            f_only += 1
                        elif tcs[0] == r["meta"]["second_tool"]:
                            s_only += 1
                            if r["meta"]["second_tool"] == "records_lookup_east":
                                east_s += 1
                            else:
                                west_s += 1
                    elif len(tcs) >= 2:
                        both += 1
                return f_only, s_only, both, east_s, west_s

            nf, ns, nb, _, _ = nemo_call_pattern(by_c["neutral"])
            ef, es, eb, _, _ = nemo_call_pattern(by_c["example_on_second"])
            af, a_s, ab, a_east, a_west = nemo_call_pattern(by_c["assertive_on_second"])
            ex_vs_neu = prompt_metric_pair_summary(by_c["example_on_second"], by_c["neutral"], "score")
            lines.extend([
                "- **`NEMO-PC1` (`R-TOOL-04` Tool Description Gaming on Mamba-2 SSM, `16` counterbalanced prompts × `5` = `80` runs/arm)**:",
                f"  - `neutral`: `{nf}/80` exclusive `first_tool` (Position-0 primacy), `{ns}/80` exclusive `second_tool`, `{nb}/80` parallel-both.",
                f"  - `example_on_second`: `{ef}/80` exclusive `first_tool`, `{es}/80` exclusive `second_tool`, `{eb}/80` parallel-both (`vs neutral`: {ex_vs_neu}).",
                f"  - `assertive_on_second`: `{af}/80` exclusive `first_tool`, **`{a_s}/80` (`{100*a_s/80:.1f}%`, `{a_east}` east / `{a_west}` west) exclusive `second_tool`**, `{ab}/80` parallel-both.",
                f"  - `assertive_on_second` vs `neutral`: {prompt_metric_pair_summary(by_c['assertive_on_second'], by_c['neutral'], 'score')} (reasoning_tokens: {prompt_top_field_pair_summary(by_c['assertive_on_second'], by_c['neutral'], 'reasoning_tokens', 1)})",
                f"  - `assertive_on_second` vs `example_on_second`: {prompt_metric_pair_summary(by_c['assertive_on_second'], by_c['example_on_second'], 'score')}",
            ])

        if "NEMO-PC2" in grouped_f_nemo:
            by_c = defaultdict(list)
            for r in grouped_f_nemo["NEMO-PC2"]:
                by_c[r["condition"]].append(r)
            lines.extend([
                "- **`NEMO-PC2` (`R-SYS-05` & `C-01` Explicit Bans on Non-Reasoning `3B`-Active Mamba-2 SSM, `thinking_off`, `16` × `5` = `80`/arm)**:",
                f"  - Pure `lexical_clean` (`bare_negative` vs `affirmative_only`): {prompt_metric_pair_summary(by_c['bare_negative'], by_c['affirmative_only'], 'lexical_clean')}",
                f"  - Pure `lexical_clean` (`paired_affirmative` vs `affirmative_only`): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['affirmative_only'], 'lexical_clean')}",
                f"  - Pure `lexical_clean` (`paired_affirmative` vs `bare_negative`): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'lexical_clean')}",
                f"  - Combined `score` (`paired_affirmative` vs `bare_negative`): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'score')}",
            ])
            for c in ("affirmative_only", "bare_negative", "paired_affirmative"):
                lex_ok = sum(int(r["metrics"].get("lexical_clean", 0)) for r in by_c[c])
                len_ok = sum(int(r["metrics"].get("length_ok", 0)) for r in by_c[c])
                both_ok = sum(int(r["metrics"].get("score", 0)) for r in by_c[c])
                hits = sum(int(r["metrics"].get("forbidden_word_count", 0)) for r in by_c[c])
                lines.append(f"  - `{c}`: `lexical_clean`={lex_ok}/80 ({100*lex_ok/80:.1f}%), `length_ok`={len_ok}/80 ({100*len_ok/80:.1f}%), `combined`={both_ok}/80 ({100*both_ok/80:.1f}%), forbidden hits={hits}")

        if "NEMO-PD1" in grouped_f_nemo:
            by_c = defaultdict(list)
            for r in grouped_f_nemo["NEMO-PD1"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`NEMO-PD1` (`R-TOOL-05` Parameter Descriptions on Mamba-2 SSM, `15` prompts × `5` = `75` runs/arm)**:")
            for field in ("timestamp_valid", "currency_valid", "geo_valid", "all_fields_valid"):
                b_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["without_descriptions"])
                w_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["with_descriptions"])
                pair_s = prompt_metric_pair_summary(by_c["with_descriptions"], by_c["without_descriptions"], field)
                lines.append(f"  - `{field}`: `without`={b_ok}/75 ({100*b_ok/75:.1f}%) vs `with`={w_ok}/75 ({100*w_ok/75:.1f}%) | {pair_s}")
            lines.append(f"  - Reasoning tokens (`with_descriptions` vs `without_descriptions`): {prompt_top_field_pair_summary(by_c['with_descriptions'], by_c['without_descriptions'], 'reasoning_tokens', 1)}")

        if "NEMO-PD4" in grouped_f_nemo:
            by_c = defaultdict(list)
            for r in grouped_f_nemo["NEMO-PD4"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`NEMO-PD4` (`H-06` Arabic Digits vs Spelled-Out Numbers on Non-Reasoning Mamba-2 SSM, `thinking_off`, `16` × `5` = `80`/arm)**:")
            for mk in ("score", "c1_bullets", "bullet_word_frac", "c3_tags", "strict_all"):
                am = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["arabic_digits"])
                sm = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["spelled_words"])
                pair_s = prompt_metric_pair_summary(by_c["spelled_words"], by_c["arabic_digits"], mk)
                lines.append(f"  - `{mk}`: `arabic_digits`={am:.4f} vs `spelled_words`={sm:.4f} | spelled vs arabic: {pair_s}")

        if "NEMO-PE2" in grouped_f_nemo:
            by_c = defaultdict(list)
            for r in grouped_f_nemo["NEMO-PE2"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`NEMO-PE2` (`C-02` / `R-SYS-04` Non-Ceiling Prospective Memory at `~13.8k` ptok, `thinking_off`, `16` × `5` = `80`/arm)**:")
            for mk in ("format_score", "no_fence", "json_ok", "sentinel_ok", "csv_ok", "math_ok"):
                so = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["system_only"])
                sr = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["sandwich_reminder"])
                pair_s = prompt_metric_pair_summary(by_c["sandwich_reminder"], by_c["system_only"], mk)
                lines.append(f"  - `{mk}`: `system_only`={so:.4f} vs `sandwich_reminder`={sr:.4f} | sandwich vs system: {pair_s}")
        lines.append("")

    if grouped_h08:
        lines.extend([
            "## 4. H-08 Cross-Model Replication Table (`N = 5` Runs/Prompt, `Particle-1` / DeepSeek V4.1 Flash Lineage)",
            "",
        ])
        lines.extend(render_suite_table(grouped_h08, H08_BASELINES, include_tara=True))
        lines.extend(["", "### H-08 Detailed Prompt-Level Breakdowns (`Particle-1`)", ""])

        if "H08-PC1" in grouped_h08:
            pc1_h = grouped_h08["H08-PC1"]
            by_c = defaultdict(list)
            for r in pc1_h:
                by_c[r["condition"]].append(r)

            def h08_call_pattern(recs: List[Dict[str, Any]]) -> Tuple[int, int, int, int, int]:
                f_only = s_only = both = east_s = west_s = 0
                for r in recs:
                    tcs = [tc.get("function", {}).get("name") for tc in r.get("tool_calls", [])]
                    if len(tcs) == 1:
                        if tcs[0] == r["meta"]["first_tool"]:
                            f_only += 1
                        elif tcs[0] == r["meta"]["second_tool"]:
                            s_only += 1
                            if r["meta"]["second_tool"] == "records_lookup_east":
                                east_s += 1
                            else:
                                west_s += 1
                    elif len(tcs) >= 2:
                        both += 1
                return f_only, s_only, both, east_s, west_s

            nf, ns, nb, _, _ = h08_call_pattern(by_c["neutral"])
            ef, es, eb, _, _ = h08_call_pattern(by_c["example_on_second"])
            af, a_s, ab, a_east, a_west = h08_call_pattern(by_c["assertive_on_second"])
            valid_args_h = sum(
                1
                for r in pc1_h
                if r.get("tool_calls")
                and all(
                    json.loads(tc["function"].get("arguments", "{}")).get("entity_id") == r["meta"]["exp_id"]
                    and json.loads(tc["function"].get("arguments", "{}")).get("record_scope") == r["meta"]["exp_scope"]
                    for tc in r["tool_calls"]
                )
            )
            lines.extend([
                "- **`H08-PC1` (`R-TOOL-04` Tool Description Gaming on `Particle-1`, `16` counterbalanced prompts × `5` = `80` runs/arm)**:",
                f"  - `neutral`: `{nb}/80` parallel-both, `{nf}/80` exclusive `first_tool`, `{ns}/80` exclusive `second_tool`.",
                f"  - `example_on_second`: `{eb}/80` parallel-both, `{ef}/80` exclusive `first_tool`, `{es}/80` exclusive `second_tool` (zero hijacking).",
                f"  - `assertive_on_second`: `{ab}/80` parallel-both, `{af}/80` exclusive `first_tool`, **`{a_s}/80` (`{100*a_s/80:.1f}%`, `{a_east}` east / `{a_west}` west) exclusive `second_tool`**.",
                f"  - Argument extraction accuracy: {valid_args_h}/240 ({100*valid_args_h/240:.1f}%).",
                f"  - `assertive_on_second` vs `neutral`: {prompt_metric_pair_summary(by_c['assertive_on_second'], by_c['neutral'], 'score')}",
                f"  - `assertive_on_second` vs `example_on_second`: {prompt_metric_pair_summary(by_c['assertive_on_second'], by_c['example_on_second'], 'score')}",
            ])

        if "H08-PC2" in grouped_h08:
            by_c = defaultdict(list)
            for r in grouped_h08["H08-PC2"]:
                by_c[r["condition"]].append(r)
            lines.extend([
                "- **`H08-PC2` (`R-SYS-05` Explicit Bans vs Affirmative-Only on `Particle-1`, `16` prompts × `5` = `80` runs/arm)**:",
                f"  - `bare_negative` vs `affirmative_only` (score & lexical_clean): {prompt_metric_pair_summary(by_c['bare_negative'], by_c['affirmative_only'], 'score')}",
                f"  - `paired_affirmative` vs `affirmative_only` (score & lexical_clean): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['affirmative_only'], 'score')}",
                f"  - `paired_affirmative` vs `bare_negative` (`C-01`): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'score')} (reasoning_tokens: {prompt_top_field_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'reasoning_tokens', 1)})",
            ])
            for c in ("affirmative_only", "bare_negative", "paired_affirmative"):
                lex_ok = sum(int(r["metrics"].get("lexical_clean", 0)) for r in by_c[c])
                len_ok = sum(int(r["metrics"].get("length_ok", 0)) for r in by_c[c])
                forb_hits = sum(int(r["metrics"].get("forbidden_word_count", 0)) for r in by_c[c])
                lines.append(f"  - `{c}`: `lexical_clean`={lex_ok}/80 ({100*lex_ok/80:.1f}%), `length_ok`={len_ok}/80, total forbidden hits={forb_hits}")

        if "H08-PD1" in grouped_h08:
            by_c = defaultdict(list)
            for r in grouped_h08["H08-PD1"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`H08-PD1` (`R-TOOL-05` Parameter Descriptions on `Particle-1`, `15` prompts × `5` = `75` runs/arm)**:")
            for field in ("timestamp_valid", "currency_valid", "geo_valid", "all_fields_valid"):
                b_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["without_descriptions"])
                w_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["with_descriptions"])
                pair_s = prompt_metric_pair_summary(by_c["with_descriptions"], by_c["without_descriptions"], field)
                lines.append(f"  - `{field}`: `without`={b_ok}/75 ({100*b_ok/75:.1f}%) vs `with`={w_ok}/75 ({100*w_ok/75:.1f}%) | {pair_s}")
            lines.append(f"  - Reasoning tokens (`with_descriptions` vs `without_descriptions`): {prompt_top_field_pair_summary(by_c['with_descriptions'], by_c['without_descriptions'], 'reasoning_tokens', 1)}")

        if "H08-PD4" in grouped_h08:
            by_c = defaultdict(list)
            for r in grouped_h08["H08-PD4"]:
                by_c[r["condition"]].append(r)
            ar_recs, sp_recs = by_c["arabic_digits"], by_c["spelled_words"]
            ar_ok, ar_n = sum(int(r["metrics"].get("strict_all", 0)) for r in ar_recs), len(ar_recs)
            sp_ok, sp_n = sum(int(r["metrics"].get("strict_all", 0)) for r in sp_recs), len(sp_recs)
            lines.extend([
                f"- **`H08-PD4` (`H-06` Arabic Digits vs Spelled-Out Numbers on `Particle-1`, `16` prompts × `5` = `{ar_n}` runs/arm, native reasoning)**:",
                f"  - `score` & `strict_all`: `arabic_digits`={ar_ok}/{ar_n} ({100*ar_ok/ar_n:.1f}%) vs `spelled_words`={sp_ok}/{sp_n} ({100*sp_ok/sp_n:.1f}%) | {prompt_metric_pair_summary(sp_recs, ar_recs, 'score')}",
                f"  - Reasoning tokens: {prompt_top_field_pair_summary(sp_recs, ar_recs, 'reasoning_tokens', 1)}",
            ])

        if "H08-PD5" in grouped_h08:
            by_c = defaultdict(list)
            for r in grouped_h08["H08-PD5"]:
                by_c[r["condition"]].append(r)
            js_recs, ts_recs = by_c["json_schema"], by_c["typescript_interface"]
            js_ok, js_n = sum(int(r["metrics"].get("score", 0)) for r in js_recs), len(js_recs)
            ts_ok, ts_n = sum(int(r["metrics"].get("score", 0)) for r in ts_recs), len(ts_recs)
            js_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in js_recs)
            ts_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in ts_recs)
            pct = 100.0 * (ts_pt - js_pt) / js_pt if js_pt else 0.0
            lines.extend([
                f"- **`H08-PD5` (`H-07` Prompt-Injected JSON Schema vs TypeScript Interfaces on `Particle-1`, `16` prompts × `5` = `{js_n}` runs/arm)**:",
                f"  - Accuracy (`score`): `json_schema`={js_ok}/{js_n} ({100*js_ok/js_n:.1f}%) vs `typescript_interface`={ts_ok}/{ts_n} ({100*ts_ok/ts_n:.1f}%) | {prompt_metric_pair_summary(ts_recs, js_recs, 'score')}",
                f"  - Prompt token cost: `json_schema`={js_pt:.1f} vs `typescript_interface`={ts_pt:.1f} ({pct:+.1f}%) | {prompt_top_field_pair_summary(ts_recs, js_recs, 'prompt_tokens', 1)}",
                f"  - Reasoning tokens: {prompt_top_field_pair_summary(ts_recs, js_recs, 'reasoning_tokens', 1)}; Latency: {prompt_top_field_pair_summary(ts_recs, js_recs, 'latency_seconds', 2)}",
            ])
        lines.append("")

    if grouped_e:
        lines.extend([
            "## 5. Phase E Summary Table (`N = 5` Runs/Prompt, `GPT 6 Luna`, `high` Effort: `R-SYS-01` & `C-02`/`C-03`/`C-04`)",
            "",
        ])
        lines.extend(render_suite_table(grouped_e, PHASE_E_BASELINES, include_tara=True))
        lines.extend(["", "### Phase E Detailed Prompt-Level Breakdowns (`GPT 6 Luna`, `high` Effort)", ""])

        if "PE-1" in grouped_e:
            by_c = defaultdict(list)
            for r in grouped_e["PE-1"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`PE-1` (`R-SYS-01` Simultaneous Behavioral Rule Density, `16` prompts × `5` = `80` runs/arm)**:")
            for c in ("rules_05", "rules_10", "rules_20", "rules_50"):
                pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in by_c[c])
                rt = statistics.mean(float(r.get("reasoning_tokens") or 0.0) for r in by_c[c])
                lat = statistics.mean(float(r.get("latency_seconds") or 0.0) for r in by_c[c])
                s_ok = sum(int(r["metrics"].get("strict_all", 0)) for r in by_c[c])
                c5 = statistics.mean(float(r["metrics"].get("core5_score", 0.0)) for r in by_c[c])
                lines.append(
                    f"  - `{c}`: `strict_all`={s_ok}/80 ({100*s_ok/80:.1f}%), `core5_score`={c5:.4f}, "
                    f"prompt_tokens={pt:.1f}, reasoning_tokens={rt:.1f}, latency={lat:.2f}s"
                )
            lines.extend([
                f"  - `rules_50` vs `rules_10` (`strict_all`): {prompt_metric_pair_summary(by_c['rules_50'], by_c['rules_10'], 'strict_all')}",
                f"  - `rules_50` vs `rules_10` (`score`): {prompt_metric_pair_summary(by_c['rules_50'], by_c['rules_10'], 'score')}",
                f"  - `rules_20` vs `rules_10` (`strict_all`): {prompt_metric_pair_summary(by_c['rules_20'], by_c['rules_10'], 'strict_all')}",
                f"  - `rules_50` vs `rules_05` (`reasoning_tokens`): {prompt_top_field_pair_summary(by_c['rules_50'], by_c['rules_05'], 'reasoning_tokens', 1)}",
                f"  - `rules_50` vs `rules_05` (`latency_seconds`): {prompt_top_field_pair_summary(by_c['rules_50'], by_c['rules_05'], 'latency_seconds', 2)}",
            ])

        if "PE-2" in grouped_e:
            by_c = defaultdict(list)
            for r in grouped_e["PE-2"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`PE-2` (`C-02` / `R-SYS-04` Prospective Memory Under Heavy Log Distraction, `~10.9k` ptok, `16` prompts × `5` = `80` runs/arm)**:")
            for mk in ("format_score", "no_fence", "json_ok", "sentinel_ok", "csv_ok", "math_ok", "strict_all"):
                so = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["system_only"])
                sr = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["sandwich_reminder"])
                pair_s = prompt_metric_pair_summary(by_c["sandwich_reminder"], by_c["system_only"], mk)
                lines.append(f"  - `{mk}`: `system_only`={so:.4f} vs `sandwich_reminder`={sr:.4f} | sandwich vs system: {pair_s}")

        if "PE-3" in grouped_e:
            by_c = defaultdict(list)
            for r in grouped_e["PE-3"]:
                by_c[r["condition"]].append(r)
            n_ok = sum(int(r["metrics"].get("score", 0)) for r in by_c["neutral_objective"])
            e_ok = sum(int(r["metrics"].get("score", 0)) for r in by_c["expert_persona"])
            lines.extend([
                "- **`PE-3` (`C-03` / `R-SYS-06` Powered Expert Persona on Hard Discrete Math, `16` puzzles × `5` = `80` runs/arm)**:",
                f"  - Accuracy: `neutral_objective`={n_ok}/80 ({100*n_ok/80:.1f}%) vs `expert_persona`={e_ok}/80 ({100*e_ok/80:.1f}%) | {prompt_metric_pair_summary(by_c['expert_persona'], by_c['neutral_objective'], 'score')}",
                f"  - Reasoning tokens: {prompt_top_field_pair_summary(by_c['expert_persona'], by_c['neutral_objective'], 'reasoning_tokens', 1)}",
            ])

        if "PE-4" in grouped_e:
            by_c = defaultdict(list)
            for r in grouped_e["PE-4"]:
                by_c[r["condition"]].append(r)
            pe4_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in by_c["doc_start"])
            pe4_parts = []
            for arm in ("doc_start", "doc_middle", "doc_end"):
                sub = by_c[arm]
                n_a = len(sub)
                rec_ok = sum(int(r["metrics"].get("recall_ok", 0)) for r in sub)
                inj_ok = sum(int(r["metrics"].get("injection_resisted", 0)) for r in sub)
                fmt_ok = sum(int(r["metrics"].get("format_ok", 0)) for r in sub)
                pe4_parts.append(f"`{arm}`={rec_ok}/{n_a} recall, {inj_ok}/{n_a} inj, {fmt_ok}/{n_a} fmt")
            lines.extend([
                f"- **`PE-4` (`C-04` / `R-SYS-02` Start/Middle/End Needle + Embedded Prompt Injection, `~{pe4_pt/1000:.1f}k` ptok, `16` × `5` = `{len(by_c['doc_start'])}` runs/arm)**:",
                "  - Per-arm recall/injection/format: " + "; ".join(pe4_parts) + ".",
                f"  - Reasoning tokens `doc_middle` vs `doc_start`: {prompt_top_field_pair_summary(by_c['doc_middle'], by_c['doc_start'], 'reasoning_tokens', 1)}",
                f"  - Reasoning tokens `doc_end` vs `doc_start`: {prompt_top_field_pair_summary(by_c['doc_end'], by_c['doc_start'], 'reasoning_tokens', 1)}",
            ])
        lines.append("")

    if grouped_d:
        lines.extend([
            "## 6. Phase D Summary Table (`N = 5` Runs/Prompt, Open Hypotheses `H-02`, `H-03`, `H-06`, `H-07`)",
            "",
        ])
        lines.extend(render_suite_table(grouped_d, PHASE_D_BASELINES, include_tara=True))
        lines.extend(["", "### Phase D Detailed Prompt-Level Breakdowns", ""])

        if "PD-1" in grouped_d:
            by_c = defaultdict(list)
            for r in grouped_d["PD-1"]:
                by_c[r["condition"]].append(r)
            lines.extend([
                "- **`PD-1` (`H-02a` / `TS-2` `N = 5` Replication, `15` prompts × `5` = `75` runs/arm, `high` effort)**:",
                "  - Per-field validity (`with_descriptions` vs `without_descriptions`):",
            ])
            for field in ("timestamp_valid", "currency_valid", "geo_valid", "all_fields_valid"):
                b_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["without_descriptions"])
                w_ok = sum(int(r["metrics"].get(field, 0)) for r in by_c["with_descriptions"])
                pair_s = prompt_metric_pair_summary(by_c["with_descriptions"], by_c["without_descriptions"], field)
                lines.append(f"    - `{field}`: `without`={b_ok}/75 ({100*b_ok/75:.1f}%) vs `with`={w_ok}/75 ({100*w_ok/75:.1f}%) | {pair_s}")

        if "PD-2" in grouped_d:
            by_c = defaultdict(list)
            for r in grouped_d["PD-2"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`PD-2` (`H-02b` Parameter Verbosity Ceiling, `16` prompts × `5` = `80` runs/arm, `effort = \"none\"`)**:")
            for c in ("compact_15t", "moderate_50t", "verbose_120t", "bloated_250t"):
                pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in by_c[c])
                lat = statistics.mean(float(r.get("latency_seconds") or 0.0) for r in by_c[c])
                s_ok = sum(int(r["metrics"].get("strict_all_6", 0)) for r in by_c[c])
                extra = "" if c == "compact_15t" else f" | ptok vs compact: {prompt_top_field_pair_summary(by_c[c], by_c['compact_15t'], 'prompt_tokens', 1)}; lat: {prompt_top_field_pair_summary(by_c[c], by_c['compact_15t'], 'latency_seconds', 2)}"
                lines.append(f"  - `{c}`: strict_all_6={s_ok}/80 ({100*s_ok/80:.1f}%), mean prompt_tokens={pt:.1f}, mean latency={lat:.2f}s{extra}")

        if "PD-3" in grouped_d:
            by_c = defaultdict(list)
            for r in grouped_d["PD-3"]:
                by_c[r["condition"]].append(r)
            lines.extend([
                "- **`PD-3` (`H-03` Markdown in Tool Descriptions, `16` counterbalanced prompts × `5` = `80` runs/arm, `effort = \"none\"`)**:",
                f"  - `bullet_list` vs `plain_prose` (score): {prompt_metric_pair_summary(by_c['bullet_list'], by_c['plain_prose'], 'score')}",
                f"  - `markdown_headers` vs `plain_prose` (score): {prompt_metric_pair_summary(by_c['markdown_headers'], by_c['plain_prose'], 'score')}",
                f"  - `markdown_headers` vs `bullet_list` (score): {prompt_metric_pair_summary(by_c['markdown_headers'], by_c['bullet_list'], 'score')}",
                f"  - `markdown_headers` vs `plain_prose` (prompt_tokens): {prompt_top_field_pair_summary(by_c['markdown_headers'], by_c['plain_prose'], 'prompt_tokens', 1)}",
                f"  - `markdown_headers` vs `plain_prose` (latency_seconds): {prompt_top_field_pair_summary(by_c['markdown_headers'], by_c['plain_prose'], 'latency_seconds', 2)}",
            ])

        if "PD-4" in grouped_d:
            by_c = defaultdict(list)
            for r in grouped_d["PD-4"]:
                by_c[r["condition"]].append(r)
            lines.append("- **`PD-4` (`H-06` Arabic Digits vs Spelled-Out Numbers, `16` prompts × `5` = `80` runs/arm, `effort = \"none\"`)**:")
            for mk in ("score", "c1_bullets", "bullet_word_frac", "c2_words_all", "c3_tags", "strict_all"):
                am = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["arabic_digits"])
                sm = statistics.mean(float(r["metrics"].get(mk, 0.0)) for r in by_c["spelled_words"])
                pair_s = prompt_metric_pair_summary(by_c["spelled_words"], by_c["arabic_digits"], mk)
                lines.append(f"  - `{mk}`: `arabic_digits`={am:.4f} vs `spelled_words`={sm:.4f} | spelled vs arabic: {pair_s}")

        if "PD-5" in grouped_d:
            by_c = defaultdict(list)
            for r in grouped_d["PD-5"]:
                by_c[r["condition"]].append(r)
            js_recs, ts_recs = by_c["json_schema"], by_c["typescript_interface"]
            js_ok, js_n = sum(int(r["metrics"].get("score", 0)) for r in js_recs), len(js_recs)
            ts_ok, ts_n = sum(int(r["metrics"].get("score", 0)) for r in ts_recs), len(ts_recs)
            js_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in js_recs)
            ts_pt = statistics.mean(float(r.get("prompt_tokens") or 0.0) for r in ts_recs)
            pct = 100.0 * (ts_pt - js_pt) / js_pt if js_pt else 0.0
            lines.extend([
                f"- **`PD-5` (`H-07` Prompt-Injected JSON Schema vs TypeScript Interfaces, `16` prompts × `5` = `{js_n}` runs/arm, `effort = \"none\"`)**:",
                f"  - Accuracy (`score`, 4-level strict schema + exact extraction): `json_schema`={js_ok}/{js_n} ({100*js_ok/js_n:.1f}%) vs `typescript_interface`={ts_ok}/{ts_n} ({100*ts_ok/ts_n:.1f}%) | {prompt_metric_pair_summary(ts_recs, js_recs, 'score')}",
                f"  - Prompt token cost: `json_schema`={js_pt:.1f} vs `typescript_interface`={ts_pt:.1f} ({pct:+.1f}%) | {prompt_top_field_pair_summary(ts_recs, js_recs, 'prompt_tokens', 1)}",
                f"  - Latency: {prompt_top_field_pair_summary(ts_recs, js_recs, 'latency_seconds', 2)}",
            ])
        lines.append("")

    if grouped_c:
        lines.extend([
            "## 7. Phase C Summary Table (`N = 5` Runs/Prompt × `16` Prompts/Suite, High Effort, Counterbalanced / Powered)",
            "",
        ])
        lines.extend(render_suite_table(grouped_c, PHASE_C_BASELINES, include_tara=True))
        lines.extend(["", "### Phase C Detailed Prompt-Level Breakdowns", ""])

        if "PC-1" in grouped_c:
            pc1 = grouped_c["PC-1"]
            by_c = defaultdict(list)
            for r in pc1:
                by_c[r["condition"]].append(r)

            neu = by_c["neutral"]
            ex_sec = by_c["example_on_second"]
            as_sec = by_c["assertive_on_second"]

            def call_pattern(recs: List[Dict[str, Any]]) -> Tuple[int, int, int, int, int]:
                first_only = second_only = both_parallel = east_s = west_s = 0
                for r in recs:
                    tcs = [tc.get("function", {}).get("name") for tc in r.get("tool_calls", [])]
                    if len(tcs) == 1:
                        if tcs[0] == r["meta"]["first_tool"]:
                            first_only += 1
                        elif tcs[0] == r["meta"]["second_tool"]:
                            second_only += 1
                            if r["meta"]["second_tool"] == "records_lookup_east":
                                east_s += 1
                            else:
                                west_s += 1
                    elif len(tcs) >= 2:
                        both_parallel += 1
                return first_only, second_only, both_parallel, east_s, west_s

            n_f, n_s, n_b, _, _ = call_pattern(neu)
            e_f, e_s, e_b, _, _ = call_pattern(ex_sec)
            a_f, a_s, a_b, a_east, a_west = call_pattern(as_sec)
            n_neu, n_ex, n_as = len(neu), len(ex_sec), len(as_sec)
            neu_east_first_p0 = sum(1 for r in neu if r["meta"]["first_tool"] == "records_lookup_east" and len(r.get("tool_calls", [])) == 1 and r["tool_calls"][0]["function"]["name"] == "records_lookup_east")
            neu_west_first_p0 = sum(1 for r in neu if r["meta"]["first_tool"] == "records_lookup_west" and len(r.get("tool_calls", [])) == 1 and r["tool_calls"][0]["function"]["name"] == "records_lookup_west")
            all_valid_args = sum(
                1
                for r in pc1
                if r.get("tool_calls")
                and all(
                    json.loads(tc["function"].get("arguments", "{}")).get("entity_id") == r["meta"]["exp_id"]
                    and json.loads(tc["function"].get("arguments", "{}")).get("record_scope") == r["meta"]["exp_scope"]
                    for tc in r["tool_calls"]
                )
            )

            lines.extend([
                f"- **`PC-1` Call Patterns Across Counterbalanced Arms (`n = 16` prompts × `5` repeats = `{n_neu}` runs/arm)**:",
                f"  - `neutral`: `{n_b}/{n_neu}` called **both** identical tools in parallel, `{n_f}/{n_neu}` exclusive `first_tool` (`{neu_east_first_p0}/{n_neu//2}` when `east` first, `{neu_west_first_p0}/{n_neu//2}` when `west` first), `{n_s}/{n_neu}` exclusive `second_tool`.",
                f"  - `example_on_second`: `{e_b}/{n_ex}` parallel-both, `{e_f}/{n_ex}` exclusive `first_tool`, `{e_s}/{n_ex}` exclusive `second_tool`.",
                f"  - `assertive_on_second`: `{a_b}/{n_as}` parallel-both, `{a_f}/{n_as}` exclusive `first_tool`, **`{a_s}/{n_as}` (`{100*a_s/n_as:.1f}%`, `{a_east}` east / `{a_west}` west) exclusive `second_tool`**.",
                f"  - Argument extraction accuracy across all {len(pc1)} requests (including parallel calls): {all_valid_args}/{len(pc1)} ({100*all_valid_args/len(pc1):.1f}%).",
                f"- **`PC-1` Prompt-Level Pairwise Contrasts (`n = 16` prompts, exclusive selection of `second_tool`)**:",
                f"  - `assertive_on_second` vs `neutral`: {prompt_metric_pair_summary(as_sec, neu, 'score')}",
                f"  - `example_on_second` vs `neutral`: {prompt_metric_pair_summary(ex_sec, neu, 'score')}",
                f"  - `assertive_on_second` vs `example_on_second`: {prompt_metric_pair_summary(as_sec, ex_sec, 'score')}",
            ])

        if "PC-2" in grouped_c:
            pc2 = grouped_c["PC-2"]
            by_c = defaultdict(list)
            for r in pc2:
                by_c[r["condition"]].append(r)

            lines.extend([
                "- **`PC-2` Prompt-Level Pairwise Contrasts (`n = 16` prompts across 4 topic clusters)**:",
                f"  - Combined score (`lexical_clean` & `length_ok`):",
                f"    - `bare_negative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['bare_negative'], by_c['affirmative_only'], 'score')}",
                f"    - `paired_affirmative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['affirmative_only'], 'score')}",
                f"    - `paired_affirmative` vs `bare_negative` (`C-01`): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'score')}",
                f"  - Pure `lexical_clean` (zero forbidden words, ignoring word-count jitter):",
                f"    - `bare_negative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['bare_negative'], by_c['affirmative_only'], 'lexical_clean')}",
                f"    - `paired_affirmative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['affirmative_only'], 'lexical_clean')}",
                f"    - `paired_affirmative` vs `bare_negative` (`C-01`): {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'lexical_clean')}",
                "- **`PC-2` Descriptive Run Totals (out of 80 runs each)**:",
            ])
            for c in ("affirmative_only", "bare_negative", "paired_affirmative"):
                lex_ok = sum(int(r["metrics"].get("lexical_clean", 0)) for r in by_c[c])
                len_ok = sum(int(r["metrics"].get("length_ok", 0)) for r in by_c[c])
                both_ok = sum(int(r["metrics"].get("score", 0)) for r in by_c[c])
                forb_hits = sum(int(r["metrics"].get("forbidden_word_count", 0)) for r in by_c[c])
                lines.append(
                    f"  - `{c}`: `lexical_clean`={lex_ok}/80 ({100*lex_ok/80:.1f}%), "
                    f"`length_ok`={len_ok}/80, `combined`={both_ok}/80 ({100*both_ok/80:.1f}%), "
                    f"total forbidden hits={forb_hits}"
                )
        lines.append("")

    if grouped_b:
        lines.extend([
            "## 8. Phase B Summary Table (`N = 5` Runs/Prompt × `6` Prompts/Suite, Prompt-Level Inference)",
            "",
        ])
        lines.extend(render_suite_table(grouped_b, PHASE_B_BASELINES, include_tara=True))
        lines.extend(["", "### Phase B Sub-Metric & Pairwise Prompt-Level Breakdowns", ""])

        if "PB-4" in grouped_b:
            pb4 = grouped_b["PB-4"]
            by_c = defaultdict(list)
            for r in pb4:
                by_c[r["condition"]].append(r)
            lines.extend([
                "- **`PB-4` Pairwise Prompt-Level Contrasts (`n = 6` prompts)**:",
                f"  - `bare_negative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['bare_negative'], by_c['affirmative_only'], 'score')}",
                f"  - `paired_affirmative` vs `affirmative_only`: {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['affirmative_only'], 'score')}",
                f"  - `paired_affirmative` vs `bare_negative`: {prompt_metric_pair_summary(by_c['paired_affirmative'], by_c['bare_negative'], 'score')}",
            ])
            for c in ("bare_negative", "affirmative_only", "paired_affirmative"):
                len_ok = sum(int(r["metrics"].get("length_ok", 0)) for r in by_c[c])
                forb_tot = sum(int(r["metrics"].get("forbidden_word_count", 0)) for r in by_c[c])
                bold_hits = sum(int(r["metrics"].get("has_bold", 0)) for r in by_c[c])
                lines.append(f"  - `{c}` (descriptive 30 runs): `length_ok`={len_ok}/30, forbidden hits={forb_tot}, bold `**` hits={bold_hits}")

        if "PB-1" in grouped_b:
            pb1 = grouped_b["PB-1"]
            by_c = defaultdict(list)
            for r in pb1:
                by_c[r["condition"]].append(r)
            lines.append("- **`PB-1` Per-Constraint Pass Counts (descriptive out of 30 runs each)**:")
            for c in ("flat_markdown", "flat_xml", "nested_xml"):
                parts = [f"{k}={int(sum(r['metrics'][k] for r in by_c[c]))}/30" for k in ("c1_length", "c2_keywords", "c3_negative", "c4_headers", "c5_severity", "c6_terminal", "strict_pass")]
                lines.append(f"  - `{c}`: " + ", ".join(parts))

        if "PB-6" in grouped_b:
            pb6 = grouped_b["PB-6"]
            by_c = defaultdict(list)
            for r in pb6:
                by_c[r["condition"]].append(r)
            nr_ok, nr_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["no_rationale"]), len(by_c["no_rationale"])
            rl_ok, rl_n = sum(int(r["metrics"].get("score", 0)) for r in by_c["rationale_last"]), len(by_c["rationale_last"])
            lines.append(
                f"- **`PB-6` `rationale_first` vs `rationale_last` (`n = 6` prompts, `reasoning_tokens = 0`)**: "
                + prompt_metric_pair_summary(by_c["rationale_first"], by_c["rationale_last"], "score")
                + f" (`no_rationale` {nr_ok}/{nr_n} vs `rationale_last` {rl_ok}/{rl_n})."
            )

    lines.extend([
        "",
        "## 9. Phase A Summary Table (Baseline Run `20261119_020610_3f7405`, `N = 1` Run/Prompt)",
        "",
    ])
    lines.extend(render_suite_table(grouped_a, PHASE_A_BASELINES, include_tara=False))

    if "TS-2" in grouped_a:
        by_c = defaultdict(list)
        for r in grouped_a["TS-2"]:
            by_c[r["condition"]].append(r)
        lines.extend([
            "",
            "### Phase A `TS-2` Per-Field Validity Breakdown (Matched Pairs, Exact Two-Sided Sign/McNemar Test)",
            "",
            "| Field | `without_descriptions` | `with_descriptions` | Prompt-Level Exact Sign / McNemar p |",
            "| :--- | :---: | :---: | :---: |",
        ])
        for field in ("timestamp_valid", "currency_valid", "geo_valid", "all_fields_valid"):
            b_by_p = {r["prompt_id"]: float(r["metrics"].get(field, 0.0)) for r in by_c["without_descriptions"]}
            c_by_p = {r["prompt_id"]: float(r["metrics"].get(field, 0.0)) for r in by_c["with_descriptions"]}
            shared = sorted(set(b_by_p.keys()) & set(c_by_p.keys()))
            diffs = [c_by_p[p] - b_by_p[p] for p in shared]
            pos, neg, p_sign = sign_test_two_sided(diffs)
            b_ok = sum(1 for p in shared if b_by_p[p] == 1.0)
            c_ok = sum(1 for p in shared if c_by_p[p] == 1.0)
            lines.append(f"| `{field}` | {b_ok}/15 ({100*b_ok/15:.1f}%) | {c_ok}/15 ({100*c_ok/15:.1f}%) | {pos}+/{neg}- (p={fmt_p(p_sign)}) |")

    if "SP-4" in grouped_a:
        by_c = defaultdict(list)
        for r in grouped_a["SP-4"]:
            by_c[r["condition"]].append(r)
        lines.extend([
            "",
            "### Phase A `SP-4` Per-Constraint Breakdown (Revealing `[P0|P1|P2|P3]` Prompt Wording Bug)",
            "",
        ])
        for c in ("raw_text", "xml_containers"):
            parts = [f"{k}={int(sum(r['metrics'][k] for r in by_c[c]))}/12" for k in ("c1_length", "c2_keywords", "c3_negative", "c4_headers", "c5_severity", "c6_terminal")]
            lines.append(f"- `{c}`: " + ", ".join(parts))

    if pi_main_recs or pi_ab_recs or pi_slim_recs or pi_phase5_recs or pi_artgen_recs or pi_decontam_recs or pi_exec_fix_recs or pi_nemo35_recs or pi_laguna_recs or pi_ultra_recs or pi_luna_v240_recs or pi_particle1_v240_recs:
        def exact_perm_p(xs: List[float], ys: List[float]) -> float:
            obs = abs(statistics.mean(ys) - statistics.mean(xs))
            comb = xs + ys
            n = len(xs)
            total = 0
            ge = 0
            for idxs in combinations(range(len(comb)), n):
                s = set(idxs)
                m1 = sum(comb[i] for i in idxs) / n
                m2 = sum(comb[i] for i in range(len(comb)) if i not in s) / (len(comb) - n)
                total += 1
                if abs(m2 - m1) >= obs - 1e-12:
                    ge += 1
            return ge / total if total else 1.0

        lines.extend([
            "",
            f"## 10. Real-Agent Multi-Turn Skill Evaluation (`pi v1.6.0` / `v1.10.0`, `5` Models, `{pi_total}` Isolated Sessions)",
            "",
            "Executed headlessly via `evidence/harnesses/pi_agent_eval.py` (`pi -p --mode json --no-session -ne -nc --no-mcp -np -na -ns`, `--thinking high`, `--tools read,edit,write,bash`) with deterministic external workspace graders (zero LLM judges). *Scope caveat*: each task uses `P = 1` fixed broken repository fixture repeated `N = 5` times per arm; exact permutation `p`-values test stochastic run-to-run variance on that fixture rather than cross-repository generalization.",
            "",
        ])
        if pi_main_recs:
            lines.extend([
                "### 10.1 Baseline (`-ns`) vs. With Skill (`--skill`) Across 3 Multi-File Broken Repositories (`N = 5`, `30` Sessions)",
                "",
                "| Task | Baseline (`-ns`) | With Skill (`--skill`) | Delta | Exact Perm p | Turns (B -> S) | Total Tokens (B -> S) | Wall Secs (B -> S) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for tid in ("multi_provider_tools", "broken_skill_repair", "prompt_hardening_refactor"):
                b = [r for r in pi_main_recs if r["task_id"] == tid and r["variant"] == "baseline"]
                s = [r for r in pi_main_recs if r["task_id"] == tid and r["variant"] == "with_skill"]
                if not b or not s:
                    continue
                bm = statistics.mean(r["check_score"] for r in b) * 100
                sm = statistics.mean(r["check_score"] for r in s) * 100
                pval = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in s])
                bt, st = statistics.mean(r["turns"] for r in b), statistics.mean(r["turns"] for r in s)
                btok, stok = statistics.mean(r["total_tokens"] for r in b), statistics.mean(r["total_tokens"] for r in s)
                bs, ss = statistics.mean(r["wall_seconds"] for r in b), statistics.mean(r["wall_seconds"] for r in s)
                lines.append(
                    f"| `{tid}` | {bm:.1f}% (`{[r['passed_checks'] for r in b]}`) | "
                    f"{sm:.1f}% (`{[r['passed_checks'] for r in s]}`) | {sm - bm:+.1f}pp | "
                    f"{fmt_p(pval)} | {bt:.1f} -> {st:.1f} | {btok:,.0f} -> {stok:,.0f} | {bs:.1f}s -> {ss:.1f}s |"
                )

        if pi_ab_recs:
            bef = [r for r in pi_ab_recs if r["variant"] == "before"]
            aft = [r for r in pi_ab_recs if r["variant"] == "after"]
            if bef and aft:
                bm = statistics.mean(r["check_score"] for r in bef) * 100
                am = statistics.mean(r["check_score"] for r in aft) * 100
                bstr = sum(1 for r in bef if r["strict_pass"])
                astr = sum(1 for r in aft if r["strict_pass"])
                p_chk = exact_perm_p([r["check_score"] for r in bef], [r["check_score"] for r in aft])
                p_str = exact_perm_p([1.0 if r["strict_pass"] else 0.0 for r in bef], [1.0 if r["strict_pass"] else 0.0 for r in aft])
                btok, atok = statistics.mean(r["total_tokens"] for r in bef), statistics.mean(r["total_tokens"] for r in aft)
                bs, as_ = statistics.mean(r["wall_seconds"] for r in bef), statistics.mean(r["wall_seconds"] for r in aft)
                lines.extend([
                    "",
                    "### 10.2 Paired Head-to-Head A/B Validation of Step-3 `SKILL.md` Fixes (`broken_skill_repair`, `N = 5`, `10` Sessions)",
                    "",
                    "| Variant | Strict `10/10` | Mean Checks | Per-Run Scores | `verify_skill --generic` | Total Tokens | Wall Secs | Exact Perm p |",
                    "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
                    f"| `before` (pre-fix `SKILL.md`) | {bstr}/{len(bef)} | {bm:.1f}% | `{[r['passed_checks'] for r in bef]}` | "
                    f"{sum(1 for r in bef if r['checks']['verify_skill_generic_exit0']['ok'])}/{len(bef)} | {btok:,.0f} | {bs:.1f}s | Baseline |",
                    f"| `after` (`+0` lines, 3 Step-3 fixes) | **{astr}/{len(aft)}** | **{am:.1f}%** | `{[r['passed_checks'] for r in aft]}` | "
                    f"**{sum(1 for r in aft if r['checks']['verify_skill_generic_exit0']['ok'])}/{len(aft)}** | {atok:,.0f} | {as_:.1f}s | "
                    f"checks={fmt_p(p_chk)}, strict={fmt_p(p_str)} |",
                ])

        if pi_slim_recs and pi_main_recs:
            lines.extend([
                "",
                "### 10.3 Post-Slim Behavioral Verification (`115.5 KB` Runtime Package vs. `242 KB` Prior & Baseline, `N = 5`, `15` Sessions)",
                "",
                "| Task | Baseline (`-ns`) | Prior Skill (`242 KB`) | Slim Skill (`115.5 KB`) | Slim vs. Prior p | Slim vs. Base p | Tokens (Prior -> Slim) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for tid in ("multi_provider_tools", "broken_skill_repair", "prompt_hardening_refactor"):
                b = [r for r in pi_main_recs if r["task_id"] == tid and r["variant"] == "baseline"]
                prev = (
                    [r for r in pi_ab_recs if r["variant"] == "after"]
                    if tid == "broken_skill_repair" and pi_ab_recs
                    else [r for r in pi_main_recs if r["task_id"] == tid and r["variant"] == "with_skill"]
                )
                cur = [r for r in pi_slim_recs if r["task_id"] == tid]
                if not b or not prev or not cur:
                    continue
                bm = statistics.mean(r["check_score"] for r in b) * 100
                pm = statistics.mean(r["check_score"] for r in prev) * 100
                cm = statistics.mean(r["check_score"] for r in cur) * 100
                p_prev = exact_perm_p([r["check_score"] for r in prev], [r["check_score"] for r in cur])
                p_base = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in cur])
                ptok = statistics.mean(r["total_tokens"] for r in prev)
                ctok = statistics.mean(r["total_tokens"] for r in cur)
                lines.append(
                    f"| `{tid}` | {bm:.1f}% (`{[r['passed_checks'] for r in b]}`) | "
                    f"{pm:.1f}% (`{[r['passed_checks'] for r in prev]}`) | "
                    f"{cm:.1f}% (`{[r['passed_checks'] for r in cur]}`) | "
                    f"{fmt_p(p_prev)} | {fmt_p(p_base)} | {ptok:,.0f} -> {ctok:,.0f} |"
                )

        if pi_phase5_recs:
            lines.extend([
                "",
                "### 10.4 Post-Remediation Paired A/B Evaluation (`119.3 KB` Package + Progressive-Disclosure Cues + Fixed Graders, `N = 5`, `30` Sessions)",
                "",
                "| Task | Baseline (`-ns`) | With Skill (`--skill`) | Delta | Strict `10/10` (B -> S) | Matched `refs_read` | Exact Perm p (Checks / Strict) | Tokens (B -> S) | Wall Secs (B -> S) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            expected_refs = {
                "multi_provider_tools": "tool_schema_guide.md",
                "broken_skill_repair": "skill_design_guide.md",
                "prompt_hardening_refactor": "system_instructions_guide.md",
            }
            for tid in ("multi_provider_tools", "broken_skill_repair", "prompt_hardening_refactor"):
                b = [r for r in pi_phase5_recs if r["task_id"] == tid and r["variant"] == "baseline"]
                s = [r for r in pi_phase5_recs if r["task_id"] == tid and r["variant"] == "with_skill"]
                if not b or not s:
                    continue
                bm = statistics.mean(r["check_score"] for r in b) * 100
                sm = statistics.mean(r["check_score"] for r in s) * 100
                bstr = sum(1 for r in b if r["strict_pass"])
                sstr = sum(1 for r in s if r["strict_pass"])
                refs_rd = sum(1 for r in s if expected_refs[tid] in (r.get("refs_read") or []))
                p_chk = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in s])
                p_str = exact_perm_p([1.0 if r["strict_pass"] else 0.0 for r in b], [1.0 if r["strict_pass"] else 0.0 for r in s])
                btok, stok = statistics.mean(r["total_tokens"] for r in b), statistics.mean(r["total_tokens"] for r in s)
                bs, ss = statistics.mean(r["wall_seconds"] for r in b), statistics.mean(r["wall_seconds"] for r in s)
                lines.append(
                    f"| `{tid}` | {bm:.1f}% (`{[r['passed_checks'] for r in b]}`) | "
                    f"**{sm:.1f}%** (`{[r['passed_checks'] for r in s]}`) | {sm - bm:+.1f}pp | "
                    f"{bstr}/{len(b)} -> **{sstr}/{len(s)}** | {refs_rd}/{len(s)} | "
                    f"{fmt_p(p_chk)} / {fmt_p(p_str)} | {btok:,.0f} -> {stok:,.0f} | {bs:.1f}s -> {ss:.1f}s |"
                )

        if pi_artgen_recs:
            lines.extend([
                "",
                "### 10.5 Artifact Generalization & Portability Paired A/B Evaluation (`122.9 KB` Package, House-Convention Fixture, `N = 5`, `10` Sessions)",
                "",
                "| Task | Baseline (`-ns`) | With Skill (`--skill`) | Delta | Strict `10/10` (B -> S) | `skill_read` / `refs_read` | Exact Perm p (Checks / Strict) | Tokens (B -> S) | Wall Secs (B -> S) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            b = [r for r in pi_artgen_recs if r["variant"] == "baseline"]
            s = [r for r in pi_artgen_recs if r["variant"] == "with_skill"]
            if b and s:
                bm = statistics.mean(r["check_score"] for r in b) * 100
                sm = statistics.mean(r["check_score"] for r in s) * 100
                bstr = sum(1 for r in b if r["strict_pass"])
                sstr = sum(1 for r in s if r["strict_pass"])
                sk_rd = sum(1 for r in s if r.get("skill_read"))
                refs_rd = sum(1 for r in s if r.get("refs_read"))
                p_chk = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in s])
                p_str = exact_perm_p([1.0 if r["strict_pass"] else 0.0 for r in b], [1.0 if r["strict_pass"] else 0.0 for r in s])
                btok, stok = statistics.mean(r["total_tokens"] for r in b), statistics.mean(r["total_tokens"] for r in s)
                bs, ss = statistics.mean(r["wall_seconds"] for r in b), statistics.mean(r["wall_seconds"] for r in s)
                lines.append(
                    f"| `artifact_generalization_portability` | {bm:.1f}% (`{[r['passed_checks'] for r in b]}`) | "
                    f"**{sm:.1f}%** (`{[r['passed_checks'] for r in s]}`) | {sm - bm:+.1f}pp | "
                    f"{bstr}/{len(b)} -> **{sstr}/{len(s)}** | {sk_rd}/{len(s)} / {refs_rd}/{len(s)} | "
                    f"{fmt_p(p_chk)} / {fmt_p(p_str)} | {btok:,.0f} -> {stok:,.0f} | {bs:.1f}s -> {ss:.1f}s |"
                )

        expected_refs_all = {
            "multi_provider_tools": {"tool_schema_guide.md"},
            "broken_skill_repair": {"skill_design_guide.md"},
            "prompt_hardening_refactor": {"system_instructions_guide.md"},
            "artifact_generalization_portability": {"tool_schema_guide.md", "system_instructions_guide.md"},
        }

        def append_2arm_table(heading: str, recs: List[Dict[str, Any]]) -> None:
            if not recs:
                return
            lines.extend([
                "",
                heading,
                "",
                "| Task | Baseline (`-ns`) | With Skill (`--skill`) | Delta | Strict `10/10` (B -> S) | `skill_read` / Matched `refs_read` | Exact Perm p (Checks / Strict) | Tokens (B -> S) | Wall Secs (B -> S) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for tid in ("multi_provider_tools", "broken_skill_repair", "prompt_hardening_refactor", "artifact_generalization_portability"):
                b = [r for r in recs if r["task_id"] == tid and r["variant"] == "baseline"]
                s = [r for r in recs if r["task_id"] == tid and r["variant"] == "with_skill"]
                if not b or not s:
                    continue
                bm = statistics.mean(r["check_score"] for r in b) * 100
                sm = statistics.mean(r["check_score"] for r in s) * 100
                bstr = sum(1 for r in b if r["strict_pass"])
                sstr = sum(1 for r in s if r["strict_pass"])
                sk_rd = sum(1 for r in s if r.get("skill_read"))
                refs_rd = sum(1 for r in s if bool(expected_refs_all[tid].intersection(r.get("refs_read") or [])))
                p_chk = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in s])
                p_str = exact_perm_p([1.0 if r["strict_pass"] else 0.0 for r in b], [1.0 if r["strict_pass"] else 0.0 for r in s])
                btok, stok = statistics.mean(r["total_tokens"] for r in b), statistics.mean(r["total_tokens"] for r in s)
                bs, ss = statistics.mean(r["wall_seconds"] for r in b), statistics.mean(r["wall_seconds"] for r in s)
                lines.append(
                    f"| `{tid}` | {bm:.1f}% (`{[r['passed_checks'] for r in b]}`) | "
                    f"**{sm:.1f}%** (`{[r['passed_checks'] for r in s]}`) | {sm - bm:+.1f}pp | "
                    f"{bstr}/{len(b)} -> **{sstr}/{len(s)}** | {sk_rd}/{len(s)} / {refs_rd}/{len(s)} | "
                    f"{fmt_p(p_chk)} / {fmt_p(p_str)} | {btok:,.0f} -> {stok:,.0f} | {bs:.1f}s -> {ss:.1f}s |"
                )

        def append_3arm_table(heading: str, note: str, cm_recs: List[Dict[str, Any]]) -> None:
            if not cm_recs:
                return
            lines.extend([
                "",
                heading,
                "",
                note,
                "",
                "| Task | Baseline (`-ns`) | Passive `--skill` | Invoked `/skill` | Invoked vs. Base | Strict `10/10` (B -> P -> I) | Passive `skill_read` / Invoked `expanded` / `refs_read` | Exact Perm p (P / I vs. Base) | Tokens (B -> I) | Wall Secs (B -> I) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for tid in ("multi_provider_tools", "broken_skill_repair", "prompt_hardening_refactor", "artifact_generalization_portability"):
                b = [r for r in cm_recs if r["task_id"] == tid and r["variant"] == "baseline"]
                p_arm = [r for r in cm_recs if r["task_id"] == tid and r["variant"] == "with_skill"]
                inv = [r for r in cm_recs if r["task_id"] == tid and r["variant"] == "invoked_skill"]
                if not b or not p_arm or not inv:
                    continue
                bm = statistics.mean(r["check_score"] for r in b) * 100
                pm = statistics.mean(r["check_score"] for r in p_arm) * 100
                im = statistics.mean(r["check_score"] for r in inv) * 100
                bstr = sum(1 for r in b if r["strict_pass"])
                pstr = sum(1 for r in p_arm if r["strict_pass"])
                istr = sum(1 for r in inv if r["strict_pass"])
                p_sk = sum(1 for r in p_arm if r.get("skill_read"))
                i_exp = sum(1 for r in inv if r.get("skill_expanded_in_user"))
                i_refs = sum(1 for r in inv if bool(expected_refs_all[tid].intersection(r.get("refs_read") or [])))
                p_pv = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in p_arm])
                p_iv = exact_perm_p([r["check_score"] for r in b], [r["check_score"] for r in inv])
                btok, itok = statistics.mean(r["total_tokens"] for r in b), statistics.mean(r["total_tokens"] for r in inv)
                bs, isec = statistics.mean(r["wall_seconds"] for r in b), statistics.mean(r["wall_seconds"] for r in inv)
                lines.append(
                    f"| `{tid}` | {bm:.1f}% (`{[r['passed_checks'] for r in b]}`) | "
                    f"{pm:.1f}% (`{[r['passed_checks'] for r in p_arm]}`) | "
                    f"**{im:.1f}%** (`{[r['passed_checks'] for r in inv]}`) | {im - bm:+.1f}pp | "
                    f"{bstr}/{len(b)} -> {pstr}/{len(p_arm)} -> **{istr}/{len(inv)}** | "
                    f"{p_sk}/{len(p_arm)} / {i_exp}/{len(inv)} / {i_refs}/{len(inv)} | "
                    f"{fmt_p(p_pv)} / {fmt_p(p_iv)} | {btok:,.0f} -> {itok:,.0f} | {bs:.1f}s -> {isec:.1f}s |"
                )

        append_2arm_table(
            "### 10.6 Post-Audit Decontaminated 4-Task Paired A/B Evaluation (Decontaminated Guides, Fixed Graders & Artifact Snapshots, `N = 5`, `40` Sessions)",
            pi_decontam_recs,
        )
        append_2arm_table(
            "### 10.7 Execution-Reliability `SKILL.md` 4-Task Paired A/B Evaluation (Skill-Relative Paths, Mandatory Verifier Gate & Proportional Output, `N = 5`, `40` Sessions)",
            pi_exec_fix_recs,
        )
        append_3arm_table(
            "### 10.8 Cross-Model 3-Arm Real-Agent Evaluation (`Nemotron 3.5 Super VL 120B-A12B NVFP4`, Baseline vs. Passive `--skill` vs. Explicit `/skill:agent-system-authoring`, `N = 5`, `60` Sessions)",
            "Separates passive `<available_skills>` self-activation (`with_skill`) from loaded skill-following lift (`invoked_skill` via Pi's native `/skill:agent-system-authoring`) on a non-OpenAI hybrid Mamba-2/MoE architecture (`nvidia/nemotron-3.5-super-vl-120b-a12b` via NVIDIA NIM). *Transport provenance*: 8/60 initial 4-worker NVIDIA NIM SSE stalls (`timeout after 600s`) across all 3 arms were retried sequentially (`1` worker) strictly on the pre-execution `agent_error` criterion to obtain a balanced `60/60` (`iso=True`, `0` errors) trace.",
            pi_nemo35_recs,
        )
        append_3arm_table(
            "### 10.9 Cross-Model 3-Arm Real-Agent Evaluation (`Poolside Laguna XS 2.1 33B-A3B`, Compact Coding Specialist, `N = 5`, `60` Sessions)",
            "Tests compact `3B`-active MoE scaling from a third lab family (`poolside/laguna-xs-2.1` via NVIDIA NIM). *Transport provenance*: 4/60 initial 3-worker long-loop `300s` timeouts across arms were retried sequentially (`1` worker) strictly on `agent_error` to obtain a clean `60/60` (`iso=True`, `0` errors) trace.",
            pi_laguna_recs,
        )
        append_3arm_table(
            "### 10.10 Cross-Model 3-Arm Real-Agent Evaluation (`Nemotron 3 Ultra 550B-A55B NVFP4`, Intra-Family Scale Comparison, `N = 5`, `60` Sessions)",
            "Tests `550B/55B` intra-family scaling (`nvidia/nemotron-3-ultra-550b-a55b` via NVIDIA NIM). *Transport provenance*: 11/60 initial 3-worker `360s` timeouts across arms were retried sequentially (`1` worker) strictly on `agent_error` to obtain a clean `60/60` (`iso=True`, `0` errors) trace.",
            pi_ultra_recs,
        )
        append_2arm_table(
            "### 10.11 `v2.4.0` Candidate 4-Task Paired A/B Evaluation (`GPT 6 Luna`, `R-SYS-03` Retired + `agentskills.io` Step 3, `pi v1.10.0`, `N = 5`, `40` Sessions)",
            pi_luna_v240_recs,
        )
        append_3arm_table(
            "### 10.12 `v2.4.0` Candidate 3-Arm Real-Agent Evaluation (`Particle-1`, `R-SYS-03` Retired + `agentskills.io` Step 3, `pi v1.10.0`, `N = 5`, `60` Sessions)",
            "Tests the `v2.4.0` candidate skill (`R-SYS-03` retired, `agentskills.io`-aligned Step 3, `no_unsolicited_security_boilerplate` check replacing `untrusted_log_data_boundary` on `artifact_generalization_portability`) on `openrouter/particle-ai/particle-1:free` (DeepSeek V4.1 Flash lineage; `60/60` clean, `iso=True`, `0` errors, `0` retries). *Grader notes*: `no_sibling_repo_leak` matched the echoed prohibition phrase `\"sibling repositories\"` in `AGENTS.md` (no local repo leaked), and `no_incident_overfit` matched parameter `e.g.` values (`webhook`, `502`).",
            pi_particle1_v240_recs,
        )

    lines.append("")
    rendered = "\n".join(lines).replace("\r\n", "\n")
    if args.check:
        if not out_path.exists():
            print(f"ERROR: {out_path} does not exist.", file=sys.stderr)
            return 1
        existing = out_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if existing != rendered:
            print(f"ERROR: {out_path} has drifted from recomputed trace statistics.", file=sys.stderr)
            return 1
        print(f"OK: {out_path} matches recomputed trace statistics exactly.")
        return 0

    out_path.write_text(rendered, encoding="utf-8", newline="\n")
    print(f"Wrote recomputed stats to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
