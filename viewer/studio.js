import * as THREE from "three";

const radians = THREE.MathUtils.degToRad;

export function studioRig() {
  const rig = new THREE.Group();
  rig.add(new THREE.HemisphereLight(0xfff9f4, 0xf3e7e4, 1.27));
  function light(color, power, x, y, z) {
    const source = new THREE.DirectionalLight(color, power);
    source.position.set(x, y, z);
    source.target.position.y = 1;
    rig.add(source, source.target);
    return source;
  }
  const key = light(0xfffaf3, 3.45, -1.3, 4.6, 3.8);
  key.castShadow = true;
  key.shadow.intensity = 0.43;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.00015;
  key.shadow.normalBias = 0.003;
  Object.assign(key.shadow.camera, { left: -1.6, right: 1.6, top: 1.6, bottom: -1.6, near: 1, far: 9 });
  light(0xdceaff, 0.85, 3, 2, 2);
  light(0xffedd8, 2.35, 2, 3.2, -3);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(18, 18), new THREE.ShadowMaterial({ opacity: 0.095 }));
  const soles = Array.from({ length: 4 }, () => new THREE.Vector3(0, 1, 0));
  floor.material.onBeforeCompile = shader => {
    shader.uniforms.soles = { value: soles };
    shader.vertexShader = "varying vec2 ground;\n" + shader.vertexShader.replace("#include <project_vertex>", `#include <project_vertex>
      ground = (modelMatrix * vec4(position, 1.)).xz;`);
    shader.fragmentShader = `varying vec2 ground;
      uniform vec3 soles[4];
      float contact(vec3 heel, vec3 ball) {
        vec2 axis = ball.xz - heel.xz;
        float u = clamp(dot(ground - heel.xz, axis) / max(dot(axis, axis), .00001), -.08, 1.21);
        vec3 foot = mix(heel, ball, u);
        float lift = max(0., foot.y - mix(.085, .037, u));
        float d = distance(foot.xz, ground) / (.078 + lift * .3);
        return exp(-lift * 12.) * (.21 * exp(-d * d) + .08 * exp(-.1 * d * d));
      }
    ` + shader.fragmentShader.replace("#include <tonemapping_fragment>", `
      gl_FragColor.a += contact(soles[0], soles[1]) + contact(soles[2], soles[3]);
      #include <tonemapping_fragment>`);
  };
  function groundFeet(skeleton) {
    const bones = ["foot_l", "ball_l", "foot_r", "ball_r"].map(name => skeleton.getBoneByName(name));
    floor.onBeforeRender = () => bones.forEach((bone, i) => soles[i].setFromMatrixPosition(bone.matrixWorld));
  }
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.002;
  floor.receiveShadow = true;
  rig.add(floor);
  const canvas = document.createElement("canvas");
  canvas.width = 1536;
  canvas.height = 1024;
  const ctx = canvas.getContext("2d");
  const wash = ctx.createRadialGradient(768, 612, 80, 768, 612, 960);
  wash.addColorStop(0, "#b2b7c1");
  wash.addColorStop(0.52, "#989eac");
  wash.addColorStop(1, "#586271");
  ctx.fillStyle = wash;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const backdrop = new THREE.CanvasTexture(canvas);
  backdrop.colorSpace = THREE.SRGBColorSpace;
  return { rig, backdrop, groundFeet };
}

export function referencePose(body, view, camera, controls) {
  const { skeleton } = body;
  const feet = ["foot_l", "foot_r"].map(name => skeleton.getBoneByName(name));
  const rotations = feet.map(bone => bone.getWorldQuaternion(new THREE.Quaternion()));
  for (const [name, [spread, swing]] of Object.entries(view.pose)) {
    const bone = skeleton.getBoneByName(name);
    const parent = bone.parent.getWorldQuaternion(new THREE.Quaternion());
    const rotation = new THREE.Quaternion().setFromEuler(new THREE.Euler(
      radians(swing), 0, radians(name.endsWith("_l") ? -spread : spread)
    ));
    bone.quaternion.premultiply(parent.clone().invert().multiply(rotation).multiply(parent));
  }
  feet.forEach((bone, i) => {
    const parent = bone.parent.getWorldQuaternion(new THREE.Quaternion());
    bone.quaternion.copy(parent.invert().multiply(rotations[i]));
  });
  body.parent.updateWorldMatrix(true, true);
  const yaw = radians(view.yaw), pitch = radians(view.pitch);
  const right = new THREE.Vector3(Math.cos(yaw), 0, Math.sin(yaw));
  const up = new THREE.Vector3(Math.sin(yaw) * Math.sin(pitch), Math.cos(pitch), -Math.cos(yaw) * Math.sin(pitch));
  const normal = new THREE.Vector3().crossVectors(right, up);
  const point = new THREE.Vector3();
  let low = Infinity;
  for (let i = 0; i < body.geometry.attributes.position.count; i++) {
    body.getVertexPosition(i, point).applyMatrix4(body.matrixWorld);
    low = Math.min(low, point.dot(up));
  }
  const distance = 90;
  const height = 1448 / view.scale;
  controls.target.copy(right).multiplyScalar((543 - view.cx) / view.scale)
    .addScaledVector(up, low + (view.floor - 724) / view.scale);
  camera.position.copy(controls.target).addScaledVector(normal, distance);
  camera.near = distance - 4;
  camera.far = distance + 4;
  camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(height / (2 * distance)));
  camera.lookAt(controls.target);
  camera.updateProjectionMatrix();
}
