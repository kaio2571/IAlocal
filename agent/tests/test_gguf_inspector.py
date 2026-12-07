import struct
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gguf_inspector


def _gguf_string(value: str) -> bytes:
    encoded = value.encode("utf-8")
    return struct.pack("<Q", len(encoded)) + encoded


def _kv_string(key: str, value: str) -> bytes:
    return _gguf_string(key) + struct.pack("<I", 8) + _gguf_string(value)


def _kv_u32(key: str, value: int) -> bytes:
    return _gguf_string(key) + struct.pack("<II", 4, value)


def _kv_string_array(key: str, values: list[str]) -> bytes:
    return (
        _gguf_string(key)
        + struct.pack("<IIQ", 9, 8, len(values))
        + b"".join(_gguf_string(value) for value in values)
    )


def make_gguf(*, architecture: str = "qwen3next", split_count: int = 4,
              architecture_last: bool = False) -> bytes:
    metadata = [
        _kv_string("general.architecture", architecture),
        _kv_string("general.name", "Qwen3-Coder-Next-F16"),
        _kv_u32("general.file_type", 1),
        _kv_u32(architecture + ".context_length", 262144),
        _kv_u32(architecture + ".block_count", 48),
        _kv_u32(architecture + ".embedding_length", 2048),
        _kv_u32(architecture + ".expert_count", 512),
        _kv_u32(architecture + ".expert_used_count", 10),
        _kv_u32("split.count", split_count),
        _kv_string_array("tokenizer.ggml.tokens", ["<unk>", "hello", "world"]),
    ]
    if architecture_last:
        metadata.append(metadata.pop(0))
    # GGUF v3 fixed header: magic, version, tensor count, metadata count.
    header = b"GGUF" + struct.pack("<IQQ", 3, 120000, len(metadata)) + b"".join(metadata)
    # The parser must stop after metadata; this stands in for tensor descriptors/data.
    return header + (b"\0" * (1024 * 1024))


class GGUFHeaderTests(unittest.TestCase):
    def test_reads_architecture_context_experts_and_only_header_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "qwen.gguf"
            payload = make_gguf()
            path.write_bytes(payload)

            result = gguf_inspector.read_gguf_header(path)

        self.assertEqual(result["format"], "GGUF")
        self.assertEqual(result["version"], 3)
        self.assertEqual(result["architecture"], "qwen3next")
        self.assertEqual(result["name"], "Qwen3-Coder-Next-F16")
        self.assertEqual(result["context_length"], 262144)
        self.assertEqual(result["block_count"], 48)
        self.assertEqual(result["embedding_length"], 2048)
        self.assertEqual(result["expert_count"], 512)
        self.assertEqual(result["expert_used_count"], 10)
        self.assertEqual(result["file_type"], 1)
        self.assertEqual(result["file_type_label"], "MOSTLY_F16")
        self.assertEqual(result["tensor_count_in_first_shard"], 120000)
        self.assertNotIn("tokenizer.ggml.tokens", result["metadata"])
        self.assertLess(result["header_bytes_read"], len(payload))

    def test_architecture_specific_metadata_is_read_even_when_general_architecture_is_last(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "architecture-last.gguf"
            path.write_bytes(make_gguf(architecture_last=True))
            result = gguf_inspector.read_gguf_header(path)
        self.assertEqual(result["architecture"], "qwen3next")
        self.assertEqual(result["context_length"], 262144)

    def test_rejects_invalid_magic_and_unsupported_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            invalid_magic = root / "bad-magic.gguf"
            invalid_magic.write_bytes(b"NOPE" + b"\0" * 64)
            with self.assertRaisesRegex(gguf_inspector.GGUFInspectionError, "gguf_magic_invalid"):
                gguf_inspector.read_gguf_header(invalid_magic)

            unsupported = root / "bad-version.gguf"
            unsupported.write_bytes(b"GGUF" + struct.pack("<IQQ", 99, 0, 0))
            with self.assertRaisesRegex(gguf_inspector.GGUFInspectionError, "gguf_version_unsupported"):
                gguf_inspector.read_gguf_header(unsupported)

    def test_rejects_truncated_metadata_and_unbounded_header(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "truncated.gguf"
            path.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 4, 1) + b"short")
            with self.assertRaises(gguf_inspector.GGUFInspectionError):
                gguf_inspector.read_gguf_header(path)


class GGUFShardSetTests(unittest.TestCase):
    def test_validates_all_sibling_shards_and_reads_only_first_shard_header(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "Qwen3-Coder-Next-F16"
            model.mkdir()
            names = [
                f"Qwen3-Coder-Next-F16-{index:05d}-of-00004.gguf"
                for index in range(1, 5)
            ]
            first_bytes = make_gguf()
            sizes = []
            for index, name in enumerate(names, start=1):
                payload = first_bytes if index == 1 else (b"shard-" + bytes([index]) * (index * 100))
                (model / name).write_bytes(payload)
                sizes.append(len(payload))

            # Passing shard 2 still resolves the set and inspects shard 1.
            result = gguf_inspector.inspect_gguf_sharded_model(model / names[1], [root])

        self.assertEqual(result["status"], "metadata_inspected")
        self.assertEqual(result["shard_count"], 4)
        self.assertEqual(result["first_shard"], names[0])
        self.assertEqual(result["total_size_bytes"], sum(sizes))
        self.assertEqual([item["name"] for item in result["shards"]], names)
        self.assertTrue(all(item["mtime_ns"] and item["ctime_ns"] for item in result["shards"]))
        self.assertEqual(result["header"]["architecture"], "qwen3next")
        self.assertFalse(result["inspection"]["tensor_payloads_read"])
        self.assertFalse(result["inspection"]["weights_loaded"])
        self.assertFalse(result["inspection"]["checksums_computed"])

    def test_rejects_shard_index_outside_declared_count(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "split"
            model.mkdir()
            for index in range(1, 5):
                (model / f"split-{index:05d}-of-00004.gguf").write_bytes(
                    make_gguf(split_count=4) if index == 1 else b"shard"
                )
            extra = model / "split-00005-of-00004.gguf"
            extra.write_bytes(b"unexpected")
            with self.assertRaisesRegex(gguf_inspector.GGUFInspectionError, "gguf_shard_index_out_of_range"):
                gguf_inspector.inspect_gguf_sharded_model(extra, [root])

    def test_rejects_missing_shard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "split"
            model.mkdir()
            (model / "split-00001-of-00002.gguf").write_bytes(make_gguf(split_count=2))
            with self.assertRaises(gguf_inspector.GGUFInspectionError):
                gguf_inspector.inspect_gguf_sharded_model(
                    model / "split-00001-of-00002.gguf", [root]
                )

    def test_rejects_split_count_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "split"
            model.mkdir()
            (model / "split-00001-of-00002.gguf").write_bytes(make_gguf(split_count=3))
            (model / "split-00002-of-00002.gguf").write_bytes(b"shard-2")
            with self.assertRaisesRegex(gguf_inspector.GGUFInspectionError, "gguf_split_count_mismatch"):
                gguf_inspector.inspect_gguf_sharded_model(
                    model / "split-00001-of-00002.gguf", [root]
                )

    def test_rejects_files_outside_recognized_roots_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "models"
            outside = Path(temporary) / "outside"
            root.mkdir()
            outside.mkdir()
            external = outside / "model.gguf"
            external.write_bytes(make_gguf())
            with self.assertRaisesRegex(gguf_inspector.GGUFInspectionError, "gguf_path_outside_model_roots"):
                gguf_inspector.inspect_gguf_sharded_model(external, [root])

            linked = root / "linked.gguf"
            linked.symlink_to(external)
            with self.assertRaises(gguf_inspector.GGUFInspectionError):
                gguf_inspector.inspect_gguf_sharded_model(linked, [root])


if __name__ == "__main__":
    unittest.main()
