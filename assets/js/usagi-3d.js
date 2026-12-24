import {
  ACESFilmicToneMapping,
  AmbientLight,
  AnimationMixer,
  CanvasTexture,
  CircleGeometry,
  Clock,
  DirectionalLight,
  Euler,
  GLTFLoader,
  HemisphereLight,
  LoopOnce,
  LoopRepeat,
  MathUtils,
  Mesh,
  MeshBasicMaterial,
  PerspectiveCamera,
  Quaternion,
  SRGBColorSpace,
  Scene,
  WebGLRenderer,
} from '../vendor/three-usagi.min.js';

const MODEL_URL = 'assets/models/usagi-web.glb';

// Curated click reactions (all embedded in usagi-web.glb)
const REACTIONS = [
  { clip: 'Yaha_Jump', label: 'Yaha!', duration: 1.4 },
  { clip: 'Ura_Shout', label: 'Ura!', duration: 1.5 },
  { clip: 'Arm_Roll', label: 'Roll~', duration: 1.6 },
  { clip: 'Spin_Shiver', label: 'Spin!', duration: 1.1 },
  { clip: 'Taunt_Mimic', label: 'Hehe', duration: 2.0 },
  { clip: 'Unana_Yaha_Dance', label: 'Unana♪', duration: 3.6 },
  { clip: 'Eat_BigBite', label: 'Nom!', duration: 2.0 },
  { clip: 'Kick_Roundhouse', label: 'Hiya!', duration: 1.3 },
];

function createContactShadow() {
  const size = 128;
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(size / 2, size / 2, 4, size / 2, size / 2, size / 2);
  g.addColorStop(0, 'rgba(21, 44, 37, 0.24)');
  g.addColorStop(0.55, 'rgba(21, 44, 37, 0.10)');
  g.addColorStop(1, 'rgba(21, 44, 37, 0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);

  const tex = new CanvasTexture(c);
  const mesh = new Mesh(
    new CircleGeometry(0.32, 32),
    new MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false })
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = 0.002;
  return mesh;
}

function initCreditPopover(card) {
  const btn = card.querySelector('.usagi-credit-btn');
  const pop = card.querySelector('.usagi-credit');
  const closeBtn = card.querySelector('.usagi-credit-close');
  if (!btn || !pop) return;

  const setOpen = (open) => {
    pop.hidden = !open;
    btn.setAttribute('aria-expanded', String(open));
  };

  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    setOpen(pop.hidden);
  });
  if (closeBtn) {
    closeBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      setOpen(false);
    });
  }
  document.addEventListener('click', (e) => {
    if (!pop.hidden && !card.contains(e.target)) setOpen(false);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !pop.hidden) setOpen(false);
  });
}

function initUsagiCompanion() {
  const card = document.querySelector('.usagi-card');
  const stage = card?.querySelector('.usagi-stage');
  const canvas = card?.querySelector('.usagi-canvas');
  const badge = card?.querySelector('.usagi-badge');
  if (!card || !stage || !canvas) return;

  initCreditPopover(card);

  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reducedMotion) {
    card.classList.add('is-fallback');
    return;
  }

  let renderer;
  try {
    renderer = new WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: 'low-power',
    });
  } catch {
    card.classList.add('is-fallback');
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.setClearColor(0x000000, 0);

  const scene = new Scene();
  const camera = new PerspectiveCamera(30, 1, 0.1, 20);
  camera.position.set(0, 0.56, 2.38);
  camera.lookAt(0, 0.51, 0);

  // Soft studio lighting harmonized with the botanical-editorial palette
  scene.add(new AmbientLight(0xffffff, 0.62));
  scene.add(new HemisphereLight(0xfafdf8, 0xd8e6d6, 0.85));

  const keyLight = new DirectionalLight(0xfffaf2, 1.35);
  keyLight.position.set(1.6, 2.6, 2.4);
  scene.add(keyLight);

  const fillLight = new DirectionalLight(0xcfe0e8, 0.55);
  fillLight.position.set(-2.0, 1.2, 1.4);
  scene.add(fillLight);

  const rimLight = new DirectionalLight(0xf3dbe4, 0.52);
  rimLight.position.set(0.4, 2.0, -2.2);
  scene.add(rimLight);

  const shadow = createContactShadow();
  scene.add(shadow);

  let mixer = null;
  let rootModel = null;
  const actions = new Map();
  let activeAction = null;
  let idleAction = null;
  let isPlayingOneShot = false;
  let reactionIndex = 0;
  let badgeTimer = 0;
  let oneShotEndTimer = 0;

  const bones = {
    root: null,
    spine: null,
    head: null,
    earsL: [],
    earsR: [],
  };

  // Pointer tracking & damped animation state
  const pointer = {
    nx: 0,
    ny: 0,
    active: false,
    lastMoveAt: 0,
    hoveringCard: false,
  };
  const smooth = {
    yaw: 0,
    pitch: 0,
    yawVel: 0,
    pitchVel: 0,
    lookWeight: 0,
    earVel: 0,
  };

  // Detect quick left-right wiggle right over the card as a playful easter egg
  const wiggle = {
    lastX: 0,
    lastDir: 0,
    flips: 0,
    windowStart: 0,
    cooldownUntil: 0,
  };

  const tmpEuler = new Euler(0, 0, 0, 'YXZ');
  const tmpQuat = new Quaternion();
  const spineQuat = new Quaternion();
  const earQuat = new Quaternion();

  const syncSize = () => {
    const rect = stage.getBoundingClientRect();
    const w = Math.max(1, Math.round(rect.width));
    const h = Math.max(1, Math.round(rect.height));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  syncSize();

  if (window.ResizeObserver) {
    new ResizeObserver(syncSize).observe(stage);
  } else {
    window.addEventListener('resize', syncSize);
  }

  const showBadge = (text, ms = 1350) => {
    if (!badge) return;
    badge.textContent = text;
    badge.classList.add('is-visible');
    window.clearTimeout(badgeTimer);
    badgeTimer = window.setTimeout(() => badge.classList.remove('is-visible'), ms);
  };

  const returnToIdle = (fade = 0.22) => {
    window.clearTimeout(oneShotEndTimer);
    isPlayingOneShot = false;
    if (!idleAction || activeAction === idleAction) return;
    idleAction.reset().setEffectiveWeight(1).play();
    if (activeAction) activeAction.crossFadeTo(idleAction, fade, false);
    activeAction = idleAction;
  };

  const playClip = (clipName, { loop = false, fade = 0.14, label = '', duration = 0 } = {}) => {
    const next = actions.get(clipName);
    if (!next || !mixer) return false;
    window.clearTimeout(oneShotEndTimer);

    if (next === activeAction && !loop) {
      next.reset().play();
    } else {
      next.reset();
      next.setLoop(loop ? LoopRepeat : LoopOnce, loop ? Infinity : 1);
      next.clampWhenFinished = !loop;
      next.setEffectiveWeight(1).play();
      if (activeAction && activeAction !== next) {
        activeAction.crossFadeTo(next, fade, false);
      }
      activeAction = next;
    }

    isPlayingOneShot = !loop;
    if (label) showBadge(label, Math.max(950, (duration || next.getClip().duration) * 780));

    if (!loop) {
      const clipSec = duration > 0 ? Math.min(duration, next.getClip().duration) : next.getClip().duration;
      oneShotEndTimer = window.setTimeout(() => returnToIdle(0.24), Math.max(250, (clipSec - 0.18) * 1000));
    }
    return true;
  };

  const triggerNextReaction = () => {
    if (!mixer) return;
    const item = REACTIONS[reactionIndex % REACTIONS.length];
    reactionIndex += 1;
    playClip(item.clip, {
      loop: false,
      fade: 0.12,
      label: item.label,
      duration: item.duration,
    });
  };

  const updatePointerTarget = (clientX, clientY) => {
    const rect = stage.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.48;
    const dx = clientX - cx;
    const dy = clientY - cy;

    // Smooth nonlinear mapping so both nearby and far-across-page pointers feel natural
    const normX = Math.tanh(dx / Math.max(360, window.innerWidth * 0.42));
    const normY = Math.tanh(dy / Math.max(260, window.innerHeight * 0.42));
    pointer.nx = MathUtils.clamp(normX, -1, 1);
    pointer.ny = MathUtils.clamp(normY, -1, 1);
    pointer.active = true;
    pointer.lastMoveAt = performance.now();
  };

  window.addEventListener('pointermove', (e) => {
    updatePointerTarget(e.clientX, e.clientY);

    if (pointer.hoveringCard && !isPlayingOneShot) {
      const now = performance.now();
      const dx = e.clientX - wiggle.lastX;
      if (Math.abs(dx) > 10) {
        const dir = dx > 0 ? 1 : -1;
        if (now - wiggle.windowStart > 700) {
          wiggle.windowStart = now;
          wiggle.flips = 0;
        }
        if (wiggle.lastDir && dir !== wiggle.lastDir) {
          wiggle.flips += 1;
          if (wiggle.flips >= 4 && now > wiggle.cooldownUntil) {
            wiggle.flips = 0;
            wiggle.cooldownUntil = now + 3500;
            playClip('Spin_Shiver', { loop: false, fade: 0.1, label: 'Whoa!', duration: 1.05 });
          }
        }
        wiggle.lastDir = dir;
        wiggle.lastX = e.clientX;
      }
    }
  }, { passive: true });

  window.addEventListener('pointerleave', () => {
    pointer.active = false;
  }, { passive: true });

  stage.addEventListener('pointerenter', (e) => {
    pointer.hoveringCard = true;
    wiggle.lastX = e.clientX;
    wiggle.flips = 0;
  }, { passive: true });

  stage.addEventListener('pointerleave', () => {
    pointer.hoveringCard = false;
    wiggle.flips = 0;
  }, { passive: true });

  stage.addEventListener('click', (e) => {
    updatePointerTarget(e.clientX, e.clientY);
    triggerNextReaction();
  });

  stage.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      triggerNextReaction();
    }
  });

  // Visibility & intersection pausing to save CPU/battery
  let isVisible = true;
  let rafId = 0;
  const clock = new Clock();

  const shouldRender = () => isVisible && !document.hidden && Boolean(rootModel);

  const animate = () => {
    rafId = 0;
    if (!shouldRender()) return;

    const dt = Math.min(clock.getDelta(), 0.05);
    const now = performance.now();

    if (mixer) mixer.update(dt);

    // Smoothly blend pointer tracking in during Idle, out during full-body one-shots or idle timeout
    const pointerFresh = pointer.active && (now - pointer.lastMoveAt) < 4200;
    const targetWeight = !isPlayingOneShot && pointerFresh ? 0.92 : 0;
    const weightLerp = 1 - Math.exp(-dt * (targetWeight > smooth.lookWeight ? 6.5 : 2.6));
    smooth.lookWeight = MathUtils.lerp(smooth.lookWeight, targetWeight, weightLerp);

    const maxYaw = 0.64; // ~37 deg
    const maxPitch = 0.34; // ~19.5 deg
    const goalYaw = pointerFresh ? pointer.nx * maxYaw : 0;
    const goalPitch = pointerFresh ? pointer.ny * maxPitch : 0;

    // Critically damped spring tracking for organic head motion
    const stiffness = 115;
    const damping = 18;
    const prevYaw = smooth.yaw;
    smooth.yawVel += ((goalYaw - smooth.yaw) * stiffness - smooth.yawVel * damping) * dt;
    smooth.pitchVel += ((goalPitch - smooth.pitch) * stiffness - smooth.pitchVel * damping) * dt;
    smooth.yaw += smooth.yawVel * dt;
    smooth.pitch += smooth.pitchVel * dt;

    const yawSpeed = (smooth.yaw - prevYaw) / Math.max(dt, 0.001);
    smooth.earVel = MathUtils.lerp(smooth.earVel, MathUtils.clamp(-yawSpeed * 0.08, -0.28, 0.28), 1 - Math.exp(-dt * 12));

    if (smooth.lookWeight > 0.002) {
      const w = smooth.lookWeight;

      // Subtle body turn & tilt in Spine
      if (bones.spine) {
        tmpEuler.set(
          smooth.pitch * 0.24 * w,
          smooth.yaw * 0.32 * w,
          -smooth.yaw * 0.08 * w,
          'YXZ'
        );
        spineQuat.setFromEuler(tmpEuler);
        bones.spine.quaternion.multiply(spineQuat);
      }

      // Head tracks pointer cleanly (slerp over Idle's look-around so gaze stays locked on pointer)
      if (bones.head) {
        tmpEuler.set(
          smooth.pitch * 0.78,
          smooth.yaw * 0.72,
          -smooth.yaw * 0.06,
          'YXZ'
        );
        tmpQuat.setFromEuler(tmpEuler);
        bones.head.quaternion.slerp(tmpQuat, w);
      }

      // Reactive ear lag/wiggle proportional to horizontal turn speed
      if (Math.abs(smooth.earVel) > 0.001) {
        const earZ = smooth.earVel * w;
        const earX = MathUtils.clamp(smooth.pitch * 0.14 * w, -0.1, 0.1);
        bones.earsL.forEach((ear, i) => {
          tmpEuler.set(earX * (i === 0 ? 1 : 0.5), 0, earZ * (i === 0 ? 1 : 0.7), 'YXZ');
          earQuat.setFromEuler(tmpEuler);
          ear.quaternion.multiply(earQuat);
        });
        bones.earsR.forEach((ear, i) => {
          tmpEuler.set(earX * (i === 0 ? 1 : 0.5), 0, earZ * (i === 0 ? 1 : 0.7), 'YXZ');
          earQuat.setFromEuler(tmpEuler);
          ear.quaternion.multiply(earQuat);
        });
      }
    }

    // Contact shadow subtly shrinks when Usagi leaps upward
    if (bones.root) {
      const h = Math.max(0, bones.root.position.y);
      const s = MathUtils.clamp(1 - h * 0.45, 0.52, 1.05);
      shadow.scale.set(s, s, 1);
      shadow.material.opacity = MathUtils.clamp(1 - h * 0.55, 0.25, 1);
    }

    renderer.render(scene, camera);
    rafId = window.requestAnimationFrame(animate);
  };

  const ensureLoop = () => {
    if (!rafId && shouldRender()) {
      clock.getDelta();
      rafId = window.requestAnimationFrame(animate);
    }
  };

  document.addEventListener('visibilitychange', () => {
    if (shouldRender()) ensureLoop();
  });

  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver(
      (entries) => {
        isVisible = Boolean(entries[0]?.isIntersecting);
        if (isVisible) ensureLoop();
      },
      { rootMargin: '120px 0px', threshold: 0.01 }
    );
    io.observe(card);
  }

  // Defer model download slightly so main text & profile paint first
  const loadModel = () => {
    const loader = new GLTFLoader();
    loader.load(
      MODEL_URL,
      (gltf) => {
        rootModel = gltf.scene;
        rootModel.traverse((obj) => {
          if (obj.isMesh && obj.material) {
            obj.frustumCulled = false;
            if (obj.material.map) {
              obj.material.map.colorSpace = SRGBColorSpace;
              obj.material.map.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
            }
          }
          if (obj.isBone) {
            switch (obj.name) {
              case 'Root': bones.root = obj; break;
              case 'Spine': bones.spine = obj; break;
              case 'Head': bones.head = obj; break;
              case 'Ear_L_1':
              case 'Ear_L_2': bones.earsL.push(obj); break;
              case 'Ear_R_1':
              case 'Ear_R_2': bones.earsR.push(obj); break;
            }
          }
        });

        scene.add(rootModel);

        mixer = new AnimationMixer(rootModel);
        gltf.animations.forEach((clip) => {
          actions.set(clip.name, mixer.clipAction(clip));
        });

        idleAction = actions.get('Idle') || null;
        if (idleAction) idleAction.setLoop(LoopRepeat, Infinity);

        card.classList.add('is-loaded');

        // Entrance pop-in animation -> Idle
        if (actions.has('Pop_In')) {
          playClip('Pop_In', { loop: false, fade: 0.01, duration: 1.0 });
        } else if (idleAction) {
          idleAction.play();
          activeAction = idleAction;
        }

        ensureLoop();
      },
      undefined,
      () => {
        card.classList.add('is-fallback');
      }
    );
  };

  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(loadModel, { timeout: 900 });
  } else {
    window.setTimeout(loadModel, 120);
  }
}

initUsagiCompanion();
