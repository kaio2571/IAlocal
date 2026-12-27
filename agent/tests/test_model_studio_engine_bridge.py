from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import model_studio
from engine_contracts import CanonicalSample, DatasetRevisionRef


class ModelStudioEngineBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=model_studio.DatasetStore(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_import_emits_dataset_revision_and_canonical_samples(self):
        content=('{"messages":[{"role":"user","content":"Oi"},{"role":"assistant","content":"Olá"}]}\n'
                 '{"messages":[{"role":"user","content":"Explique GPU"},{"role":"assistant","content":"Memória de vídeo"}]}\n')
        record=self.store.create(name="bridge-test",data_format="auto",content=content,
                                 source="curated-source",license_name="CC-BY-4.0")
        revision,count=self.store.engine_dataset(record["dataset_id"])
        self.assertIsInstance(revision,DatasetRevisionRef)
        self.assertEqual(revision.revision,"sha256:"+revision.content_sha256)
        self.assertEqual(revision.split_sha256,{"train":revision.content_sha256})
        self.assertEqual(count,2)
        samples=list(self.store.iter_engine_samples(record["dataset_id"]))
        self.assertEqual(len(samples),2)
        self.assertTrue(all(isinstance(sample,CanonicalSample) for sample in samples))
        self.assertTrue(all(sample.provenance.source_asset_id==record["dataset_id"] for sample in samples))
        self.assertTrue(all(sample.metadata["dataset_source"]=="curated-source" for sample in samples))
        self.assertTrue(all(sample.metadata["dataset_license"]=="CC-BY-4.0" for sample in samples))

    def test_bridge_rejects_content_that_does_not_match_registry_hash(self):
        from model_studio_engine_bridge import DatasetBridgeError, validate_dataset_record
        record=self.store.create(
            name="hash-test",data_format="chatml",
            content='{"messages":[{"role":"user","content":"oi"},{"role":"assistant","content":"olá"}]}\n',
        )
        with self.assertRaises(DatasetBridgeError):
            validate_dataset_record(record,b'{"messages":[]}\n')


if __name__ == "__main__":
    unittest.main()
