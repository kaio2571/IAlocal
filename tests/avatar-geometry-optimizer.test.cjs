// SPDX-License-Identifier: GPL-2.0-only
"use strict";

const assert = require("node:assert/strict");

async function main() {
  const { buildMorphSafeIndex } = await import("../assets/avatar/avatar-geometry-optimizer.mjs");

  const attributes = {
    position: {
      count: 6,
      itemSize: 3,
      array: new Float32Array([
        0, 0, 0,
        1, 0, 0,
        0, 1, 0,
        0, 0, 0,
        0, 0, 0,
        0, 0, 0
      ])
    },
    normal: {
      count: 6,
      itemSize: 3,
      array: new Float32Array([
        0, 0, 1,
        0, 0, 1,
        0, 0, 1,
        0, 0, 1,
        0, 0, 1,
        0, 0, 1
      ])
    },
    uv: {
      count: 6,
      itemSize: 2,
      array: new Float32Array([
        0, 0,
        1, 0,
        0, 1,
        0, 0,
        0.5, 0,
        0, 0
      ])
    }
  };
  const morphAttributes = {
    position: Array.from({ length: 51 }, (_, targetIndex) => {
      const values = new Float32Array(18);
      if (targetIndex === 0) {
        values.set([0, 0, 0, 0.1, 0, 0, 0, 0.2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
      }
      // The final target differs only on vertex 5. It must not be merged
      // with vertex 0 even though position, normal and UV are identical.
      if (targetIndex === 50) values[15] = 0.2;
      return { count: 6, itemSize: 3, array: values };
    })
  };
  const result = buildMorphSafeIndex(attributes, morphAttributes);
  assert.equal(result.originalVertexCount, 6);
  assert.equal(result.compactedVertexCount, 5);
  assert.equal(result.morphTargetAssignmentCount, 51);
  assert.deepEqual(result.indices, [0, 1, 2, 0, 3, 4]);
  assert.deepEqual(result.uniqueSourceIndices, [0, 1, 2, 4, 5]);

  const noMorph = buildMorphSafeIndex({
    position: {
      count: 3,
      itemSize: 3,
      array: new Float32Array([0, 0, 0, 1, 0, 0, 0, 0, 0])
    }
  });
  assert.deepEqual(noMorph.indices, [0, 1, 0]);

  assert.throws(() => buildMorphSafeIndex({
    position: { count: 2, itemSize: 3, array: new Float32Array(6) },
    normal: { count: 1, itemSize: 3, array: new Float32Array(3) }
  }), /avatar_geometry_attribute_count_mismatch/);

  assert.throws(() => buildMorphSafeIndex({
    position: { count: 1, itemSize: 3, array: new Float32Array([NaN, 0, 0]) }
  }), /avatar_geometry_attribute_non_finite/);

  assert.throws(() => buildMorphSafeIndex({
    position: { count: 1, itemSize: 3, array: new Float32Array([0, 0, 0]) }
  }, {
    position: [{
      count: 1,
      itemSize: 3,
      array: new Float32Array([Infinity, 0, 0])
    }]
  }), /avatar_geometry_morph_non_finite/);

  console.log("Morph-safe FBX vertex indexing tests passed.");
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
