/* SPDX-License-Identifier: GPL-2.0-only */
import * as THREE from 'three';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { buildMorphSafeIndex } from './avatar-geometry-optimizer.mjs';

const FACE_MESH_NAMES = Object.freeze([
  'head_lod0_ORIGINAL', 'eyeLeft_ORIGINAL', 'eyeRight_ORIGINAL', 'teeth_ORIGINAL'
]);
const TRANSPARENT_PIXEL = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=';
const MAX_HTML_BYTES = 100 * 1024 * 1024;
const MAX_GLB_BYTES = 80 * 1024 * 1024;

function report(onProgress, message) {
  if (typeof onProgress === 'function') onProgress(message);
}
function extractDataUrl(source, constantName, required = true) {
  const pattern = new RegExp('const\\s+' + constantName + '\\s*=\\s*[\\x27\\x22](data:image/[^\\x27\\x22]+)[\\x27\\x22]');
  const match = source.match(pattern);
  if (!match && required) throw new Error('avatar_texture_missing_' + constantName.toLowerCase());
  return match ? match[1] : null;
}
function decodeBase64(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes.buffer;
}
function loadImage(dataUrl) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('avatar_embedded_texture_decode_failed'));
    image.src = dataUrl;
  });
}
function createTexture(canvas, isColor = true) {
  const texture = new THREE.CanvasTexture(canvas);
  if (isColor) texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.generateMipmaps = true;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.magFilter = THREE.LinearFilter;
  return texture;
}
async function makeSkinMaps(source) {
  const image = await loadImage(extractDataUrl(source, 'PHOTO_SKIN_DATA'));
  const size = 1024;
  const albedoCanvas = document.createElement('canvas');
  const bumpCanvas = document.createElement('canvas');
  const roughCanvas = document.createElement('canvas');
  for (const canvas of [albedoCanvas, bumpCanvas, roughCanvas]) {
    canvas.width = size;
    canvas.height = size;
  }
  const albedoContext = albedoCanvas.getContext('2d', { willReadFrequently: true });
  const bumpContext = bumpCanvas.getContext('2d', { willReadFrequently: true });
  const roughContext = roughCanvas.getContext('2d', { willReadFrequently: true });
  albedoContext.filter = 'blur(1.6px) grayscale(1) contrast(0.78)';
  albedoContext.drawImage(image, 0, 0, size, size);
  albedoContext.filter = 'none';
  const pixels = albedoContext.getImageData(0, 0, size, size);
  const bump = bumpContext.createImageData(size, size);
  const rough = roughContext.createImageData(size, size);
  for (let index = 0; index < pixels.data.length; index += 4) {
    const luminance = (pixels.data[index] * 0.299 + pixels.data[index + 1] * 0.587 + pixels.data[index + 2] * 0.114) / 255;
    const tone = THREE.MathUtils.clamp((luminance - 0.12) / 0.76, 0, 1);
    const smooth = tone * tone * (3 - 2 * tone);
    const shadow = 1 - smooth;
    pixels.data[index] = Math.round(226 + 28 * smooth - 5 * shadow);
    pixels.data[index + 1] = Math.round(181 + 51 * smooth - 5 * shadow);
    pixels.data[index + 2] = Math.round(174 + 55 * smooth - 2 * shadow);
    pixels.data[index + 3] = 255;
    const light = pixels.data[index] * 0.299 + pixels.data[index + 1] * 0.587 + pixels.data[index + 2] * 0.114;
    const height = THREE.MathUtils.clamp(128 + (light - 128) * 0.035, 125, 131);
    bump.data[index] = bump.data[index + 1] = bump.data[index + 2] = height;
    bump.data[index + 3] = 255;
    const roughness = THREE.MathUtils.clamp(218 + Math.round((light - 128) * 0.015), 214, 222);
    rough.data[index] = rough.data[index + 1] = rough.data[index + 2] = roughness;
    rough.data[index + 3] = 255;
  }
  albedoContext.putImageData(pixels, 0, 0);
  bumpContext.putImageData(bump, 0, 0);
  roughContext.putImageData(rough, 0, 0);
  return {
    color: createTexture(albedoCanvas),
    bump: createTexture(bumpCanvas, false),
    roughness: createTexture(roughCanvas, false)
  };
}
async function makeOralMaps(source) {
  const atlasImage = await loadImage(extractDataUrl(source, 'ORAL_ATLAS_DATA'));
  const atlasCanvas = document.createElement('canvas');
  atlasCanvas.width = atlasCanvas.height = 512;
  atlasCanvas.getContext('2d').drawImage(
    atlasImage, 0, 0, atlasImage.width / 2, atlasImage.height / 2, 0, 0, 512, 512
  );
  const eyeCanvas = document.createElement('canvas');
  eyeCanvas.width = 1024;
  eyeCanvas.height = 512;
  const eyeContext = eyeCanvas.getContext('2d');
  const sclera = eyeContext.createRadialGradient(eyeCanvas.width * 0.5, eyeCanvas.height * 0.48, 12, eyeCanvas.width * 0.5, eyeCanvas.height * 0.48, eyeCanvas.height * 0.78);
  sclera.addColorStop(0, '#fffdf7');
  sclera.addColorStop(0.72, '#f1eee7');
  sclera.addColorStop(1, '#d7d9df');
  eyeContext.fillStyle = sclera;
  eyeContext.fillRect(0, 0, eyeCanvas.width, eyeCanvas.height);
  const irisCanvas = document.createElement('canvas');
  irisCanvas.width = irisCanvas.height = 512;
  const irisContext = irisCanvas.getContext('2d');
  irisContext.drawImage(atlasCanvas, 0, 0);
  const maskCanvas = document.createElement('canvas');
  maskCanvas.width = maskCanvas.height = 512;
  const maskContext = maskCanvas.getContext('2d');
  const mask = maskContext.createRadialGradient(256, 256, 238, 256, 256, 256);
  mask.addColorStop(0, 'rgba(255,255,255,1)');
  mask.addColorStop(0.965, 'rgba(255,255,255,1)');
  mask.addColorStop(1, 'rgba(255,255,255,0)');
  maskContext.fillStyle = mask;
  maskContext.fillRect(0, 0, 512, 512);
  irisContext.globalCompositeOperation = 'destination-in';
  irisContext.drawImage(maskCanvas, 0, 0);
  irisContext.globalCompositeOperation = 'source-over';
  const irisSize = 512 * 0.29;
  eyeContext.drawImage(irisCanvas, 512 - irisSize, 256 - irisSize * 0.5, irisSize * 2, irisSize);
  const dentalImage = await loadImage(extractDataUrl(source, 'DENTAL_ALBEDO_DATA'));
  const dentalCanvas = document.createElement('canvas');
  dentalCanvas.width = dentalImage.naturalWidth || dentalImage.width;
  dentalCanvas.height = dentalImage.naturalHeight || dentalImage.height;
  dentalCanvas.getContext('2d').drawImage(dentalImage, 0, 0, dentalCanvas.width, dentalCanvas.height);
  const mouthData = extractDataUrl(source, 'ORAL_SOFT_TISSUE_SKIN_DATA', false);
  let mouthTexture = null;
  if (mouthData) {
    const mouthImage = await loadImage(mouthData);
    const mouthCanvas = document.createElement('canvas');
    mouthCanvas.width = mouthImage.naturalWidth || mouthImage.width;
    mouthCanvas.height = mouthImage.naturalHeight || mouthImage.height;
    mouthCanvas.getContext('2d').drawImage(mouthImage, 0, 0, mouthCanvas.width, mouthCanvas.height);
    mouthTexture = createTexture(mouthCanvas);
  }
  const eyeTexture = createTexture(eyeCanvas);
  eyeTexture.wrapT = THREE.ClampToEdgeWrapping;
  return {
    eyes: eyeTexture,
    teeth: createTexture(dentalCanvas),
    mouth: mouthTexture
  };
}
function cloneMappedMaterial(original, name, map, roughness, options = {}) {
  const material = new THREE.MeshStandardMaterial();
  if (original) material.copy(original);
  // Source FBX maps are replaced below by the verified V9 face maps. Do not
  // carry unused roughness/metalness/normal maps into the GLB exporter.
  for (const slot of [
    'alphaMap', 'aoMap', 'displacementMap', 'emissiveMap', 'envMap',
    'lightMap', 'metalnessMap', 'normalMap', 'roughnessMap', 'specularMap'
  ]) {
    if (slot in material) material[slot] = null;
  }
  material.name = name;
  material.map = map;
  material.color.set(0xffffff);
  material.roughness = roughness;
  material.metalness = 0;
  material.side = options.side === undefined ? THREE.DoubleSide : options.side;
  material.bumpMap = options.bumpMap || null;
  if (options.bumpScale) material.bumpScale = options.bumpScale;
  material.needsUpdate = true;
  return material;
}
function applyFaceMaterials(meshes, skin, oral) {
  let skinMeshes = 0;
  let eyeMeshes = 0;
  let dentalMeshes = 0;
  for (const mesh of meshes) {
    const name = String(mesh.name || '');
    const originals = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    if (/^head_lod0_ORIGINAL$/i.test(name)) {
      const materials = originals.map(original => cloneMappedMaterial(
        original, 'IAlocal_Face_Skin', skin.color, 0.88,
        { bumpMap: skin.bump, bumpScale: 0.003 }
      ));
      mesh.material = Array.isArray(mesh.material) ? materials : materials[0];
      for (const material of materials) material.roughnessMap = skin.roughness;
      skinMeshes += 1;
    } else if (/^eye(left|right)_ORIGINAL$/i.test(name)) {
      const materials = originals.map(original => cloneMappedMaterial(
        original, 'IAlocal_Face_Eye', oral.eyes, 0.34, { side: THREE.FrontSide }
      ));
      mesh.material = Array.isArray(mesh.material) ? materials : materials[0];
      eyeMeshes += 1;
    } else if (/^teeth_ORIGINAL$/i.test(name)) {
      const materials = originals.map(original => {
        const materialName = String(original && original.name || '');
        const isGum = /^(xgum|gumm)(?:[|._ -]|$)/i.test(materialName);
        const material = cloneMappedMaterial(
          original,
          isGum ? 'IAlocal_Oral_Soft_Tissue' : 'IAlocal_Teeth',
          isGum && oral.mouth ? oral.mouth : oral.teeth,
          isGum ? 0.72 : 0.48
        );
        if (isGum) {
          material.alphaTest = 0.01;
          material.transparent = false;
          material.depthWrite = true;
        }
        return material;
      });
      mesh.material = Array.isArray(mesh.material) ? materials : materials[0];
      dentalMeshes += 1;
    }
  }
  if (skinMeshes !== 1 || eyeMeshes !== 2 || dentalMeshes !== 1) {
    throw new Error('avatar_face_material_contract_failed');
  }
}
function retainFaceMeshes(parsed) {
  const selected = [];
  parsed.traverse(node => {
    if (node.isMesh && FACE_MESH_NAMES.includes(String(node.name || ''))) selected.push(node);
  });
  const found = new Set(selected.map(mesh => mesh.name));
  const missing = FACE_MESH_NAMES.filter(name => !found.has(name));
  if (missing.length) throw new Error('avatar_face_meshes_missing:' + missing.join(','));
  const retained = new Set();
  for (const mesh of selected) {
    let parent = mesh;
    while (parent) {
      retained.add(parent);
      parent = parent.parent;
    }
  }
  const trim = parent => {
    for (const child of [...parent.children]) {
      if (!retained.has(child)) {
        parent.remove(child);
        child.traverse(node => {
          if (node.geometry) node.geometry.dispose();
          if (Array.isArray(node.material)) node.material.forEach(material => material && material.dispose());
          else if (node.material) node.material.dispose();
        });
      } else trim(child);
    }
  };
  trim(parsed);
  parsed.name = 'IAlocal_Face_Only';
  parsed.updateMatrixWorld(true);
  return selected;
}
function compactedAttribute(source, uniqueSourceIndices) {
  if (!source || !ArrayBuffer.isView(source.array)) {
    throw new Error('avatar_geometry_attribute_not_compactable');
  }
  const itemSize = source.itemSize;
  const compactArray = new source.array.constructor(uniqueSourceIndices.length * itemSize);
  for (let compactIndex = 0; compactIndex < uniqueSourceIndices.length; compactIndex += 1) {
    const sourceOffset = uniqueSourceIndices[compactIndex] * itemSize;
    compactArray.set(
      source.array.subarray(sourceOffset, sourceOffset + itemSize),
      compactIndex * itemSize
    );
  }
  const result = new source.constructor(compactArray, itemSize, source.normalized);
  result.name = source.name || '';
  if (source.usage !== undefined && typeof result.setUsage === 'function') {
    result.setUsage(source.usage);
  }
  if (source.gpuType !== undefined) result.gpuType = source.gpuType;
  return result;
}

function compactFaceGeometry(mesh) {
  const geometry = mesh.geometry;
  const position = geometry && geometry.getAttribute('position');
  if (!geometry || !position) throw new Error('avatar_face_geometry_position_missing');
  if (geometry.index) {
    return {
      before: position.count,
      after: position.count,
      assignments: Object.values(geometry.morphAttributes || {}).reduce(
        (sum, targets) => sum + targets.length, 0
      ),
      alreadyIndexed: true
    };
  }

  const morphAttributes = geometry.morphAttributes || {};
  const indexed = buildMorphSafeIndex(geometry.attributes, morphAttributes);
  for (const [name, attribute] of Object.entries(geometry.attributes)) {
    geometry.setAttribute(name, compactedAttribute(attribute, indexed.uniqueSourceIndices));
  }
  for (const [name, targets] of Object.entries(morphAttributes)) {
    geometry.morphAttributes[name] = targets.map(target =>
      compactedAttribute(target, indexed.uniqueSourceIndices)
    );
  }
  // Index count is unchanged, so FBXLoader material group ranges remain valid.
  geometry.setIndex(indexed.indices);
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();

  return {
    before: indexed.originalVertexCount,
    after: indexed.compactedVertexCount,
    assignments: indexed.morphTargetAssignmentCount,
    alreadyIndexed: false
  };
}

function exportGlb(root) {
  const exporter = new GLTFExporter();
  return new Promise((resolve, reject) => {
    exporter.parse(root, result => {
      if (!(result instanceof ArrayBuffer)) {
        reject(new Error('avatar_glb_export_not_binary'));
        return;
      }
      const blob = new Blob([result], { type: 'model/gltf-binary' });
      if (blob.size > MAX_GLB_BYTES) {
        reject(new Error('avatar_extracted_model_too_large:' + (blob.size / (1024 * 1024)).toFixed(1) + 'MiB'));
        return;
      }
      resolve(blob);
    }, reject, {
      binary: true, onlyVisible: true, maxTextureSize: 2048, trs: false
    });
  });
}
export async function extractFaceFromHtml(source, onProgress = () => {}) {
  if (typeof source !== 'string' || !source.trim()) throw new Error('avatar_html_source_empty');
  if (new Blob([source]).size > MAX_HTML_BYTES) throw new Error('avatar_html_source_too_large');
  if (!source.includes('fbx-payload')) throw new Error('avatar_source_is_not_metahuman_v9');
  const fbxMatch = source.match(/<script\b[^>]*id=['"]fbx-payload['"][^>]*>([\s\S]*?)<\/script>/i);
  if (!fbxMatch) throw new Error('avatar_embedded_fbx_missing');
  const fbxBase64 = fbxMatch[1].replace(/\s+/g, '');
  if (fbxBase64.length < 1024) throw new Error('avatar_embedded_fbx_empty');
  report(onProgress, 'Lendo a malha facial incorporada…');
  const manager = new THREE.LoadingManager();
  manager.setURLModifier(() => TRANSPARENT_PIXEL);
  const loader = new FBXLoader(manager);
  const parsed = loader.parse(decodeBase64(fbxBase64), '');
  report(onProgress, 'Retendo cabeça, olhos, dentes e Morph Targets…');
  const meshes = retainFaceMeshes(parsed);
  const channels = new Set();
  let morphMeshCount = 0;
  for (const mesh of meshes) {
    const dictionary = mesh.morphTargetDictionary || {};
    const targetNames = Object.entries(dictionary).sort((left, right) => left[1] - right[1]).map(entry => entry[0]);
    if (targetNames.length) {
      morphMeshCount += 1;
      mesh.userData.targetNames = targetNames;
    }
    for (const name of targetNames) channels.add(name);
    mesh.frustumCulled = true;
  }
  if (channels.size < 20 || morphMeshCount < 1) throw new Error('avatar_facial_morph_contract_failed');
  report(onProgress, 'Otimizando a topologia sem perder UVs ou deltas faciais…');
  const geometryStats = meshes.map(mesh => compactFaceGeometry(mesh));
  const originalVertexCount = geometryStats.reduce((sum, item) => sum + item.before, 0);
  const compactedVertexCount = geometryStats.reduce((sum, item) => sum + item.after, 0);
  const morphTargetAssignments = geometryStats.reduce((sum, item) => sum + item.assignments, 0);
  const reductionPercent = originalVertexCount
    ? Math.round((1 - compactedVertexCount / originalVertexCount) * 1000) / 10
    : 0;
  report(
    onProgress,
    'Topologia indexada: ' + originalVertexCount.toLocaleString('pt-BR') +
      ' → ' + compactedVertexCount.toLocaleString('pt-BR') +
      ' vértices · ' + morphTargetAssignments + ' atribuições Morph Target preservadas.'
  );
  report(onProgress, 'Recriando os mapas faciais originais…');
  const skin = await makeSkinMaps(source);
  const oral = await makeOralMaps(source);
  applyFaceMaterials(meshes, skin, oral);
  report(onProgress, 'Exportando o rosto como GLB independente…');
  const blob = await exportGlb(parsed);
  for (const texture of [...Object.values(skin), ...Object.values(oral)]) {
    if (texture && typeof texture.dispose === 'function') texture.dispose();
  }
  const metadata = {
    version: 1,
    source: 'MetaHuman Facial Lab V9',
    meshes: meshes.map(mesh => mesh.name),
    morphChannels: [...channels].sort(),
    morphChannelCount: channels.size,
    morphMeshCount,
    morphTargetAssignments,
    originalVertexCount,
    renderableVertexCount: compactedVertexCount,
    vertexReductionPercent: reductionPercent,
    sizeBytes: blob.size,
    exportedAt: new Date().toISOString()
  };
  return { blob, metadata };
}
