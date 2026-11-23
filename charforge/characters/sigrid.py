NAME = "sigrid"

RIG = "game_engine_with_breast"

MACRO = {"gender": 0.0, "age": 0.52, "muscle": 0.95, "weight": 0.5, "proportions": 1.0, "height": 0.6,
         "cupsize": 0.75, "firmness": 1.0, "race": {"asian": 0.0, "caucasian": 1.0, "african": 0.0}}

TARGETS = {
    "pelvis/bulge-decr": 1.0, "arms/l-lowerarm-fat-decr": 0.85, "arms/l-lowerarm-scale-depth-incr": 0.6, "arms/l-lowerarm-scale-horiz-incr": 0.05,
    "arms/l-lowerarm-scale-vert-incr": 0.21, "arms/measure-lowerarm-length-decr": 0.75, "arms/measure-upperarm-circ-incr": 0.35,
    "arms/measure-upperarm-length-incr": 0.86, "arms/l-upperarm-fat-decr": 0.15, "arms/l-upperarm-scale-depth-decr": 0.09,
    "arms/l-upperarm-scale-horiz-incr": 0.45, "arms/l-upperarm-scale-vert-incr": 0.21, "arms/l-upperarm-shoulder-muscle-incr": 0.93,
    "breast/breast-point-decr": 0.3, "breast/breast-trans-up": 0.95, "breast/nipple-size-decr": 0.5, "breast/nipple-point-incr": 0.3, "breast/breast-volume-vert-up": 0.45, "breast/breast-dist-decr": 0.8,
    "buttocks/buttocks-volume-incr": 1.0, "feet/l-foot-scale-incr": 0.8, "feet/l-foot-scale-depth-decr": 0.28, "feet/l-foot-scale-horiz-incr": 0.18,
    "feet/measure-ankle-circ-decr": 0.89, "hands/l-hand-fingers-length-decr": 0.49, "hands/l-hand-scale-decr": 0.37,
    "hands/measure-wrist-circ-incr": 1.25, "hip/hip-scale-depth-incr": 0.5, "hip/hip-scale-horiz-incr": 0.24, "hip/hip-scale-vert-decr": 0.05,
    "hip/hip-trans-forward": 1.13, "hip/hip-trans-up": 1.13, "hip/hip-waist-up": 1.23, "legs/l-leg-valgus-decr": 0.34,
    "legs/l-lowerleg-fat-decr": 0.16, "legs/l-lowerleg-muscle-incr": 0.21, "legs/l-lowerleg-scale-depth-incr": 0.28,
    "legs/l-lowerleg-scale-horiz-incr": 1.0, "legs/l-lowerleg-scale-vert-decr": 0.45, "legs/lowerlegs-height-incr": 0.11,
    "legs/measure-calf-circ-incr": 0.7, "legs/measure-knee-circ-decr": 0.26, "legs/measure-lowerleg-height-incr": 0.93,
    "legs/measure-upperleg-height-decr": 0.25, "legs/l-upperleg-fat-decr": 0.18, "legs/l-upperleg-muscle-incr": 0.21,
    "legs/l-upperleg-scale-depth-incr": 0.43, "legs/l-upperleg-scale-horiz-incr": 0.86, "legs/l-upperleg-scale-vert-incr": 0.09,
    "neck/measure-neck-height-incr": 0.5, "neck/neck-scale-depth-decr": 0.58, "neck/neck-scale-horiz-incr": 0.42, "neck/neck-scale-vert-decr": 0.27,
    "neck/neck-trans-forward": 0.11, "neck/neck-trans-up": 0.11, "pelvis/pelvis-tone-decr": 0.41, "stomach/stomach-tone-decr": 0.46,
    "torso/measure-bust-circ-decr": 0.55, "torso/measure-frontchest-dist-incr": 0.71, "torso/measure-hips-circ-incr": 0.07,
    "torso/measure-napetowaist-dist-decr": 0.34, "torso/measure-shoulder-dist-incr": 0.22, "torso/measure-underbust-circ-incr": 0.99,
    "torso/measure-waist-circ-decr": 0.5, "torso/measure-waisttohip-dist-incr": 0.5, "torso/torso-muscle-dorsi-decr": 0.69,
    "torso/torso-muscle-pectoral-incr": 0.59, "torso/torso-scale-depth-incr": 0.22, "torso/torso-scale-horiz-decr": 0.55,
    "torso/torso-trans-forward": 0.37, "torso/torso-trans-up": 0.37, "torso/torso-vshape-incr": 0.58, "arms/l-upperarm-muscle-incr": 0.7,
    "arms/l-lowerarm-muscle-incr": 0.3, "eyes/l-eye-scale-incr": 0.25, "eyes/l-eye-eyefold-down": 0.6, "eyes/l-eye-height2-decr": 0.5,
    "eyes/l-eye-corner2-up": 0.35, "eyebrows/eyebrows-trans-down": 0.4, "mouth/mouth-cupidsbow-incr": 0.4,
    "mouth/mouth-lowerlip-volume-decr": 0.1, "mouth/mouth-angles-up": 0.3, "nose/nose-scale-horiz-decr": 0.4,
    "nose/nose-scale-vert-incr": 0.15, "nose/nose-point-down": 0.3, "nose/nose-point-width-decr": 0.4, "chin/chin-width-decr": 0.95, "chin/chin-bones-decr": 0.6, "chin/chin-prominent-incr": 0.4, "chin/chin-height-decr": 0.18,
    "chin/chin-jaw-drop-incr": 0.1, "head/head-oval": 0.6, "head/head-invertedtriangular": 0.9,
    "head/head-fat-decr": 0.4, "head/head-trans-backward": 1.1, "head/head-trans-up": 0.27, "cheek/l-cheek-bones-incr": 0.7, "neck/neck-double-decr": 1.0, "ears/l-ear-wing-decr": 0.6,
}

LOWPOLY = {"ratio": 0.22, "facets": 0.55, "smooth": {"breast": 0.85, "head": 0.55, "glute": 0.6, "thigh_back": 0.3},
           "cloth": {"Breastband": 0.3, "Panties": 0.0, "Top": 0.3, "Bottom": 0.0, "Belt": 0.3, "Skirt": 0.3, "Mantle": 0.3, "Boots": 0.3, "Bracers": 0.3, "Helmet": 0.3, "Axe": 0.3},
           "keep": ("hand", "thumb", "index", "middle", "ring", "pinky", "foot", "ball", "breast"), "crotch": 0.06}

PARTS = {"Eye_L": "helper-l-eye", "Eye_R": "helper-r-eye"}

MUSCLE_BOOST = 0.3
RELIEF = {"amount": 0.12, "iterations": 8, "gap": 0.008, "regions": {"breast": 0.0, "head": 0.0, "hand": 0.0, "foot": 0.0, "pelvis": 0.26, "thigh": 0.57, "calf": 0.94, "spine": 0.71, "upperarm": 0.78, "lowerarm": 0.78}}

PROPORTIONS = {
    "scale": {"head": 1.12},
    "gap": 0.008,
    "torso": [(0.0, 1.0, 1.0, 1.0), (0.25, 1.0, 1.0, 1.0), (0.42, 0.95, 0.99, 0.99), (0.6, 0.98, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)],
    "limbs": {},
}

INFLATE = []

CLEFT = {"gap": 0.018, "soft": 0.008, "width": 0.05, "rise": 0.0, "span": 0.07, "front": 0.03}

SCULPT = {"offsets": "sigrid_sculpt.npy", "socket": 0.03, "amount": {"head": 1.0, "spine_01": 0.5, "spine_02": 0.5, "spine_03": 0.25, "neck": 0.5, "clavicle": 0.5, "upperarm": 0.5, "lowerarm": 0.5, "pelvis": 0.3, "thigh": 0.5, "calf": 0.5}, "detail": "sigrid_detail.npy",
          "strength": {"head": 0.0, "spine_01": 0.8, "spine_02": 0.3, "spine_03": 0.0, "neck": 0.1, "clavicle": 0.4, "upperarm": 0.95, "lowerarm": 0.9, "pelvis": 0.15, "thigh": 0.35, "calf": 0.6}}

MUSCLES = [
    {"anchor": ("torso", 0.47, 14), "size": (0.05, 0.05, 0.02), "protrude": 0.007},
    {"anchor": ("torso", 0.36, 14), "size": (0.05, 0.054, 0.02), "protrude": 0.008},
    {"anchor": ("torso", 0.25, 14), "size": (0.048, 0.05, 0.02), "protrude": 0.007},
    {"anchor": ("torso", 0.12, 12), "size": (0.045, 0.075, 0.02), "protrude": 0.004},
    {"anchor": ("torso", 0.3, 38), "size": (0.014, 0.26, 0.02), "carve": 0.004, "tilt": 6},
    {"anchor": ("thigh_l", 0.02, 160), "size": (0.18, 0.19, 0.1), "protrude": 0.025},
]

SKIN = {
    "colors": {"skin": "#a6501f", "shadow": "#843213", "flush": "#b55326", "blush": "#c85332",
               "areola": "#8e4418", "nipple": "#7c3612", "crotch": "#b55c34", "genitals": "#aa4c2d", "cleft": "#772b19",
               "nails": "#ce7d4c", "lips": "#984010", "lip_line": "#7a2a12", "eyeshadow": "#84351a", "contour": "#8f3719", "lash": "#190602",
               "brow": "#651a01"},
    "flush": [("thigh_l", 1.0, 0.045, 0.25), ("lowerarm_l", 0.0, 0.04, 0.2), ("hand_l", 0.9, 0.035, 0.3),
              ("foot_l", 0.9, 0.05, 0.3), ("head", 0.35, 0.05, 0.15)],
    "areola": {"gain": 4.0, "offset": 2.7, "opacity": 0.75, "tip": 0.003},
    "face": "sigrid_face.npy",
    "contrast": 0.35,
    "cavity": 0.35,
    "occlusion": 0.4,
    "blush": {"offset": (0.018, -0.012, -0.03), "sigma": 0.014, "amount": 0.35},
    "brow": {"path": [(-0.019, 0.0085), (-0.006, 0.0115), (0.009, 0.0155), (0.018, 0.017), (0.027, 0.011)],
             "width": [0.0045, 0.0055, 0.005, 0.004, 0.0018]},
    "vulva": {"front": 0.042, "under": 0.04, "cleft": 0.0042, "labia": 0.0026, "labia_x": 0.0065, "width": 0.003,
              "anus": {"back": 0.035, "radius": 0.008, "depth": 0.006}},
}

EYES = {
    "radius_scale": 1.0,
    "roughness": 0.55,
    "iris_angle": 37.0,
    "gaze_up": 8.0,
    "pupil_angle": 13.0,
    "lid_shadow": 0.5,
    "catchlights": [],
    "colors": {"sclera": "#8a7e76", "sclera_edge": "#8f766e", "iris_inner": "#3c3a2c", "iris_outer": "#1c1a12",
               "iris_ring": "#2a2a1c", "limbus": "#1b2226", "pupil": "#0b0908"},
}

HAIR = {
    "lashes": {"length": (0.002, 0.0045)},
    "centre": (0.0, 0.085, 0.02),
    "lift": 0.003,
    "cap": 0.0027,
    "volume": "sigrid_hairshell.npz",
    "hairline": [(0, 0.068), (12, 0.073), (24, 0.073), (30, 0.067), (36, 0.06), (42, 0.031), (51, 0.022), (56, 0.008), (61, -0.024), (66, -0.04), (72, -0.018), (78, -0.003), (90, 0.006), (97, 0.002), (102, -0.034), (110, -0.065), (180, -0.075)],
    "gather": (138.4, -0.085),
    "seed": 3,
    "facets": 1.0,
    "sweep": {"part": -12.0, "temple": 35.0, "margin": 0.004, "edge": 0.03, "span": (18.0, 238.0), "wrap": 110.0, "root": 0.1, "merge": 0.3, "bands": 8, "riser": 0.2, "rows": 14,
              "groove": 0.0009, "jitter": 0.05, "ramp": 0.2, "taper": 0.8},
    "locks": [{"side": -1, "radius": 0.02, "hang": 3, "bones": 3, "path": [(0.035, 0.0, 0.066), (0.066, -0.012, 0.064), (0.088, -0.012, 0.036), (0.09, -0.006, 0.0)]},
              {"side": -1, "radius": 0.016, "hang": 3, "bones": 3, "path": [(0.02, 0.0, 0.064), (0.05, -0.016, 0.058), (0.07, -0.02, 0.04), (0.076, -0.016, 0.02)]}],
    "braid": {"bones": 6, "side": 1, "radius": (0.034, 0.0218), "lobes": 14, "weave": {"offset": 0.03, "length": 1.35, "width": 1.0, "tilt": 28.0, "squash": 0.8, "sides": 7}, "clearance": 0.005, "settle": 0.08, "samples": 40,
              "anchors": [(0.073, 0.109, -0.14), (0.115, 0.042, -0.196), (0.146, -0.01, -0.24)],
              "drape": [(0.158, -0.29), (0.166, -0.32), (0.173, -0.34)]},
}

JIGGLE = {
    "breast": {"length": 0.075, "gain": 1.45, "amount": 0.95, "tip_share": 0.65,
               "physics": {"frequency": 2.2, "damping": 0.16, "inertia": 0.55, "gravity": 0.6, "limit": 28, "translate": 0.5, "squash": 0.28}},
    "breast_tip": {"back": 0.036, "physics": {"frequency": 3.4, "damping": 0.16, "inertia": 0.45, "gravity": 0.3, "limit": 18, "translate": 0.25, "squash": 0.2}},
    "glute": {"anchor": ("torso", -0.16, 0.08, -0.02, 180), "paired": True, "parent": "pelvis", "region": (0.2, 0.22, 0.08, 0.9),
              "physics": {"frequency": 2.6, "damping": 0.21, "inertia": 0.38, "gravity": 0.45, "limit": 17, "translate": 0.45, "squash": 0.24}},
    "glute_low": {"anchor": ("thigh_l", 0.08, 0.0, 0.0, 175), "paired": True, "parent": "thigh_l", "region": (0.17, 0.11, 0.06, 0.55), "follow": "glute",
                  "physics": {"frequency": 2.6, "damping": 0.21, "inertia": 0.38, "gravity": 0.45, "limit": 17, "translate": 0.45, "squash": 0.24}},
    "thigh_front": {"anchor": ("thigh_l", 0.45, 0.0, 0.0, 15), "paired": True, "parent": "thigh_l", "region": (0.14, 0.34, 0.05, 0.65),
                    "physics": {"frequency": 2.5, "damping": 0.16, "inertia": 0.33, "gravity": 0.25, "limit": 19, "translate": 0.4, "squash": 0.15}},
    "thigh_back": {"anchor": ("thigh_l", 0.4, 0.0, 0.0, 180), "paired": True, "parent": "thigh_l", "region": (0.13, 0.3, 0.045, 0.6),
                   "physics": {"frequency": 2.3, "damping": 0.16, "inertia": 0.33, "gravity": 0.3, "limit": 19, "translate": 0.4, "squash": 0.15}},
    "thigh_outer": {"anchor": ("thigh_l", 0.4, 0.0, 0.0, 90), "paired": True, "parent": "thigh_l", "region": (0.13, 0.3, 0.045, 0.6),
                    "physics": {"frequency": 2.4, "damping": 0.16, "inertia": 0.38, "gravity": 0.25, "limit": 19, "translate": 0.4, "squash": 0.15}},
    "thigh_inner": {"anchor": ("thigh_l", 0.36, 0.0, 0.0, -90), "paired": True, "parent": "thigh_l", "region": (0.11, 0.2, 0.04, 0.55),
                    "physics": {"frequency": 2.2, "damping": 0.16, "inertia": 0.33, "gravity": 0.3, "limit": 17, "translate": 0.4, "squash": 0.15}},
    "hip": {"anchor": ("torso", 0.06, 0.0, 0.0, 90), "paired": True, "parent": "pelvis", "region": (0.1, 0.12, 0.04, 0.45),
            "physics": {"frequency": 3.1, "damping": 0.2, "inertia": 0.33, "gravity": 0.25, "limit": 10, "translate": 0.4, "squash": 0.15}},
    "belly": {"anchor": ("torso", 0.14, 0.0, 0.0, 0), "paired": False, "parent": "spine_01", "region": (0.2, 0.14, 0.06, 0.6),
              "physics": {"frequency": 3.0, "damping": 0.2, "inertia": 0.4, "gravity": 0.3, "limit": 12, "translate": 0.45, "squash": 0.2}},
    "belly_lower": {"anchor": ("torso", 0.02, 0.0, 0.0, 0), "paired": False, "parent": "pelvis", "region": (0.2, 0.12, 0.05, 0.55), "follow": "belly",
                    "physics": {"frequency": 3.0, "damping": 0.2, "inertia": 0.4, "gravity": 0.3, "limit": 12, "translate": 0.45, "squash": 0.2}},
    "arm_jiggle": {"anchor": ("upperarm_l", 0.5, 0.0, 0.0, 180), "paired": True, "parent": "upperarm_l", "region": (0.08, 0.2, 0.035, 0.55),
                   "physics": {"frequency": 3.4, "damping": 0.2, "inertia": 0.33, "gravity": 0.35, "limit": 12, "translate": 0.4, "squash": 0.15}},
    "calf_jiggle": {"anchor": ("calf_l", 0.28, 0.0, 0.0, 180), "paired": True, "parent": "calf_l", "region": (0.09, 0.2, 0.035, 0.5),
                    "physics": {"frequency": 3.8, "damping": 0.22, "inertia": 0.28, "gravity": 0.15, "limit": 10, "translate": 0.35, "squash": 0.12}},
    "braid": {"physics": {"frequency": 3.0, "damping": 0.45, "inertia": 0.3, "gravity": 0.35, "limit": 12, "translate": 0.0, "squash": 0.0}},
    "braid_lock": {"physics": {"frequency": 2.8, "damping": 0.35, "inertia": 0.38, "gravity": 0.35, "limit": 16, "translate": 0.0, "squash": 0.0}},
}

COLLIDERS = ("spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r",
             "breast_l", "breast_r", "thigh_l", "thigh_r", "calf_l", "calf_r")

HAIR_LOOK = {"grain": 0.0, "paint": "sigrid_hairpaint.npz", "contrast": 0.68, "reach": -0.07, "root": "#651a01", "mid": "#7f2302", "tip": "#973104", "tie": "#4a2d1c", "lash": "#1c0f0b"}

OUTFIT = {
    "top": {"segments": 40, "rows": 10, "bottom": ("breast_l", 1.0, -0.07), "top": ("breast_l", 1.0, 0.05), "dip": 0.0, "underarm": 0.045, "sag": 0.004, "lift": 0.0071, "puff": 0.003, "tension": 1.0},
    "belt": {"segments": 48, "bottom": ("torso", 0.035, 0.0), "top": ("torso", 0.1, 0.0), "lift": 0.011},
    "skirt": {"panels": 10, "columns": 7, "gap": 3.0, "rows": 11, "top": ("torso", 0.07, 0.0), "length_front": 0.24, "length_back": 0.3, "lift": 0.016,
              "flare": 0.07},
    "mantle": {"tufts": 15, "collar": ("neck_01", 0.2, 0.0), "hem": ("torso", 0.8, 0.0), "lift": 0.012, "drape": 0.016, "squash": 0.55,
               "rows": [(0.6, 1.35, 0.06), (0.3, 1.0, 0.054), (0.08, 0.62, 0.04)], "profile": (0.55, 1.0, 0.95, 0.7, 0.3, 0.04)},
    "boots": {"segments": 32, "top": 0.38, "lift": 0.005, "cuff": 0.017},
    "bracers": {"segments": 20, "start": 0.35, "lift": 0.004},
    "helmet": {"segments": 56, "rows": 13, "band": 0.034, "lift": 0.014, "horn_radius": 0.013,
               "horn": [(0.075, 0.045, 0.07), (0.092, 0.042, 0.1), (0.103, 0.03, 0.13), (0.1, 0.015, 0.16)]},
    "axe": {"top": (0.78, -0.11), "bottom": (0.18, 0.1), "gap": 0.035, "blade": 0.1},
    "bottom": {"lift": 0.0035, "relax": 24, "waist": 0.12, "dip": (0.085, 0.03), "band": 0.02, "side": 0.12, "gusset": (0.0194, 0.011),
               "crotch": (-0.0992, -0.09), "curve": (0.7, 0.55), "floor": 0.004, "blend": 0.06},
    "underwear": {"segments": 48, "rows": 6, "lift": 0.003,
                  "bra": {"band": 0.035, "width": 0.025, "cup_angle": 24.0, "over": 0.03, "dip": 0.03, "puff": 0.005, "tension": 0.45},
                  "panties": {"lift": 0.003, "relax": 30, "waist": 0.05, "dip": (0.015, 0.0), "band": 0.018, "side": 0.13, "gusset": (0.018, 0.018),
                              "crotch": (-0.075, -0.1), "curve": (1.0, 0.6), "floor": 0.004, "blend": 0.06}},
}

OUTFIT_LOOK = {"bra": "#4a2f1c", "panties": "#4a2f1c", "top": "#8c6c4a", "bottom": "#54463a", "cleft": "#2a231d", "trim": "#845532", "skirt": "#6e4526", "belt": "#3b2618", "boot": "#4a3020", "bracer": "#5c3a22",
               "fur": "#ece6dc", "fur_shade": "#a39a8e", "gold": "#d4a94a", "steel": "#9aa3ad", "horn": "#e9dfc8", "wood": "#6b4a2e"}

SKIN_MATERIAL = {"roughness": 0.8, "specular": 0.22, "subsurface": 0.25, "radius": (1.0, 0.4, 0.22), "scale": 0.015}

HAIR_MATERIAL = {"roughness": 0.75, "specular": 0.03}

FACE = {"keep": 0.035,
        "lids": {"reach": 0.014, "band": 0.55, "corner": 0.2, "clearance": 0.0012, "cheek": 0.02, "lift": 0.0022,
                 "blink": (0.78, 0.25), "squint": (0.2, 0.33), "rest": (0.15, 0.0), "tuck": 0.35},
        "press": {"inward": 0.0016, "squeeze": 0.4},
        "flare": {"width": 0.015, "back": 0.014, "drop": 0.009, "radius": 0.007, "amount": 0.0013},
        "curves": {"press": 0.9, "squint": 0.55, "breath": 0.35, "effort_flare": 0.5},
        "brow": {"path": SKIN["brow"]["path"], "fade": 0.012, "fold": 0.004,
                 "forehead": 0.024, "below": 0.009, "raise": 0.0072, "lower": 0.0046, "knit": 0.0028, "sad": 0.0085},
        "crinkle": {"cheek": (0.004, -0.012, -0.02), "crow": (0.028, -0.004, -0.002), "sigma": 0.013, "lift": 0.0036, "pinch": 0.0016},
        "smile": {"sigma": 0.015, "wide": 0.0055, "back": 0.0038, "up": 0.0085, "cheek": 0.0042},
        "frown": {"down": 0.0072, "chin": 0.002, "chin_drop": 0.035}}

GRADE = {"skin": {"hue": 0.008, "saturation": 0.9, "value": 0.958},
         "hair": {"hue": 0.006, "saturation": 1.2, "value": 0.91},
         "outfit": {"hue": 0.0, "saturation": 0.8, "value": 0.93}}

CLEARANCE = {"margin": 0.008, "garments": ("Top", "Belt", "Skirt", "Boots")}

OUTFIT_SOLID = {"Breastband": 0.0025, "Panties": 0.0025, "Bottom": 0.0025}

OUTFIT_BONES = {"Top": ("spine_01", "spine_02", "spine_03", "breast", "clavicle", "belly"),
                "Belt": ("pelvis", "spine_01", "belly", "glute"),
                "Skirt": ("pelvis", "spine_01", "belly", "glute", "thigh", "thigh_front", "thigh_back", "thigh_outer"),
                "Mantle": ("spine_02", "spine_03", "neck", "clavicle", "upperarm", "breast"),
                "Boots": ("calf", "foot", "ball", "calf_jiggle"),
                "Bracers": ("lowerarm", "hand"),
                "Helmet": ("head",),
                "Axe": ("spine_02",),
                "Breastband": ("spine_02", "spine_03", "breast", "clavicle"),
                "Panties": ("pelvis", "spine_01", "belly", "glute", "thigh", "hip"),
                "Bottom": ("pelvis", "spine_01", "belly", "glute", "thigh", "hip")}
