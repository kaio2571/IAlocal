import base64
import hashlib
import json
import tempfile
import tracemalloc
import unittest
import subprocess
import sys
from pathlib import Path
from unittest import mock

import attachment_store
import attachment_stream_validation


class AttachmentStructuredStreamingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = attachment_store.AttachmentStore(Path(self.temp.name) / "attachments")
        self.conversation_id = "stream-validation-001"

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, filename, raw):
        return self.store.ingest_base64(
            conversation_id=self.conversation_id,
            filename=filename,
            content_base64=base64.b64encode(raw).decode("ascii"),
        )

    def validate(self, manifest, extension):
        return attachment_stream_validation.validate_structured_attachment(
            self.store,
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
            extension=extension,
        )

    def test_json_stream_accepts_bom_escapes_numbers_and_nested_values(self):
        raw = b'\xef\xbb\xbf{"text":"linha\\n\\u00e7","array":[-1,0,2.5,6e+2,true,false,null]}'
        manifest = self.ingest("structured.json", raw)
        result = self.validate(manifest, ".json")
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["processor"], "stdlib-json-stream-v1")
        self.assertEqual(result["bytes_read"], len(raw))
        self.assertEqual(result["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertGreaterEqual(result["separator_count"], 2)

    def test_json_scanner_handles_utf8_and_escape_boundaries_between_blocks(self):
        raw = ('{"value":"' + ("x" * 17) + 'ç\\u00e9"}').encode("utf-8")
        manifest = self.ingest("boundaries.json", raw)
        with mock.patch.object(attachment_stream_validation, "READ_BLOCK_BYTES", 7):
            result = self.validate(manifest, ".json")
        self.assertEqual(result["status"], "VALIDATED")

    def test_json_scanner_rejects_invalid_grammar_and_nonstandard_constants(self):
        for raw in (b'{"a":}', b'{"a":01}', b'{"a":"\\x"}', b'{"a":true} trailing', b'NaN', b'[1,]'):
            manifest = self.ingest("invalid.json", raw)
            with self.subTest(raw=raw):
                with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
                    self.validate(manifest, ".json")
                self.assertEqual(error.exception.code, "attachment_invalid_json")

    def test_json_scanner_enforces_depth_and_string_limits(self):
        deep = self.ingest(
            "deep.json",
            ("[" * (attachment_stream_validation.MAX_JSON_DEPTH + 1) + "0"
             + "]" * (attachment_stream_validation.MAX_JSON_DEPTH + 1)).encode(),
        )
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(deep, ".json")
        self.assertEqual(error.exception.code, "attachment_json_complexity_limit")

        long_string = self.ingest(
            "long.json",
            ('{"value":"' + ("a" * (attachment_stream_validation.MAX_JSON_STRING_CHARS + 1)) + '"}').encode(),
        )
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(long_string, ".json")
        self.assertEqual(error.exception.code, "attachment_json_complexity_limit")

    def test_csv_stream_handles_crlf_multiline_escaped_quotes_and_utf8(self):
        raw = '"nome","observação"\r\n"Ana","linha 1\r\nlinha ""2"" ç"\r\n'.encode("utf-8")
        manifest = self.ingest("structured.csv", raw)
        with mock.patch.object(attachment_stream_validation, "READ_BLOCK_BYTES", 5):
            result = self.validate(manifest, ".csv")
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["row_count"], 2)
        self.assertEqual(result["cell_count"], 4)

    def test_csv_stream_rejects_unclosed_quotes_and_characters_after_closing_quote(self):
        for raw in (b'"unfinished', b'"quoted"x,tail', b'"quoted" x,tail'):
            manifest = self.ingest("invalid.csv", raw)
            with self.subTest(raw=raw):
                with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
                    self.validate(manifest, ".csv")
                self.assertEqual(error.exception.code, "attachment_invalid_csv")

    def test_csv_stream_enforces_field_and_row_limits_before_unbounded_growth(self):
        raw = ("x" * (attachment_stream_validation.MAX_CSV_FIELD_CHARS + 1)).encode()
        manifest = self.ingest("field.csv", raw)
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(manifest, ".csv")
        self.assertEqual(error.exception.code, "attachment_csv_complexity_limit")

        too_many_columns = ",".join(["x"] * (attachment_stream_validation.MAX_CSV_COLUMNS_PER_ROW + 1)).encode()
        manifest = self.ingest("columns.csv", too_many_columns)
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(manifest, ".csv")
        self.assertEqual(error.exception.code, "attachment_csv_complexity_limit")

    def test_streaming_validation_rejects_valid_same_size_source_tampering(self):
        original = b'{"value":1}'
        manifest = self.ingest("tampered.json", original)
        source = self.store._directory(manifest["attachment_id"]) / "source.bin"
        source.write_bytes(b'{"value":2}')
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(manifest, ".json")
        self.assertEqual(error.exception.code, "attachment_integrity_mismatch")


    def test_manifest_persists_validated_parser_hash_limits_and_statistics(self):
        raw = b'{"items":[1,2,3],"ok":true}'
        manifest = self.ingest("persisted.json", raw)
        result = self.validate(manifest, ".json")
        stored = self.store.get_manifest(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
        )
        state = stored["structured_validation"]
        latest = state["latest"]
        self.assertEqual(latest["status"], "VALIDATED")
        self.assertEqual(latest["parser"], "stdlib-json-stream-v1")
        self.assertEqual(latest["parser_version"], "1")
        self.assertEqual(latest["bytes_read"], len(raw))
        self.assertTrue(latest["integrity_verified"])
        self.assertEqual(latest["expected_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(latest["statistics"]["max_depth"], 2)
        self.assertEqual(latest["limits"]["max_json_depth"], attachment_stream_validation.MAX_JSON_DEPTH)
        self.assertEqual(state["history"], [])
        self.assertEqual(result["validation_record"]["status"], "VALIDATED")
        serialized_manifest = json.dumps(stored, ensure_ascii=False)
        self.assertNotIn('"items":[1,2,3]', serialized_manifest)

    def test_manifest_persists_failed_validation_after_verifying_source_integrity(self):
        manifest = self.ingest("invalid-persisted.json", b'{"items":[1,]}')
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError):
            self.validate(manifest, ".json")
        stored = self.store.get_manifest(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
        )
        latest = stored["structured_validation"]["latest"]
        self.assertEqual(latest["status"], "FAILED")
        self.assertEqual(latest["error_code"], "attachment_invalid_json")
        self.assertTrue(latest["integrity_verified"])
        self.assertEqual(latest["bytes_read"], manifest["size_bytes"])

    def test_malformed_source_tampering_reports_integrity_failure_over_syntax(self):
        original = b'{"items":[1,2]}'
        manifest = self.ingest("tampered-invalid.json", original)
        source = self.store._directory(manifest["attachment_id"]) / "source.bin"
        source.write_bytes(b'{"items":[1,x]}')
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(manifest, ".json")
        self.assertEqual(error.exception.code, "attachment_integrity_mismatch")
        stored = self.store.get_manifest(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
        )
        latest = stored["structured_validation"]["latest"]
        self.assertEqual(latest["status"], "FAILED")
        self.assertFalse(latest["integrity_verified"])
        self.assertEqual(latest["error_code"], "attachment_integrity_mismatch")

    def test_unavailable_source_is_persisted_as_inconclusive(self):
        manifest = self.ingest("missing-source.json", b'{"available":true}')
        source = self.store._directory(manifest["attachment_id"]) / "source.bin"
        source.unlink()
        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            self.validate(manifest, ".json")
        self.assertEqual(error.exception.code, "attachment_source_unavailable")
        stored = self.store.get_manifest(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
        )
        latest = stored["structured_validation"]["latest"]
        self.assertEqual(latest["status"], "INCONCLUSIVE")
        self.assertEqual(latest["error_code"], "attachment_source_unavailable")
        self.assertEqual(latest["bytes_read"], 0)
        self.assertFalse(latest["integrity_verified"])

    def test_invalid_encoding_and_binary_content_report_verified_source_hash(self):
        original = b'{"value":"a"}'
        cases = [
            ("invalid-encoding.json", b'{"value":"' + bytes([0xFF]) + b'"}', "attachment_invalid_encoding"),
            ("nul-content.json", b'{"value":"' + bytes([0x00]) + b'"}', "attachment_binary_content_not_supported"),
        ]
        self.assertEqual(len(original), len(cases[0][1]))
        self.assertEqual(len(original), len(cases[1][1]))

        for filename, replacement, expected_error in cases:
            with self.subTest(filename=filename):
                manifest = self.ingest(filename, original)
                source = self.store._directory(manifest["attachment_id"]) / "source.bin"
                source.write_bytes(replacement)
                current = self.store.get_manifest(
                    attachment_id=manifest["attachment_id"],
                    conversation_id=self.conversation_id,
                )
                current["sha256"] = hashlib.sha256(replacement).hexdigest()
                self.store._write_manifest(self.store._directory(manifest["attachment_id"]), current)

                with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
                    self.validate(manifest, ".json")
                self.assertEqual(error.exception.code, expected_error)
                stored = self.store.get_manifest(
                    attachment_id=manifest["attachment_id"],
                    conversation_id=self.conversation_id,
                )
                latest = stored["structured_validation"]["latest"]
                self.assertEqual(latest["status"], "FAILED")
                self.assertEqual(latest["error_code"], expected_error)
                self.assertTrue(latest["integrity_verified"])
                self.assertEqual(latest["bytes_read"], manifest["size_bytes"])

    def test_abandoned_in_progress_validation_is_recorded_as_inconclusive(self):
        manifest = self.ingest("resumed.json", b'{"resumed":true}')
        initial = {
            "status": "IN_PROGRESS",
            "parser": "stdlib-json-stream-v1",
            "parser_version": "1",
            "extension": ".json",
            "expected_bytes": manifest["size_bytes"],
            "expected_sha256": manifest["sha256"],
            "bytes_read": 0,
            "integrity_verified": False,
            "limits": {"read_block_bytes": attachment_stream_validation.READ_BLOCK_BYTES},
        }
        self.store.record_structured_validation(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
            validation=initial,
        )
        self.validate(manifest, ".json")
        stored = self.store.get_manifest(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
        )
        history = stored["structured_validation"]["history"]
        self.assertEqual(history[-1]["status"], "INCONCLUSIVE")
        self.assertEqual(history[-1]["error_code"], "validation_interrupted")
        self.assertEqual(stored["structured_validation"]["latest"]["status"], "VALIDATED")

    def test_validation_progress_is_bounded_monotonic_and_finishes_at_eof(self):
        raw = b'{"progress":true}' + (b" " * (3 * 1024 * 1024))
        manifest = self.ingest("progress.json", raw)
        progress = []
        result = attachment_stream_validation.validate_structured_attachment(
            self.store,
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
            extension=".json",
            on_progress=lambda current, total: progress.append((current, total)),
        )
        self.assertEqual(result["status"], "VALIDATED")
        self.assertGreaterEqual(len(progress), 3)
        self.assertEqual(progress[-1], (len(raw), len(raw)))
        self.assertEqual([current for current, _total in progress],
                         sorted(current for current, _total in progress))
        self.assertTrue(all(total == len(raw) for _current, total in progress))

    def test_client_disconnect_cancels_validation_and_persists_inconclusive_state(self):
        raw = b'{"cancel":true}' + (b" " * (3 * 1024 * 1024))
        manifest = self.ingest("cancel.json", raw)

        def disconnected(_current, _total):
            raise BrokenPipeError("simulated closed client")

        with self.assertRaises(attachment_stream_validation.StructuredStreamValidationError) as error:
            attachment_stream_validation.validate_structured_attachment(
                self.store,
                attachment_id=manifest["attachment_id"],
                conversation_id=self.conversation_id,
                extension=".json",
                on_progress=disconnected,
            )
        self.assertEqual(error.exception.code, "attachment_validation_cancelled")
        stored = self.store.get_manifest(
            attachment_id=manifest["attachment_id"],
            conversation_id=self.conversation_id,
        )
        latest = stored["structured_validation"]["latest"]
        self.assertEqual(latest["status"], "INCONCLUSIVE")
        self.assertEqual(latest["error_code"], "attachment_validation_cancelled")
        self.assertFalse(latest["integrity_verified"])
        self.assertGreater(latest["bytes_read"], 0)
        self.assertLess(latest["bytes_read"], len(raw))

    @unittest.skipUnless(sys.platform == "linux", "RSS gate uses Linux resource.getrusage units")
    def test_streaming_validation_peak_rss_stays_below_source_materialization(self):
        probes = [
            ("large-whitespace.json", ".json", "f" * 32),
            ("large-fields.csv", ".csv", "e" * 32),
        ]
        script = (
            "import resource,sys;"
            "sys.path.insert(0,sys.argv[1]);"
            "import attachment_store,attachment_stream_validation;"
            "store=attachment_store.AttachmentStore(sys.argv[2]);"
            "baseline=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;"
            "result=attachment_stream_validation.validate_structured_attachment("
            "store,attachment_id=sys.argv[3],conversation_id=sys.argv[4],extension=sys.argv[5]);"
            "assert result['status']=='VALIDATED';"
            "peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;"
            "print(str(baseline)+','+str(peak))"
        )

        for filename, extension, upload_id in probes:
            with self.subTest(extension=extension):
                upload_dir = self.store.root / ".uploads" / upload_id
                upload_dir.mkdir(parents=True)
                source_path = upload_dir / filename
                if extension == ".json":
                    size_bytes = 32 * 1024 * 1024
                    with source_path.open("wb") as handle:
                        handle.write(b'{"ok":true}')
                        remaining = size_bytes - handle.tell()
                        block = b" " * (1024 * 1024)
                        while remaining:
                            chunk = block[:min(len(block), remaining)]
                            handle.write(chunk)
                            remaining -= len(chunk)
                else:
                    # Three 100 kB fields per record stay below both the field
                    # and row limits while exercising the CSV state machine.
                    row = b"x" * 100_000 + b"," + b"y" * 100_000 + b"," + b"z" * 100_000 + b"\n"
                    with source_path.open("wb") as handle:
                        for _ in range(112):
                            handle.write(row)

                manifest = self.store.ingest_uploaded_file(
                    conversation_id=self.conversation_id,
                    filename=filename,
                    source_path=source_path,
                )
                completed = subprocess.run(
                    [
                        sys.executable, "-c", script,
                        str(Path(__file__).resolve().parents[1]),
                        str(self.store.root),
                        manifest["attachment_id"],
                        self.conversation_id,
                        extension,
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    (completed.stderr or "RSS validator subprocess failed")[-1000:],
                )
                baseline_rss_kib, peak_rss_kib = (
                    int(value) for value in completed.stdout.strip().splitlines()[-1].split(",")
                )
                self.assertLess(
                    peak_rss_kib - baseline_rss_kib,
                    16 * 1024,
                    f"{extension} validation should add less than 16 MiB RSS",
                )

    def test_large_whitespace_json_validation_has_bounded_peak_memory(self):
        raw = b'{"needle_marker":true}' + (b" " * (3 * 1024 * 1024))
        manifest = self.ingest("large.json", raw)
        tracemalloc.start()
        try:
            result = self.validate(manifest, ".json")
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(result["bytes_read"], len(raw))
        self.assertLess(peak, 2 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
