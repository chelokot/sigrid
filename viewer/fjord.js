import * as THREE from "three";

export const HORIZON = new THREE.Color(0x987e9e);
export const SEA = -1.35;
const SUN = new THREE.Vector3(-0.294, 0.134, 0.96).normalize();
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
        gl_Position = projectionMatrix * vec4(mat3(modelViewMatrix) * position, 1.0);
        gl_Position.z = gl_Position.w;
      }`,
    fragmentShader: `
      uniform vec3 sun;
      uniform float time;
      varying vec3 ray;
      ${noise}
      float billows(vec2 p) {
        vec2 curl = vec2(noise2(p * 0.62), noise2(p + 7.0));
        p += 0.55 * curl;
        return 0.53 * noise2(p) + 0.26 * noise2(p * 2.35) + 0.14 * noise2(p * 5.2) + 0.07 * noise2(p * 12.5);
      }
      void main() {
        vec3 d = normalize(ray);
        float h = max(0.0, d.y);
        float radius = length(d - sun);
        float light = exp(-4.4 * radius);
        vec3 horizon = mix(vec3(0.48, 0.23, 0.32), vec3(2.42, 0.69, 0.14), light);
        vec3 color = mix(horizon, vec3(0.044, 0.125, 0.35), smoothstep(0.055, 0.39, h));
        color = mix(color, vec3(0.016, 0.047, 0.17), smoothstep(0.31, 0.95, h));
        vec2 drift = d.xz / (0.09 + h) * vec2(1.45, 2.18);
        float cirrus = billows(drift * vec2(1.1, 2.6) + time * vec2(0.011, 0.002));
        color += vec3(0.65, 0.24, 0.18) * smoothstep(0.45, 0.72, cirrus) * (0.38 + light);
        vec2 p = drift + vec2(time * 0.026, 0.0);
        float cloud = billows(p);
        float rim = smoothstep(0.06, 0.31, cloud - billows(p + vec2(0.05, 0.24)));
        float veil = smoothstep(0.48, 0.53, cloud) * smoothstep(0.06, 0.16, h);
        vec3 vapor = mix(vec3(0.205, 0.106, 0.24), vec3(0.057, 0.07, 0.2), smoothstep(0.49, 0.74, cloud));
        vapor += vec3(1.1, 0.29, 0.105) * (0.21 + light * 0.8) * (rim + 1.0 - smoothstep(0.5, 0.59, cloud));
        color = mix(color, vapor, veil);
        color += vec3(1.0, 0.32, 0.045) * (light * 1.18 + 3.5 * exp(-radius * 17.0));
        color += vec3(13.0, 9.0, 3.2) * (1.0 - smoothstep(0.035, 0.038, radius));
        gl_FragColor = vec4(color, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  mesh.frustumCulled = false;
  return mesh;
}

function mountains(random) {
  const vertices = [], colors = [], count = 488;
  const peaks = [[-0.99, 0.37, 0.36], [-0.76, 0.24, 0.32], [-0.55, 0.16, 0.21], [-0.055, 0.115, 0.2], [0.195, 0.145, 0.18], [0.43, 0.255, 0.22], [0.58, 0.34, 0.32], [0.86, 0.34, 0.37]];
  for (const [layer, radius] of [245, 141, 81].entries()) {
    const rows = [[], [], [], [], [], []];
    for (let i = 0; i < count; i++) {
      const a = (i / count * 2 - 1) * Math.PI;
      const crags = Math.sin(a * 31 + layer) * 0.018 + Math.sin(a * 72 + 2 * layer) * 0.011 + random() * 0.025;
      let h = 0.16 + 0.07 * Math.cos(a * 7 + layer * 3) + 0.065 * Math.sin(a * 17);
      if (Math.abs(a) < 1.1) {
        h = Math.max(0.027, ...peaks.map(([p, height, width]) => height * (1 - Math.abs(p - a - (1 - layer) * 0.085) / width)));
        if (layer === 0) h = h * 0.77 + 0.045;
        h *= 0.35 + 0.65 * THREE.MathUtils.smoothstep(Math.abs(a + 0.297), 0.035, 0.252);
      }
      if (layer === 2) h *= 0.58 * THREE.MathUtils.smoothstep(Math.abs(a), 0.08, 0.95);
      const elevation = Math.max(0.005, h + crags * (0.28 + 2.3 * h));
      const ridge = 0.93 + 0.08 * Math.cos(a * 8 + layer) + 0.035 * Math.sin(35 * a);
      rows.forEach((row, j) => {
        const f = j / (rows.length - 1), r = radius * (ridge - (1 - f) * 0.21 + random() * 0.035);
        const angle = a + 0.04 * (1 - f) * Math.sin(a * 23) + (random() - 0.5) * 0.011;
        const y = j ? (elevation * f + random() * 0.01) * radius : -3.2;
        row.push(new THREE.Vector3(r * Math.sin(angle), y + SEA, r * Math.cos(angle)));
      });
    }
    const shade = new THREE.Color([0x776694, 0x343760, 0x11283f][layer]);
    const shine = new THREE.Color([0xff9065, 0xc96049, 0x773f3b][layer]);
    const mist = new THREE.Color([0xe88d91, 0xaa7691, 0x3c5064][layer]);
    const snow = new THREE.Color(0x7994d8), ice = new THREE.Color(0xffbf89);
    const triangle = (a, b, c) => {
      const normal = THREE.Triangle.getNormal(a, b, c, new THREE.Vector3());
      const exposure = THREE.MathUtils.clamp(normal.dot(SUN) * 2.1 + 0.09, 0, 1);
      const altitude = (a.y + b.y + c.y) / (radius * 3);
      const snowLine = 0.212 + 0.026 * Math.sin(a.x * 0.25 + a.z * 0.21) + 0.015 * Math.sin(a.x * 0.81);
      const frost = altitude + 0.047 * normal.y + random() * 0.032 > snowLine;
      const face = frost ? snow.clone().lerp(ice, exposure).multiplyScalar(0.52 + exposure * 1.65) : shade.clone().lerp(shine, exposure);
      face.multiplyScalar(0.86 + random() * 0.26);
      for (const p of [a, b, c]) {
        const sun = Math.max(0, p.dot(SUN) / p.length()) ** 23;
        const color = face.clone().lerp(mist, 0.95 * Math.exp(-Math.max(0, p.y - SEA) * 18 / radius));
        color.lerp(shine, 0.56 * sun);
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

function water(time, height, wakes, boat, air, cliffs) {
  const reflection = new THREE.WebGLRenderTarget(576, 384, { type: THREE.HalfFloatType });
  const mirror = new THREE.Scene();
  mirror.position.y = 2 * SEA;
  mirror.scale.y = -1;
  const ship = new THREE.Mesh(boat.geometry, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }));
  ship.matrix = boat.matrix;
  ship.matrixAutoUpdate = false;
  mirror.add(air.clone(false), cliffs.clone(), ship);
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
  const surface = new THREE.Mesh(plane, new THREE.ShaderMaterial({
    uniforms: { time, sun: { value: SUN }, wakes: { value: wakes }, hull: { value: boat.position }, mirror: { value: reflection.texture } },
    vertexShader: `
      attribute float depth;
      uniform float time;
      varying vec3 point;
      varying float level;
      varying vec4 projected;
      void main() {
        point = position;
        projected = projectionMatrix * modelViewMatrix * vec4(point, 1.0);
        float wave = 0.04 * sin(point.z * 1.18 + 0.37 * point.x + time * 1.52) + 0.017 * sin(1.7 * point.x - 0.8 * point.z - time * 1.1);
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
      uniform sampler2D mirror;
      varying vec3 point;
      varying float level;
      varying vec4 projected;
      ${noise}
      void main() {
        vec3 v = normalize(point - cameraPosition);
        vec2 p = point.xz * vec2(1.65, 8.2);
        float swell = noise2(p * 0.49 + vec2(time * 0.19, time * 1.14));
        float chop = noise2(p * 1.5 + vec2(time * 0.51, time * 2.41));
        float ruffle = noise2(p * 3.6 - vec2(time * 0.81, time * 2.8));
        float ripple = (swell * 0.45 + chop * 0.34 + ruffle * 0.21) - 0.5;
        float fresnel = 1.0 - smoothstep(0.0, 0.33, -v.y + ripple * 0.18);
        float shore = 1.0 - smoothstep(0.0, 0.24, level);
        float ray = max(dot(normalize(v.xz), normalize(sun.xz)), 0.0);
        vec2 uv = projected.xy / projected.w * 0.5 + 0.5;
        uv += vec2((chop - 0.5) * 0.019, ripple * 0.143) * (1.15 - fresnel * 0.64);
        vec3 reflected = texture2D(mirror, uv).rgb;
        vec3 sea = mix(vec3(0.004, 0.055, 0.094), vec3(0.023, 0.305, 0.24), shore);
        vec3 color = mix(sea, reflected * vec3(0.65, 0.79, 0.95), fresnel * 0.85) * (0.94 + ripple * 0.67);
        color += smoothstep(0.235, 0.31, ripple) * vec3(0.075, 0.119, 0.158);
        float sunpath = pow(ray, 161.0) * (0.09 + 0.91 * fresnel);
        float glitter = smoothstep(0.085, 0.195, ripple) * sunpath * smoothstep(0.02, 0.125, -v.y);
        color += vec3(1.0, 0.42, 0.09) * (4.1 * glitter + 0.09 * sunpath);
        vec2 sand = point.xz * 4.1 + vec2(0, time * 0.6);
        float froth = noise2(sand) * 0.63 + noise2(sand * 3.7) * 0.37;
        float foam = level + (froth - 0.5) * 0.09;
        float crest = 1.0 - smoothstep(0.012, 0.032, abs(foam - 0.033));
        float wash = (1.0 - smoothstep(0.02, 0.135, foam)) * smoothstep(0.42, 0.63, froth);
        color = mix(color, vec3(0.69, 0.86, 0.93), max(wash, crest * 0.82));
        vec2 delta = point.xz - hull.xz;
        delta.y += 0.14 * delta.x;
        float keel = length(delta / vec2(5.75, 1.21));
        color *= 0.29 + 0.71 * smoothstep(0.90, 1.74, keel + ripple * 0.18);
        for (int i = 0; i < 4; i++) {
          float age = time - wakes[i].z;
          float r = length(point.xz - wakes[i].xy);
          float rim = abs(r - 0.15 - age * 0.73 + ripple * 0.085);
          float ring = 1.0 - smoothstep(0.0, 0.035 + 0.02 * age, rim);
          color += vec3(0.35, 0.58, 0.68) * ring * (0.25 + froth) * max(0.0, 1.0 - age / 1.25);
        }
        gl_FragColor = vec4(color, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  surface.onBeforeRender = (renderer, scene, camera) => {
    if (scene.overrideMaterial) return;
    const target = renderer.getRenderTarget();
    renderer.setRenderTarget(reflection);
    renderer.clear();
    renderer.render(mirror, camera);
    renderer.setRenderTarget(target);
  };
  return surface;
}

function pollen(random, height, time) {
  const seeds = [];
  for (let i = 0; i < 1150; i++) {
    const a = random() * 2 * Math.PI, r = 3.7 + 24 * random();
    const x = Math.cos(a) * r, z = Math.sin(a) * r;
    seeds.push(x, height(x, z) + 0.35 + random() ** 1.8 * 2.7, z);
  }
  const geometry = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(seeds, 3));
  return new THREE.Points(geometry, new THREE.ShaderMaterial({
    uniforms: { time }, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false,
    vertexShader: `
      uniform float time;
      varying float glint;
      void main() {
        float a = position.x + 2.7 * position.z;
        float drift = 0.43 * time + a;
        vec3 p = position + vec3(1.15 * cos(drift), 0.24 * sin(1.2 * time + a), 0.52 * sin(drift));
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
        float z = gl_Position.w;
        glint = smoothstep(1.8, 3.9, z) * (1.0 - smoothstep(8.0, 17.0, z)) * pow(0.5 + 0.5 * sin(time * 2.2 + a * 3.0), 2.0);
        gl_PointSize = clamp((48.0 + 26.0 * sin(a)) / max(0.1, z), 1.0, 20.0);
      }`,
    fragmentShader: `
      varying float glint;
      void main() {
        float radius = length(gl_PointCoord - 0.5);
        float halo = 0.32 * exp(-radius * 6.5);
        float core = 1.0 - smoothstep(0.068, 0.15, radius);
        gl_FragColor = vec4(vec3(2.35, 0.93, 0.14), glint * (halo + core));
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
      const x = -7.5 + (4 + i * 0.83) * Math.sin(a), z = 26 + 9 * Math.cos(a);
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

export function fjord(group, random, height, boat, islands) {
  const time = { value: 0 };
  const fly = gulls(group);
  const wakes = Array.from({ length: 4 }, () => new THREE.Vector3(0, 0, -2));
  let latest = 0;
  boat.position.set(15.8, SEA, 37.5);
  const air = sky(time), cliffs = mountains(random);
  cliffs.add(new THREE.Mesh(islands, cliffs.material));
  group.add(air, cliffs, water(time, height, wakes, boat, air, cliffs), boat, pollen(random, height, time));
  return {
    wade({ x, y, z }) {
      if (y > SEA + 0.05) return;
      const last = wakes[latest];
      const distance = Math.hypot(x - last.x, z - last.y);
      if (distance < 0.1 || (distance < 0.58 && time.value - last.z < 0.9)) return;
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
