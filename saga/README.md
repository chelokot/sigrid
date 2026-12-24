# Sigrid Saga

![Portrait](release/Portrait.jpg)

Self-contained successor of the `viewer/` demo: a head fitted to scan-based proportions, real strand hair and fur, layered costume with simulated cloth, a furnished fjord village with sunset, aurora and blizzard, a playable third-person mode and a rendered film.

## Run it

Any GPU with WebGL 2, needs only `curl` and `python3`:

```bash
git clone --single-branch https://github.com/chelokot/sigrid
sigrid/saga/play.sh
```

The first start downloads the built model (105 MB) from [Releases](https://github.com/chelokot/sigrid/releases/tag/assets-3) with `fetch.sh`, then opens Chrome or prints the address to open. Built files stay out of git; `pack.sh` makes the packs, `packs.sha256` pins them.

## Build it

| Command | Result |
| --- | --- |
| `saga/play.sh` | Playable build in Chrome on the discrete GPU |
| `python3 saga/forge/likeness.py saga/work/base/realistic.npz saga/work/ict/m saga/work/likeness.npz` | Head: facial proportions fitted in the ICT face space, wrapped onto the body mesh, with expressions |
| `blender -b --python-exit-code 1 -P saga/forge/dump_figure.py -- saga/work` | Body, skin weights, face shapes and distance field |
| `python3 saga/forge/moves.py` | Motion clips |
| `python3 saga/forge/faces.py saga/work/faces` | `saga/assets/faces.json`: recorded facial performances (BEAT2 files of the takes named in `TAKES`, their TextGrid and `mat_final.npy` from BEAT2_Tools in `work/faces`) |
| `python3 -u saga/forge/dress.py` | `saga/assets/sigrid.{json,bin}`: skin, costume, hair, fur, axe |
| `python3 saga/forge/world.py` | `saga/assets/world/`: sky, props and textures |
| `saga/film.sh NAME 1920x1080 24 "eyes craft" "axe orbit"` | Film shots rendered on `server`, one browser per quoted group |
| `python3 saga/forge/score.py saga/work/events.json saga/work/score.wav` | Soundtrack, footsteps taken from the simulation |
| `saga/cut.sh title.png ../release/SigridSaga.mp4 NAME` | Final cut (needs an ffmpeg with libx264; on Silverblue run it on the host) |
| `node saga/clear.mjs` | After every `dress.py` and `hull.py`: rewrites the arm keys of the clips so that arms and axe pass the body on a smooth path planned over the whole clip |
| `python3 saga/forge/grasp.py`, `python3 saga/forge/hull.py` | Finger pose around the axe handle; contact samples of the body, gear and axe |
| `cd saga && node clip.mjs run,axe && python3 forge/clip.py run,axe 4 1` | Clipping audit: dumps every simulated frame of the named shots (`c_Run` for a bare clip), then checks cloth, limbs, axe and braid against the full-resolution body, joint limits and creased cloth with four workers on every frame |
| `python3 saga/forge/unrest.py run,fire 4` | Motion audit of the same dumps: hanging things that move harder than the body, gravity and wind can pull them, cloth that shivers back and forth, joints and face shapes that jump for one frame |
| `python3 saga/forge/watch.py heat.png take_*.mkv` | The same question asked of the finished film: optical flow finds whatever jerks on screen and paints it red (needs `opencv-python-headless`) |
| `node --test saga/face.test.mjs saga/slide.test.mjs saga/cloth.test.mjs saga/pose.test.mjs saga/unrest.test.mjs saga/game.test.mjs` | Smiles compared with recorded people, foot contact, cloth behaviour, arm contact, unrest and end-to-end control checks (`CDP=http://127.0.0.1:PORT` runs them in an already started Chrome) |

`web/film.js` holds the shots, `web/world.js` the moods, `web/runes.js` the rune stones, `web/sigrid.js` the character, `web/acting.js` the emotions, `web/view.js` accumulation, exposure and tone mapping.

## Face

- `web/acting.js`: a mood (`feel`) or a recorded performance (`perform`). Under both runs a loop of a person who listens in silence: small face, eye, blink and head movements that nobody has to invent.
- BEAT2 stores faces as FLAME expressions computed from ARKit weights with a fixed 51 x 103 matrix of rank 51. `forge/faces.py` inverts it, which returns the original weights with zero residual, all of them between 0 and 1. Every person's resting face is subtracted, then the weights drive the ICT shapes.
- The moods follow 3.7 hours of silence from 25 people: in a broad smile the brows sink (median 0.22) and the outer brows stay down, the cheeks rise (0.36) and the corners of the mouth differ by 0.015. `face.test.mjs` holds the smiles to the limits of these recordings.
- The pupils look 4.5 degrees outwards from the line of sight, as the measured angle kappa of real eyes (about 5 degrees); lips are sealed at rest; the lower lids rise with the cheeks.

## Mask

`./mask-native.sh` turns Sigrid into a live mask: she repeats the face, the hands with every finger and the turns of the person in front of the webcam, and the picture becomes the camera "Sigrid" for Telegram, Zoom, a browser or OBS. A native Rust program without a browser or a window. Start the mask first, then choose the camera. Keys in its terminal: B background, G green background, C learn the calm pose again, L learn the face again (10 seconds, needed once per person), 1 to 4 a helmet, 0 no helmet, Q quit.

What the person holds, she holds the viking way: a mug becomes a tankard with foam that sinks with every sip, a bottle a drinking horn, food a haunch, a golden apple or a fish on a stick, and it gets smaller with every bite. Headphones become a helmet: berserker, valkyrie, Huginn and Muninn, or Vendel.

- `camera.sh` builds and loads the v4l2loopback module for the running kernel (asks for the password after every reboot). `native/src/camera.rs` finds the webcam and the loopback device by their drivers.
- Trackers, all local, on CUDA through ONNX Runtime (`native/src/watch.rs`): GLR-Small of Google GNM v4 for 729 face points, InstantHMR for the body and its turn, FAH-S with its palm detector for 21 joints per hand, D-FINE-S (Objects365) a few times a second for the things on the table and in the hands. InstantHMR and FAH-S are licensed for non-commercial use only.
- `face.rs` fits the GNM head with 68 one-sided muscles to the face points (Gauss-Newton, points weighted by the network's own uncertainty). A person is an identity, a calm face and a residual, stored in `~/.local/share/sigrid/person.bin`.
- `lids.rs`: the face network evens the two eyes out, so a wink almost disappears. `eyes.onnx` looks at each eye alone; it was trained on blinks, where both eyes agree (`native/tools/eyenet.py`).
- `mimic.rs`: the shapes of Sigrid's face are solved directly from the face points, all 43 at once and bounded, so opposite shapes cancel out: disgust stays disgust instead of leaking into a smile. `native/tools/mimic.py` wraps the GNM head onto Sigrid and writes how every shape moves every point (`assets/mask/mimic.*`). The resting face is learned all the time, as a point in space for every mark, so leaning in or tilting the head does not raise the brows. An expression whose marks are hidden by a hand holds still, and directions the marks barely tell apart move slowly.
- `hands.rs`, `fingers.rs`: a hand is found once and then followed: a missed frame keeps the area and its motion, two hands never sit on one, and the wrists of the body tell left from right. Fists close all the way, and a pinch brings the fingertips together without letting them pass through each other.
- `tongue.rs`: no public tracker sees a tongue, so `tongue.onnx` (a few small nets that vote) looks at the mouth and says whether the tongue is out, where its tip is and where it leaves the mouth, so it can swing sideways, rise and hang. It learned from faces in FFHQ (`native/tools/tongue.py`). Sigrid's tongue is sculpted in `forge/tongue.py` from the one inside her mouth: it goes over the teeth, rests on the lower lip and hangs, and the jaw and the height follow the lips of the moment so that nothing cuts through anything. It takes near certainty to show the tongue and less to keep it.
- `keeper.rs`: decides what is in a hand. Things that stay on the table are furniture; what comes with a hand is held; the kind is a running vote, so a slice of pizza taken for a cup on one frame stays food. `loot.rs` seats every thing in one solved grip (`forge/loot.py`), sipping and biting follow the distance to the lips.
- `helm.rs`: a helmet goes on with the headphones and comes off a few seconds after them; a key puts it on without them. Models: `forge/helms.py`, grown from the outline of her head and hair, with a solid shape for the hands to feel.
- `flesh.rs`: hands against each other are measured on every vertex of their skin, because fingers are thinner than the samples of `contact.rs`. Hands that would overlap are drawn apart along the line between them by exactly the overlap, as the last step. Laced fingers are a pose of their own: `forge/weave.py` grows thin fingers to their real thickness between each other and then draws the hands apart, and the live hands move along that series.
- `puppet.rs`: gains, lids, gaze and head. The gap between the lips is measured in millimetres and reproduced exactly, so p, b and m really close the mouth. A mouth that is outside of the picture or behind a hand stays calm instead of repeating a guess.
- `steady.rs`: one filter for everything that moves. It knows the measured noise of every channel, stays deaf inside it and follows without delay outside of it. `Flow` in the same file is for the face: it learns the noise of every expression by itself and moves between a still and a quick cutoff with the whole region of the face, never in a leap.
- `arms.rs`: the palm keeps its place in the picture relative to the face, the elbow follows the body network, every finger bone follows its own joint. When a hand touches the face, the finger that touches is what lands: her own fingertip comes to the same spot on her own skin, the hand turns around it and moves away from the face by the smallest amount that keeps the rest of it out, and the elbow swings aside when the forearm would meet the chest. `contact.rs` then keeps hands out of the head, the body and each other on every frame. `forge/hull.py` leaves out the lining of the mouth, the nostrils and the eye sockets, so the surface it measures against has one skin.
- Speed: every network keeps its own thread for its whole life and warms up one after another, because a recorded CUDA graph belongs to one thread and cannot be recorded while another network runs. Run the mask only from the `release` profile: without inlining across modules cropping is about six times slower. Hands count as clean only if `examples/audit.rs` reports 0 deep frames at 0.0333, 0.05 and 0.06 s steps.
- `scene.rs` replays the draw calls recorded from the web version (`native/capture.mjs`) in OpenGL ES through EGL, `stage.rs` feeds them the live pose. After a change of shaders, costume or `FRAME` in `web/mask.js` run `node native/capture.mjs` again.
- Checks: `cargo test` (physics against the web original, a fingertip put on five spots of the face, the tongue against lips and teeth on 160 random faces, laced and meeting hands on their full skin, hands around every helmet, kernel codes), `cargo run --example audit -- SIGHTS:FRAME` (hands against the body on every frame), `cargo run --example act` (raw frames of a take, the person and Sigrid side by side), `cargo run --example rehearse` (speed on recorded frames).

### Setting it up

Linux with a webcam and a Rust toolchain. The scene and the network weights (395 MB) come from [Releases](https://github.com/chelokot/sigrid/releases/tag/assets-3). They are for research and non-commercial use only, the licence texts are inside.

```bash
saga/fetch.sh model mask
cd saga/native
cargo build --release                                          # NVIDIA, CUDA 13
cargo build --release --no-default-features --features webgpu  # AMD and Intel, through Vulkan
../mask-native.sh
```

- `../kit.sh target/release/sigrid` keeps a copy of the mask with every file it reads in `~/.cache/sigrid-native`, and `mask-native.sh` prefers it. Work in this folder then cannot break the installed mask.
- NVIDIA needs the CUDA libraries: `pip install -r tools/requirements.txt` in a venv at `~/.cache/sigrid-py/v`. An RTX laptop runs all the networks in about 16 ms per frame.
- The Vulkan build works but is slow so far: about 92 ms per frame on a busy RX 7900 XTX, roughly 10 frames a second.
- `camera.sh` builds the camera module on Fedora. Elsewhere install `v4l2loopback` from the distribution and load it before the start: `sudo modprobe v4l2loopback devices=1 video_nr=9 card_label=Sigrid exclusive_caps=1`.
- `eyes.onnx` is personal and is not published. Without it the lids follow the face points and winks are weaker. To train your own: `record.sh`, `eyecut.py`, `eyenet.py`.

### Recordings

Every start writes a take to `~/.local/share/sigrid/takes`: the camera picture, what the networks saw, every moving value on every frame and a log. Nothing leaves the computer. `--private` turns it off. A take keeps at most 1.5 GB of video, all takes together 3 GB, and filming stops when less than 4 GB of disk is left.

On exit the mask prints a report and saves it as `report.txt`: frame rate, time of every stage, shaking by body part, how often the face and hands were lost, and the worst moments with their time. `cargo run --release --example replay -- TAKE PERSON OUT [FROM TO]` runs the current code over an old take and prints the same report, so every change is measured on the same movements.

### Rebuilding the parts

1. Models go to `work/models`: [GNM and GLR](https://github.com/google/GNM) (`69a73d4`), [FAH](https://github.com/noahcao/FAH) (`4c0902a`), [InstantHMR](https://github.com/Naturalpad-studio/InstantHMR).
2. From this folder: `native/tools/fahexport.py` and `detexport.py` export the hand networks, `half.py` turns a network into half precision. `anatomy.py` writes the face muscles for `face.rs` and runs from `work`, as do the other tools that read `track/`.
3. `node native/capture.mjs` records the scene, `node native/golden.mjs` the reference motion for `cargo test`.

The browser version is still there as `./mask.sh`: MediaPipe in `web/tracker.js`, `web/puppet.js`, `web/mask.js`. A test browser must run without access to real cameras: `--use-fake-ui-for-media-stream` alone opens the webcam.

## VRM

`Sigrid.vrm` (in [Releases](https://github.com/chelokot/sigrid/releases/tag/assets-2), 140 MB) is the same character as a standard VRM 1.0 avatar: humanoid skeleton in a T-pose, 18 VRM expressions plus the ARKit names including `tongueOut`, bone gaze, spring bones for the braid, the locks and the cape, baked PBR textures. Any VRM program opens it. The game and the mask do not use this file and lose nothing to it.

Hair and fur are ribbons there and the cape hangs on bones. The originals travel in the same file as extensions listed in `extensionsUsed` only, so a program that does not know them ignores them. All indices are ordinary glTF indices, lengths are metres, positions are in the bind pose of skin 0.

| Extension | Content |
| --- | --- |
| `WAYTUBER_strands` | `groups[]`: every hair as a line. `strands` lines of `pointsPerStrand` points in a row. `POSITION` is a normalized unsigned short VEC4, place = `offset + scale * xyz`. `BINDING` is an unsigned byte VEC4 per point: joint A, joint B, share of B / 255, openness to light / 255. `STRAND` is an unsigned byte VEC4 per line: random seed / 255, width factor / 127, taper / 255, tint / 255. `thickness`, `gloss`, `windSway`, three colours from root to tip, `chains`: joints of every simulated braid. `replaces`: nodes to hide when the strands are drawn. |
| `WAYTUBER_cloth` | `cloths[]`: a grid of `rows` x `columns` particles for XPBD, `closed` if the last column meets the first. `POSITION`, `JOINTS_0`, `WEIGHTS_0` per particle, `pinnedRows` rows follow the skeleton, `massPerArea` kg/m², `stretchCompliance` and `bendCompliance` for XPBD, `damping` 1/s, `windDrag`, `thickness`. `colliderGroups` point into `VRMC_springBone`, `node` is the mesh to move, `replaces` names the springs to switch off. |
| `WAYTUBER_jiggle` | `bones[]`: soft thighs and calves as damped springs: `frequency` in Hz, `damping` ratio, `inertia`, `limitDegrees`, `translate`, `length`. |

Build it with `python3 forge/atlas.py assets work/vrm` (needs `xatlas`), `node vrm.mjs work/vrm` (bakes the procedural materials in a browser) and `cd forge && python3 vrm.py ../assets ../work/vrm ../release/Portrait.jpg Sigrid.vrm`.

## Cloth

- `web/cape.js`: the cape. A directed drape (`drape`) decides where the cape should be: deep folds from the shoulders, tilt and hem wave growing with airspeed, resting on the back when she stoops and on the snow when she crouches. An XPBD cloth cut from a flat pattern follows it with inertia, so the shape is always readable and the motion is still physical.
- `web/physics.js`: the skirt (`Cloth`), the leather strips lying on it (`Overlay`), the braid (`Chain`). The braid is a damped spring chain whose behaviour does not depend on the time step; contact takes speed away and never adds any. The skirt keeps folds after bending (plastic creases that fade over nine seconds) and damps relative motion between neighbours like friction inside a weave. When a thigh rises, the panel over it keeps its length and folds forward from the waist (`unfold`) instead of being squeezed under the belt.
- `web/contact.js`: contact. `Hull` is the posed body as oriented samples, `Veil` a height field of everything the cape must stay behind, `Arm` and `Weapon` move limbs and the axe out of the body when `clear.mjs` could not foresee the contact, `fold` bends an arm or a leg towards a goal.
- `web/fabric.js`, `web/gear.js`: thick rolled hems, fibre layers over the wool, sheen and wrinkles driven by the measured compression of the cloth.

Read while building it: [Fabric flyaways, SIGGRAPH Asia 2026](https://graphics.unizar.es/projects/Khattar2026FabricFlyaways/), [Fabric 101 for Wrinkles, SIGGRAPH Asia 2026](https://arxiv.org/abs/2609.13707), [Self-supervised Garment Dynamics with Persistent Wrinkles](https://arxiv.org/abs/2606.25065), [Estevez and Kulla, sheen](https://blog.selfshadow.com/publications/s2017-shading-course/imageworks/s2017_pbs_imageworks_sheen.pdf). None of their code is used.

`LOOK` in `forge/likeness.py` holds the facial proportions as ratios. They were chosen from average measurements over photographs of many people; no single person is reproduced. Body proportions follow the ANSUR II female averages.

## Sources

| Source | Used for | Licence |
| --- | --- | --- |
| Blender Studio Human Base Meshes 1.4.1 | Body mesh | CC0 |
| USC ICT-FaceKit (light) | Face shape space and expressions | MIT, © 2020 USC Institute for Creative Technologies |
| BEAT2 (Liu et al., EMAGE, CVPR 2024) | Facial performances, 4 excerpts of face, eye and head motion | Apache 2.0 |
| Quaternius Universal Animation Library 1 and 2 | Combat, crouch, sit, idle | CC0 |
| ACCAD Motion Capture Lab, The Ohio State University | Walk and run | CC BY 3.0 |
| FFHQ (Karras et al., NVIDIA) | Training photos for `tongue.onnx`, not included | CC BY-NC-SA 4.0 |
| D-FINE (Peng et al.), Objects365 weights | Things in the hands and headphones | Apache 2.0 |
| Poly Haven | Sky, props, trees, textures | CC0 |
| ANSUR II | Body proportions | US Army public data |
