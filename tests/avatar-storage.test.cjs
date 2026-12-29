// SPDX-License-Identifier: GPL-2.0-only
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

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

function vrm0Document() {
  return {
    asset: { version: "2.0" },
    buffers: [{ byteLength: 4 }],
    nodes: [{ name: "hips" }, { name: "spine" }, { name: "head" }, { name: "face", mesh: 0 }],
    meshes: [{
      name: "Face",
      primitives: [{ attributes: { POSITION: 0 }, targets: [{ POSITION: 1 }, { POSITION: 2 }] }]
    }],
    extensionsUsed: ["VRM"],
    extensions: {
      VRM: {
        meta: { title: "VRM 0 test", author: "IAlocal test", licenseName: "Other", otherLicenseUrl: "https://example.test/license" },
        humanoid: { humanBones: [
          { bone: "hips", node: 0 }, { bone: "spine", node: 1 }, { bone: "head", node: 2 }
        ] },
        blendShapeMaster: { blendShapeGroups: [
          { name: "A", presetName: "a", binds: [{ mesh: 0, index: 0, weight: 100 }] },
          { name: "Blink", presetName: "blink", binds: [{ mesh: 0, index: 1, weight: 100 }] }
        ] }
      }
    }
  };
}

function vrm1Document() {
  return {
    asset: { version: "2.0" },
    buffers: [{ byteLength: 4 }],
    nodes: [{ name: "hips" }, { name: "spine" }, { name: "head" }, { name: "face", mesh: 0 }],
    meshes: [{
      name: "Face",
      primitives: [{ attributes: { POSITION: 0 }, targets: [{ POSITION: 1 }, { POSITION: 2 }] }]
    }],
    extensionsUsed: ["VRMC_vrm"],
    extensions: {
      VRMC_vrm: {
        specVersion: "1.0",
        meta: { name: "VRM 1 test", authors: ["IAlocal test"], licenseUrl: "https://example.test/license" },
        humanoid: { humanBones: {
          hips: { node: 0 }, spine: { node: 1 }, head: { node: 2 }
        } },
        expressions: {
          preset: { happy: { morphTargetBinds: [{ node: 3, index: 0, weight: 1 }] } },
          custom: {}
        }
      }
    }
  };
}

async function main() {
  const { isValidGlbContainer, inspectAvatarContainer, AvatarStore } = await import("../assets/avatar/avatar-store.mjs");
  const valid = makeGlb(facialDocument());
  assert.equal(await isValidGlbContainer(valid), true, "valid facial GLB should be accepted");

  const legacyVrm = makeGlb(vrm0Document());
  const modernVrm = makeGlb(vrm1Document());
  const legacyInspection = await inspectAvatarContainer(legacyVrm);
  const modernInspection = await inspectAvatarContainer(modernVrm);
  assert.equal(legacyInspection && legacyInspection.kind, "vrm", "VRM 0.0 should be recognized");
  assert.equal(legacyInspection && legacyInspection.format, "VRM 0.0", "VRM 0.0 format should be reported");
  assert.equal(legacyInspection && legacyInspection.humanoidBoneCount, 3, "VRM 0.0 humanoid bones should be counted");
  assert.equal(legacyInspection && legacyInspection.expressionCount, 2, "VRM 0.0 blend-shape presets should be counted");
  assert.equal(modernInspection && modernInspection.kind, "vrm", "VRM 1.0 should be recognized");
  assert.equal(modernInspection && modernInspection.format, "VRM 1.0", "VRM 1.0 format should be reported");
  assert.equal(await AvatarStore.isValidModel(legacyVrm), true, "VRM 0.0 should pass the import contract");
  assert.equal(await AvatarStore.isValidModel(modernVrm), true, "VRM 1.0 should pass the import contract");

  const malformedVrm = vrm0Document();
  malformedVrm.extensions.VRM.blendShapeMaster.blendShapeGroups.forEach(group => { group.binds[0].index = 9; });
  assert.equal(await inspectAvatarContainer(makeGlb(malformedVrm)), null, "VRM with an out-of-range expression bind should be rejected");

  const missingHumanoid = vrm1Document();
  delete missingHumanoid.extensions.VRMC_vrm.humanoid.humanBones.head;
  assert.equal(await inspectAvatarContainer(makeGlb(missingHumanoid)), null, "VRM missing its head bone should be rejected");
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

  // A user-selected avatar overrides the bundled model; removing it restores the default.
  const records = new Map();
  const database = {
    objectStoreNames: { contains: () => true },
    transaction() {
      const transaction = { oncomplete: null, onerror: null };
      const complete = () => queueMicrotask(() => {
        if (typeof transaction.oncomplete === "function") transaction.oncomplete();
      });
      transaction.objectStore = () => ({
        get(key) {
          const request = {};
          queueMicrotask(() => {
            request.result = records.has(key) ? records.get(key) : undefined;
            if (typeof request.onsuccess === "function") request.onsuccess();
          });
          return request;
        },
        put(value, key) {
          records.set(key, value);
          complete();
        },
        delete(key) {
          records.delete(key);
          complete();
        }
      });
      return transaction;
    }
  };
  globalThis.indexedDB = {
    open() {
      const request = {};
      queueMicrotask(() => {
        request.result = database;
        if (typeof request.onsuccess === "function") request.onsuccess();
      });
      return request;
    }
  };

  const bundledBytes = fs.readFileSync(path.join(__dirname, "../assets/avatar/avatars/Seed-san.vrm"));
  const bundledVrm = new Blob([bundledBytes], { type: "model/gltf-binary" });
  const bundledInspection = await inspectAvatarContainer(bundledVrm);
  assert.equal(bundledVrm.size, 10917800, "the bundled VRM should retain its expected original size");
  assert.equal(bundledInspection && bundledInspection.kind, "vrm", "the real bundled VRM should pass the production validator");
  assert.equal(bundledInspection && bundledInspection.format, "VRM 1.0", "the bundled avatar should remain VRM 1.0");
  assert.equal(bundledInspection && bundledInspection.title, "Avatar VRM", "the bundled VRM metadata should retain its actual fallback title");

  let bundledFetchCount = 0;
  globalThis.fetch = async url => {
    assert.match(String(url), /assets\/avatar\/avatars\/Seed-san\.vrm$/,
      "the default fetch must resolve relative to avatar-store.mjs");
    bundledFetchCount += 1;
    return { ok: true, blob: async () => bundledVrm };
  };

  // A valid previous bundled avatar must not mask the new default asset.
  records.set("bundled-avatar-v1", makeGlb(vrm1Document()));
  records.set("bundled-avatar-meta-v1", { title: "Previous bundled model", source: "bundled-default" });
  const firstModel = await AvatarStore.getModel();
  assert.equal(firstModel.size, bundledVrm.size, "the bundled VRM should be the active model when no custom model exists");
  assert.equal((await AvatarStore.getMetadata()).source, "bundled-default", "bundled metadata should identify its origin");
  assert.equal(await AvatarStore.getModelSource(), "bundled-default", "the store should report the bundled default source");
  assert.equal(bundledFetchCount, 1, "the default VRM should be fetched only once per browser cache");

  const customModel = makeGlb(vrm1Document());
  await AvatarStore.saveModel(customModel, { title: "User-selected avatar" });
  assert.equal(await AvatarStore.getModelSource(), "imported", "a user avatar should become the active model");
  assert.equal((await AvatarStore.getMetadata()).title, "User-selected avatar", "custom metadata should take precedence");
  assert.equal((await AvatarStore.getModel()).size, customModel.size, "the custom model should override the bundled default");

  await AvatarStore.removeModel();
  assert.equal(await AvatarStore.getModelSource(), "bundled-default", "removing a custom model should restore the bundled default");
  const restoredDefault = await AvatarStore.getModel();
  assert.deepEqual(
    Buffer.from(await restoredDefault.arrayBuffer()),
    Buffer.from(await bundledVrm.arrayBuffer()),
    "restoring the default should preserve the bundled model bytes"
  );
  assert.equal(bundledFetchCount, 1, "the cached default should not be fetched again after removing a custom model");

  console.log("Persistent facial GLB validation and bundled-default tests passed.");
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
