"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const app = readAppSource();
const processor = fs.readFileSync(path.join(root, "agent", "attachment_processor.py"), "utf8");
const indexer = fs.readFileSync(path.join(root, "agent", "attachment_intelligence.py"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");

assert.match(app, /event\.phase==="deep_inspection"/, "the composer must expose indexing progress");
assert.match(app, /setCognitiveStatus\("Lendo os anexos"/, "attachment extraction must have a distinct, user-friendly status");
assert.match(app, /context\.mode==="deep_inspection"/, "the UI must distinguish Deep Inspection from Full Context");
assert.match(app, /context\.retrieved_bytes/, "the UI must show retrieved bytes separately from source bytes");
assert.match(app, /source\.coverage/, "the UI must disclose model coverage from the source metadata");
assert.match(app, /source\.index_coverage/, "the UI must distinguish full source indexing from selected model segments");
assert.match(processor, /_prepare_deep_inspection_context/, "oversized sources must route through Deep Inspection");
assert.match(processor, /attachment_stream_validation\.validate_structured_attachment/, "large JSON/CSV must pass through the streaming structural validator");
const streamValidator = fs.readFileSync(path.join(root, "agent", "attachment_stream_validation.py"), "utf8");
assert.match(streamValidator, /_verified_text_blocks/, "stream validation must verify complete-source integrity at EOF");
assert.match(streamValidator, /MAX_JSON_DEPTH/, "streaming JSON validation must enforce nesting limits");
assert.match(streamValidator, /MAX_CSV_FIELD_CHARS/, "streaming CSV validation must enforce per-field limits");
assert.match(indexer, /CREATE TABLE IF NOT EXISTS chunks/, "the index must persist chunk locators");
assert.match(indexer, /source_sha256/, "index metadata must bind to the source digest");
assert.match(indexer, /snippet_sha256/, "retrieved excerpts must expose their own integrity hash");
assert.match(indexer, /retrieval_method/, "retrieval provenance must be explicit");
assert.match(agent, /on_progress=attachment_progress/, "the Agent must stream indexing progress to the composer");

console.log("Deep Inspection UI contracts passed.");
