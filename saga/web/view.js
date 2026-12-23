import * as THREE from "three";

const quadVertex = "out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }";
const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };

export class View {
  constructor(renderer, scene, shared, world) {
    Object.assign(this, { renderer, scene, shared, world });
    renderer.toneMapping = THREE.NoToneMapping;
    renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.info.autoReset = false;
    this.camera = new THREE.PerspectiveCamera(35, 16 / 9, 0.05, 4000);
    this.camera.layers.enable(1);
    this.sun = new THREE.DirectionalLight(0xffffff, 1);
    this.sky = new THREE.DirectionalLight(0xffffff, 1);
    for (const [light, size] of [[this.sun, 4096], [this.sky, 2048]]) { light.castShadow = true; light.shadow.mapSize.set(size, size); light.shadow.bias = -0.0002; light.shadow.normalBias = 0.006; light.shadow.radius = 2.5; scene.add(light, light.target); }
    const blank = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1); blank.needsUpdate = true;
    Object.assign(shared, { sunMap: { value: blank }, skyMap: { value: blank }, sunMatrix: { value: this.sun.shadow.matrix }, skyMatrix: { value: this.sky.shadow.matrix } });
    this.focus = new THREE.Vector3(); this.reach = 9; this.aperture = 0; this.focusPoint = null; this.fade = 1; this.lift = 1;
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)); this.quad.frustumCulled = false;
    this.flat = new THREE.Camera(); this.room = new THREE.Scene(); this.room.add(this.quad);
    const pass = (fragmentShader, uniforms, extra = {}) => new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: quadVertex, fragmentShader: `precision highp float; in vec2 vUv; out vec4 o; ${fragmentShader}`, uniforms, depthTest: false, depthWrite: false, ...extra });
    this.add = pass("uniform sampler2D t; uniform float k; void main() { vec4 c = texture(t, vUv); o = vec4(min(max(c.rgb, 0.) * k, vec3(60.)), c.a * k); }", { t: { value: null }, k: { value: 1 } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendEquation: THREE.AddEquation });
    this.down = pass("uniform sampler2D t; uniform vec2 px; uniform float first; void main() { vec3 s = vec3(0.); float w = 0.; for (int y = -1; y <= 2; y++) for (int x = -1; x <= 2; x++) { vec3 c = texture(t, vUv + (vec2(x, y) - .5) * px).rgb; if (first > .5) { float l = max(c.r, max(c.g, c.b)); c *= smoothstep(.9, 2.6, l); float k = 1. / (1. + l * .25); s += c * k; w += k; } else { s += c; w += 1.; } } o = vec4(s / w, 1.); }", { t: { value: null }, px: { value: new THREE.Vector2() }, first: { value: 0 } });
    this.up = pass("uniform sampler2D t; uniform vec2 px; void main() { vec3 s = texture(t, vUv).rgb * 4.; for (int i = 0; i < 4; i++) { vec2 d = vec2(i < 2 ? 1. : -1., i % 2 == 0 ? 1. : -1.); s += texture(t, vUv + d * px).rgb * 2.; s += texture(t, vUv + (i < 2 ? vec2(d.y, 0.) : vec2(0., d.y)) * px * 1.4).rgb; } o = vec4(s / 16. * .82, 1.); }", { t: { value: null }, px: { value: new THREE.Vector2() } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor });
    this.finish = pass(`uniform sampler2D t, glow; uniform float exposure, time, fade, night, aspect, share; uniform vec4 key;
      #include <tonemapping_pars_fragment>
      float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233)) + time * 43.7) * 43758.5453); }
      void main() { vec2 c = vUv - .5; vec3 x = texture(t, vUv).rgb; x.r = mix(x.r, texture(t, .5 + c * 1.0009).r, .8); x.b = mix(x.b, texture(t, .5 + c * .9991).b, .8);
        x += texture(glow, vUv).rgb * .042; x *= exposure * (1. - .42 * smoothstep(.25, 1.05, dot(c * vec2(aspect * .72, 1.) , c * vec2(aspect * .72, 1.)) * 2.4)); x = AgXToneMapping(x * 1.02);
        float l = dot(x, vec3(.2126, .7152, .0722)); x = mix(vec3(l), x, mix(1.24, 1.06, night)); x = mix(x, x * vec3(.93, 1.0, 1.08), (1. - smoothstep(0., .45, l)) * .25); x = mix(x, x * vec3(1.02, 1.0, .97), smoothstep(.4, .95, l) * .5);
        x = pow(max(x, 0.), vec3(1. / 2.2)); x = mix(x, x * x * (3. - 2. * x), .70); x += (grain(gl_FragCoord.xy) - .5) * .018 * (1. - .5 * l); x = mix(x, key.rgb, key.a * (1. - clamp(texture(t, vUv).a * share, 0., 1.))); o = vec4(x * fade, 1.); }`,
      { t: { value: null }, glow: { value: null }, exposure: { value: 1 }, time: { value: 0 }, fade: { value: 1 }, share: { value: 1 }, key: { value: new THREE.Vector4(0, 0, 0, 0) }, night: shared.night, aspect: { value: 1.7 } });
    this.index = 0;
    this.backdrop = new THREE.Mesh(this.quad.geometry, new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: "out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 1., 1.); }", fragmentShader: "precision highp float; uniform sampler2D plate; uniform vec4 crop; in vec2 vUv; out vec4 o; void main() { o = vec4(texture(plate, crop.xy + vUv * crop.zw).rgb, 0.); }", uniforms: { plate: { value: null }, crop: { value: new THREE.Vector4(0, 0, 1, 1) } }, depthTest: false, depthWrite: false }));
    Object.assign(this.backdrop, { frustumCulled: false, renderOrder: -1, visible: false }); scene.add(this.backdrop);
    this.shown = new Map();
  }

  size(width, height, samples = 4) {
    this.width = width; this.height = height;
    this.renderer.setPixelRatio(1); this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    for (const t of [this.frame, this.sum, ...(this.mips ?? [])]) t?.dispose();
    this.frame = new THREE.WebGLRenderTarget(width, height, { type: THREE.HalfFloatType, samples });
    this.sum = new THREE.WebGLRenderTarget(width, height, { type: THREE.FloatType, depthBuffer: false });
    this.mips = Array.from({ length: 6 }, (_, i) => new THREE.WebGLRenderTarget(Math.max(2, width >> (i + 1)), Math.max(2, height >> (i + 1)), { type: THREE.HalfFloatType, depthBuffer: false }));
    this.shared.screen.value.set(width, height);
    this.finish.uniforms.aspect.value = width / height;
  }

  blit(material, target, clear = false) {
    this.quad.material = material;
    this.renderer.setRenderTarget(target);
    if (clear) { this.renderer.setClearColor(0, 1); this.renderer.clear(); }
    this.renderer.autoClear = false;
    this.renderer.render(this.room, this.flat);
    this.renderer.autoClear = true;
  }

  aim(jitter) {
    const { shared, sun, sky, focus, reach } = this, i = this.index;
    const place = (light, base, cone, span, color, scale) => {
      const d = base.clone();
      if (jitter) {
        const a = halton(i + 1, 5) * Math.PI * 2, r = Math.sqrt(halton(i + 1, 7)) * cone, side = new THREE.Vector3(0, 1, 0.01).cross(d).normalize(), top = d.clone().cross(side);
        d.addScaledVector(side, Math.cos(a) * r).addScaledVector(top, Math.sin(a) * r).normalize();
        if (d.y < 0.05) d.setY(0.05).normalize();
      }
      const far = span * 3 + 24;
      light.position.copy(focus).addScaledVector(d, far * 0.6); light.target.position.copy(focus);
      const c = light.shadow.camera;
      Object.assign(c, { left: -span, right: span, top: span, bottom: -span, near: 0.5, far }); c.updateProjectionMatrix();
      light.color.setRGB(color.x, color.y, color.z); light.intensity = Math.PI * scale;
      light.target.updateMatrixWorld();
      return d;
    };
    place(sun, shared.sunDirection.value, this.world.softness, reach, shared.sunColor.value, 1);
    this.skyBase ??= new THREE.Vector3();
    this.skyBase.copy(this.world.skyDirection ?? shared.skyDirection.value);
    const d = place(sky, this.skyBase, 0.85, Math.min(reach, 5), shared.skyColor.value, 1);
    shared.skyDirection.value.copy(d);
  }

  sample(jitter) {
    const { renderer, camera, frame, shared } = this, i = this.index++;
    const position = camera.position.clone(), turn = camera.quaternion.clone(), base = shared.skyDirection.value.clone();
    this.world.skyDirection = base;
    this.aim(jitter);
    if (jitter) {
      camera.setViewOffset(this.width, this.height, halton(i + 1, 2) - 0.5, halton(i + 1, 3) - 0.5, this.width, this.height);
      if (this.aperture > 0 && this.focusPoint) {
        const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(turn), distance = this.focusPoint.clone().sub(position).dot(forward), target = position.clone().addScaledVector(forward, distance);
        const a = halton(i + 1, 11) * Math.PI * 2, r = Math.sqrt(halton(i + 1, 13)) * this.aperture;
        camera.position.addScaledVector(new THREE.Vector3(1, 0, 0).applyQuaternion(turn), Math.cos(a) * r).addScaledVector(new THREE.Vector3(0, 1, 0).applyQuaternion(turn), Math.sin(a) * r);
        const up = new THREE.Vector3(0, 1, 0).applyQuaternion(turn); camera.up.copy(up); camera.lookAt(target); camera.up.set(0, 1, 0);
      }
    } else camera.clearViewOffset();
    camera.updateMatrixWorld();
    renderer.setRenderTarget(frame); renderer.setClearColor(0, 1);
    renderer.render(this.scene, camera);
    if (this.sun.shadow.map) { shared.sunMap.value = this.sun.shadow.map.texture; shared.skyMap.value = this.sky.shadow.map.texture; }
    camera.position.copy(position); camera.quaternion.copy(turn);
    shared.skyDirection.value.copy(base);
    this.world.skyDirection = null;
  }

  paint(samples) {
    const { scene, renderer, world } = this, particles = [world.snow, world.puff, world.embers].map((p) => p.mesh);
    this.backdrop.visible = false;
    for (const o of this.set) o.visible = !particles.includes(o);
    for (const o of this.cast) this.shown.set(o, o.visible), o.visible = false;
    this.begin();
    for (let i = 0; i < samples; i++) { this.sample(true); this.gather(); }
    this.plate?.dispose();
    this.plate = new THREE.WebGLRenderTarget(this.width, this.height, { type: THREE.HalfFloatType, depthBuffer: false });
    this.add.uniforms.t.value = this.sum.texture; this.add.uniforms.k.value = 1 / samples; this.blit(this.add, this.plate, true); this.add.uniforms.t.value = this.frame.texture;
    this.backdrop.material.uniforms.plate.value = this.plate.texture;
    for (const o of this.set) o.visible = particles.includes(o);
    for (const o of this.cast) o.visible = this.shown.get(o);
    this.backdrop.visible = true;
    scene.updateMatrixWorld(); renderer.setRenderTarget(null);
  }

  begin() { this.blit(this.add, this.sum, true); this.renderer.setRenderTarget(this.sum); this.renderer.setClearColor(0, 0); this.renderer.clear(); this.taken = this.index = 0; }

  gather() { this.add.uniforms.t.value = this.frame.texture; this.add.uniforms.k.value = 1; this.blit(this.add, this.sum); this.taken++; }

  meter(blend = 1) {
    const m = this.mips.at(-1), pixels = this.pixels(m);
    this.renderer.readRenderTargetPixels(m, 0, 0, m.width, m.height, pixels);
    this.expose(m, pixels, blend);
  }

  async observe(blend) {
    if (this.observing) return;
    this.observing = true;
    const m = this.mips.at(-1);
    this.expose(m, await this.renderer.readRenderTargetPixelsAsync(m, 0, 0, m.width, m.height, this.pixels(m)), blend);
    this.observing = false;
  }

  pixels({ width, height }) { return this.buffer?.length === width * height * 4 ? this.buffer : (this.buffer = new Uint16Array(width * height * 4)); }

  expose(m, pixels, blend) {
    const size = m.width * m.height, scale = 1 / Math.max(1, this.taken);
    const lights = [];
    for (let i = 0; i < size; i++) {
      const c = [0, 1, 2].map((k) => THREE.DataUtils.fromHalfFloat(pixels[i * 4 + k])), x = (i % m.width + 0.5) / m.width - 0.5;
      const copies = Math.abs(x) < 0.2 ? 3 : 1;
      for (let n = 0; n < copies; n++) lights.push((0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) * scale);
    }
    lights.sort((a, b) => a - b);
    const want = THREE.MathUtils.clamp(THREE.MathUtils.lerp(0.44, 0.098, this.shared.night.value) / Math.max(lights[Math.floor(lights.length * 0.86)], 1e-3), 0.12, 1.9);
    this.gain = this.gain ? this.gain * Math.pow(want / this.gain, blend) : want;
  }

  show(target = null, adapt = 1) {
    const { mips, down, up, finish } = this;
    this.add.uniforms.k.value = 1;
    let source = this.sum.texture, w = this.width, h = this.height;
    const scale = 1 / Math.max(1, this.taken);
    mips.forEach((m, i) => { down.uniforms.t.value = source; down.uniforms.px.value.set(1 / w, 1 / h); down.uniforms.first.value = 0; this.blit(down, m, true); source = m.texture; w = m.width; h = m.height; });
    if (adapt > 0) this.meter(adapt);
    for (let i = mips.length - 2; i >= 0; i--) { up.uniforms.t.value = mips[i + 1].texture; up.uniforms.px.value.set(1 / mips[i + 1].width, 1 / mips[i + 1].height); this.blit(up, mips[i]); }
    finish.uniforms.t.value = this.sum.texture; finish.uniforms.glow.value = mips[0].texture; finish.uniforms.exposure.value = this.world.exposure * scale * this.gain * this.lift; finish.uniforms.time.value = this.shared.time.value % 17; finish.uniforms.fade.value = this.fade; finish.uniforms.share.value = scale;
    this.blit(finish, target);
    this.renderer.setRenderTarget(null);
  }
}
