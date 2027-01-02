"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const app = readAppSource();

function extract(startMarker, endMarker) {
  const start = app.indexOf(startMarker);
  const end = app.indexOf(endMarker, start);
  assert.ok(start >= 0 && end > start, "expected source block: " + startMarker);
  return app.slice(start, end);
}

const bytes = new Function(extract("function bytes(value){", "\nfunction ggufInventoryFingerprint(") + "; return bytes;")();
assert.equal(bytes(1), "1 B");
assert.equal(bytes(1024), "1.0 KiB");
assert.equal(bytes(1024 ** 2), "1.0 MiB");
assert.equal(bytes(148.51 * (1024 ** 3)), "148.51 GiB");
assert.equal(bytes(1024 ** 4), "1.00 TiB");
assert.equal(bytes(0), "—");
assert.equal(bytes(Number.NaN), "—");

const helperSource = extract("function ggufInventoryFingerprint(", "\nfunction modelName(");
const storage = new Map();
const helpers = new Function(
  "safeGet",
  "safeSet",
  'const GGUF_METADATA_CACHE_KEY = "ialocal.gguf-metadata.v1";\n' +
    helperSource +
    "\nreturn {ggufInventoryFingerprint,ggufQuantizationLabel,saveGgufMetadata,ggufMetadataLabel};"
)(
  key => storage.get(key) ?? null,
  (key, value) => storage.set(key, value)
);

const shards = [
  {name:"model-00001-of-00002.gguf",relative_path:"Qwen/model-00001-of-00002.gguf",size_bytes:1024,mtime_ns:"1700000000000000001",ctime_ns:"1700000000000000002"},
  {name:"model-00002-of-00002.gguf",relative_path:"Qwen/model-00002-of-00002.gguf",size_bytes:2048,mtime_ns:"1700000000000000003",ctime_ns:"1700000000000000004"}
];
const header = {file_type:1,file_type_label:"MOSTLY_F16"};
assert.equal(helpers.ggufQuantizationLabel(header), "MOSTLY_F16");
assert.equal(helpers.saveGgufMetadata("Qwen/model-00001-of-00002.gguf",shards,header), "MOSTLY_F16");
const groupedModel = {
  relative_path:"Qwen/model",
  quantization:"",
  artifacts:shards
};
assert.equal(helpers.ggufMetadataLabel({...groupedModel,grouped_artifacts:true},shards[0]), "MOSTLY_F16");
assert.equal(
  helpers.ggufMetadataLabel({...groupedModel,grouped_artifacts:true,artifacts:[{...shards[0],mtime_ns:"changed"},shards[1]]},shards[0]),
  "Quantização não informada",
  "metadata cache must invalidate when any shard's filesystem identity changes"
);
assert.equal(helpers.ggufQuantizationLabel({file_type:99,file_type_label:"UNKNOWN_OR_UNDECLARED"}), "Tipo GGUF não mapeado (enum 99)");
assert.equal(helpers.ggufQuantizationLabel({}), "Quantização não informada");

assert.match(app, /const GGUF_METADATA_CACHE_KEY = "ialocal\.gguf-metadata\.v1"/);
assert.match(app, /data-model-quantization/);
assert.match(app, /saveGgufMetadata\(relativePath,shards,header\)/);
assert.match(app, /\["B","KiB","MiB","GiB","TiB"\]/);
assert.match(app, /KiB · aguardando envio/);
assert.match(app, /"KiB","MiB","GiB","TiB"/);

assert.match(app, /data-hash-gguf/);
assert.match(app, /action:"start",relative_path:relativePath/);
assert.match(app, /action:"status",job_id:jobId/);
assert.match(app, /Checksums: não calculados automaticamente/);
assert.match(app, /SHA-256 disponível em ação independente/);

console.log("Model inventory binary unit and GGUF metadata sync checks passed.");
