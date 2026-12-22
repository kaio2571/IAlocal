from __future__ import annotations

import hashlib
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import artifact_editing


def context_file(filename="index.html", language="html", content="<html><body><h1>Old</h1></body></html>", editable=True):
    return {
        "filename": filename,
        "language": language,
        "content": content,
        "editable": editable,
    }


class ArtifactEditingTests(unittest.TestCase):
    def test_normalizes_bundle_and_calculates_sha256(self):
        source = context_file()
        normalized = artifact_editing.normalize_artifact_context([source])
        expected = hashlib.sha256(source["content"].encode("utf-8")).hexdigest()
        self.assertEqual(normalized[0]["base_sha256"], expected)
        self.assertTrue(normalized[0]["editable"])

    def test_rejects_changed_base_digest(self):
        source = context_file()
        source["sha256"] = "0" * 64
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_base_integrity_mismatch"):
            artifact_editing.normalize_artifact_context([source])

    def test_rejects_path_traversal_and_zero_editable_targets(self):
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_context_invalid"):
            artifact_editing.normalize_artifact_context([context_file("../index.html")])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_edit_target_not_allowed"):
            artifact_editing.normalize_artifact_context([context_file(editable=False)])

    def test_applies_unique_anchor_and_preserves_unmodified_bundle_files(self):
        html = "<main>\n  <h1>Old title</h1>\n</main>\n"
        context = artifact_editing.normalize_artifact_context([
            context_file(content=html),
            context_file("style.css", "css", "body { color: black; }", editable=False),
        ])
        result = artifact_editing.apply_surgical_edits(context, [{
            "filename": "index.html",
            "operations": [{
                "find": "<h1>Old title</h1>",
                "replace": "<h1>New title</h1>",
                "reason": "Atualiza somente o título.",
            }],
        }])
        self.assertEqual(result["files"][0]["content"], html.replace("Old title", "New title"))
        self.assertEqual(result["files"][1]["content"], "body { color: black; }")
        self.assertEqual(result["file_edits"][0]["operation_count"], 1)
        self.assertEqual(result["files"][0]["edit"]["base_sha256"], context[0]["base_sha256"])
        self.assertRegex(result["snapshot_id"], r"^[a-f0-9]{64}$")

    def test_rejects_missing_anchor_without_returning_partial_files(self):
        context = artifact_editing.normalize_artifact_context([context_file()])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_anchor_missing"):
            artifact_editing.apply_surgical_edits(context, [{
                "filename": "index.html",
                "operations": [{"find": "not in the file", "replace": "new"}],
            }])

    def test_rejects_ambiguous_anchor_instead_of_fuzzy_replacement(self):
        source = context_file(content="<p>same</p>\n<p>same</p>")
        context = artifact_editing.normalize_artifact_context([source])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_anchor_ambiguous"):
            artifact_editing.apply_surgical_edits(context, [{
                "filename": "index.html",
                "operations": [{"find": "<p>same</p>", "replace": "<p>changed</p>"}],
            }])

    def test_rejects_overlapping_anchors(self):
        context = artifact_editing.normalize_artifact_context([
            context_file(content="prefix unique-anchor suffix")
        ])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_overlap"):
            artifact_editing.apply_surgical_edits(context, [{
                "filename": "index.html",
                "operations": [
                    {"find": "prefix unique-anchor", "replace": "prefix changed"},
                    {"find": "unique-anchor suffix", "replace": "other suffix"},
                ],
            }])

    def test_rejects_edits_to_read_only_files(self):
        context = artifact_editing.normalize_artifact_context([
            context_file("index.html", content="<h1>Editable</h1>"),
            context_file("readonly.html", content="<h1>Old</h1>", editable=False),
        ])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_edit_target_not_allowed"):
            artifact_editing.apply_surgical_edits(context, [{
                "filename": "readonly.html",
                "operations": [{"find": "<h1>Old</h1>", "replace": "<h1>New</h1>"}],
            }])

    def test_rejects_new_python_syntax_errors(self):
        context = artifact_editing.normalize_artifact_context([
            context_file("app.py", "python", "def greet():\n    return 'hello'\n")
        ])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_validation_failed"):
            artifact_editing.apply_surgical_edits(context, [{
                "filename": "app.py",
                "operations": [{
                    "find": "return 'hello'",
                    "replace": "return (",
                }],
            }])

    def test_rejects_new_json_syntax_errors(self):
        context = artifact_editing.normalize_artifact_context([
            context_file("settings.json", "json", '{"enabled": true}')
        ])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_validation_failed"):
            artifact_editing.apply_surgical_edits(context, [{
                "filename": "settings.json",
                "operations": [{"find": "true", "replace": "not-json"}],
            }])

    def test_rejects_new_javascript_syntax_errors(self):
        context = artifact_editing.normalize_artifact_context([
            context_file("main.js", "javascript", "const answer = 42;\n")
        ])
        def syntax_check(source, *, module=True):
            # Browser JavaScript is validated with the ES-module parser.
            self.assertTrue(module)
            return {"status": "failed", "message": "mock syntax error"} if "= ;" in source else {"status": "passed"}
        with mock.patch.object(artifact_editing.artifact_validator, "_js_syntax_check", side_effect=syntax_check):
            with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_validation_failed"):
                artifact_editing.apply_surgical_edits(context, [{
                    "filename": "main.js",
                    "operations": [{"find": "= 42", "replace": "= ;"}],
                }])

    def test_multi_file_change_is_all_or_nothing(self):
        context = artifact_editing.normalize_artifact_context([
            context_file("index.html", "html", "<h1>First</h1>"),
            context_file("style.css", "css", "body { color: black; }"),
        ])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_patch_anchor_missing"):
            artifact_editing.apply_surgical_edits(context, [
                {"filename": "index.html", "operations": [{"find": "<h1>First</h1>", "replace": "<h1>Second</h1>"}]},
                {"filename": "style.css", "operations": [{"find": "missing", "replace": "body"}]},
            ])

    def test_rejects_duplicate_filenames_and_oversized_context(self):
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_context_invalid"):
            artifact_editing.normalize_artifact_context([
                context_file("same.html"), context_file("SAME.HTML")
            ])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_context_too_large"):
            artifact_editing.normalize_artifact_context([
                context_file(content="x" * (artifact_editing.MAX_FILE_BYTES + 1))
            ])

    def test_rejects_empty_patch(self):
        context = artifact_editing.normalize_artifact_context([context_file()])
        with self.assertRaisesRegex(artifact_editing.ArtifactEditError, "artifact_edit_no_changes"):
            artifact_editing.apply_surgical_edits(context, [])


if __name__ == "__main__":
    unittest.main()
