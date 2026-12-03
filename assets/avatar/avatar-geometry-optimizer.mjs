/* SPDX-License-Identifier: GPL-2.0-only */

/**
 * Build an index for expanded FBX triangle vertices without losing UV seams
 * or per-vertex Morph Target differences.
 *
 * Attributes and morphAttributes are maps of BufferAttribute-like objects.
 * Their backing typed arrays are read directly; no Three.js runtime is needed.
 */
export function buildMorphSafeIndex(attributes, morphAttributes = {}) {
  if (!attributes || typeof attributes !== 'object' || !attributes.position) {
    throw new Error('avatar_geometry_position_attribute_missing');
  }

  const attributeNames = Object.keys(attributes).sort();
  const morphNames = Object.keys(morphAttributes || {}).sort();
  const vertexCount = Number(attributes.position.count);
  if (!Number.isInteger(vertexCount) || vertexCount < 1) {
    throw new Error('avatar_geometry_vertex_count_invalid');
  }

  const validateAttribute = (attribute, expectedCount, errorCode) => {
    if (!attribute || !ArrayBuffer.isView(attribute.array) ||
        !Number.isInteger(attribute.itemSize) || attribute.itemSize < 1 ||
        attribute.count !== expectedCount ||
        attribute.array.length < expectedCount * attribute.itemSize) {
      throw new Error(errorCode);
    }
  };

  for (const name of attributeNames) {
    validateAttribute(attributes[name], vertexCount, 'avatar_geometry_attribute_count_mismatch:' + name);
  }

  const morphEntries = [];
  for (const name of morphNames) {
    const targets = morphAttributes[name];
    if (!Array.isArray(targets)) {
      throw new Error('avatar_geometry_morph_attribute_invalid:' + name);
    }
    for (let targetIndex = 0; targetIndex < targets.length; targetIndex += 1) {
      const attribute = targets[targetIndex];
      validateAttribute(
        attribute,
        vertexCount,
        'avatar_geometry_morph_count_mismatch:' + name + ':' + targetIndex
      );
      morphEntries.push(attribute);
    }
  }
  // Reject invalid deltas even when a vertex has no duplicate candidate.
  for (const attribute of morphEntries) {
    for (let index = 0; index < attribute.count * attribute.itemSize; index += 1) {
      if (!Number.isFinite(attribute.array[index])) {
        throw new Error('avatar_geometry_morph_non_finite');
      }
    }
  }

  const buckets = new Map();
  const uniqueSourceIndices = [];
  const indices = new Array(vertexCount);

  const baseKeyAt = vertexIndex => {
    const values = [];
    for (const name of attributeNames) {
      const attribute = attributes[name];
      const offset = vertexIndex * attribute.itemSize;
      for (let component = 0; component < attribute.itemSize; component += 1) {
        const value = attribute.array[offset + component];
        if (!Number.isFinite(value)) {
          throw new Error('avatar_geometry_attribute_non_finite:' + name);
        }
        values.push(Object.is(value, -0) ? '0' : String(value));
      }
    }
    return values.join(',');
  };

  const sameMorphValues = (leftIndex, rightIndex) => {
    for (const attribute of morphEntries) {
      const leftOffset = leftIndex * attribute.itemSize;
      const rightOffset = rightIndex * attribute.itemSize;
      for (let component = 0; component < attribute.itemSize; component += 1) {
        const left = attribute.array[leftOffset + component];
        const right = attribute.array[rightOffset + component];
        if (!Number.isFinite(left) || !Number.isFinite(right)) {
          throw new Error('avatar_geometry_morph_non_finite');
        }
        if (left !== right) return false;
      }
    }
    return true;
  };

  for (let vertexIndex = 0; vertexIndex < vertexCount; vertexIndex += 1) {
    const key = baseKeyAt(vertexIndex);
    const candidates = buckets.get(key);
    let matched = null;

    if (candidates) {
      for (const candidate of candidates) {
        if (sameMorphValues(vertexIndex, candidate.sourceIndex)) {
          matched = candidate;
          break;
        }
      }
    }

    if (matched) {
      indices[vertexIndex] = matched.compactIndex;
      continue;
    }

    const compactIndex = uniqueSourceIndices.length;
    uniqueSourceIndices.push(vertexIndex);
    indices[vertexIndex] = compactIndex;

    const candidate = { sourceIndex: vertexIndex, compactIndex };
    if (candidates) candidates.push(candidate);
    else buckets.set(key, [candidate]);
  }

  return {
    indices,
    uniqueSourceIndices,
    originalVertexCount: vertexCount,
    compactedVertexCount: uniqueSourceIndices.length,
    morphTargetAssignmentCount: morphEntries.length
  };
}
