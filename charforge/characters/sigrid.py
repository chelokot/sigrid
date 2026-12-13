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

LOWPOLY = {"ratio": 0.22, "facets": 0.78, "smooth": {"breast": 0.68, "head": 0.22, "glute": 0.18, "thigh_back": 0.12},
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
               "nails": "#ce7d4c", "lips": "#9f3f1e", "lip_line": "#3e160a", "eyeshadow": "#84351a", "contour": "#8f3719", "lash": "#0d0502",
               "brow": "#571904"},
    "flush": [("thigh_l", 1.0, 0.045, 0.25), ("lowerarm_l", 0.0, 0.04, 0.2), ("hand_l", 0.9, 0.035, 0.3),
              ("foot_l", 0.9, 0.05, 0.3), ("head", 0.35, 0.05, 0.15)],
    "areola": {"gain": 4.0, "offset": 2.7, "opacity": 0.75, "tip": 0.003},
    "face": "sigrid_face.npy",
    "contrast": 0.35,
    "cavity": 0.35,
    "occlusion": 0.4,
    "blush": {"offset": (0.018, -0.012, -0.03), "sigma": 0.014, "amount": 0.35},
    "brow": {"path": [(-0.024, 0.015), (-0.01, 0.018), (0.006, 0.0215), (0.014, 0.023), (0.028, 0.014)],
             "width": [0.006, 0.007, 0.006, 0.005, 0.0004]},
    "vulva": {"front": 0.042, "under": 0.04, "cleft": 0.0042, "labia": 0.0026, "labia_x": 0.0065, "width": 0.003,
              "anus": {"back": 0.035, "radius": 0.008, "depth": 0.006}},
}

EYES = {
    "radius_scale": 1.0,
    "roughness": 0.29,
    "iris_angle": 26.5,
    "gaze_up": 0.0,
    "pupil_angle": 10.5,
    "lid_shadow": 0.42,
    "catchlights": [(16.5, 142, 3.8, 0.92), (20, -35, 1.8, 0.4)],
    "colors": {"sclera": "#9b8b71", "sclera_edge": "#755042", "iris_inner": "#56472c", "iris_outer": "#252418",
               "iris_ring": "#866333", "limbus": "#110b08", "pupil": "#040201"},
}

HAIR = {
    "lashes": {"length": (0.002, 0.0045)},
    "centre": (0.0, 0.085, 0.02),
    "lift": 0.0065,
    "facets": 0.88,
    "sweep": {
        "part_mm": (-9, -18, -23, -22, -18, -17, -11, -7, 2, 18, 38),
        "ridges_mm": (9, 8, 6, 4, 5),
        "guides_mm": [
            [(0,-19,61), (0,-16,87), (0,5,106), (0,47,120), (0,94,125), (0,145,110), (0,181,83), (0,206,44), (0,210,4), (0,178,-39), (0,151,-86)],
            [(35,-16,73), (45,-6,89), (50,20,105), (49,60,113), (50,99,117), (47,149,95), (43,180,60), (35,195,30), (26,193,-7), (19,173,-49), (12,149,-86)],
            [(55,2,61), (66,12,75), (73,28,84), (78,60,85), (78,105,76), (71,139,59), (62,165,25), (56,175,-5), (50,171,-36), (36,160,-73), (25,148,-91)],
            [(67,10,50), (76,23,55), (85,47,55), (91,80,50), (91,114,37), (83,139,23), (75,151,1), (64,153,-29), (56,150,-57), (48,149,-79), (31,142,-94)],
            [(76,25,25), (82,39,35), (90,65,37), (93,94,27), (93,112,11), (88,120,-5), (80,124,-30), (75,129,-53), (66,130,-74), (54,130,-87), (36,134,-95)],
            [(79,48,-38), (82,59,-9), (88,75,5), (90,94,4), (89,106,-9), (86,108,-24), (84,108,-54), (77,108,-68), (64,111,-79), (43,116,-85), (30,124,-94)],
        ],
    },
    "folds_mm": [
        [(-82,100,10,10,8), (-86,119,-13,22,12), (-75,146,-36,30,18), (-53,171,-51,31,20), (-17,181,-66,31,22), (16,181,-76,24,20), (47,161,-83,15,12)],
        [(-68,108,52,8,7), (-72,137,39,23,14), (-62,165,17,29,17), (-37,187,0,35,20), (0,188,-25,34,21), (26,174,-60,21,16), (39,156,-83,8,8)],
        [(71,37,43,8,5), (82,73,34,17,12), (83,104,19,22,14), (80,134,-2,25,17), (67,162,-31,30,19), (47,175,-58,29,21), (45,165,-86,29,23), (59,143,-111,17,14)],
    ],
    "locks": [
        {"radius": 0.021, "bones": 3, "path": [(-0.002,-0.006,0.079), (-0.030,-0.027,0.084), (-0.060,-0.026,0.066), (-0.074,-0.012,0.039), (-0.103,0.005,0.015)]},
        {"radius": 0.010, "bones": 3, "path": [(-0.017,-0.013,0.080), (-0.035,-0.028,0.071), (-0.050,-0.031,0.049), (-0.056,-0.029,0.022)]},
    ],
    "braid": {
        "bones": 6, "turns": 1.78, "radius": (0.044, 0.0195),
        "path": [(0.031,0.149,-0.053), (0.052,0.142,-0.106), (0.075,0.114,-0.135), (0.099,0.063,-0.168),
                 (0.123,0.018,-0.211), (0.137,-0.014,-0.251), (0.146,-0.037,-0.284)],
    },
}

JIGGLE = {
    "breast": {"length": 0.075, "gain": 1.45, "amount": 0.95, "tip_share": 0.65,
               "physics": {"frequency": 2.2, "damping": 0.16, "inertia": 0.55, "gravity": 0.6, "limit": 28, "translate": 0.5, "squash": 0.28}},
    "breast_tip": {"back": 0.036, "physics": {"frequency": 3.4, "damping": 0.16, "inertia": 0.45, "gravity": 0.3, "limit": 18, "translate": 0.25, "squash": 0.2}},
    "glute": {"anchor": ("torso", -0.04, 0.094, -0.02, 180), "paired": True, "parent": "pelvis", "region": (0.22, 0.26, 0.088, 0.85),
              "physics": {"frequency": 2.6, "damping": 0.21, "inertia": 0.38, "gravity": 0.45, "limit": 17, "translate": 0.45, "squash": 0.24}},
    "glute_low": {"anchor": ("thigh_l", 0.155, -0.012, 0.0, 180), "paired": True, "parent": "thigh_l", "region": (0.22, 0.2, 0.078, 0.72), "follow": "glute",
                  "physics": {"frequency": 2.6, "damping": 0.21, "inertia": 0.38, "gravity": 0.45, "limit": 17, "translate": 0.45, "squash": 0.24}},
    "thigh_front": {"anchor": ("thigh_l", 0.45, 0.0, 0.0, 15), "paired": True, "parent": "thigh_l", "region": (0.175, 0.36, 0.065, 0.63),
                    "physics": {"frequency": 2.5, "damping": 0.19, "inertia": 0.3, "gravity": 0.25, "limit": 16, "translate": 0.4, "squash": 0.15}},
    "thigh_back": {"anchor": ("thigh_l", 0.4, 0.0, 0.0, 180), "paired": True, "parent": "thigh_l", "region": (0.175, 0.315, 0.065, 0.58),
                   "physics": {"frequency": 2.3, "damping": 0.19, "inertia": 0.3, "gravity": 0.3, "limit": 16, "translate": 0.4, "squash": 0.15}},
    "thigh_outer": {"anchor": ("thigh_l", 0.4, 0.0, 0.0, 90), "paired": True, "parent": "thigh_l", "region": (0.175, 0.335, 0.072, 0.6),
                    "physics": {"frequency": 2.4, "damping": 0.19, "inertia": 0.35, "gravity": 0.25, "limit": 18, "translate": 0.4, "squash": 0.15}},
    "thigh_inner": {"anchor": ("thigh_l", 0.36, 0.0, 0.0, -90), "paired": True, "parent": "thigh_l", "region": (0.155, 0.235, 0.06, 0.47),
                    "physics": {"frequency": 2.2, "damping": 0.16, "inertia": 0.33, "gravity": 0.3, "limit": 17, "translate": 0.4, "squash": 0.15}},
    "hip": {"anchor": ("torso", 0.09, 0.0, 0.0, 90), "paired": True, "parent": "pelvis", "region": (0.16, 0.17, 0.068, 0.6),
            "physics": {"frequency": 3.1, "damping": 0.2, "inertia": 0.33, "gravity": 0.25, "limit": 10, "translate": 0.4, "squash": 0.15}},
    "belly": {"anchor": ("torso", 0.24, 0.0, 0.0, 0), "paired": False, "parent": "spine_01", "region": (0.234, 0.22, 0.073, 0.68),
              "physics": {"frequency": 2.85, "damping": 0.24, "inertia": 0.4, "gravity": 0.3, "limit": 11, "translate": 0.45, "squash": 0.2}},
    "belly_lower": {"anchor": ("torso", 0.085, 0.0, 0.0, 0), "paired": False, "parent": "pelvis", "region": (0.198, 0.205, 0.068, 0.58), "follow": "belly",
                    "physics": {"frequency": 2.85, "damping": 0.24, "inertia": 0.4, "gravity": 0.3, "limit": 11, "translate": 0.45, "squash": 0.2, "lag": 0.045}},
    "arm_jiggle": {"anchor": ("upperarm_l", 0.5, 0.0, 0.0, 180), "paired": True, "parent": "upperarm_l", "region": (0.08, 0.2, 0.035, 0.55),
                   "physics": {"frequency": 3.4, "damping": 0.2, "inertia": 0.33, "gravity": 0.35, "limit": 12, "translate": 0.4, "squash": 0.15}},
    "calf_jiggle": {"anchor": ("calf_l", 0.28, 0.0, 0.0, 180), "paired": True, "parent": "calf_l", "region": (0.09, 0.2, 0.035, 0.5),
                    "physics": {"frequency": 3.8, "damping": 0.22, "inertia": 0.28, "gravity": 0.15, "limit": 10, "translate": 0.35, "squash": 0.12}},
    "braid": {"physics": {"frequency": 3.0, "damping": 0.45, "inertia": 0.3, "gravity": 0.35, "limit": 12, "translate": 0.0, "squash": 0.0}},
    "braid_lock": {"physics": {"frequency": 2.8, "damping": 0.35, "inertia": 0.38, "gravity": 0.35, "limit": 16, "translate": 0.0, "squash": 0.0}},
}

COLLIDERS = ("spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r",
             "breast_l", "breast_r", "thigh_l", "thigh_r", "calf_l", "calf_r")

HAIR_LOOK = {"grain": 0.58, "paint": "sigrid_hairpaint.npz", "contrast": 0.62, "reach": -0.07, "root": "#793f16", "mid": "#b45b20", "tip": "#bd6124", "tie": "#37180a", "lash": "#1c0f0b"}

OUTFIT = {
    "top": {"segments": 56, "rows": 11, "bottom": ("breast_l", 1.0, -0.069), "top": ("breast_l", 1.0, 0.054), "dip": 0.009, "underarm": 0.078, "sag": 0.031, "arch": 0.006, "lift": 0.0055, "puff": 0.001, "tension": 0.8},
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
    "bottom": {"lift": 0.0045, "relax": 20, "waist": 0.091, "dip": (0.042, 0.022), "band": 0.02, "side": (0.164, 0.149), "gusset": (0.022, 0.016),
               "crotch": (-0.11, -0.11), "curve": (0.88, 0.75), "floor": 0.004, "blend": 0.06, "bridge": 0.051},
    "underwear": {"bra": {"segments": 56, "rows": 11, "bottom": ("breast_l", 1.0, -0.073), "top": ("breast_l", 1.0, 0.049),
                         "sag": 0.022, "width": 0.042, "cup_angle": 32.0, "spread": 36.0, "puff": 0.001, "lift": 0.004, "tension": 0.45},
                  "panties": {"lift": 0.0034, "relax": 20, "waist": 0.05, "dip": (0.015, 0.0), "band": 0.018, "side": (0.158, 0.165), "gusset": (0.018, 0.018),
                              "crotch": (-0.075, -0.1), "curve": (1.35, 0.95), "floor": 0.004, "blend": 0.06, "bridge": 0.047}},
}

OUTFIT_LOOK = {"bra": "#4a2f1c", "panties": "#4a2f1c", "top": "#b69e89", "bottom": "#a08976", "cleft": "#534032", "trim": "#845532", "skirt": "#6e4526", "belt": "#3b2618", "boot": "#4a3020", "bracer": "#5c3a22",
               "fur": "#ece6dc", "fur_shade": "#a39a8e", "gold": "#d4a94a", "steel": "#9aa3ad", "horn": "#e9dfc8", "wood": "#6b4a2e"}

SKIN_MATERIAL = {"roughness": 0.8, "specular": 0.22, "subsurface": 0.25, "radius": (1.0, 0.4, 0.22), "scale": 0.015}

HAIR_MATERIAL = {"roughness": 0.75, "specular": 0.03}

FACE = {"keep": 0.035,
        "profile": [(0.025, 0.0, 0.0, 0.0), (0.046, 0.025, 0.001, 0.002), (0.08, 0.14, 0.005, 0.003),
                    (0.094, 0.16, 0.004, 0.002), (0.125, 0.0, 0.005, 0.004), (0.177, 0.0, 0.0, 0.0)],
        "planes": [((-0.013, -0.015, -0.003), (0.009, 0.013, 0.01), (-0.0034, 0.001, 0.0005)),
                   ((0.011, -0.017, -0.027), (0.023, 0.028, 0.012), (0.001, -0.0035, 0.0)),
                   ((0.013, -0.01, -0.051), (0.02, 0.028, 0.016), (-0.001, 0.002, 0.0)),
                   ((0.019, 0.032, -0.079), (0.021, 0.029, 0.013), (0.007, 0, -0.002)),
                   ((-0.029, -0.041, -0.067), (0.006, 0.01, 0.006), (0, -0.0008, 0.0026))],
        "lids": {"reach": 0.014, "band": 0.55, "corner": 0.2, "clearance": 0.0012, "cheek": 0.02, "lift": 0.0022,
                 "blink": (0.82, 0.26), "squint": (0.2, 0.33), "rest": (0.04, 0.0), "tuck": 0.35},
        "press": {"inward": 0.0016, "squeeze": 0.4},
        "flare": {"width": 0.015, "back": 0.014, "drop": 0.009, "radius": 0.007, "amount": 0.0013},
        "curves": {"press": 0.9, "squint": 0.55, "breath": 0.35, "effort_flare": 0.5},
        "brow": {"path": SKIN["brow"]["path"], "fade": 0.012, "fold": 0.004,
                 "forehead": 0.024, "below": 0.009, "raise": 0.0072, "lower": 0.0046, "knit": 0.0028, "sad": 0.0085},
        "crinkle": {"cheek": (0.004, -0.012, -0.02), "crow": (0.028, -0.004, -0.002), "sigma": 0.013, "lift": 0.0036, "pinch": 0.0016},
        "smile": {"sigma": 0.015, "wide": 0.0055, "back": 0.0038, "up": 0.0085, "cheek": 0.0042},
        "frown": {"down": 0.0072, "chin": 0.002, "chin_drop": 0.035}}

GRADE = {"skin": {"hue": 0.019, "saturation": 0.66, "value": 1.2},
         "hair": {"hue": -0.002, "saturation": 1.01, "value": 1.02},
         "outfit": {"hue": 0.0, "saturation": 0.8, "value": 0.93}}

CLEARANCE = {"margin": 0.008, "garments": ("Top", "Belt", "Skirt", "Boots")}

OUTFIT_SOLID = {"Breastband": 0.0015, "Panties": 0.0015, "Top": 0.002, "Bottom": 0.002}

BRIEF_BONES = ("pelvis", "spine_01", "belly", "belly_lower", "glute", "glute_low", "thigh", "thigh_front", "thigh_inner", "thigh_back", "hip")

OUTFIT_BONES = {"Top": ("spine_01", "spine_02", "spine_03", "breast", "breast_tip", "clavicle", "belly"),
                "Belt": ("pelvis", "spine_01", "belly", "glute"),
                "Skirt": ("pelvis", "spine_01", "belly", "glute", "thigh", "thigh_front", "thigh_back", "thigh_outer"),
                "Mantle": ("spine_02", "spine_03", "neck", "clavicle", "upperarm", "breast"),
                "Boots": ("calf", "foot", "ball", "calf_jiggle"),
                "Bracers": ("lowerarm", "hand"),
                "Helmet": ("head",),
                "Axe": ("spine_02",),
                "Breastband": ("spine_01", "spine_02", "spine_03", "breast", "breast_tip", "clavicle", "neck_01", "upperarm"),
                "Panties": BRIEF_BONES,
                "Bottom": BRIEF_BONES}
