// SPDX-License-Identifier: GPL-2.0-only
"use strict";

const assert = require("node:assert/strict");

async function main() {
  const { buildMorphSafeIndex, compactMorphSafeGeometry } = await import("../assets/avatar/avatar-geometry-optimizer.mjs");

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

  class FakeAttribute {
    constructor(array, itemSize, normalized = false) {
      this.array = array;
      this.itemSize = itemSize;
      this.count = array.length / itemSize;
      this.normalized = normalized;
      this.name = "";
      this.usage = 35044;
    }
    setUsage(value) { this.usage = value; }
  }
  const fakeGeometry = {
    attributes: {
      position: new FakeAttribute(attributes.position.array.slice(), 3),
      normal: new FakeAttribute(attributes.normal.array.slice(), 3),
      uv: new FakeAttribute(attributes.uv.array.slice(), 2)
    },
    morphAttributes: {
      position: morphAttributes.position.map((target, i) => {
        const attribute = new FakeAttribute(target.array.slice(), 3);
        attribute.name = "morph_" + i;
        return attribute;
      })
    },
    groups: [{ start: 0, count: 6, materialIndex: 0 }],
    index: null,
    getAttribute(name) { return this.attributes[name]; },
    setAttribute(name, attribute) { this.attributes[name] = attribute; },
    setIndex(indices) { this.index = indices; },
    computeBoundingBox() { this.boundingBoxComputed = true; },
    computeBoundingSphere() { this.boundingSphereComputed = true; }
  };
  const geometryStats = compactMorphSafeGeometry(fakeGeometry);
  assert.deepEqual(geometryStats, {
    before: 6, after: 5, assignments: 51, alreadyIndexed: false
  });
  assert.equal(fakeGeometry.attributes.position.count, 5);
  assert.equal(fakeGeometry.attributes.uv.count, 5);
  assert.deepEqual(fakeGeometry.index, [0, 1, 2, 0, 3, 4]);
  assert.equal(fakeGeometry.morphAttributes.position.length, 51);
  assert.equal(fakeGeometry.morphAttributes.position[50].name, "morph_50");
  assert.ok(Math.abs(fakeGeometry.morphAttributes.position[50].array[12] - 0.2) < 1e-6);
  assert.deepEqual(fakeGeometry.groups, [{ start: 0, count: 6, materialIndex: 0 }]);
  assert.equal(fakeGeometry.boundingBoxComputed, true);
  assert.equal(fakeGeometry.boundingSphereComputed, true);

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
