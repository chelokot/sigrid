import * as THREE from "three";

export const HORIZON = new THREE.Color(0xadc2c5);
export const SEA = -1.35;
const SUN = new THREE.Vector3(-0.49, 0.155, 0.86).normalize();
const horizonDepth = "gl_Position.z = min(gl_Position.z, gl_Position.w + 0.4 * projectionMatrix[3][2]);";

const noise = `
  float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
  }
  float noise2(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1,0)), f.x),
               mix(hash(i + vec2(0,1)), hash(i + vec2(1,1)), f.x), f.y);
  }
`;

export function sky(time = { value: 0 }) {
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(500, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { sun: { value: SUN }, time },
    vertexShader: `
      varying vec3 ray;
      void main() {
        ray = position;
        gl_Position = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0);
        gl_Position.z = gl_Position.w;
      }`,
    fragmentShader: `
      uniform vec3 sun;
      uniform float time;
      varying vec3 ray;
      ${noise}
      void main() {
        vec3 d = normalize(ray);
        float h = max(0.0, d.y);
        float radius = length(d - sun);
        float light = exp(-3.8 * radius);
        vec3 low = mix(vec3(0.96, 0.83, 0.70), vec3(1.9, 1.02, 0.43), light);
        vec3 color = mix(low, vec3(0.063, 0.25, 0.46), smoothstep(0.0, 0.46, pow(h, 0.76)));
        color = mix(color, vec3(0.029, 0.086, 0.21), smoothstep(0.36, 1.0, h));
        vec2 drift = d.xz / (0.055 + h) * vec2(1.7, 4.0) + vec2(time * 0.011, 0);
        float cloud = noise2(drift) * 0.65 + noise2(drift * 2.8) * 0.23 + noise2(drift * 7.3) * 0.12;
        float veil = smoothstep(0.51, 0.68, cloud) * smoothstep(0.055, 0.21, h);
        color = mix(color, vec3(1.2, 0.91, 0.74) * (1.3 - cloud + light), veil * 0.85);
        color += vec3(1.0, 0.54, 0.18) * (light * 1.4 + 2.1 * exp(-radius * 24.0));
        color += vec3(9.0, 6.8, 3.4) * (1.0 - smoothstep(0.030, 0.033, radius));
        gl_FragColor = vec4(color, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  mesh.frustumCulled = false;
  return mesh;
}

function mountains(random) {
  const vertices = [], colors = [], count = 296;
  const peaks = [[-0.98, 0.36, 0.35], [-0.74, 0.23, 0.27], [-0.22, 0.18, 0.2], [0.06, 0.255, 0.24], [0.24, 0.17, 0.19], [0.71, 0.36, 0.4], [0.89, 0.3, 0.23]];
  for (const [layer, radius] of [245, 141, 81].entries()) {
    const rows = [[], [], [], [], [], []];
    for (let i = 0; i < count; i++) {
      const a = (i / count * 2 - 1) * Math.PI;
      const crags = Math.sin(a * 31 + layer) * 0.018 + Math.sin(a * 72 + 2 * layer) * 0.011 + random() * 0.025;
      let h = 0.16 + 0.07 * Math.cos(a * 7 + layer * 3) + 0.065 * Math.sin(a * 17);
      if (Math.abs(a) < 1.1) {
        h = Math.max(0.04, ...peaks.map(([p, height, width]) => height * (1 - Math.abs(p - a - (1 - layer) * 0.09) / width)));
        if (layer === 0) h = h * 0.74 + 0.054;
      }
      if (layer === 2) h *= 0.58 * THREE.MathUtils.smoothstep(Math.abs(a), 0.08, 0.95);
      const elevation = Math.max(0.018, h + crags);
      const ridge = 0.93 + 0.08 * Math.cos(a * 8 + layer) + 0.035 * Math.sin(35 * a);
      rows.forEach((row, j) => {
        const f = j / (rows.length - 1), r = radius * (ridge - (1 - f) * 0.21 + random() * 0.035);
        const angle = a + 0.04 * (1 - f) * Math.sin(a * 23) + (random() - 0.5) * 0.011;
        const y = j ? (elevation * f + random() * 0.018) * radius : -3.2;
        row.push(new THREE.Vector3(r * Math.sin(angle), y + SEA, r * Math.cos(angle)));
      });
    }
    const shade = new THREE.Color([0x9ca6c0, 0x5b7496, 0x214458][layer]);
    const shine = new THREE.Color([0xe5c7bf, 0xb79384, 0x756855][layer]);
    const mist = new THREE.Color([0xe3c9b8, 0xb2b1ad, 0x77969a][layer]);
    const snow = new THREE.Color(0xb6cfef), ice = new THREE.Color(0xffe6c6);
    const triangle = (a, b, c) => {
      const normal = THREE.Triangle.getNormal(a, b, c, new THREE.Vector3());
      const exposure = THREE.MathUtils.clamp(normal.dot(SUN) * 1.6 + 0.13, 0, 1);
      const altitude = (a.y + b.y + c.y) / (radius * 3);
      const frost = altitude + 0.062 * normal.y + random() * 0.052 > 0.234;
      const face = frost ? snow.clone().lerp(ice, exposure).multiplyScalar(0.66 + exposure) : shade.clone().lerp(shine, exposure);
      face.multiplyScalar(0.86 + random() * 0.26);
      for (const p of [a, b, c]) {
        const sun = Math.max(0, p.dot(SUN) / p.length()) ** 14;
        const color = face.clone().lerp(mist, 0.83 * Math.exp(-Math.max(0, p.y - SEA) * 15 / radius));
        color.lerp(ice, 0.29 * sun);
        vertices.push(p.x, p.y, p.z);
        colors.push(color.r, color.g, color.b);
      }
    };
    for (let row = 1; row < rows.length; row++) {
      const low = rows[row - 1], high = rows[row];
      for (let i = 0; i < count; i++) {
        const j = (i + 1) % count;
        triangle(low[i], high[i], high[j]);
        triangle(low[i], high[j], low[j]);
      }
    }
    if (layer === 2) {
      for (let i = 0; i < count; i++) {
        const a = rows[1][i], b = rows[1][(i + 1) % count];
        if (a.z < 0 || a.y < SEA + 0.3 || Math.cos(i * 0.64) < -0.5) continue;
        const trees = shade.clone().lerp(mist, 0.35).lerp(ice, 0.25 * Math.max(0, a.dot(SUN) / a.length()) ** 14);
        const bank = trees.clone().lerp(mist, 0.72);
        for (let k = 0; k < 7; k++) {
          const base = a.clone().lerp(b, (k + random()) / 7);
          const h = 0.45 + random() * 1.5;
          base.multiplyScalar(0.984);
          vertices.push(base.x - h * 0.33, SEA - 0.16, base.z, base.x, base.y + h, base.z, base.x + h * 0.33, SEA - 0.16, base.z);
          colors.push(bank.r, bank.g, bank.b, trees.r, trees.g, trees.b, bank.r, bank.g, bank.b);
        }
      }
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  geometry.computeVertexNormals();
  const material = new THREE.ShaderMaterial({
    vertexColors: true, side: THREE.DoubleSide,
    vertexShader: `
      varying vec3 tint;
      void main() {
        tint = color;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        ${horizonDepth}
      }`,
    fragmentShader: `
      varying vec3 tint;
      void main() {
        gl_FragColor = vec4(tint, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  return new THREE.Mesh(geometry, material);
}

function water(time, height, wakes, hull) {
  const plane = new THREE.PlaneGeometry(96, 48, 96, 48);
  plane.rotateX(-Math.PI / 2);
  plane.translate(0, SEA, 24);
  const position = plane.attributes.position, depth = [];
  for (let i = 0; i < position.count; i++) {
    const x = position.getX(i), z = position.getZ(i);
    depth.push(SEA - height(x, z) + 0.02);
    position.setX(i, x + Math.sign(x) * 4 * Math.max(0, Math.abs(x) - 40) ** 2);
    position.setZ(i, z + 4 * Math.max(0, z - 40) ** 2);
  }
  plane.setAttribute("depth", new THREE.Float32BufferAttribute(depth, 1));
  return new THREE.Mesh(plane, new THREE.ShaderMaterial({
    uniforms: { time, sun: { value: SUN }, wakes: { value: wakes }, hull: { value: hull } },
    vertexShader: `
      attribute float depth;
      uniform float time;
      varying vec3 point;
      varying float level;
      void main() {
        point = position;
        float wave = 0.025 * sin(point.z * 2.4 + point.x + time * 1.6) + 0.014 * sin(3.2 * point.x + time * 2.1);
        point.y += wave;
        level = depth + wave;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(point, 1.0);
        ${horizonDepth}
      }`,
    fragmentShader: `
      uniform float time;
      uniform vec3 sun;
      uniform vec3 wakes[4];
      uniform vec3 hull;
      varying vec3 point;
      varying float level;
      ${noise}
      void main() {
        vec3 v = normalize(point - cameraPosition);
        vec2 p = point.xz * vec2(1.45, 7.5);
        float swell = noise2(p + vec2(time * 0.6, time * 1.8));
        float ruffle = noise2(p * 2.6 - vec2(time * 0.85, time * 2.2));
        float ripple = (swell * 0.65 + ruffle * 0.35) - 0.5;
        float fresnel = 1.0 - smoothstep(0.0, 0.29, -v.y + ripple * 0.15);
        float shore = 1.0 - smoothstep(0.035, 0.245, level);
        float ray = dot(normalize(v.xz), normalize(sun.xz));
        vec3 water = mix(vec3(0.012, 0.12, 0.155), vec3(0.041, 0.33, 0.27), shore);
        vec3 sky = mix(vec3(0.20, 0.43, 0.53), vec3(0.92, 0.59, 0.30), pow(max(ray, 0.0), 16.0));
        vec3 color = mix(water, sky, fresnel * 0.72) * (0.94 + ripple * 0.50);
        color += smoothstep(0.25, 0.31, ripple) * vec3(0.16, 0.25, 0.26);
        float sunpath = pow(max(ray, 0.0), 145.0);
        color *= 1.0 - 0.34 * smoothstep(32.0, 62.0, length(point.xz)) * (1.0 - sunpath);
        float glitter = smoothstep(0.08, 0.28, ripple + 0.07) * sunpath;
        color += vec3(1.0, 0.59, 0.24) * (3.8 * glitter + 0.27 * sunpath);
        float crest = 1.0 - smoothstep(0.02, 0.045, abs(level + ripple * 0.085 - 0.035));
        color = mix(color, vec3(0.68, 0.86, 0.81), crest * smoothstep(-0.25, 0.18, ripple));
        vec2 delta = point.xz - hull.xz;
        delta.y += 0.14 * delta.x;
        float keel = length(delta / vec2(5.75, 1.21));
        color *= 0.29 + 0.71 * smoothstep(0.90, 1.74, keel + ripple * 0.18);
        for (int i = 0; i < 4; i++) {
          float age = time - wakes[i].z;
          float r = length(point.xz - wakes[i].xy);
          float rim = abs(r - 0.18 - age * 0.68 + ripple * 0.08);
          color += vec3(0.28, 0.42, 0.45) * (1.0 - smoothstep(0.0, 0.06, rim)) * max(0.0, 1.0 - age / 1.25);
        }
        gl_FragColor = vec4(color, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
}

function gulls(group) {
  const count = 5, vertices = new THREE.BufferAttribute(new Float32Array(count * 12 * 3), 3);
  const flock = new THREE.Mesh(new THREE.BufferGeometry().setAttribute("position", vertices),
    new THREE.MeshBasicMaterial({ color: 0x25333d, side: THREE.DoubleSide }));
  flock.frustumCulled = false;
  group.add(flock);
  return t => {
    let vertex = 0;
    for (let i = 0; i < count; i++) {
      const a = 1.12 + t * 0.19 + i * 0.095;
      const x = -9.8 + (4 + i * 0.83) * Math.sin(a), z = 26 + 9 * Math.cos(a);
      const y = 4.12 + 0.53 * Math.sin(a * 2 + i * 2.4) + 0.13 * i;
      const bank = 0.14 * Math.sin(a * 5), flap = Math.sin(t * 7.4 + i) * Math.max(0, Math.cos(t * 1.14 + i));
      for (const side of [-1, 1]) {
        const spread = side * Math.sin(a), sweep = side * Math.cos(a);
        const elbow = y + 0.14 + bank * side + flap * 0.08;
        vertices.setXYZ(vertex++, x, y, z + 0.08);
        vertices.setXYZ(vertex++, x + spread * 0.29, elbow, z + sweep * 0.29);
        vertices.setXYZ(vertex++, x, y, z - 0.09);
        vertices.setXYZ(vertex++, x + spread * 0.29, elbow, z + sweep * 0.29);
        vertices.setXYZ(vertex++, x, y, z + 0.08);
        vertices.setXYZ(vertex++, x + spread * 0.62, y + bank * side + flap * 0.33, z + sweep * 0.62);
      }
    }
    vertices.needsUpdate = true;
    flock.geometry.computeVertexNormals();
  };
}

function reflection(geometry, time) {
  return new THREE.Mesh(geometry, new THREE.ShaderMaterial({
    vertexColors: true, side: THREE.DoubleSide, transparent: true, depthWrite: false, forceSinglePass: true,
    uniforms: { sea: { value: SEA }, time },
    vertexShader: `
      uniform float sea;
      uniform float time;
      varying vec3 tint;
      varying vec3 surface;
      varying float altitude;
      void main() {
        vec3 p = (modelMatrix * vec4(position, 1.0)).xyz;
        altitude = p.y - sea;
        p.y = sea - max(altitude, 0.0);
        surface = mix(cameraPosition, p, (cameraPosition.y - sea) / max(cameraPosition.y - p.y, 0.001));
        surface.x += 0.055 * sin(surface.z * 6.0 + time * 1.8);
        surface.y += 0.05;
        tint = color;
        gl_Position = projectionMatrix * viewMatrix * vec4(surface, 1.0);
        ${horizonDepth}
      }`,
    fragmentShader: `
      uniform float time;
      varying vec3 tint;
      varying vec3 surface;
      varying float altitude;
      ${noise}
      void main() {
        float chop = noise2(surface.xz * vec2(1.2, 8.0) + vec2(0, time * 1.8));
        if (altitude < 0.0 || chop < 0.3) discard;
        gl_FragColor = vec4(tint, (1.0 - smoothstep(0.1, 7.8, altitude)) * min(0.55, chop - 0.29));
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
}

export function fjord(group, random, height, boat) {
  const time = { value: 0 };
  const fly = gulls(group);
  const wakes = Array.from({ length: 4 }, () => new THREE.Vector3(0, 0, -2));
  let latest = 0;
  boat.position.set(17.7, SEA, 34);
  boat.add(reflection(boat.geometry, time));
  group.add(sky(time), mountains(random), water(time, height, wakes, boat.position), boat);
  return {
    wade({ x, y, z }) {
      if (y > SEA + 0.05) return;
      const last = wakes[latest];
      if (time.value - last.z < 0.9 && Math.hypot(x - last.x, z - last.y) < 0.58) return;
      latest = (latest + 1) % wakes.length;
      wakes[latest].set(x, z, time.value);
    },
    update(t) {
      time.value = t;
      fly(t);
      boat.position.y = SEA + 0.065 * Math.sin(t * 1.9);
      boat.rotation.set(0.036 * Math.sin(t * 1.2), 0.14 + 0.04 * Math.sin(t * 0.48), 0.018 * Math.sin(t * 1.5));
    },
  };
}
