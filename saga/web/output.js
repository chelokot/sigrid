import * as THREE from "three";

export const WIDTH = 1280, HEIGHT = 720;
const SIZE = WIDTH * HEIGHT * 2;

export class Output {
  constructor(view) {
    this.view = view; this.gl = view.renderer.getContext(); this.taken = false; this.sent = 0; this.spare = [];
    this.courier = new Worker(new URL("courier.js", import.meta.url), { type: "module" });
    this.courier.onmessage = ({ data }) => { if (data) { this.sent++; this.spare.push(data); } else this.spare = [0, 1, 2].map(() => new ArrayBuffer(SIZE)); };
    this.picture = new THREE.WebGLRenderTarget(WIDTH, HEIGHT, { depthBuffer: false });
    this.packed = new THREE.WebGLRenderTarget(WIDTH / 2, HEIGHT, { depthBuffer: false });
    this.buffer = this.gl.createBuffer();
    this.gl.bindBuffer(this.gl.PIXEL_PACK_BUFFER, this.buffer); this.gl.bufferData(this.gl.PIXEL_PACK_BUFFER, SIZE, this.gl.STREAM_READ); this.gl.bindBuffer(this.gl.PIXEL_PACK_BUFFER, null);
    const pass = (body) => new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, depthTest: false, depthWrite: false, uniforms: { t: { value: this.picture.texture } }, vertexShader: "void main() { gl_Position = vec4(position.xy, 0., 1.); }", fragmentShader: `precision highp float; uniform sampler2D t; out vec4 o; void main() { ivec2 at = ivec2(gl_FragCoord.xy); ${body} }` });
    this.plain = pass("o = texelFetch(t, at, 0);");
    this.pack = pass(`at = ivec2(at.x * 2, ${HEIGHT - 1} - at.y); vec3 a = texelFetch(t, at, 0).rgb, b = texelFetch(t, at + ivec2(1, 0), 0).rgb, m = (a + b) * .5, luma = vec3(.299, .587, .114); float y = dot(m, luma);
      o = (vec4(16., 128., 16., 128.) + vec4(219., 224., 219., 224.) * vec4(dot(a, luma), (m.b - y) / 1.772, dot(b, luma), (m.r - y) / 1.402)) / 255.;`);
  }

  show(here) {
    this.view.show(this.picture, 0);
    if (here) this.view.blit(this.plain, null);
  }

  send() {
    const { gl, buffer, spare } = this;
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
    if (this.taken) { const frame = spare.pop(); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, new Uint8Array(frame)); this.courier.postMessage(frame, [frame]); }
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    this.taken = false;
  }

  take() {
    const { view, gl, buffer } = this;
    if (!this.spare.length) return;
    view.blit(this.pack, this.packed); view.renderer.setRenderTarget(this.packed);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
    gl.readPixels(0, 0, WIDTH / 2, HEIGHT, gl.RGBA, gl.UNSIGNED_BYTE, 0);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.flush();
    this.taken = true;
  }
}
