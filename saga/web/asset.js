import * as THREE from "three";

const TYPES = { float32: Float32Array, uint8: Uint8Array, uint32: Uint32Array, uint16: Uint16Array };

export async function load(base) {
  const [manifest, faces, buffer] = await Promise.all([fetch(`${base}/sigrid.json`).then((r) => r.json()), fetch(`${base}/faces.json`).then((r) => r.json()), fetch(`${base}/sigrid.bin`).then((r) => r.arrayBuffer())]);
  const array = (name) => {
    const { offset, type, shape } = manifest.arrays[name];
    return { data: new TYPES[type](buffer, offset, shape.reduce((a, b) => a * b, 1)), shape };
  };
  return { ...manifest, faces, array };
}

export function geometry(asset, name, extras) {
  const g = new THREE.BufferGeometry();
  const put = (attribute, key, normalized = false) => {
    const { data, shape } = asset.array(`${name}.${key}`);
    g.setAttribute(attribute, new THREE.BufferAttribute(data, shape[1] ?? 1, normalized));
  };
  for (const key of ["position", "normal", "uv", "skinIndex", "skinWeight"]) put(key, key);
  for (const [attribute, key] of Object.entries(extras)) put(attribute, key);
  g.setIndex(new THREE.BufferAttribute(asset.array(`${name}.index`).data, 1));
  g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 1, 0), 4);
  return g;
}

const TO_YUP = new THREE.Matrix4().set(1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1);

export function skeleton(asset) {
  const world = asset.bones.map((b) => TO_YUP.clone().multiply(new THREE.Matrix4().set(...b.matrix.flat())));
  const index = Object.fromEntries(asset.bones.map((b, i) => [b.name, i]));
  const bones = asset.bones.map((b, i) => {
    const bone = new THREE.Bone();
    bone.name = b.name;
    bone.length = b.length;
    const local = b.parent ? world[index[b.parent]].clone().invert().multiply(world[i]) : world[i].clone();
    local.decompose(bone.position, bone.quaternion, bone.scale);
    bone.rest = { position: bone.position.clone(), quaternion: bone.quaternion.clone(), world: world[i] };
    return bone;
  });
  const root = new THREE.Group();
  asset.bones.forEach((b, i) => (b.parent ? bones[index[b.parent]] : root).add(bones[i]));
  root.updateMatrixWorld(true);
  const rig = new THREE.Skeleton(bones, world.map((m) => m.clone().invert()));
  return { root, bones, index, rig, bone: (name) => bones[index[name]] };
}
