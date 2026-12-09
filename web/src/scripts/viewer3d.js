// The 3D view: the glTF model written by the same build, with its animation
// driven by the page clock so plate and model stay in step. Loaded on demand.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

export async function startViewer(host, modelUrl, clock) {
  const gltf = await new GLTFLoader().loadAsync(modelUrl);
  host.textContent = "";
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.add(gltf.scene);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(0.4, 0.8, 1);
  scene.add(sun);

  const box = new THREE.Box3().setFromObject(gltf.scene);
  const centre = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3()).length() || 1;
  const camera = new THREE.PerspectiveCamera(32, 1, size / 100, size * 20);
  camera.position.copy(centre).add(new THREE.Vector3(0.35, -0.55, 1).normalize().multiplyScalar(size * 1.5));
  camera.up.set(0, 1, 0);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(centre);
  controls.update();

  const mixer = new THREE.AnimationMixer(gltf.scene);
  const actions = gltf.animations.map((clip) => {
    const action = mixer.clipAction(clip);
    action.play();
    return action;
  });
  const duration = Math.max(0.001, ...gltf.animations.map((c) => c.duration));

  const state = { active: true };
  const fit = () => {
    const w = host.clientWidth || 300;
    renderer.setSize(w, w, false);
    renderer.domElement.style.width = "100%";
    renderer.domElement.style.height = "100%";
  };
  new ResizeObserver(fit).observe(host);
  fit();
  const draw = () => {
    if (!state.active) return;
    for (const action of actions) action.time = clock.phase * duration;
    mixer.update(0);
    renderer.render(scene, camera);
  };
  controls.addEventListener("change", draw);
  clock.onTick(draw);
  draw();
  return state;
}
