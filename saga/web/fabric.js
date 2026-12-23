import * as THREE from "three";
import { gearMaterial } from "./gear.js";

const TURN = 5;

export class Hem {
  constructor(cloth, thick) {
    this.cloth = cloth; this.thick = thick;
    const from = cloth.geometry.attributes, count = cloth.rims.reduce((sum, rim) => sum + rim.length, 0) * TURN, uv = new Float32Array(count * 2), index = [];
    let base = 0;
    for (const rim of cloth.rims) {
      rim.forEach(([at], i) => { for (let k = 0; k < TURN; k++) { uv.set([from.uv.getX(at), from.uv.getY(at)], (base + i * TURN + k) * 2); if (i + 1 < rim.length && k + 1 < TURN) { const a = base + i * TURN + k; index.push(a, a + 1, a + TURN, a + 1, a + TURN + 1, a + TURN); } } });
      base += rim.length * TURN;
    }
    const g = (this.geometry = new THREE.BufferGeometry());
    for (const name of ["position", "normal"]) g.setAttribute(name, new THREE.BufferAttribute(new Float32Array(count * 3), 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("uv", new THREE.BufferAttribute(uv, 2)); g.setAttribute("edge", new THREE.BufferAttribute(new Float32Array(count), 1)); g.setAttribute("fold", new THREE.BufferAttribute(new Float32Array(count * 2), 2));
    g.setIndex(index); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e5);
    this.arc = Array.from({ length: TURN }, (_, k) => [Math.sin(Math.PI * k / (TURN - 1)), Math.cos(Math.PI * k / (TURN - 1))]);
  }

  update() {
    const { cloth, thick, arc } = this, P = cloth.geometry.attributes.position.array, N = cloth.geometry.attributes.normal.array, to = this.geometry.attributes.position.array, way = this.geometry.attributes.normal.array, { facing } = cloth, half = thick / 2;
    let o = 0;
    for (const rim of cloth.rims) for (const [at, inner] of rim) {
      const a = at * 3, b = inner * 3, nx = N[a] * facing, ny = N[a + 1] * facing, nz = N[a + 2] * facing;
      let x = P[a] - P[b], y = P[a + 1] - P[b + 1], z = P[a + 2] - P[b + 2];
      const flat = x * nx + y * ny + z * nz; x -= flat * nx; y -= flat * ny; z -= flat * nz;
      const size = 1 / Math.max(Math.hypot(x, y, z), 1e-9); x *= size; y *= size; z *= size;
      for (const [s, c] of arc) {
        const u = x * s + nx * c, v = y * s + ny * c, w = z * s + nz * c;
        to[o] = P[a] + (u - nx) * half; to[o + 1] = P[a + 1] + (v - ny) * half; to[o + 2] = P[a + 2] + (w - nz) * half;
        way[o] = u; way[o + 1] = v; way[o + 2] = w; o += 3;
      }
    }
    this.geometry.attributes.position.needsUpdate = this.geometry.attributes.normal.needsUpdate = true;
  }
}

export function tailored(cloth, shared, { kind, thick, pile = 0, shells = 7 }) {
  const { geometry, facing } = cloth, outer = facing > 0 ? THREE.FrontSide : THREE.BackSide, inner = facing > 0 ? THREE.BackSide : THREE.FrontSide, group = new THREE.Group();
  const add = (shape, material) => { const mesh = new THREE.Mesh(shape, material); mesh.frustumCulled = false; mesh.receiveShadow = true; group.add(mesh); return mesh; };
  const face = add(geometry, gearMaterial(shared, { kind, side: outer }));
  face.castShadow = true; face.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, side: THREE.DoubleSide });
  add(geometry, gearMaterial(shared, { kind, side: inner, sink: -thick * facing }));
  cloth.hem = new Hem(cloth, thick);
  add(cloth.hem.geometry, gearMaterial(shared, { kind, side: THREE.DoubleSide }));
  if (pile) for (const [side, sink] of [[outer, 0], [inner, -thick * facing]]) {
    const coat = new THREE.InstancedBufferGeometry();
    for (const name of ["position", "normal", "uv", "edge", "fold"]) coat.setAttribute(name, geometry.attributes[name]);
    coat.setIndex(geometry.index); coat.instanceCount = shells; coat.boundingSphere = geometry.boundingSphere;
    add(coat, gearMaterial(shared, { kind, side, sink, pile: pile * (sink ? -facing : facing), shells }));
  }
  return group;
}
