NAME = "sigrid"

RIG = "game_engine_with_breast"

MACRO = {"gender": 0.0, "age": 0.52, "muscle": 0.95, "weight": 0.5, "proportions": 1.0, "height": 0.6,
         "cupsize": 0.65, "firmness": 1.0, "race": {"asian": 0.0, "caucasian": 1.0, "african": 0.0}}

TARGETS = {
    "pelvis/bulge-decr": 1.0, "arms/l-lowerarm-fat-decr": 0.85, "arms/l-lowerarm-scale-depth-incr": 0.98, "arms/l-lowerarm-scale-horiz-incr": 0.17,
    "arms/l-lowerarm-scale-vert-incr": 0.21, "arms/measure-lowerarm-length-decr": 0.75, "arms/measure-upperarm-circ-incr": 0.75,
    "arms/measure-upperarm-length-incr": 0.86, "arms/l-upperarm-fat-decr": 0.15, "arms/l-upperarm-scale-depth-decr": 0.09,
    "arms/l-upperarm-scale-horiz-incr": 0.79, "arms/l-upperarm-scale-vert-incr": 0.21, "arms/l-upperarm-shoulder-muscle-incr": 0.93,
    "breast/breast-point-decr": 0.42, "breast/breast-trans-up": 0.83, "breast/breast-volume-vert-up": 0.21, "buttocks/buttocks-volume-incr": 0.6,
    "cheek/l-cheek-bones-incr": 0.3, "chin/chin-height-incr": 0.12, "chin/chin-jaw-drop-decr": 0.35, "chin/chin-prominent-incr": 0.26,
    "feet/l-foot-scale-incr": 0.8, "feet/l-foot-scale-depth-decr": 0.28, "feet/l-foot-scale-horiz-incr": 0.18, "feet/measure-ankle-circ-decr": 0.89,
    "forehead/forehead-trans-backward": 0.7, "hands/l-hand-fingers-length-decr": 0.49, "hands/l-hand-scale-decr": 0.37,
    "hands/measure-wrist-circ-incr": 1.53, "head/head-fat-decr": 0.13, "head/head-scale-depth-decr": 0.73, "hip/hip-scale-depth-incr": 0.5,
    "hip/hip-scale-horiz-incr": 0.15, "hip/hip-scale-vert-decr": 0.05, "hip/hip-trans-forward": 1.13, "hip/hip-trans-up": 1.13,
    "hip/hip-waist-up": 1.23, "legs/l-leg-valgus-decr": 0.34, "legs/l-lowerleg-fat-decr": 0.16, "legs/l-lowerleg-muscle-incr": 0.21,
    "legs/l-lowerleg-scale-depth-incr": 0.28, "legs/l-lowerleg-scale-horiz-incr": 1.0, "legs/l-lowerleg-scale-vert-decr": 0.45,
    "legs/lowerlegs-height-incr": 0.11, "legs/measure-calf-circ-incr": 0.7, "legs/measure-knee-circ-decr": 0.26,
    "legs/measure-lowerleg-height-incr": 0.93, "legs/measure-upperleg-height-decr": 0.25, "legs/l-upperleg-fat-decr": 0.18,
    "legs/l-upperleg-muscle-incr": 0.21, "legs/l-upperleg-scale-depth-incr": 0.43, "legs/l-upperleg-scale-horiz-incr": 0.8,
    "legs/l-upperleg-scale-vert-incr": 0.09, "neck/measure-neck-height-incr": 0.5, "neck/neck-scale-depth-decr": 0.58,
    "neck/neck-scale-horiz-incr": 0.57, "neck/neck-scale-vert-decr": 0.27, "neck/neck-trans-forward": 0.11, "neck/neck-trans-up": 0.11,
    "nose/nose-point-down": 0.27, "nose/nose-trans-forward": 0.9, "pelvis/pelvis-tone-decr": 0.41, "stomach/stomach-tone-decr": 0.46,
    "torso/measure-bust-circ-decr": 0.55, "torso/measure-frontchest-dist-incr": 0.71, "torso/measure-hips-circ-incr": 0.07,
    "torso/measure-napetowaist-dist-decr": 0.34, "torso/measure-shoulder-dist-incr": 0.22, "torso/measure-underbust-circ-incr": 0.99,
    "torso/measure-waist-circ-decr": 0.5, "torso/measure-waisttohip-dist-incr": 0.5, "torso/torso-muscle-dorsi-decr": 0.69,
    "torso/torso-muscle-pectoral-incr": 0.59, "torso/torso-scale-depth-incr": 0.22, "torso/torso-scale-horiz-decr": 0.55,
    "torso/torso-trans-forward": 0.37, "torso/torso-trans-up": 0.37, "torso/torso-vshape-incr": 0.58, "eyes/l-eye-scale-incr": 1.0,
    "eyes/l-eye-height1-incr": 0.25, "eyes/l-eye-height3-incr": 0.2, "eyes/l-eye-corner2-up": 0.5, "eyebrows/eyebrows-trans-down": 0.4,
    "nose/nose-width1-decr": 0.25, "nose/nose-greek-incr": 0.2, "mouth/mouth-upperlip-volume-incr": 0.2, "mouth/mouth-lowerlip-volume-incr": 0.3,
    "mouth/mouth-cupidsbow-incr": 0.4, "head/head-invertedtriangular": 0.25, "forehead/forehead-scale-vert-decr": 0.4, "head/head-oval": 0.8,
    "head/head-rectangular": 0.05, "eyebrows/eyebrows-angle-down": 0.3, "mouth/mouth-angles-up": 0.15, "mouth/mouth-scale-horiz-incr": 0.1,
    "eyes/l-eye-height2-incr": 0.15, "mouth/mouth-trans-forward": 0.3, "chin/chin-bones-decr": 0.3, "chin/chin-width-decr": 0.3,
    "cheek/l-cheek-volume-incr": 0.3, "nose/nose-point-width-decr": 0.4, "nose/nose-volume-decr": 0.3, "eyes/l-eye-trans-out": 0.2,
    "eyebrows/eyebrows-trans-backward": 0.5, "chin/chin-prognathism-incr": 0.3, "nose/nose-scale-vert-incr": 0.3, "arms/l-upperarm-muscle-incr": 0.5,
    "arms/l-lowerarm-muscle-incr": 0.3,
}

LOWPOLY = {"ratio": 0.12, "facets": 1.0, "cloth": 0.2, "smooth": {"breast": 0.4, "head": 0.5},
           "keep": ("hand", "thumb", "index", "middle", "ring", "pinky", "foot", "ball", "breast"), "crotch": 0.06}

PARTS = {"Eye_L": "helper-l-eye", "Eye_R": "helper-r-eye"}

MUSCLE_BOOST = 0.3
RELIEF = {"amount": 0.12, "iterations": 8, "gap": 0.008, "regions": {"breast": 0.0, "head": 0.0, "hand": 0.0, "foot": 0.0, "pelvis": 0.26, "thigh": 0.57, "calf": 0.94, "spine": 0.71, "upperarm": 0.78, "lowerarm": 0.78}}

PROPORTIONS = {
    "scale": {"head": 1.12},
    "gap": 0.008,
    "torso": [(0.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)],
    "limbs": {},
}

INFLATE = []

SCULPT = {"offsets": "sigrid_sculpt.npy", "socket": 0.03, "amount": {"head": 1.0, "spine": 0.5, "neck": 0.5, "clavicle": 0.5, "upperarm": 0.5, "lowerarm": 0.5, "breast": 0.5, "pelvis": 0.25, "thigh": 0.3, "calf": 0.5}, "detail": "sigrid_detail.npy",
          "strength": {"head": 1.0, "spine": 0.5, "neck": 0.1, "clavicle": 0.5, "upperarm": 0.5, "lowerarm": 0.5, "breast": 0.2, "pelvis": 0.3, "thigh": 0.5, "calf": 0.5}}

MUSCLES = [
    {"anchor": ("torso", 0.47, 14), "size": (0.05, 0.05, 0.02), "protrude": 0.007},
    {"anchor": ("torso", 0.36, 14), "size": (0.05, 0.054, 0.02), "protrude": 0.008},
    {"anchor": ("torso", 0.25, 14), "size": (0.048, 0.05, 0.02), "protrude": 0.007},
    {"anchor": ("torso", 0.12, 12), "size": (0.045, 0.075, 0.02), "protrude": 0.004},
    {"anchor": ("torso", 0.3, 38), "size": (0.014, 0.26, 0.02), "carve": 0.004, "tilt": 6},
]

SKIN = {
    "colors": {"skin": "#ac531d", "shadow": "#843213", "flush": "#b55326", "blush": "#c85332",
               "areola": "#aa4d28", "nipple": "#9a3e21", "crotch": "#b55c34", "genitals": "#aa4c2d", "cleft": "#772b19",
               "nails": "#ce7d4c", "lips": "#973b19", "lip_line": "#6a200a", "eyeshadow": "#84351a", "contour": "#8f3719", "lash": "#190602",
               "brow": "#682009"},
    "flush": [("thigh_l", 1.0, 0.045, 0.25), ("lowerarm_l", 0.0, 0.04, 0.2), ("hand_l", 0.9, 0.035, 0.3),
              ("foot_l", 0.9, 0.05, 0.3), ("head", 0.35, 0.05, 0.15)],
    "cavity": 0.35,
    "occlusion": 0.4,
    "blush": {"offset": (0.018, -0.012, -0.03), "sigma": 0.014, "amount": 0.35},
    "brow": {"path": [(-0.017, 0.011), (-0.006, 0.0135), (0.007, 0.015), (0.016, 0.0148), (0.025, 0.009)],
             "width": [0.0095, 0.0105, 0.0098, 0.008, 0.0035]},
    "vulva": {"front": 0.042, "under": 0.04, "cleft": 0.0042, "labia": 0.0026, "labia_x": 0.0065, "width": 0.003,
              "anus": {"back": 0.035, "radius": 0.008, "depth": 0.006}},
}

EYES = {
    "radius_scale": 1.0,
    "roughness": 0.3,
    "iris_angle": 36.0,
    "gaze_up": 8.0,
    "pupil_angle": 11.0,
    "lid_shadow": 0.35,
    "catchlights": [],
    "colors": {"sclera": "#f3eee8", "sclera_edge": "#e6c9c2", "iris_inner": "#4f6163", "iris_outer": "#26323a",
               "iris_ring": "#8c8a6a", "limbus": "#1b2226", "pupil": "#0b0908"},
}

HAIR = {
    "lashes": {"length": (0.003, 0.0068)},
    "centre": (0.0, 0.085, 0.02),
    "lift": 0.007,
    "hairline": [(0, 0.0812), (25, 0.0772), (40, 0.045), (50, 0.022), (62, 0.006), (76, 0.0012), (86, 0.018), (105, 0.016), (122, -0.0052), (145, -0.065), (180, -0.085)],
    "mesh": "sigrid_hair.npz",
    "gather": (191.4198, -0.0653),
    "seed": 3,
    "facets": 0.75,
    "sweep": {"twist": 54.5541, "part": 20.7662, "front": 0.0444, "spread": 96.2323, "wrap": 80, "root": 0.2289, "columns": 16, "temple": (42, 120), "temple_columns": 10, "arch": 0.01, "rows": 10, "thickness": 0.0246, "sides": 0.5236, "groove": 0.005, "jitter": 0.4, "ramp": 0.15, "taper": 0.9256},
    "lock": {"path": [(0.01, -0.01, 0.08), (0.035, -0.025, 0.055), (0.058, -0.02, 0.03), (0.07, -0.005, 0.005)], "radius": 0.011, "sides": (), "hang": 3, "bones": 3},
    "braid": {"bones": 6, "side": 1, "radius": (0.0326, 0.0121), "lobes": 18, "clearance": 0.005, "settle": 0.08, "samples": 40,
              "anchors": [(0.11, 0.05, -0.19), (0.125, 0.02, -0.24)],
              "drape": [(0.154, -0.2341), (0.159, -0.3141), (0.154, -0.3941)]},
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

HAIR_LOOK = {"root": "#6a1f03", "mid": "#862907", "tip": "#9f3a0a", "tie": "#4a2d1c", "lash": "#1c0f0b"}

OUTFIT = {
    "top": {"segments": 56, "rows": 20, "bottom": ("breast_l", 1.0, -0.08), "top": ("breast_l", 1.0, 0.035), "dip": 0.0, "underarm": 0.045, "sag": 0.012, "lift": 0.0071, "puff": 0.003, "tension": 1.0},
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
    "bottom": {"lift": 0.005, "relax": 30, "waist": 0.12, "dip": (0.085, 0.02), "band": 0.02, "side": 0.12, "gusset": (0.0194, 0.015),
               "crotch": (-0.0992, -0.09), "curve": (0.7, 1.3), "floor": -0.13, "blend": 0.06},
    "underwear": {"segments": 48, "rows": 6, "lift": 0.003,
                  "bra": {"band": 0.035, "width": 0.025, "cup_angle": 24.0, "over": 0.03, "dip": 0.03, "puff": 0.005, "tension": 0.45},
                  "panties": {"lift": 0.003, "relax": 30, "waist": 0.05, "dip": (0.015, 0.0), "band": 0.018, "side": 0.13, "gusset": (0.018, 0.018),
                              "crotch": (-0.075, -0.1), "curve": (1.0, 0.6), "floor": -0.13, "blend": 0.06}},
}

OUTFIT_LOOK = {"bra": "#4a2f1c", "panties": "#4a2f1c", "top": "#845532", "trim": "#845532", "skirt": "#6e4526", "belt": "#3b2618", "boot": "#4a3020", "bracer": "#5c3a22",
               "fur": "#ece6dc", "fur_shade": "#a39a8e", "gold": "#d4a94a", "steel": "#9aa3ad", "horn": "#e9dfc8", "wood": "#6b4a2e"}

SKIN_MATERIAL = {"roughness": 0.7, "specular": 0.25, "subsurface": 0.25, "radius": (1.0, 0.4, 0.22), "scale": 0.015}

HAIR_MATERIAL = {"roughness": 0.85, "specular": 0.1}

FACE = {"keep": 0.035,
        "lids": {"reach": 0.014, "band": 0.55, "corner": 0.2, "clearance": 0.0012, "cheek": 0.02, "lift": 0.0022,
                 "blink": (0.78, 0.25), "squint": (0.2, 0.33), "tuck": 0.35},
        "press": {"inward": 0.0016, "squeeze": 0.4},
        "flare": {"width": 0.015, "back": 0.014, "drop": 0.009, "radius": 0.007, "amount": 0.0013},
        "curves": {"press": 0.9, "squint": 0.55, "breath": 0.35, "effort_flare": 0.5},
        "brow": {"path": SKIN["brow"]["path"], "fade": 0.012, "fold": 0.004,
                 "forehead": 0.024, "below": 0.009, "raise": 0.0072, "lower": 0.0046, "knit": 0.0028, "sad": 0.0085},
        "crinkle": {"cheek": (0.004, -0.012, -0.02), "crow": (0.028, -0.004, -0.002), "sigma": 0.013, "lift": 0.0036, "pinch": 0.0016},
        "smile": {"sigma": 0.015, "wide": 0.0055, "back": 0.0038, "up": 0.0085, "cheek": 0.0042},
        "frown": {"down": 0.0072, "chin": 0.002, "chin_drop": 0.035}}

GRADE = {"skin": {"hue": 0.008, "saturation": 0.9, "value": 0.94},
         "hair": {"hue": 0.006, "saturation": 1.2, "value": 0.88},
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
