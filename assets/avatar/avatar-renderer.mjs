/* SPDX-License-Identifier: GPL-2.0-only */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';
import { normalizeOpenAniFace, normalizeOpenAniRotations, mapOpenAniFaceToVrm } from './avatar-live-motion.mjs?v=0.1.0';

const MORPH_NAME = value => String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');

export class AvatarRenderer {
  constructor(canvas, options = {}) {
    if (!(canvas instanceof HTMLCanvasElement)) throw new Error('avatar_canvas_required');
    this.canvas = canvas;
    this.fpsLimit = this.clamp(Number(options.fpsLimit) || 30, 15, 60);
    this.visible = true;
    this.loaded = false;
    this.raf = 0;
    this.lastFrame = 0;
    this.lastTime = 0;
    this.pose = new Map();
    this.liveBonePose = new Map();
    this.liveFacePose = new Map();
    this.gazeKeys = [];
    this.morphMeshes = [];
    this.availableMorphChannels = new Set();
    this.root = null;
    this.vrm = null;
    this.forwardSign = 1;
    this.vrmExpressionNames = new Map();
    this.vrmGaze = { x: 0, y: 0 };
    this.vrmaRuntimePromise = null;
    this.vrmaPluginRegistered = false;
    this.animationMixer = null;
    this.animationRoot = null;
    this.activeAnimationAction = null;
    this.onAnimationFinished = null;
    this.nextBlinkAt = 0;
    this.blinkStartedAt = 0;
    this.zoom = 1;
    this.scene = new THREE.Scene();
    this.scene.background = null;
    this.camera = new THREE.PerspectiveCamera(34, 1, 0.001, 1000);
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: 'low-power',
      preserveDrawingBuffer: false
    });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.1));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.1;
    this.scene.add(new THREE.HemisphereLight(0xc8dcff, 0x302438, 2.0));
    const key = new THREE.DirectionalLight(0xffe3cf, 3.0);
    key.position.set(2, 3, 4);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0x83baff, 1.4);
    fill.position.set(-3, 1, -2);
    this.scene.add(fill);
    const rim = new THREE.DirectionalLight(0xffffff, 1.8);
    rim.position.set(0, 2, -4);
    this.scene.add(rim);
    this.loader = new GLTFLoader();
    this.loader.register(parser => new VRMLoaderPlugin(parser));
    this.resizeObserver = typeof ResizeObserver === 'function'
      ? new ResizeObserver(() => this.resize()) : null;
    if (this.resizeObserver) this.resizeObserver.observe(canvas);
    else window.addEventListener('resize', this.boundResize = () => this.resize(), { passive: true });
    canvas.addEventListener('webglcontextlost', event => {
      event.preventDefault();
      if (this.onStatus) this.onStatus('Contexto WebGL perdido; aguardando restauração.');
    });
    canvas.addEventListener('webglcontextrestored', () => {
      if (this.onStatus) this.onStatus('Contexto WebGL restaurado.');
    });
    this.resize();
  }

  clamp(value, min, max) {
    return Math.min(max, Math.max(min, Number.isFinite(value) ? value : 0));
  }

  async load(blob) {
    if (!(blob instanceof Blob) || blob.size < 1024) throw new Error('avatar_model_missing');
    const buffer = await blob.arrayBuffer();
    const gltf = await new Promise((resolve, reject) => this.loader.parse(buffer, '', resolve, reject));
    const nextVrm = gltf.userData && gltf.userData.vrm ? gltf.userData.vrm : null;
    const nextRoot = nextVrm ? nextVrm.scene : gltf.scene;
    if (!nextRoot) throw new Error('avatar_glb_scene_missing');
    this.clearLivePose();
    this.clearAnimation();
    this.disposeObject(this.root);
    if (this.root) this.scene.remove(this.root);
    this.root = nextRoot;
    this.vrm = nextVrm;
    // VRM 0.0 characters face -Z; VRM 1.0 and facial GLBs use +Z.
    this.forwardSign = nextVrm && nextVrm.meta && String(nextVrm.meta.metaVersion) === '0' ? -1 : 1;
    this.vrmExpressionNames.clear();
    this.scene.add(this.root);
    this.morphMeshes = [];
    this.availableMorphChannels.clear();
    this.pose.clear();
    this.gazeKeys = [];
    this.root.traverse(node => {
      if (!node.isMesh) return;
      node.frustumCulled = true;
      const dictionary = node.morphTargetDictionary || {};
      const influences = node.morphTargetInfluences || [];
      const channels = Object.entries(dictionary)
        .filter(entry => Number.isInteger(entry[1]) && entry[1] >= 0 && entry[1] < influences.length)
        .map(entry => ({ name: MORPH_NAME(entry[0]), index: entry[1] }));
      if (channels.length) {
        this.morphMeshes.push({ node, channels });
        for (const channel of channels) this.availableMorphChannels.add(channel.name);
      }
    });
    if (this.vrm && this.vrm.expressionManager) {
      const expressionMap = this.vrm.expressionManager.expressionMap || {};
      for (const name of Object.keys(expressionMap)) this.vrmExpressionNames.set(MORPH_NAME(name), name);
      this.registerVrmSemanticChannels();
    }
    if (!this.morphMeshes.length && !this.vrmExpressionNames.size) {
      throw new Error('avatar_glb_has_no_morph_targets_or_vrm_expressions');
    }
    const bounds = new THREE.Box3().setFromObject(this.root);
    const center = bounds.getCenter(new THREE.Vector3());
    const size = bounds.getSize(new THREE.Vector3());
    this.center = center;
    this.baseDistance = Math.max(size.x, size.y, size.z) * 2.8;
    this.camera.near = Math.max(this.baseDistance / 1000, 0.001);
    this.camera.far = this.baseDistance * 100;
    this.updateCameraDistance();
    this.loaded = true;
    this.nextBlinkAt = (typeof performance !== 'undefined' ? performance.now() : Date.now()) + 3300;
    this.resize();
    this.start();
    this.renderOnce();
    return {
      morphChannelCount: this.morphMeshes.reduce((sum, item) => sum + item.channels.length, 0),
      morphMeshCount: this.morphMeshes.length,
      vrm: Boolean(this.vrm),
      expressionCount: this.vrmExpressionNames.size,
      format: this.vrm ? 'VRM' : 'GLB facial'
    };
  }

  async ensureVrmaRuntime() {
    if (!this.vrmaRuntimePromise) {
      this.vrmaRuntimePromise = import('@pixiv/three-vrm-animation').then(module => {
        if (!this.vrmaPluginRegistered) {
          this.loader.register(parser => new module.VRMAnimationLoaderPlugin(parser));
          this.vrmaPluginRegistered = true;
        }
        return module;
      }).catch(error => {
        this.vrmaRuntimePromise = null;
        throw error;
      });
    }
    return this.vrmaRuntimePromise;
  }

  async loadAnimation(blob) {
    if (!this.loaded || !this.vrm) throw new Error('avatar_vrma_requires_humanoid_vrm');
    if (!(blob instanceof Blob) || blob.size < 1024 || blob.size > 32 * 1024 * 1024) {
      throw new Error('avatar_vrma_file_invalid');
    }
    const runtime = await this.ensureVrmaRuntime();
    const buffer = await blob.arrayBuffer();
    const gltf = await new Promise((resolve, reject) => this.loader.parse(buffer, '', resolve, reject));
    const vrmAnimation = gltf.userData && Array.isArray(gltf.userData.vrmAnimations)
      ? gltf.userData.vrmAnimations[0] : null;
    if (!vrmAnimation) {
      this.disposeObject(gltf.scene);
      throw new Error('avatar_vrma_extension_missing');
    }
    if (this.vrm.lookAt && !this.vrm.scene.getObjectByName('lookAtQuaternionProxy')) {
      const proxy = new runtime.VRMLookAtQuaternionProxy(this.vrm.lookAt);
      proxy.name = 'lookAtQuaternionProxy';
      this.vrm.scene.add(proxy);
    }
    const clip = runtime.createVRMAnimationClip(vrmAnimation, this.vrm);
    this.disposeObject(gltf.scene);
    if (!clip || !Array.isArray(clip.tracks) || clip.tracks.length === 0 ||
        !Number.isFinite(clip.duration) || clip.duration <= 0) {
      throw new Error('avatar_vrma_has_no_retargetable_humanoid_tracks');
    }
    return { clip, duration: clip.duration, trackCount: clip.tracks.length };
  }

  playAnimation(clip, options = {}) {
    if (!this.loaded || !this.vrm || !(clip instanceof THREE.AnimationClip)) {
      throw new Error('avatar_vrma_clip_or_model_invalid');
    }
    if (!this.animationMixer || this.animationRoot !== this.root) {
      this.clearAnimation();
      this.animationMixer = new THREE.AnimationMixer(this.root);
      this.animationRoot = this.root;
      this.animationMixer.addEventListener('finished', event => {
        if (event.action === this.activeAnimationAction) {
          this.activeAnimationAction = null;
          if (typeof this.onAnimationFinished === 'function') this.onAnimationFinished(event.action);
        }
      });
    }

    const loop = options.loop === true;
    const fadeSeconds = this.clamp(Number(options.fadeSeconds ?? 0.18), 0, 1.2);
    const previous = this.activeAnimationAction;
    const action = this.animationMixer.clipAction(clip);
    action.reset();
    action.enabled = true;
    action.setLoop(loop ? THREE.LoopRepeat : THREE.LoopOnce, loop ? Infinity : 1);
    action.clampWhenFinished = !loop;

    if (previous && previous !== action) {
      action.crossFadeFrom(previous, fadeSeconds, false).play();
    } else {
      this.animationMixer.stopAllAction();
      action.reset().fadeIn(fadeSeconds).play();
    }
    this.activeAnimationAction = action;
    this.start();
    this.renderOnce();
    return { duration: clip.duration, trackCount: clip.tracks.length, loop };
  }

  stopAnimation() {
    if (this.animationMixer) this.animationMixer.stopAllAction();
    this.activeAnimationAction = null;
    if (this.loaded) {
      this.applyPose(0);
      this.renderOnce();
    }
  }

  clearAnimation() {
    if (this.animationMixer) {
      this.animationMixer.stopAllAction();
      if (this.animationRoot) this.animationMixer.uncacheRoot(this.animationRoot);
    }
    this.animationMixer = null;
    this.animationRoot = null;
    this.activeAnimationAction = null;
  }

  get hasLiveBodyPose() {
    return this.liveBonePose.size > 0;
  }

  get hasLivePose() {
    return this.hasLiveBodyPose || this.liveFacePose.size > 0;
  }

  setLivePose(input = {}) {
    if (!this.loaded || !this.vrm || !this.vrm.humanoid ||
        typeof this.vrm.humanoid.getNormalizedBoneNode !== 'function') {
      return { active: false, reason: 'avatar_humanoid_unavailable', boneCount: 0, faceCount: 0 };
    }
    const humanoid = this.vrm.humanoid;
    const previousBoneCount = this.liveBonePose.size;
    const rotations = normalizeOpenAniRotations(
      input && input.rotations,
      name => Boolean(humanoid.getNormalizedBoneNode(name))
    );
    const face = normalizeOpenAniFace(input && input.face);

    if (rotations.size && this.animationMixer) this.clearAnimation();
    this.liveBonePose = rotations;
    this.liveFacePose = new Map(Object.entries(face));
    if (rotations.size) this.applyLiveBonePose();
    else if (previousBoneCount) humanoid.resetNormalizedPose();
    this.renderOnce();
    return {
      active: this.hasLivePose,
      boneCount: rotations.size,
      faceCount: this.liveFacePose.size
    };
  }

  applyLiveBonePose() {
    const humanoid = this.vrm && this.vrm.humanoid;
    if (!humanoid || !this.liveBonePose.size) return;
    const pose = {};
    for (const [name, rotation] of this.liveBonePose) {
      pose[name] = { rotation };
    }
    // Producer rotations are local rotations relative to the normalized VRM T-pose.
    // Reset first so omitted joints cannot retain a pose from an earlier sample.
    humanoid.resetNormalizedPose();
    humanoid.setNormalizedPose(pose);
  }

  clearLivePose() {
    const hadPose = this.hasLivePose;
    if (this.vrm && this.vrm.humanoid && this.liveBonePose.size &&
        typeof this.vrm.humanoid.resetNormalizedPose === 'function') {
      this.vrm.humanoid.resetNormalizedPose();
    }
    this.liveBonePose.clear();
    this.liveFacePose.clear();
    if (hadPose && this.loaded) this.renderOnce();
    return hadPose;
  }

  registerVrmSemanticChannels() {
    const has = name => this.vrmExpressionNames.has(MORPH_NAME(name));
    const add = (...names) => names.forEach(name => this.availableMorphChannels.add(MORPH_NAME(name)));

    if (has('happy')) add('mouthSmileLeft', 'mouthSmileRight', 'cheekSquintLeft', 'cheekSquintRight');
    if (has('angry')) add('browDownLeft', 'browDownRight', 'noseSneerLeft', 'noseSneerRight', 'mouthPressLeft', 'mouthPressRight');
    if (has('sad')) add('mouthFrownLeft', 'mouthFrownRight');
    if (has('surprised')) add('browInnerUp', 'eyeWideLeft', 'eyeWideRight');
    if (has('relaxed')) add('browOuterUpLeft', 'browOuterUpRight');
    if (has('aa')) add('jawOpen');
    if (has('ou')) add('mouthFunnel');
  }

  setVrmExpression(name, value) {
    if (!this.vrm || !this.vrm.expressionManager) return;
    const actualName = this.vrmExpressionNames.get(MORPH_NAME(name));
    if (actualName) this.vrm.expressionManager.setValue(actualName, this.clamp(value, 0, 1));
  }

  applyVrmPose(timestamp) {
    if (!this.vrm || !this.vrm.expressionManager) return;
    const value = (...names) => Math.max(0, ...names.map(name => Number(this.pose.get(MORPH_NAME(name))) || 0));
    const live = mapOpenAniFaceToVrm(Object.fromEntries(this.liveFacePose));
    const smile = value('mouthSmileLeft', 'mouthSmileRight', 'cheekSquintLeft', 'cheekSquintRight');
    const anger = value('browDownLeft', 'browDownRight', 'noseSneerLeft', 'noseSneerRight', 'mouthPressLeft', 'mouthPressRight');
    const sadness = value('mouthFrownLeft', 'mouthFrownRight');
    const surprise = value('browInnerUp', 'eyeWideLeft', 'eyeWideRight');
    const relaxed = value('browOuterUpLeft', 'browOuterUpRight');
    const jaw = value('jawOpen');
    const funnel = value('mouthFunnel');

    this.setVrmExpression('happy', Math.max(smile, live.happy || 0));
    this.setVrmExpression('angry', Math.max(anger, live.angry || 0));
    this.setVrmExpression('sad', Math.max(sadness, live.sad || 0));
    this.setVrmExpression('surprised', Math.max(surprise, live.surprised || 0));
    this.setVrmExpression('relaxed', relaxed);
    for (const name of ['aa', 'ih', 'ou', 'ee', 'oh']) {
      const fallback = name === 'aa' ? jaw : name === 'ou' ? funnel : 0;
      this.setVrmExpression(name, Math.max(fallback, live[name] || 0));
    }
    this.setVrmExpression('blinkLeft', live.blinkLeft || 0);
    this.setVrmExpression('blinkRight', live.blinkRight || 0);

    if (this.vrmExpressionNames.has('blink')) {
      if (timestamp >= this.nextBlinkAt) {
        this.blinkStartedAt = timestamp;
        this.nextBlinkAt = timestamp + 2850 + (Math.sin(timestamp / 1370) + 1) * 1050;
      }
      const elapsed = timestamp - this.blinkStartedAt;
      const blink = this.blinkStartedAt > 0 && elapsed >= 0 && elapsed < 180
        ? Math.sin(Math.PI * elapsed / 180)
        : 0;
      this.setVrmExpression('blink', Math.max(blink, live.blink || 0));
    }
  }

  applyVrmGaze() {
    if (!this.vrm || !this.vrm.lookAt || typeof this.vrm.lookAt.lookAt !== 'function') return;
    const target = new THREE.Vector3(
      this.camera.position.x + this.vrmGaze.x * this.baseDistance * 0.48,
      this.camera.position.y + this.vrmGaze.y * this.baseDistance * 0.38,
      this.camera.position.z
    );
    this.vrm.lookAt.lookAt(target);
  }

  disposeObject(object) {
    if (!object) return;
    const geometries = new Set();
    const materials = new Set();
    const textures = new Set();
    object.traverse(node => {
      if (node.geometry) geometries.add(node.geometry);
      const list = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of list) {
        if (!material || materials.has(material)) continue;
        materials.add(material);
        for (const value of Object.values(material)) {
          if (value && value.isTexture) textures.add(value);
        }
      }
    });
    for (const geometry of geometries) geometry.dispose();
    for (const material of materials) material.dispose();
    for (const texture of textures) texture.dispose();
  }

  setVisible(visible) {
    this.visible = Boolean(visible);
    if (this.visible) this.start();
    else if (this.raf) {
      cancelAnimationFrame(this.raf);
      this.raf = 0;
    }
  }

  setFrameRate(value) {
    this.fpsLimit = this.clamp(Number(value), 15, 60);
  }

  setZoom(value) {
    this.zoom = this.clamp(Number(value), 0.65, 1.8);
    this.updateCameraDistance();
  }

  updateCameraDistance() {
    if (!this.center || !this.baseDistance) return;
    this.camera.position.set(
      this.center.x,
      this.center.y + this.baseDistance * 0.015,
      this.center.z + this.forwardSign * this.baseDistance / this.zoom
    );
    this.camera.lookAt(this.center);
    this.camera.updateProjectionMatrix();
  }

  setGaze(x, y, sensitivity = 1) {
    if (this.vrm) {
      this.vrmGaze = {
        x: this.clamp(Number(x) * sensitivity, -1, 1),
        y: this.clamp(Number(y) * sensitivity, -1, 1)
      };
      return;
    }
    for (const key of this.gazeKeys) this.pose.delete(key);
    const horizontal = this.clamp(Number(x) * sensitivity, -1, 1);
    const vertical = this.clamp(Number(y) * sensitivity, -1, 1);
    const gaze = {};
    if (horizontal > 0) {
      gaze.eyeLookOutLeft = horizontal * 0.65;
      gaze.eyeLookInRight = horizontal * 0.65;
    } else {
      gaze.eyeLookInLeft = -horizontal * 0.65;
      gaze.eyeLookOutRight = -horizontal * 0.65;
    }
    if (vertical > 0) {
      gaze.eyeLookUpLeft = vertical * 0.55;
      gaze.eyeLookUpRight = vertical * 0.55;
    } else {
      gaze.eyeLookDownLeft = -vertical * 0.55;
      gaze.eyeLookDownRight = -vertical * 0.55;
    }
    this.gazeKeys = Object.keys(gaze)
      .map(MORPH_NAME)
      .filter(name => this.availableMorphChannels.has(name));
    for (const [name, value] of Object.entries(gaze)) {
      const normalized = MORPH_NAME(name);
      if (this.availableMorphChannels.has(normalized)) this.pose.set(normalized, value);
    }
  }

  setPose(pose, merge = false) {
    if (!merge) this.pose.clear();
    if (!pose || typeof pose !== 'object' || Array.isArray(pose)) return;
    for (const [name, raw] of Object.entries(pose)) {
      const normalized = MORPH_NAME(name);
      if (!this.availableMorphChannels.has(normalized)) continue;
      if (typeof raw !== 'number' || !Number.isFinite(raw)) continue;
      this.pose.set(normalized, this.clamp(raw, 0, 1));
    }
  }

  getPoseDiagnostics() {
    if (this.vrm) {
      let activeInfluenceCount = 0;
      for (const [name] of this.vrmExpressionNames) {
        const actualName = this.vrmExpressionNames.get(name);
        const weight = this.vrm.expressionManager.getValue(actualName);
        if (Number.isFinite(weight) && weight > 0.01) activeInfluenceCount += 1;
      }
      return {
        loaded: this.loaded,
        morphMeshCount: this.morphMeshes.length,
        morphChannelCount: this.morphMeshes.reduce((sum, item) => sum + item.channels.length, 0),
        requestedPoseChannelCount: this.pose.size,
        invalidPoseTargetCount: [...this.pose.keys()].filter(name => !this.availableMorphChannels.has(name)).length,
        nonFiniteInfluenceCount: 0,
        outOfRangeInfluenceCount: 0,
        poseLagCount: 0,
        activeInfluenceCount,
        vrm: true,
        expressionCount: this.vrmExpressionNames.size
      };
    }
    let nonFiniteInfluenceCount = 0;
    let outOfRangeInfluenceCount = 0;
    let poseLagCount = 0;
    let activeInfluenceCount = 0;
    for (const item of this.morphMeshes) {
      const influences = item.node.morphTargetInfluences || [];
      for (const channel of item.channels) {
        const value = influences[channel.index];
        const target = Number(this.pose.get(channel.name) || 0);
        if (!Number.isFinite(value)) nonFiniteInfluenceCount += 1;
        else {
          if (value < 0 || value > 1) outOfRangeInfluenceCount += 1;
          if (Math.abs(value) > 0.01) activeInfluenceCount += 1;
          if (Math.abs(value - target) > 0.18) poseLagCount += 1;
        }
      }
    }
    const invalidPoseTargets = [...this.pose.keys()]
      .filter(name => !this.availableMorphChannels.has(name));
    return {
      loaded: this.loaded,
      morphMeshCount: this.morphMeshes.length,
      morphChannelCount: this.availableMorphChannels.size,
      requestedPoseChannelCount: this.pose.size,
      invalidPoseTargetCount: invalidPoseTargets.length,
      nonFiniteInfluenceCount,
      outOfRangeInfluenceCount,
      poseLagCount,
      activeInfluenceCount
    };
  }

  clearPose() {
    this.pose.clear();
    this.gazeKeys = [];
  }

  applyPose(delta) {
    if (!this.loaded) return;
    if (this.animationMixer) this.animationMixer.update(Math.max(0, Number(delta) || 0));
    if (this.vrm) {
      if (this.liveBonePose.size) this.applyLiveBonePose();
      const now = typeof performance !== 'undefined' ? performance.now() : Date.now();
      this.applyVrmPose(now);
      this.applyVrmGaze();
      this.vrm.update(delta);
      return;
    }
    const smoothing = 1 - Math.exp(-Math.min(delta, 0.08) * 14);
    for (const item of this.morphMeshes) {
      for (const channel of item.channels) {
        const target = this.pose.get(channel.name) || 0;
        const current = item.node.morphTargetInfluences[channel.index] || 0;
        item.node.morphTargetInfluences[channel.index] = THREE.MathUtils.lerp(current, target, smoothing);
      }
    }
  }

  resize() {
    const width = Math.max(1, this.canvas.clientWidth || this.canvas.width || 1);
    const height = Math.max(1, this.canvas.clientHeight || this.canvas.height || 1);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.1));
    this.renderer.setSize(width, height, false);
    this.renderOnce();
  }

  clearModel() {
    this.clearLivePose();
    this.clearAnimation();
    this.disposeObject(this.root);
    if (this.root) this.scene.remove(this.root);
    this.root = null;
    this.vrm = null;
    this.forwardSign = 1;
    this.vrmExpressionNames.clear();
    this.morphMeshes = [];
    this.availableMorphChannels.clear();
    this.pose.clear();
    this.gazeKeys = [];
    this.loaded = false;
    this.renderer.clear(true, true, true);
  }

  renderOnce() {
    if (this.loaded && this.visible) this.renderer.render(this.scene, this.camera);
  }

  start() {
    if (this.raf || !this.visible || !this.loaded) return;
    const frame = timestamp => {
      this.raf = requestAnimationFrame(frame);
      if (!this.visible || document.hidden || !this.loaded) return;
      const interval = 1000 / this.fpsLimit;
      if (timestamp - this.lastFrame < interval) return;
      const delta = this.lastTime ? (timestamp - this.lastTime) / 1000 : 1 / this.fpsLimit;
      this.lastFrame = timestamp;
      this.lastTime = timestamp;
      this.applyPose(delta);
      this.renderer.render(this.scene, this.camera);
    };
    this.raf = requestAnimationFrame(frame);
  }

  destroy() {
    this.setVisible(false);
    this.clearAnimation();
    this.resizeObserver && this.resizeObserver.disconnect();
    if (this.boundResize) window.removeEventListener('resize', this.boundResize);
    this.disposeObject(this.root);
    if (this.root) this.scene.remove(this.root);
    this.root = null;
    this.vrm = null;
    this.forwardSign = 1;
    this.vrmExpressionNames.clear();
    this.morphMeshes = [];
    this.availableMorphChannels.clear();
    this.pose.clear();
    this.renderer.dispose();
  }
}
