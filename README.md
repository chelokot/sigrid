# Sigrid

![Sigrid](saga/release/Portrait.jpg)

The current character, her world and the live webcam mask are in [`saga/`](saga/README.md). To see her: `saga/play.sh`. Everything below describes the first version.

# Jiggle Lab

Sigrid is an adult Viking built procedurally in Blender. The web viewer opens on **Sway**. Drag to orbit, click the character to send a ripple across the surface, and switch between the studio and the playable fjord.

Open `release/Sigrid.html` in a WebGL 2 browser. It contains the GLB, four original reference images and the renderer. It works offline. To generate it from the exported model run `npm ci` and `npm run pack` in the project root.

`release/Sigrid.mp4` opens with the original studio sequence, shows the dark two-piece and both tunics, follows the run and jump in slow motion and ends by the fjord. To render a contact sheet sequence, run `node viewer/reel.js draft`. For the full film, run `node viewer/reel.js` then `ffmpeg -framerate 30 -i frames/%04d.jpg -c:v libx264 -pix_fmt yuv420p -crf 16 -movflags +faststart release/Sigrid.mp4`.

Open `release/Sigrid.blend` for the reference outfit or `release/Tunic.blend` for the field outfit. Press Space to play the baked Sway loop. The other outfits and the armature are hidden in the Outliner. The five cameras are orthographic. Use the web viewer for interactive springs and surface ripples. The raw asset in `output/sigrid` keeps all layers visible and all tracks muted.

**Compare** places the artwork over a posed 3D model. Choose front three-quarter, side, rear three-quarter or back, then drag the divider to inspect the alignment. Each view sets the camera and limb rotations on the same mesh. **Done** restores the previous outfit, pose and camera. The four images were generated separately and disagree in places.

**Face → Fullness** blends between a leaner face at 0, the sculpted cheeks and jaw at 60 and the rounder version at 100. It works during expressions, blinking and motion. The GLB and editable scene use the middle sculpt by default.

**Dress** switches to the embroidered wrap tunic. **Outfit → Classic** restores the previous teal tunic. **Bikini** returns to the reference outfit. **View → Portrait lighting** switches between the portrait and neutral studio rigs. **Compare** always uses neutral light. **J** toggles secondary motion during playback. Try Leap at ¼ speed or switch between Sway and Run. **H** hides the controls. Click Show controls or press H again to restore them.

## Files

| File | What it is |
|---|---|
| `output/sigrid/sigrid.glb` | Body, eyes, hair with lashes and a woven braid, 14 outfit pieces and 12 animations. Bone `extras` store the spring settings. Armature `extras` store colliders, each clip’s `travel` speed in m/s and the `leap` takeoff, landing and exit times in seconds. |
| `output/sigrid/sigrid.fbx` | The same asset for Unity or Unreal. Every animation is a separate take. |
| `output/sigrid/sigrid.blend` | Editable source with packed textures. Each animation is a muted NLA track; unmute one to preview it. |
| `output/sigrid/sigrid_*.png` | Textures: skin 2048², outfit 2048², hair 1024², eyes 512². |
| `viewer/index.html` | Jiggle Lab source. The raw development page loads Three.js from a CDN. |
| `viewer/studio.js`, `viewer/views.js` | Studio lighting, foot contact shadows and reference alignment. |
| `viewer/dynamics.js` | Springs, surface ripples and garment contacts. |
| `viewer/world.js`, `viewer/fjord.js` | Walkable landscape, shoreline, longship, birds, moving water and reflections. |
| `viewer/player.js` | Play mode: third-person controller, camera and clip state machine. |
| `game/` | Earlier Godot client with its own world, solver and export pipeline. |

The exported meshes total 125,436 triangles across all outfit pieces and the character.

The body retains dense geometry at the hands, feet, facial features, breasts and crotch. Other regions are subdivided, shaped with `charforge/characters/sigrid_detail.npy` and decimated. Normals blend faceted and smooth shading by region.

The Blender rig has 95 bones, including 24 soft-tissue springs, 12 hair springs and 6 eye and eyelid bones. The GLB skin lists 96 joints including the exporter’s `neutral_bone`. Where more than four bones affect a vertex, the exporter fits four weights against sampled poses, then restores the full editable weights for FBX and Blender.

**Outfit pieces** are separate objects. The field set uses `Bottom`, `Boots`, `Bracers`, `Belt`, `Skirt` and `Mantle`. Classic replaces the last three with `ClassicBelt`, `ClassicSkirt` and `ClassicMantle`. Their original cut, per-face materials and texture coordinates are stored in `charforge/characters/sigrid_classic.npz` and fitted to the same rig at build time. The remaining pieces are `Breastband`, `Panties`, `Top`, `Helmet` and `Axe`. `Top` and `Bottom` are the matching set from the artwork.

**Animations:** all run at 30 fps and are in place; the cyclic ones loop seamlessly. Timing comes from monotone splines, so poses flow into each other without stops.

| Clip | What happens |
|---|---|
| `Idle` | Contrapposto weight shift with a hand on the hip, and breathing. |
| `Sway` | Four-second loop. The head leads the shoulders, the pelvis counter-rotates and the wrists trail the change of direction. |
| `Walk` | Heel strike → flat → heel lift with the toes bending → toe-off. |
| `Run` | A 20-frame cycle at 3.95 m/s with a forward lean, opposite arm drive, compression and flight between contacts. |
| `Crouch` | Low ready stance with breathing. |
| `Sneak` | Crouched walk with short, soft steps. |
| `Jump` | Anticipation, push-off onto the toes, flight with pointed feet, then a landing that absorbs the impact. |
| `Leap` | A running takeoff on the right foot, 16 frames airborne, then a left-foot landing. The player can mirror the clip to match the current stride. |
| `Squat` | One smooth deep squat with the arms reaching forward for balance. |
| `Split` | A straddle split lowered with the hands sliding from thighs to knees to the floor. She sits upright with her palms planted beside her hips, leans into a stretch, then loads her half-bent arms and pushes explosively back up to standing. |
| `Kick` | Guard → chamber → snap high front kick on a slightly bent support knee. |
| `Punch` | Guard → cocked → right cross with a torso twist → back to guard. |

**Automatic clip removal:** baking checks every frame.
1. The forearm and hand vertices are tested against the deformed body, excluding that arm, and against the tight garments.
2. Any penetration becomes a small rotation at the shoulder.
3. The corrections are dilated and smoothed over time, so they never pop. Symmetric clips mirror them.

The build prints the correction per clip.

**Secondary motion:** a procedural layer runs on top of every clip.
- The lower-back curve follows the pelvis tilt.
- The spine flexes and the neck counters with the pelvis's vertical and sideways acceleration.
- Breathing loops seamlessly.

**Elbows:** the arm solver never bends an elbow backwards. The upper-arm twist follows a natural elbow direction, so fast arm swings rotate instead of flipping.

## Face

**Bones:** `eye_l`/`eye_r` sit at the eyeball centres. `lid_upper_*`/`lid_lower_*` also pivot there.
- **Eyelids:** they turn over the eye sphere, so a blink stays one even arc at every moment. A morph target would cut straight through the eyeball halfway.
- **Weights:** the lid weights fall off away from the lid edge, and each part of the edge is scaled so the whole edge meets at full closure.
- **Lashes:** they ride the upper lid bone.
- **Eye data:** each eye mesh carries `extras.iris`: centre, gaze axis, radius, pupil and iris angles, and the lid closing angles.

**Morph targets:** generated from the face geometry, so they transfer to other characters.
- **Fullness** in the Face tab changes cheek volume, the jawline and the taper of the chin. At 60 the model uses its sculpted basis. At 0 the `Lean` shape has full weight, at 100 the `Round` shape does. These shapes are separate from expressions and leave the eyelid margins in place.
- Body: `Squint`, `Press` (lips), `Flare` (nostrils), `Smile`, `Frown`, `BrowDown` (knit and lower), `BrowUpL`, `BrowUpR`, `BrowSad` (inner brows up) and `Crinkle` (cheek raise and crow's feet).
- Hair: every lash is bound to the lid-edge vertex at its root — it copies that vertex's bone weights and its offset in every expression shape — so lashes stay on the lid through blinks, squints and brow moves.

**Baked face curves:** every clip carries effort curves for `Press`, `Squint` and `Flare`, derived from the motion (pelvis acceleration, limb angular speed) plus breathing.

**Mood system (viewer, Face tab):** there are Joy, Anger, Sadness, Surprise and Doubt sliders, plus presets such as Rage, Shy joy and Suspicious. A mood drives expression and behaviour:
- **Face:** each mood mixes the morph targets. Anger lowers and knits the brows. Joy smiles and crinkles the eyes. Doubt raises one brow, and a smile flickers when joy is present too.
- **Breathing:** it adds chest rotation on top of the clip. Anger breathes faster and deeper, sadness sighs.
- **Gaze:** anger and doubt make the eyes more restless. Doubt and sadness look away more often.
- **Blinking:** anger stares, doubt blinks more, sadness blinks slower and lowers the lids.
- **Micro-expressions:** short twitches of the brows, lips or smile, more frequent under doubt or anger.
- **Pupils:** they dilate with surprise, anger and effort.

The clip's own effort curves add on top of the mood.

**Per-frame deformation (viewer):** the flesh ripple, garment contact and neck tendons are fed to the shader through a `deform` vertex attribute added before skinning. three.js builds its morph-target texture only once, so morph targets cannot carry per-frame data.

## Jiggle Lab

```bash
python3 -m http.server 8765
```

Open `http://127.0.0.1:8765/viewer/`.

- Pick an animation.
- Speed and time scale (slow motion) have sliders.
- The jiggle has sliders for amount, softness, bounciness and gravity.
- The skin-ripple layer has its own sliders for amount, rate and flow.
- Each body region can be switched off: breasts, glutes, thighs, hips, belly, arms, calves, braid.
- Click the body to poke it; the impulse goes to the springs and the skin ripples. Hop, Slap and Shake send impulses too.
- Rendering:
  - Skin uses a matte physical material with a subsurface-scattering approximation: warm light bleeds through at thin edges. A "Skin scatter" slider controls it.
  - Ambient occlusion (GTAO) is on by default. Depth of field is an optional DOF toggle, off by default because it also softens the character. Post-processing runs with 4× MSAA.
  - A final contrast and saturation pass stands in for Blender's "AgX Medium High Contrast" look.
  - Studio uses neutral lights and a grey backdrop. Fjord uses AgX tone mapping and a separate contrast and saturation pass.
- A low-poly Nordic scene: sky dome with sun glow and clouds, hills, a paved plaza, a dirt path with stepping stones to a longhouse, a fence, a stone circle, a runestone, a campfire with flickering light, pines and birches, mossy rocks, bushes and wind-swept grass with flowers. A full-length mirror stands at the plaza edge. It has image-based lighting from the sky, a warm key light with soft shadows, a cool rim light and fog.
- Neck tendons tense with head rotation and effort: the side opposite the turn bulges.
- Outfit presets (Nude, Underwear, Bikini, Dressed, Warrior) toggle whole sets. Each piece also has its own switch. The tunic and shoulder strap share the exported mesh name `Mantle`. Dressed adds `Bottom`, `Belt`, `Skirt`, `Boots` and `Bracers`. Two damped anchors let the hem trail the legs while keeping the waist fixed.
- Skin that is fully covered by a tight garment is not drawn, so it can't poke through. With the helmet on, the hair above its rim is tucked inside the skull, so no render pass (shadows, ambient occlusion) sees it.
- Thighs, calves and arms push the Belt, Skirt and Mantle out of the way. They also push the soft flesh of other body parts, so a high kick dents the belly instead of passing through it.
- **Play as Sigrid** switches to play mode:
  - WASD or arrows move relative to the camera, Shift runs, Ctrl or C crouches (moving while crouched sneaks), F punches. Space triggers Jump at rest or Leap in motion. Keep Shift and W held to continue the run after landing.
  - The mouse turns the camera and the wheel zooms. V or F5 toggles the camera between behind-above and in-front-above.
  - Esc frees the mouse and pauses. A click captures it again, and "Back to lab" leaves play mode.
  - Play mode asks for fullscreen with a keyboard lock where the browser supports it (Chromium), so Ctrl+W can't close the tab. Without the lock, use C to crouch.
  - Ground speed follows each clip's `travel` speed and the playback rate. The punch plays on the upper body only, so it works while walking or running. She collides with trees, rocks, the house, the fence and the mirror.
- Camera presets are placed relative to bones, so they fit any character. There is also a follow-body camera, a turntable, faceted shading and spring markers.

## Verifying the export

Run these checks after building the GLB and packing the offline viewer. The browser check needs Playwright Chromium or its executable path in `CHROMIUM`. The image comparison needs NumPy and OpenCV.

```bash
npm test
node viewer/review.js
python3 viewer/measure.py release/review
for check in contour cloth blink; do
  blender --factory-startup -b --python-exit-code 1 -P charforge/tests/$check.py -- output/sigrid/sigrid.glb || exit 1
done
blender -b output/sigrid/sigrid.blend --python-exit-code 1 -P charforge/tests/packing.py
blender -b output/sigrid/sigrid.blend --python-exit-code 1 -P charforge/tests/stride.py
```

The browser check saves the canvas directly at 1086 × 1448 with the reference overlay excluded. `measure.py` estimates foreground from the warm colour of the character and fills holes. It reports silhouette intersection over union, the share of the foreground union within a CIELAB distance of 10, and mean colour distance inside the intersection. Each view has equal weight. These measurements depend on lighting and registration. The geometry tests instead reimport the asset and inspect landmark positions, mesh contacts and eyelid closure.

## Godot game (`game/`)

Godot builds its own scenes and materials from scripts. The new reference comparison, fjord and web dynamics are specific to the three.js client. Rebuild Godot’s baked assets separately to pick up a new model.

```bash
game/build.sh
```

`build.sh` does four things:
1. Imports the project.
2. Bakes `baked/sigrid.scn` and `baked/world.scn` from `output/sigrid/sigrid.glb`.
3. Exports `build/web/`, `build/linux/sigrid.x86_64` and `build/windows/sigrid.exe`.
4. Needs `godot` 4.7.2 on the `PATH`, with the export templates installed.

Run the editor build with `godot --path game`. Serve `game/build/web/` over HTTP. The web build is single-threaded, so it needs no special headers.

**Baking (`tools/`, offline, headless):**
- `character_baker.gd` loads the glb with `GLTFDocument` and does all per-vertex work once:
  - welding, ripple neighbours and neck-tendon masks;
  - skin-hiding masks per garment (eroded by two rings) and garment coverage;
  - limb-pusher exemptions and the helmet hair tuck;
  - eye-local positions for the pupil.
  
  The results go into custom vertex attributes and float data textures. Textures are stored as WebP-compressed `PortableCompressedTexture2D`.
- `world_baker.gd` builds the world with the same seeded layout as `viewer/world.js`: terrain, plaza, path, longhouse, fence, stone circle, campfire, mirror frame, trees, rocks, bushes and clouds. The static geometry is merged into one mesh. The grass is a MultiMesh buffer, and its tints are a texture read by `INSTANCE_ID`.

**Runtime (`scripts/`):**

| Part | Where it runs |
|---|---|
| Springs (`springs.gd`) | Godot’s `SkeletonModifier3D` applies spring movement after animation. |
| Face (`face.gd`) | `SkeletonModifier3D` before the springs: gaze, blinks, lids, breathing, moods, blend shapes and pupil dilation. |
| Skin ripple | GPU. Two ping-pong `SubViewport` passes (`flesh_step.gdshader`) integrate the per-vertex waves. Each pass skins the vertex from three frames of bone matrices to get its acceleration. |
| Limb push, neck tendons, skin hiding, helmet tuck | The vertex and fragment shaders (`skin`, `garment`, `hair`). |
| Animation | An `AnimationTree`: a transition for the clips, a one-shot jump, and a one-shot punch filtered to the upper body. |
| Mirror | A planar reflection camera with an off-axis frustum, rendered only while the mirror is on screen. |
| Lab UI, orbit camera, play mode | `lab_ui.gd`, `orbit.gd`, `player.gd`. |
| Shader warm-up | Behind the loading screen, every garment is worn and four views (the whole world from above, plus front, mirror and back) are drawn once. Pipelines compile before the first interaction, so dressing or turning the camera doesn't hitch. |

CPU cost per frame is about 0.5 ms for the springs, 0.02 ms for the face and 0.2 ms to upload the deformation data (`tools/profile.gd`). On an Intel Iris Xe the native build holds the 144 Hz monitor cap at 1080p.

**Checks:**
- `godot --path game -s res://tools/check.gd` runs the real scene and verifies:
  - ripple reaction and settling;
  - spring and braid swing, smile and blinks;
  - skin hiding and the helmet tuck;
  - no frame over 50 ms when changing outfits and cameras after the warm-up;
  - walk, run, jump, punch, crouch, sneak, the camera flip, and leaving play mode.
- `-- --bench` prints the frame time.
- `-- --shot=path.png [--outfit=Warrior] [--preset=Face | --look=x,y,z,tx,ty,tz,fov]` saves a screenshot.

**Web build differences:** the web build uses the Compatibility (WebGL 2) renderer. It has no screen-space ambient occlusion, no clearcoat on the eyes and no sky reflections, which that renderer tints purple. It uses exponential fog because it has no depth fog. The native builds use Forward+ (Vulkan) with SSAO. A poke hits the body collider capsules instead of the exact mesh.

## Jiggle model (for porting to an engine)

Every jiggle bone carries `extras.jiggle`, a JSON string:

```json
{"frequency": 1.5, "damping": 0.12, "gravity": 0.6, "limit": 34, "translate": 0.6, "squash": 0.35, "length": 0.075}
```

**Bones:**
- Breasts, as a two-stage chain: `breast_l/r` → `breast_tip_l/r`.
- Glutes: `glute_l/r`, `glute_low_l/r`.
- Thighs use `thigh_front_l/r`, `thigh_back_l/r`, `thigh_inner_l/r` and `thigh_outer_l/r`.
- Hips use `hip_l/r`. The lower abdomen follows `belly` via `belly_lower` with a 45 ms time constant.
- Upper arms: `arm_jiggle_l/r`. Calves: `calf_jiggle_l/r`.
- The main braid uses `braid_01..06`. Two face locks use `braid_lock_0_01..03` and `braid_lock_1_01..03`.

Each soft-tissue bone takes its skin weight **only from its parent bone**, inside a smooth surface falloff. With no jiggle the deformation is therefore exactly the original skinning. Joints never tear, even in splits and kicks.

**Solver, per bone (see `Spring` in the viewer):**
1. Put the bone back at its animated rest pose. Its tail is the goal.
2. Derive acceleration from the animated goal. Integrate the damped response in steps of at most 1/240 second. Apply greater resistance along the surface normal and compensate for gravity in the bind pose.
3. Soft tissue gets a second, faster stage that follows the first. The two cascaded stages give the overshoot-then-wobble feel.
4. Limit the displacement using the bone length and angular limit. Remove outward velocity when the simulation reaches its travel limit.
5. Apply the result three ways:
   - rotate the bone toward the point;
   - slide it by `translate` × displacement;
   - scale it for volume-preserving squash and stretch (`1/√s, s, 1/√s`).

**Coupling and collisions:**
- Neighbouring regions are lightly coupled, so flesh drags its neighbours: left/right breasts, left/right glutes, glute/lower glute, the three thigh masses, hips/glutes and belly/breasts/hips.
- Hair chains collide with the body capsules in the armature `extras.colliders` (bone, length, radius), skipping capsules a bone already rests inside. The ponytail is draped by gravity onto the shoulder at build time.
- The breasts collide with the arm capsules.

**Skin ripple (viewer only):** a per-vertex second layer adds surface waves on top of the bones.
1. Soft vertices come from the jiggle weights.
2. They are CPU-skinned and pulled toward their skinned positions by damped springs, with neighbour coupling so waves travel across the surface.
3. Transform the offset into local space for the GPU’s `deform` vertex attribute. Suppress visible ripples under fitted garments.

## Colour grading and demo render

The skin, hair and outfit textures are colour-graded at bake time (hue, saturation, value) from `GRADE` in the character file. The engine, the viewer and renders therefore all get the same look. The skin's roughness and subsurface settings come from `SKIN_MATERIAL`.

`charforge/demo.py` renders the hero image in Cycles: a custom pose with the axe in hand, light-linked character lighting, mist and depth of field. It never modifies the game asset.

```bash
blender -b output/sigrid/sigrid.blend -P charforge/demo.py -- output/sigrid/sigrid_demo.jpg
```

## Rebuilding

The build needs **Blender 4.2** and the **MPFB 2.0.17** extension (MakeHuman for Blender).

```bash
blender --command extension install-file -r user_default -e assets/downloads/mpfb-2.0.17.zip
blender -b -P charforge/build.py -- sigrid output/sigrid
mkdir -p release
blender -b output/sigrid/sigrid.blend --python-exit-code 1 -P charforge/studio.py -- release/Sigrid.blend
blender -b output/sigrid/sigrid.blend --python-exit-code 1 -P charforge/studio.py -- release/Tunic.blend Dressed
```

## Pipeline (`charforge/`)

| Module | Role |
|---|---|
| `human.py` | Makes an MPFB human from `MACRO` + `TARGETS`. Adds the `game_engine_with_breast` rig with artist skin weights. Pulls the eyes out of the helper geometry. |
| `muscles.py` | Surface-anchored SDF muscle volumes (abs, delts, quads, calves…) pushed out along normals for definition. |
| `skin.py` | Procedural skin painting from MakeHuman UV masks and 3D landmarks. Covers tone, flush, cavity/AO, freckles, blush and contour, lips, brows, liner, eyeshadow, areolae, vulva shading and nails. Also carves a modest vulva. |
| `eyes.py` | Eyeballs and painted irises with catchlights. |
| `face.py` | Shapes the facial planes and nose, smooths local normals, fits eyelids and builds the expression and fullness controls. |
| `contour.py`, `torso.py` | Shape the pelvis, thigh sweep, shoulders, arms and abdomen before fitting clothing. |
| `hair.py` | Sculpt swept locks, weave three strands down the shoulder, fit lashes to the lids and bake local occlusion between strands. |
| `gear.py`, `wardrobe.py` | Fit garments around the body, shape the boots and trim, paint the atlas and distribute skirt weights between the pelvis and thighs. |
| `cutout.py` | Garments cut out of the body surface by a region function. Triangles near the cut are refined so narrow bands survive, then the shell is lifted off the skin and relaxed so it spans hollows like real fabric. |
| `jiggle.py` | Jiggle bone placement, parent-only weight transfer, breast tip chains, physics tags and colliders. |
| `motion.py` | Procedural animation: monotone-spline keyed poses and procedural gaits with a foot-roll model, driven through analytic 2-bone IK with pole-aligned twist and baked to FK keys. |
| `build.py` | Orchestration, texture baking and export. |

## Making another character

1. Copy `charforge/characters/sigrid.py`.
2. Change what differs:
   - `MACRO` (gender, age, muscle, weight, height, cup size);
   - MakeHuman `TARGETS`;
   - `MUSCLES`;
   - `SKIN` colours;
   - `HAIR`;
   - `OUTFIT`;
   - `JIGGLE`.
3. Run the build with the new name.

Rig, animations, jiggle, viewer and export are shared. A bearded male Viking starts from `gender: 1.0`. A different hairstyle is mostly a new `HAIR` spec: scalp lobes, bun, temple braids and ponytail are all data.

## Licensing notes

- The MakeHuman base mesh, targets, rig and weights used through MPFB are CC0.
- MPFB's GPL code only runs at build time. It is not part of the exported asset.
- Everything in `output/` is procedurally generated for this project.
