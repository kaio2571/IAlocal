// SPDX-License-Identifier: GPL-2.0-only
"use strict";

const assert = require("node:assert/strict");

function makeGlb(document) {
  const json = Buffer.from(JSON.stringify(document), "utf8");
  const padding = (4 - (json.length % 4)) % 4;
  const jsonChunk = Buffer.concat([json, Buffer.alloc(padding, 0x20)]);
  const binaryChunk = Buffer.alloc(4);
  const totalLength = 12 + 8 + jsonChunk.length + 8 + binaryChunk.length;
  const bytes = Buffer.alloc(totalLength);
  bytes.writeUInt32LE(0x46546c67, 0);
  bytes.writeUInt32LE(2, 4);
  bytes.writeUInt32LE(totalLength, 8);
  bytes.writeUInt32LE(jsonChunk.length, 12);
  bytes.writeUInt32LE(0x4e4f534a, 16);
  jsonChunk.copy(bytes, 20);
  const binaryHeader = 20 + jsonChunk.length;
  bytes.writeUInt32LE(binaryChunk.length, binaryHeader);
  bytes.writeUInt32LE(0x004e4942, binaryHeader + 4);
  binaryChunk.copy(bytes, binaryHeader + 8);
  return new Blob([bytes], { type: "model/gltf-binary" });
}

function facialDocument() {
  return {
    asset: { version: "2.0" },
    buffers: [{ byteLength: 4 }],
    nodes: [{ mesh: 0 }],
    meshes: ["head_lod0_ORIGINAL", "eyeLeft_ORIGINAL", "eyeRight_ORIGINAL", "teeth_ORIGINAL"].map(name => ({
      name,
      primitives: [{ attributes: { POSITION: 0 }, targets: [{ POSITION: 1 }] }]
    }))
  };
}

async function main() {
  const { isValidGlbContainer } = await import("../assets/avatar/avatar-store.mjs");
  const valid = makeGlb(facialDocument());
  assert.equal(await isValidGlbContainer(valid), true, "valid facial GLB should be accepted");
  assert.equal(await isValidGlbContainer(null), false, "missing model should fail closed");
  assert.equal(await isValidGlbContainer(valid.slice(0, valid.size - 1)), false, "truncated GLB should be rejected");

  const renamedFace = facialDocument();
  renamedFace.meshes[3].name = "unrelated_mesh";
  assert.equal(await isValidGlbContainer(makeGlb(renamedFace)), false, "unrelated four-mesh model should be rejected");

  // Three.js GLTFExporter stores names on nodes, with node.mesh indices;
  // mesh.name is optional and is omitted by its exporter implementation.
  const threeExporterDocument = {
    ...facialDocument(),
    meshes: facialDocument().meshes.map(({ primitives }) => ({ primitives })),
    nodes: ["head_lod0_ORIGINAL", "eyeLeft_ORIGINAL", "eyeRight_ORIGINAL", "teeth_ORIGINAL"]
      .map((name, mesh) => ({ name, mesh }))
  };
  assert.equal(
    await isValidGlbContainer(makeGlb(threeExporterDocument)),
    true,
    "Three.js GLTFExporter node.name -> node.mesh GLB should be accepted"
  );

  const renamedExporterNode = structuredClone(threeExporterDocument);
  renamedExporterNode.nodes[3].name = "unrelated_mesh";
  assert.equal(
    await isValidGlbContainer(makeGlb(renamedExporterNode)),
    false,
    "GLB missing the original teeth node name should be rejected"
  );

  const duplicatedExporterNode = structuredClone(threeExporterDocument);
  duplicatedExporterNode.nodes[3].name = "head_lod0_ORIGINAL";
  assert.equal(
    await isValidGlbContainer(makeGlb(duplicatedExporterNode)),
    false,
    "duplicate face node names must be rejected"
  );

  const wrongVersion = facialDocument();
  wrongVersion.asset.version = "1.0";
  assert.equal(await isValidGlbContainer(makeGlb(wrongVersion)), false, "non-GLB 2.0 model should be rejected");

  const noMorphTargets = facialDocument();
  noMorphTargets.meshes.forEach(mesh => { delete mesh.primitives[0].targets; });
  assert.equal(await isValidGlbContainer(makeGlb(noMorphTargets)), false, "model without facial morph targets should be rejected");

  const invalidMagic = Buffer.from(await valid.arrayBuffer());
  invalidMagic.writeUInt32LE(0, 0);
  assert.equal(await isValidGlbContainer(new Blob([invalidMagic])), false, "invalid GLB signature should be rejected");

  console.log("Persistent facial GLB validation tests passed.");
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
