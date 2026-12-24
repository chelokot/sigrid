(() => {
  const P = WebGL2RenderingContext.prototype, G = WebGL2RenderingContext, shapes = new WeakMap(), bound = new WeakMap();
  const store = { textures: [], buffers: [], programs: [], targets: [], renderbuffers: [], scenes: [] }, ids = new Map(), chunks = [];
  let ops = null, size = 0;
  const put = (array) => { const bytes = new Uint8Array(array.buffer, array.byteOffset, array.byteLength), at = size; chunks.push(bytes.slice()); size += bytes.length; const pad = (4 - (size % 4)) % 4; if (pad) { chunks.push(new Uint8Array(pad)); size += pad; } return [at, bytes.length]; };
  const wrap = (name, before) => { const real = P[name]; P[name] = function (...a) { before.call(this, ...a); return real.apply(this, a); }; return real; };
  const held = (gl, target) => gl.getParameter({ [G.TEXTURE_2D]: G.TEXTURE_BINDING_2D, [G.TEXTURE_2D_ARRAY]: G.TEXTURE_BINDING_2D_ARRAY, [G.TEXTURE_3D]: G.TEXTURE_BINDING_3D, [G.TEXTURE_CUBE_MAP]: G.TEXTURE_BINDING_CUBE_MAP }[target]);
  const shape = (gl, target, value) => { const t = held(gl, target >= G.TEXTURE_CUBE_MAP_POSITIVE_X && target <= G.TEXTURE_CUBE_MAP_NEGATIVE_Z ? G.TEXTURE_CUBE_MAP : target); if (t) shapes.set(t, { ...shapes.get(t), ...value }); };
  wrap("texStorage2D", function (target, levels, format, w, h) { shape(this, target, { target, levels, format, w, h, d: 1 }); });
  wrap("texStorage3D", function (target, levels, format, w, h, d) { shape(this, target, { target, levels, format, w, h, d }); });
  wrap("texImage2D", function (target, level, format, ...rest) { if (level) return; const [w, h] = rest.length >= 5 ? rest : [rest[2].width, rest[2].height]; shape(this, target, { target, levels: 1, format, w, h, d: 1 }); });
  wrap("texImage3D", function (target, level, format, w, h, d) { if (!level) shape(this, target, { target, levels: 1, format, w, h, d }); });
  wrap("generateMipmap", function (target) { const t = held(this, target), s = shapes.get(t); s.levels = Math.max(s.levels, 1 + Math.floor(Math.log2(Math.max(s.w, s.h)))); });

  const PIXELS = { [G.RGBA8]: [G.UNSIGNED_BYTE, Uint8Array], [G.SRGB8_ALPHA8]: [G.UNSIGNED_BYTE, Uint8Array], [G.R8]: [G.UNSIGNED_BYTE, Uint8Array], [G.RG8]: [G.UNSIGNED_BYTE, Uint8Array], [G.RGBA]: [G.UNSIGNED_BYTE, Uint8Array], [G.RGBA16F]: [G.HALF_FLOAT, Uint16Array], [G.R16F]: [G.HALF_FLOAT, Uint16Array], [G.RG16F]: [G.HALF_FLOAT, Uint16Array] };
  const id = (kind, object, make) => { if (!object) return -1; if (!ids.has(object)) { ids.set(object, store[kind].length); store[kind].push(null); store[kind][ids.get(object)] = make(object); } return ids.get(object); };
  const texture = (gl, object) => id("textures", object, () => {
    const s = shapes.get(object); if (!s) throw new Error("texture of unknown shape");
    const target = s.target >= G.TEXTURE_CUBE_MAP_POSITIVE_X && s.target <= G.TEXTURE_CUBE_MAP_NEGATIVE_Z ? G.TEXTURE_CUBE_MAP : s.target, unit = gl.getParameter(gl.ACTIVE_TEXTURE), keep = held(gl, target);
    gl.bindTexture(target, object);
    const params = Object.fromEntries(["TEXTURE_MIN_FILTER", "TEXTURE_MAG_FILTER", "TEXTURE_WRAP_S", "TEXTURE_WRAP_T", "TEXTURE_WRAP_R", "TEXTURE_COMPARE_MODE", "TEXTURE_COMPARE_FUNC"].map((k) => [G[k], gl.getTexParameter(target, G[k])]));
    const loose = gl.getExtension("EXT_texture_filter_anisotropic"), fine = gl.getTexParameter(target, loose.TEXTURE_MAX_ANISOTROPY_EXT);
    gl.bindTexture(target, keep);
    return { ...s, target, params, fine, object };
  });
  const pour = (gl, t) => {
    const { object, target, levels, format, w, h, d } = t; delete t.object;
    if (t.drawn || [G.DEPTH_COMPONENT16, G.DEPTH_COMPONENT24, G.DEPTH_COMPONENT32F, G.DEPTH24_STENCIL8].includes(format)) return (t.data = []);
    const [type, Kind] = PIXELS[format] ?? [G.FLOAT, Float32Array], fbo = gl.createFramebuffer(); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fbo); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.pixelStorei(gl.PACK_ALIGNMENT, 1);
    t.data = []; t.type = type;
    for (let level = 0; level < levels; level++) {
      const W = Math.max(1, w >> level), H = Math.max(1, h >> level), layers = target === G.TEXTURE_CUBE_MAP ? 6 : target === G.TEXTURE_3D ? Math.max(1, d >> level) : d, all = new Kind(W * H * 4 * layers);
      for (let k = 0; k < layers; k++) {
        if (target === G.TEXTURE_2D) gl.framebufferTexture2D(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, target, object, level);
        else if (target === G.TEXTURE_CUBE_MAP) gl.framebufferTexture2D(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, G.TEXTURE_CUBE_MAP_POSITIVE_X + k, object, level);
        else gl.framebufferTextureLayer(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, object, level, k);
        const state = gl.checkFramebufferStatus(gl.READ_FRAMEBUFFER); if (state !== gl.FRAMEBUFFER_COMPLETE) throw new Error(`cannot read texture ${format} ${w}x${h}x${d} level ${level}: ${state}`);
        gl.readPixels(0, 0, W, H, gl.RGBA, type, all.subarray(W * H * 4 * k, W * H * 4 * (k + 1)));
      }
      t.data.push(put(all));
    }
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null); gl.deleteFramebuffer(fbo);
  };
  const buffer = (gl, object, target) => id("buffers", object, () => ({ object, target }));
  const program = (gl, object) => id("programs", object, () => {
    const [vertex, fragment] = gl.getAttachedShaders(object).sort((a, b) => gl.getShaderParameter(b, gl.SHADER_TYPE) - gl.getShaderParameter(a, gl.SHADER_TYPE)).map((s) => gl.getShaderSource(s));
    const attributes = Array.from({ length: gl.getProgramParameter(object, gl.ACTIVE_ATTRIBUTES) }, (_, i) => gl.getActiveAttrib(object, i)).filter((a) => !a.name.startsWith("gl_")).map((a) => [a.name, gl.getAttribLocation(object, a.name)]);
    return { vertex, fragment, attributes };
  });
  const attachment = (gl, target, point) => {
    const ask = (what) => gl.getFramebufferAttachmentParameter(target, point, what), type = ask(gl.FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE);
    if (type === gl.NONE) return null;
    const object = ask(gl.FRAMEBUFFER_ATTACHMENT_OBJECT_NAME);
    if (type === gl.TEXTURE) { const t = texture(gl, object); store.textures[t].drawn = true; return { texture: t, level: ask(gl.FRAMEBUFFER_ATTACHMENT_TEXTURE_LEVEL) }; }
    return { renderbuffer: id("renderbuffers", object, () => { const keep = gl.getParameter(gl.RENDERBUFFER_BINDING); gl.bindRenderbuffer(gl.RENDERBUFFER, object); const r = Object.fromEntries([["format", "RENDERBUFFER_INTERNAL_FORMAT"], ["w", "RENDERBUFFER_WIDTH"], ["h", "RENDERBUFFER_HEIGHT"], ["samples", "RENDERBUFFER_SAMPLES"]].map(([k, v]) => [k, gl.getRenderbufferParameter(gl.RENDERBUFFER, gl[v])])); gl.bindRenderbuffer(gl.RENDERBUFFER, keep); return r; }) };
  };
  const target = (gl, which = gl.DRAW_FRAMEBUFFER) => {
    const object = gl.getParameter(which === gl.DRAW_FRAMEBUFFER ? gl.DRAW_FRAMEBUFFER_BINDING : gl.READ_FRAMEBUFFER_BINDING); if (!object) return -1;
    return id("targets", object, () => ({ color: attachment(gl, which, gl.COLOR_ATTACHMENT0), depth: attachment(gl, which, gl.DEPTH_ATTACHMENT) }));
  };
  const plain = (x) => (x?.length === undefined ? [Number(x)] : [...x].map(Number));
  const SAMPLERS = { [G.SAMPLER_2D]: G.TEXTURE_2D, [G.SAMPLER_2D_SHADOW]: G.TEXTURE_2D, [G.SAMPLER_CUBE]: G.TEXTURE_CUBE_MAP, [G.SAMPLER_3D]: G.TEXTURE_3D, [G.SAMPLER_2D_ARRAY]: G.TEXTURE_2D_ARRAY };
  const draw = (gl, call) => {
    if (!ops) return;
    const now = gl.getParameter(gl.CURRENT_PROGRAM), on = (x) => gl.isEnabled(x), get = (x) => gl.getParameter(x), uniforms = {}, samplers = {}, unit = get(gl.ACTIVE_TEXTURE);
    for (let i = 0, n = gl.getProgramParameter(now, gl.ACTIVE_UNIFORMS); i < n; i++) {
      const { name, size: many, type } = gl.getActiveUniform(now, i), stem = name.replace(/\[0\]$/, "");
      const spots = Array.from({ length: many }, (_, k) => gl.getUniformLocation(now, many > 1 || name.endsWith("[0]") ? `${stem}[${k}]` : name)).filter(Boolean), values = spots.map((spot) => plain(gl.getUniform(now, spot)));
      if (SAMPLERS[type]) samplers[stem] = values.map(([u]) => { gl.activeTexture(gl.TEXTURE0 + u); return texture(gl, held(gl, SAMPLERS[type])); });
      else uniforms[stem] = { type, many, value: values.flat() };
    }
    gl.activeTexture(unit);
    const p = program(gl, now), attributes = store.programs[p].attributes.map(([name, at]) => { const ask = (x) => gl.getVertexAttrib(at, x); return ask(gl.VERTEX_ATTRIB_ARRAY_ENABLED) ? { name, at, buffer: buffer(gl, ask(gl.VERTEX_ATTRIB_ARRAY_BUFFER_BINDING), gl.ARRAY_BUFFER), size: ask(gl.VERTEX_ATTRIB_ARRAY_SIZE), type: ask(gl.VERTEX_ATTRIB_ARRAY_TYPE), normalized: ask(gl.VERTEX_ATTRIB_ARRAY_NORMALIZED), integer: ask(gl.VERTEX_ATTRIB_ARRAY_INTEGER), stride: ask(gl.VERTEX_ATTRIB_ARRAY_STRIDE), offset: gl.getVertexAttribOffset(at, gl.VERTEX_ATTRIB_ARRAY_POINTER), divisor: ask(gl.VERTEX_ATTRIB_ARRAY_DIVISOR) } : { name, at, value: plain(ask(gl.CURRENT_VERTEX_ATTRIB)) }; });
    ops.push({ op: "draw", what: window.drawing ?? "", target: target(gl), program: p, uniforms, samplers, attributes, index: buffer(gl, get(gl.ELEMENT_ARRAY_BUFFER_BINDING), gl.ELEMENT_ARRAY_BUFFER), ...call,
      viewport: plain(get(gl.VIEWPORT)), blend: on(gl.BLEND) ? [gl.BLEND_SRC_RGB, gl.BLEND_DST_RGB, gl.BLEND_SRC_ALPHA, gl.BLEND_DST_ALPHA, gl.BLEND_EQUATION_RGB, gl.BLEND_EQUATION_ALPHA].map(get) : null,
      depth: on(gl.DEPTH_TEST) ? get(gl.DEPTH_FUNC) : null, write: get(gl.DEPTH_WRITEMASK), cull: on(gl.CULL_FACE) ? get(gl.CULL_FACE_MODE) : null, front: get(gl.FRONT_FACE), color: get(gl.COLOR_WRITEMASK).map(Boolean), offset: on(gl.POLYGON_OFFSET_FILL) ? [get(gl.POLYGON_OFFSET_FACTOR), get(gl.POLYGON_OFFSET_UNITS)] : null });
  };
  wrap("drawElements", function (mode, count, type, first) { draw(this, { mode, count, type, first, instances: 0 }); });
  wrap("drawElementsInstanced", function (mode, count, type, first, instances) { draw(this, { mode, count, type, first, instances }); });
  wrap("drawArrays", function (mode, first, count) { draw(this, { mode, count, type: 0, first, instances: 0 }); });
  wrap("drawArraysInstanced", function (mode, first, count, instances) { draw(this, { mode, count, type: 0, first, instances }); });
  wrap("clear", function (mask) { if (ops) ops.push({ op: "clear", target: target(this), mask, color: plain(this.getParameter(this.COLOR_CLEAR_VALUE)), depth: this.getParameter(this.DEPTH_CLEAR_VALUE) }); });
  wrap("blitFramebuffer", function (...box) { if (ops) ops.push({ op: "blit", from: target(this, this.READ_FRAMEBUFFER), target: target(this), box: box.slice(0, 8), mask: box[8], filter: box[9] }); });

  window.recorder = {
    begin(name) { ops = []; store.scenes.push({ name, ops }); },
    end(gl) {
      ops = null;
      for (const t of store.textures) if (t.object) pour(gl, t);
      for (const b of store.buffers) if (b.object) { const n = (gl.bindBuffer(gl.COPY_READ_BUFFER, b.object), gl.getBufferParameter(gl.COPY_READ_BUFFER, gl.BUFFER_SIZE)), data = new Uint8Array(n); gl.getBufferSubData(gl.COPY_READ_BUFFER, 0, data); gl.bindBuffer(gl.COPY_READ_BUFFER, null); delete b.object; b.data = put(data); }
    },
    finish() {
      const all = new Uint8Array(size); let at = 0; for (const c of chunks) { all.set(c, at); at += c.length; }
      window.taken = all; return { size, store };
    },
    slice(a, b) { let t = ""; for (let i = a; i < Math.min(b, window.taken.length); i += 32768) t += String.fromCharCode(...window.taken.subarray(i, Math.min(b, i + 32768))); return btoa(t); },
  };
})();
