"""Unit tests for skills/agent-system-authoring/scripts/verify_skill.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_ROOT = REPO_ROOT / "skills" / "agent-system-authoring"
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import verify_skill as vs  # noqa: E402


class TestVerifySkillLivePackage(unittest.TestCase):
    def test_shipped_skill_passes_strict_and_generic(self) -> None:
        v_strict = vs.SkillVerifier(SKILL_ROOT, generic=False)
        self.assertTrue(v_strict.run_all(), msg=[str(e) for e in v_strict.errors])
        self.assertFalse(v_strict.generic)

        v_generic = vs.SkillVerifier(SKILL_ROOT, generic=True)
        self.assertTrue(v_generic.run_all(), msg=[str(e) for e in v_generic.errors])
        self.assertTrue(v_generic.generic)


class TestVerifySkillSecurityAndEdgeCases(unittest.TestCase):
    def _make_minimal_skill(self, base: Path, name: str = "demo-skill", body: str = "# Demo\nBody line.\n", extra_fm: str = "") -> Path:
        skill_dir = base / name
        skill_dir.mkdir(parents=True, exist_ok=True)
        fm = f"---\nname: {name}\ndescription: Runs a focused workflow. Use when auditing demo inputs.\n{extra_fm}---\n\n{body}"
        (skill_dir / "SKILL.md").write_text(fm, encoding="utf-8", newline="\n")
        return skill_dir

    def test_rejects_absolute_and_backslash_link_escapes_in_skill_md(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            outside = td_path / "outside.txt"
            outside.write_text("secret", encoding="utf-8")

            # POSIX / platform absolute path
            d_abs = self._make_minimal_skill(td_path, "abs-skill", f"# Demo\nSee [out]({outside.as_posix()}).\n")
            v_abs = vs.SkillVerifier(d_abs, generic=True)
            self.assertFalse(v_abs.run_all())
            self.assertTrue(any("absolute path" in e.message.lower() for e in v_abs.errors))

            # Explicit Windows drive path
            d_drv = self._make_minimal_skill(td_path, "drv-skill", "# Demo\nSee [win](C:/Windows/win.ini).\n")
            v_drv = vs.SkillVerifier(d_drv, generic=True)
            self.assertFalse(v_drv.run_all())
            self.assertTrue(any("absolute path" in e.message.lower() for e in v_drv.errors))

            # Windows backslash parent traversal
            d_bs = self._make_minimal_skill(td_path, "bs-skill", r"# Demo" + "\n" + r"See [up](..\outside.txt)." + "\n")
            v_bs = vs.SkillVerifier(d_bs, generic=True)
            self.assertFalse(v_bs.run_all())
            self.assertTrue(any("backslash" in e.message.lower() for e in v_bs.errors))

    def test_ignores_markdown_links_inside_fenced_and_inline_code(self) -> None:
        body = (
            "# Demo\n"
            "Inline example `[fake](references/missing_inline.md)` should not fail.\n\n"
            "```markdown\n"
            "- [Example](references/missing_block.md)\n"
            "```\n"
        )
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "code-links-skill", body=body)
            v = vs.SkillVerifier(d, generic=True)
            self.assertTrue(v.run_all(), msg=[str(e) for e in v.errors])

    def test_rejects_env_key_files_and_shell_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "secret-skill")
            (d / ".env").write_text("OPENAI_API_KEY=sk-1234567890abcdefghijklmnop\n", encoding="utf-8")
            (d / ".env.local").write_text("FOO=bar\n", encoding="utf-8")
            (d / "private.pem").write_text("dummy\n", encoding="utf-8")
            (d / "scripts").mkdir()
            (d / "scripts" / "deploy.sh").write_text(
                "curl -H 'Authorization: Bearer token_1234567890abcdefghij' https://192.168.1.50:8080\n",
                encoding="utf-8",
            )
            v = vs.SkillVerifier(d, generic=True)
            self.assertFalse(v.run_all())
            msgs = "\n".join(str(e) for e in v.errors)
            self.assertIn(".env", msgs)
            self.assertIn(".env.local", msgs)
            self.assertIn("private.pem", msgs)
            self.assertIn("deploy.sh", msgs)

    def test_allows_clean_env_example_template(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "env-tmpl-skill")
            (d / ".env.example").write_text("API_KEY=replace_me\n", encoding="utf-8")
            v = vs.SkillVerifier(d, generic=True)
            self.assertTrue(v.run_all(), msg=[str(e) for e in v.errors])

    def test_rejects_nested_references_subdirectories(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(
                Path(td),
                "deep-ref-skill",
                body="# Demo\nSee [deep](references/sub/deep.md).\n",
            )
            (d / "references" / "sub").mkdir(parents=True)
            (d / "references" / "sub" / "deep.md").write_text("# Deep\n", encoding="utf-8")
            v = vs.SkillVerifier(d, generic=True)
            self.assertFalse(v.run_all())
            self.assertTrue(any("one-level depth" in e.message.lower() for e in v.errors))

    def test_generic_mode_does_not_exempt_unlinked_evidence_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "orphan-ledger-skill")
            (d / "references").mkdir()
            (d / "references" / "evidence_ledger.md").write_text("# Orphan\n", encoding="utf-8")
            v = vs.SkillVerifier(d, generic=True)
            self.assertFalse(v.run_all())
            self.assertTrue(any("Orphaned reference file" in e.message for e in v.errors))

    def test_rejects_unknown_top_level_frontmatter_keys(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "extra-fm-skill", extra_fm="version: 1.0.0\nauthor: dev\n")
            v = vs.SkillVerifier(d, generic=True)
            self.assertFalse(v.run_all())
            self.assertTrue(any("Unrecognized top-level frontmatter" in e.message for e in v.errors))

    def test_yaml_frontmatter_literal_folded_comments_and_lists(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "yaml-test")
            v = vs.SkillVerifier(d, generic=True)
            sample = (
                "---\n"
                "name: yaml-test # trailing comment\n"
                "description: |\n"
                "  Line one.\n"
                "  Line two.\n"
                "license: \"MIT # keep hash in quotes\"\n"
                "metadata:\n"
                "  version: \"1.0.0\" # inline comment\n"
                "tags:\n"
                "  - Read\n"
                "  - Bash\n"
                "---\n\n# Body\n"
            )
            fm, _, _ = v.extract_frontmatter(sample)
            self.assertEqual(fm["name"], "yaml-test")
            self.assertEqual(fm["description"], "Line one.\nLine two.")
            self.assertEqual(fm["license"], "MIT # keep hash in quotes")
            self.assertEqual(fm["metadata"]["version"], "1.0.0")
            self.assertEqual(fm["tags"], ["Read", "Bash"])

    def test_standalone_copy_of_shipped_skill_passes_without_monorepo_evidence(self) -> None:
        import shutil

        with tempfile.TemporaryDirectory() as td:
            standalone = Path(td) / "agent-system-authoring"
            shutil.copytree(SKILL_ROOT, standalone)
            v = vs.SkillVerifier(standalone, generic=False)
            self.assertTrue(v.run_all(), msg=[str(e) for e in v.errors])
            # Explicit --monorepo still fails when repo-root evidence_ledger.md is absent
            v_mono = vs.SkillVerifier(standalone, generic=False, monorepo=True)
            self.assertFalse(v_mono.run_all())

    def test_secret_scanner_checks_env_example_and_extended_token_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "env-secret-skill")
            (d / ".env.example").write_text("KEY=sk-live-1234567890abcdefghijkl\n", encoding="utf-8")
            (d / "notes.md").write_text(
                "ghp_1234567890abcdefghijklmnop\n"
                "AKIAIOSFODNN7EXAMPLE\n"
                "AIzaSyD-1234567890abcdefghijklmnopqrstu\n"
                "-----BEGIN RSA PRIVATE KEY-----\n",
                encoding="utf-8",
            )
            v = vs.SkillVerifier(d, generic=True)
            self.assertFalse(v.run_all())
            msgs = "\n".join(str(e) for e in v.errors)
            self.assertIn(".env.example", msgs)
            self.assertIn("notes.md", msgs)

    def test_multiline_plain_scalar_description_and_escaped_single_quote_before_hash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            long_desc = "First line only.\n" + "".join(f"  {'word ' * 25}\n" for _ in range(10))
            d_long = self._make_minimal_skill(td_p := Path(td), "long-desc-skill")
            (d_long / "SKILL.md").write_text(
                f"---\nname: long-desc-skill\ndescription: {long_desc}---\n\n# Body\nOk.\n",
                encoding="utf-8",
            )
            v_long = vs.SkillVerifier(d_long, generic=True)
            self.assertFalse(v_long.run_all())
            self.assertTrue(any("exceeds 1024" in e.message for e in v_long.errors))

            v = vs.SkillVerifier(d_long, generic=True)
            fm, _, _ = v.extract_frontmatter("---\nname: q\ndescription: 'It''s a tool #1 for auditing.'\n---\n# B\n")
            self.assertEqual(fm["description"], "It's a tool #1 for auditing.")

    def test_rejects_list_allowed_tools_and_allows_non_python_test_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d_list = self._make_minimal_skill(Path(td), "list-tools", extra_fm="allowed-tools:\n  - Read\n  - Bash\n")
            v_list = vs.SkillVerifier(d_list, generic=True)
            self.assertFalse(v_list.run_all())
            self.assertTrue(any("space-separated string" in e.message for e in v_list.errors))

            d_md = self._make_minimal_skill(
                Path(td),
                "md-test-doc",
                body="# Demo\nSee [strategy](references/test_strategy.md).\n",
                extra_fm="allowed-tools: Read Bash\n",
            )
            (d_md / "references").mkdir()
            (d_md / "references" / "test_strategy.md").write_text("# Test Strategy\n", encoding="utf-8")
            v_md = vs.SkillVerifier(d_md, generic=True)
            self.assertTrue(v_md.run_all(), msg=[str(e) for e in v_md.errors])

    def test_chained_ref_hops_inline_code_headings_and_link_titles_angles(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d_ok = self._make_minimal_skill(
                Path(td),
                "link-syntax-skill",
                body=(
                    "# Demo\n\n"
                    "## Run `verify`\n"
                    "Jump to [Run verify](#run-verify), [A](references/a.md \"Title A\"), and [B](<references/b.md>).\n"
                ),
            )
            (d_ok / "references").mkdir()
            (d_ok / "references" / "a.md").write_text("# A\n", encoding="utf-8")
            (d_ok / "references" / "b.md").write_text("# B\n", encoding="utf-8")
            v_ok = vs.SkillVerifier(d_ok, generic=True)
            self.assertTrue(v_ok.run_all(), msg=[str(e) for e in v_ok.errors])

            # Adding a chained hop a.md -> b.md must fail even though b.md is also linked in SKILL.md
            (d_ok / "references" / "a.md").write_text("# A\nSee [B](b.md).\n", encoding="utf-8")
            v_chain = vs.SkillVerifier(d_ok, generic=True)
            self.assertFalse(v_chain.run_all())
            self.assertTrue(any("Chained reference hop" in e.message for e in v_chain.errors))

    def test_structural_constraint_helper_supports_array_and_multipleof(self) -> None:
        v = vs.SkillVerifier(SKILL_ROOT, generic=True)
        self.assertTrue(v._has_structural_constraint({"type": "array", "minItems": 1}))
        self.assertTrue(v._has_structural_constraint({"type": "array", "maxItems": 10}))
        self.assertTrue(v._has_structural_constraint({"type": "integer", "multipleOf": 5}))
        self.assertFalse(v._has_structural_constraint({"type": "string", "description": "Plain text"}))

    def test_generic_mode_allows_spec_valid_extras_and_loopback_but_rejects_empty_fields(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(
                Path(td),
                "spec-valid",
                body="# Demo\nLocal dev at http://127.0.0.1:8000 and http://0.0.0.0:8080.\nSee [guide](references/guide.md).\n",
            )
            (d / "tests").mkdir()
            (d / "tests" / "test_demo.py").write_text("assert True\n", encoding="utf-8")
            (d / "assets" / "evidence").mkdir(parents=True)
            (d / "assets" / "evidence" / "sample.txt").write_text("ok\n", encoding="utf-8")
            (d / "assets" / "sample.jsonl").write_text('{"ok": true}\n', encoding="utf-8")
            (d / "scripts").mkdir()
            (d / "scripts" / "plain.py").write_text("print('hi')\n", encoding="utf-8")
            (d / "references").mkdir()
            (d / "references" / "guide.md").write_text("See [data](../assets/evidence/sample.txt).\n", encoding="utf-8")
            v = vs.SkillVerifier(d, generic=True)
            self.assertTrue(v.run_all(), msg=[str(e) for e in v.errors])
            self.assertGreaterEqual(len(v.warnings), 3)

            # Empty compatibility and allowed-tools must fail per Agent Skills spec
            d_bad = self._make_minimal_skill(Path(td), "empty-opt", extra_fm='compatibility: ""\nallowed-tools: ""\n')
            v_bad = vs.SkillVerifier(d_bad, generic=True)
            self.assertFalse(v_bad.run_all())
            msgs = "\n".join(str(e) for e in v_bad.errors)
            self.assertIn("compatibility", msgs)
            self.assertIn("allowed-tools", msgs)

    def test_hygiene_case_insensitive_jsonl_gz_nested_scripts_and_pep723_toml(self) -> None:
        import shutil

        with tempfile.TemporaryDirectory() as td:
            # Strict mode catches case-variant dirs/files, .jsonl.gz, and nested scripts without PEP 723
            strict_copy = Path(td) / "agent-system-authoring"
            shutil.copytree(SKILL_ROOT, strict_copy)
            (strict_copy / "Tests").mkdir()
            (strict_copy / ".ENV").write_text("SECRET=1\n", encoding="utf-8")
            (strict_copy / "ID_RSA").write_text("dummy\n", encoding="utf-8")
            (strict_copy / "trace.jsonl.gz").write_bytes(b"gz")
            (strict_copy / "scripts" / "sub").mkdir(parents=True)
            (strict_copy / "scripts" / "sub" / "helper.py").write_text("print(1)\n", encoding="utf-8")
            v_strict = vs.SkillVerifier(strict_copy, generic=False)
            self.assertFalse(v_strict.run_all())
            msgs = "\n".join(str(e) for e in v_strict.errors)
            self.assertIn("Tests", msgs)
            self.assertIn(".ENV", msgs)
            self.assertIn("ID_RSA", msgs)
            self.assertIn("trace.jsonl.gz", msgs)
            self.assertIn("helper.py", msgs)

            # Invalid PEP 723 syntax and duplicate blocks must fail even in --generic
            d_pep = self._make_minimal_skill(Path(td), "bad-pep")
            (d_pep / "scripts" / "sub").mkdir(parents=True)
            (d_pep / "scripts" / "sub" / "bad_toml.py").write_text(
                "# /// script\nNOT_COMMENT requires-python dependencies\n# ///\n", encoding="utf-8"
            )
            (d_pep / "scripts" / "dup.py").write_text(
                '# /// script\n# requires-python = ">=3.10"\n# dependencies = []\n# ///\n'
                '# /// script\n# requires-python = ">=3.10"\n# dependencies = []\n# ///\n',
                encoding="utf-8",
            )
            v_pep = vs.SkillVerifier(d_pep, generic=True)
            self.assertFalse(v_pep.run_all())
            pep_msgs = "\n".join(str(e) for e in v_pep.errors)
            self.assertIn("bad_toml.py", pep_msgs)
            self.assertIn("Duplicate", pep_msgs)

    def test_inline_code_markdown_links_valid_and_traversal_caught(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # Valid link with inline-code label must NOT trigger false orphan
            d_ok = self._make_minimal_skill(
                Path(td),
                "code-label-ok",
                body="# Demo\nSee [`guide.md`](references/guide.md) and ignore ``[fake](../../etc/passwd)``.\n",
            )
            (d_ok / "references").mkdir()
            (d_ok / "references" / "guide.md").write_text("# Guide\n", encoding="utf-8")
            v_ok = vs.SkillVerifier(d_ok, generic=True)
            self.assertTrue(v_ok.run_all(), msg=[str(e) for e in v_ok.errors])

            # Traversal link with inline-code label MUST be caught
            d_esc = self._make_minimal_skill(
                Path(td),
                "code-label-esc",
                body="# Demo\nSee [`evil`](../../etc/passwd).\n",
            )
            v_esc = vs.SkillVerifier(d_esc, generic=True)
            self.assertFalse(v_esc.run_all())
            self.assertTrue(any("parent traversal" in e.message.lower() for e in v_esc.errors))

    def test_yaml_parser_bom_block_indicators_flow_dict_quotes_and_fenced_body(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = self._make_minimal_skill(Path(td), "yaml-edge")
            v = vs.SkillVerifier(d, generic=True)
            sample = (
                "\ufeff---\n"
                "name: yaml-edge\n"
                "description: >+\n"
                "  Handles edge cases cleanly.\n"
                "  Use when validating YAML.\n"
                'metadata: {author: "me", version: "1.0"}\n'
                'compatibility: "Python" and stdlib # trailing note\n'
                "---\n\n"
                "# Body\n"
                "```text\n"
                + "\n".join("| a | b |" for _ in range(30))
                + "\n```\n"
            )
            (d / "SKILL.md").write_text(sample, encoding="utf-8")
            fm, _, _ = v.extract_frontmatter(sample)
            self.assertEqual(fm["name"], "yaml-edge")
            self.assertEqual(fm["description"], "Handles edge cases cleanly. Use when validating YAML.")
            self.assertEqual(fm["metadata"], {"author": "me", "version": "1.0"})
            self.assertEqual(fm["compatibility"], '"Python" and stdlib')
            self.assertTrue(v.run_all(), msg=[str(e) for e in v.errors])
            self.assertEqual(v.warnings, [])

    def test_provider_guide_json_contracts_and_zero_fixture_leakage(self) -> None:
        import json
        import re

        tool_guide = (SKILL_ROOT / "references" / "tool_schema_guide.md").read_text(encoding="utf-8")
        sys_guide = (SKILL_ROOT / "references" / "system_instructions_guide.md").read_text(encoding="utf-8")

        # Zero Pi fixture leakage inside installed skill guides
        for leaked in ("create_refund_ticket", "issue_credit_memo", "schedule_account_audit", "query_billing_ledger"):
            self.assertNotIn(leaked, tool_guide)
        for leaked in ("consecutive-bug", "system-crash", "APPROVE, ESCALATE, or DENY"):
            self.assertNotIn(leaked, sys_guide)

        # Validate every documented provider JSON block in tool_schema_guide.md
        blocks = [json.loads(m) for m in re.findall(r"```json\s*\n(.*?)\n```", tool_guide, re.DOTALL)]
        self.assertEqual(len(blocks), 5)

        # 1. OpenAI Chat Completions
        b_chat = blocks[0]
        self.assertEqual(b_chat["type"], "function")
        fn = b_chat["function"]
        self.assertTrue(fn["strict"])
        self.assertFalse(fn["parameters"]["additionalProperties"])
        self.assertEqual(set(fn["parameters"]["properties"].keys()), set(fn["parameters"]["required"]))

        # 2. OpenAI Responses API
        b_resp = blocks[1]
        self.assertEqual(b_resp["type"], "function")
        self.assertNotIn("function", b_resp)
        self.assertTrue(b_resp["strict"])
        self.assertFalse(b_resp["parameters"]["additionalProperties"])
        self.assertEqual(set(b_resp["parameters"]["properties"].keys()), set(b_resp["parameters"]["required"]))

        # 3. Anthropic Messages API
        b_anth = blocks[2]
        self.assertTrue(b_anth["strict"])
        self.assertIn("input_schema", b_anth)
        self.assertNotIn("parameters", b_anth)
        self.assertNotIn("type", b_anth)
        self.assertFalse(b_anth["input_schema"]["additionalProperties"])
        anth_txt = json.dumps(b_anth["input_schema"])
        for bad_k in ('"minimum"', '"maximum"', '"multipleOf"', '"minLength"', '"maxLength"', '"maxItems"'):
            self.assertNotIn(bad_k, anth_txt)

        # 4. Gemini GenerateContent / Vertex FunctionDeclaration
        b_gem_gc = blocks[3]
        self.assertNotIn("strict", b_gem_gc)
        self.assertNotIn("type", b_gem_gc)
        self.assertNotIn("parameters", b_gem_gc)
        self.assertIn("parametersJsonSchema", b_gem_gc)

        # 5. Gemini Interactions API
        b_gem_int = blocks[4]
        self.assertEqual(b_gem_int["type"], "function")
        self.assertNotIn("strict", b_gem_int)
        self.assertIn("parameters", b_gem_int)

    def test_cli_rejects_generic_and_monorepo_together(self) -> None:
        import subprocess

        proc = subprocess.run(
            [sys.executable, "-B", str(SKILL_ROOT / "scripts" / "verify_skill.py"), "--generic", "--monorepo", str(SKILL_ROOT)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("cannot be combined", proc.stderr.lower())


if __name__ == "__main__":
    unittest.main()
