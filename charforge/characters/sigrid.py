NAME = "sigrid"

RIG = "game_engine_with_breast"

MACRO = {"gender": 0.0, "age": 0.52, "muscle": 0.95, "weight": 0.5, "proportions": 1.0, "height": 0.6,
         "cupsize": 0.78, "firmness": 0.8, "race": {"asian": 0.0, "caucasian": 1.0, "african": 0.0}}

TARGETS = {
    "torso/measure-waist-circ-decr": 0.3, "torso/torso-scale-depth-incr": 0.3, "torso/torso-muscle-dorsi-incr": 0.2, "torso/torso-muscle-pectoral-incr": 0.1,
    "stomach/stomach-tone-incr": 1.0, "pelvis/pelvis-tone-incr": 0.4, "buttocks/buttocks-volume-incr": 0.6,
    "hip/hip-scale-horiz-incr": 0.45,
    "arms/l-upperarm-shoulder-muscle-incr": 0.45, "arms/l-upperarm-muscle-incr": 0.75, "arms/l-lowerarm-muscle-incr": 0.6,
    "torso/measure-shoulder-dist-decr": 0.25,
    "legs/l-upperleg-muscle-incr": 1.0,
    "legs/l-lowerleg-muscle-incr": 0.9, "legs/measure-calf-circ-incr": 0.35,
    "eyes/l-eye-scale-incr": 0.15, "eyes/l-eye-height1-incr": 0.25, "eyes/l-eye-height2-incr": 0.15,
    "eyes/l-eye-height3-incr": 0.25, "eyes/l-eye-corner2-up": 0.4, "eyebrows/eyebrows-trans-down": 0.45,
    "nose/nose-scale-horiz-decr": 0.25, "nose/nose-point-up": 0.1, "nose/nose-width1-decr": 0.25, "nose/nose-greek-incr": 0.2,
    "mouth/mouth-upperlip-volume-incr": 0.4, "mouth/mouth-lowerlip-volume-incr": 0.5, "mouth/mouth-cupidsbow-incr": 0.4,
    "chin/chin-width-decr": 0.3, "chin/chin-prominent-incr": 0.2, "head/head-invertedtriangular": 0.15,
    "forehead/forehead-scale-vert-decr": 0.4,
    "cheek/l-cheek-bones-incr": 0.45, "head/head-oval": 0.6, "head/head-rectangular": 0.35, "head/head-scale-horiz-decr": 0.12, "head/head-scale-vert-incr": 0.2, "eyebrows/eyebrows-angle-down": 0.3, "mouth/mouth-angles-up": 0.15, "mouth/mouth-scale-horiz-incr": 0.1,
}

LOWPOLY = {"ratio": 0.72, "front_ratio": 0.88, "facets": 0.32, "smooth": {"breast": 0.65, "belly": 0.45, "spine": 0.35, "pelvis": 0.2, "head": -0.5},
           "keep": ("hand", "thumb", "index", "middle", "ring", "pinky", "foot", "ball", "breast"),
           "front": ("spine", "pelvis", "breast", "belly", "hip", "thigh", "calf", "upperarm", "lowerarm"), "crotch": 0.06}

PARTS = {"Eye_L": "helper-l-eye", "Eye_R": "helper-r-eye"}

INFLATE = [("thigh_l", 0.45, 0.4, 0.014), ("calf_l", 0.32, 0.2, 0.006)]

MUSCLES = [
    {"anchor": ("torso", 0.44, 13), "size": (0.052, 0.052, 0.02), "protrude": 0.013},
    {"anchor": ("torso", 0.32, 13), "size": (0.052, 0.056, 0.02), "protrude": 0.014},
    {"anchor": ("torso", 0.215, 13), "size": (0.048, 0.05, 0.02), "protrude": 0.011},
    {"anchor": ("torso", 0.26, 55), "size": (0.05, 0.1, 0.025), "protrude": 0.005, "tilt": -25},
    {"anchor": ("torso", 0.45, 72), "size": (0.03, 0.05, 0.015), "protrude": 0.006, "tilt": 30},
    {"anchor": ("torso", 0.52, 140), "size": (0.1, 0.2, 0.04), "protrude": 0.005, "tilt": 25},
    {"anchor": ("torso", 0.23, 168), "size": (0.04, 0.2, 0.03), "protrude": 0.009},
    {"anchor": ("torso", 0.65, 168), "size": (0.1, 0.14, 0.03), "protrude": 0.004},
    {"anchor": ("torso", 0.58, 148), "size": (0.08, 0.08, 0.03), "protrude": 0.005},
    {"anchor": ("clavicle_l", 0.4, 115), "size": (0.08, 0.1, 0.035), "protrude": 0.004},
    {"anchor": ("upperarm_l", 0.12, 35), "size": (0.05, 0.1, 0.03), "protrude": 0.008},
    {"anchor": ("upperarm_l", 0.15, 90), "size": (0.055, 0.11, 0.035), "protrude": 0.009},
    {"anchor": ("upperarm_l", 0.12, 150), "size": (0.05, 0.1, 0.03), "protrude": 0.005},
    {"anchor": ("upperarm_l", 0.55, 0), "size": (0.045, 0.11, 0.03), "protrude": 0.008},
    {"anchor": ("upperarm_l", 0.45, 180), "size": (0.05, 0.13, 0.03), "protrude": 0.006},
    {"anchor": ("upperarm_l", 0.38, 130), "size": (0.04, 0.09, 0.025), "protrude": 0.004},
    {"anchor": ("lowerarm_l", 0.22, 70), "size": (0.035, 0.11, 0.025), "protrude": 0.004},
    {"anchor": ("thigh_l", 0.64, 66), "size": (0.09, 0.26, 0.05), "protrude": 0.009},
    {"anchor": ("thigh_l", 0.78, 58), "size": (0.07, 0.13, 0.04), "protrude": 0.012},
    {"anchor": ("thigh_l", 0.45, 5), "size": (0.06, 0.28, 0.04), "protrude": 0.009},
    {"anchor": ("thigh_l", 0.83, -45), "size": (0.07, 0.11, 0.045), "protrude": 0.016},
    {"anchor": ("thigh_l", 0.5, 160), "size": (0.06, 0.25, 0.04), "protrude": 0.008},
    {"anchor": ("thigh_l", 0.5, -160), "size": (0.06, 0.25, 0.04), "protrude": 0.008},
    {"anchor": ("thigh_l", 0.99, 0), "size": (0.05, 0.055, 0.02), "protrude": 0.005},
    {"anchor": ("calf_l", 0.25, -150), "size": (0.065, 0.17, 0.045), "protrude": 0.014},
    {"anchor": ("calf_l", 0.22, 150), "size": (0.055, 0.15, 0.04), "protrude": 0.011},
    {"anchor": ("calf_l", 0.3, 25), "size": (0.035, 0.2, 0.025), "protrude": 0.005},
    {"anchor": ("torso", 0.03, 125), "size": (0.08, 0.08, 0.035), "protrude": 0.004},
    {"anchor": ("torso", -0.13, 138), "size": (0.16, 0.17, 0.08), "protrude": 0.028},
    {"anchor": ("torso", -0.05, 100), "size": (0.12, 0.16, 0.05), "protrude": 0.016},
    {"anchor": ("torso", -0.09, 180), "size": (0.07, 0.08, 0.04), "carve": 0.014},
    {"anchor": ("thigh_l", 0.2, 95), "size": (0.12, 0.3, 0.05), "protrude": 0.007},
    {"anchor": ("thigh_l", 0.22, -90), "size": (0.08, 0.22, 0.04), "carve": 0.01},
    {"anchor": ("thigh_l", 0.5, -100), "size": (0.07, 0.26, 0.04), "carve": 0.008},
    {"anchor": ("thigh_l", 0.1, 195), "size": (0.09, 0.022, 0.025), "carve": 0.006, "tilt": -15},
    {"anchor": ("torso", -0.1, 180), "size": (0.03, 0.17, 0.03), "carve": 0.008},
]

SKIN = {
    "colors": {"skin": "#dc9e75", "shadow": "#b86f5c", "flush": "#e59a82", "freckle": "#b8653f", "blush": "#ec8a80",
               "areola": "#c9826f", "nipple": "#b56a5c", "crotch": "#d59a86", "genitals": "#c98078", "cleft": "#8e4c4b",
               "nails": "#f3cdbd", "lips": "#b9655c", "lip_line": "#8c3c38", "eyeshadow": "#9d5d50", "contour": "#a8604e", "lash": "#1f100c",
               "brow": "#6a2e16"},
    "flush": [("thigh_l", 1.0, 0.045, 0.25), ("lowerarm_l", 0.0, 0.04, 0.2), ("hand_l", 0.9, 0.035, 0.3),
              ("foot_l", 0.9, 0.05, 0.3), ("head", 0.35, 0.05, 0.15)],
    "cavity": 1.6,
    "occlusion": 0.35,
    "blush": {"offset": (0.018, -0.012, -0.03), "sigma": 0.014, "amount": 0.35},
    "brow": {"path": [(-0.017, 0.011), (-0.006, 0.0135), (0.007, 0.015), (0.016, 0.0148), (0.025, 0.009)],
             "width": [0.0085, 0.009, 0.0085, 0.0072, 0.003]},
    "vulva": {"front": 0.042, "under": 0.04, "cleft": 0.0042, "labia": 0.0026, "labia_x": 0.0065, "width": 0.003,
              "anus": {"back": 0.035, "radius": 0.008, "depth": 0.006}},
}

EYES = {
    "radius_scale": 1.0,
    "iris_angle": 36.0,
    "gaze_up": 8.0,
    "pupil_angle": 11.0,
    "lid_shadow": 0.35,
    "catchlights": [],
    "colors": {"sclera": "#f3eee8", "sclera_edge": "#e6c9c2", "iris_inner": "#9a7a3c", "iris_outer": "#4d4a2a",
               "iris_ring": "#b88a40", "limbus": "#1b2a1a", "pupil": "#0b0908"},
}

HAIR = {
    "lashes": {"length": (0.003, 0.0068)},
    "centre": (0.0, 0.085, 0.02),
    "lift": 0.003,
    "hairline": [(0, 0.04), (25, 0.039), (50, 0.03), (80, 0.022), (100, 0.018), (115, -0.02), (130, -0.05), (180, -0.085)],
    "gather": (172.0, -0.06),
    "seed": 3,
    "facets": 0.75,
    "clumps": 11,
    "fan": (118.0, 242.0),
    "clump_width": 0.05,
    "clump_thickness": 0.008,
    "part": 14.0,
    "sweep": 28.0,
    "volume": 0.006,
    "scales": {"candidates": 6000, "radius": (0.022, 0.031), "spacing": 1.3, "length": 1.1, "sink": 0.75, "squash": 0.95, "jitter": 16.0, "profile": (0.5, 0.88, 1.0, 1.0, 0.88, 0.5),
               "edge": 1.0, "floor": -0.06, "shuffle": 0.03, "front": (-0.4, 0.1), "bun_clear": 24.0, "split": (30.0, 55.0)},
    "bun": {"theta": 180.0, "elevation": 62.0, "rise": 0.3, "radius": 0.052, "sink": 1.65, "lobes": 10, "band": (0.97, 0.62, 0.018)},
    "temple": {"bones": 3, "theta": 82.0, "elevation": 2.0, "radius": (0.0085, 0.007), "lobes": 11, "path": [(0.004, -0.004, -0.06), (0.006, -0.002, -0.135)]},
    "lock": {"path": [(-0.005, -0.035, 0.072), (0.03, -0.05, 0.045), (0.052, -0.04, 0.012), (0.065, -0.025, -0.025)], "radius": 0.016, "sides": (-1,), "hang": 3, "bones": 3},
    "braid": {"bones": 6, "side": 1, "radius": (0.036, 0.026), "clearance": 0.005, "settle": 0.08, "segments": 7, "tip": 0.05, "samples": 40,
              "anchors": [(0.03, 0.19, -0.12), (0.075, 0.14, -0.17), (0.11, 0.07, -0.2)],
              "drape": [(0.122, 1.36), (0.125, 1.28), (0.12, 1.2)]},
}

JIGGLE = {
    "breast": {"length": 0.075, "gain": 1.45, "amount": 0.95, "tip_share": 0.65,
               "physics": {"frequency": 2.2, "damping": 0.16, "inertia": 0.55, "gravity": 0.6, "limit": 28, "translate": 0.5, "squash": 0.28}},
    "breast_tip": {"back": 0.036, "physics": {"frequency": 3.4, "damping": 0.16, "inertia": 0.45, "gravity": 0.3, "limit": 18, "translate": 0.25, "squash": 0.2}},
    "glute": {"anchor": ("torso", -0.16, 0.08, -0.02, 180), "paired": True, "parent": "pelvis", "region": (0.16, 0.18, 0.06, 0.9),
              "physics": {"frequency": 2.6, "damping": 0.17, "inertia": 0.55, "gravity": 0.45, "limit": 24, "translate": 0.45, "squash": 0.24}},
    "glute_low": {"anchor": ("thigh_l", 0.08, 0.0, 0.0, 175), "paired": True, "parent": "thigh_l", "region": (0.14, 0.09, 0.05, 0.55), "follow": "glute",
                  "physics": {"frequency": 2.6, "damping": 0.17, "inertia": 0.55, "gravity": 0.45, "limit": 24, "translate": 0.45, "squash": 0.24}},
    "thigh_front": {"anchor": ("thigh_l", 0.45, 0.0, 0.0, 15), "paired": True, "parent": "thigh_l", "region": (0.14, 0.34, 0.05, 0.65),
                    "physics": {"frequency": 2.5, "damping": 0.16, "inertia": 0.33, "gravity": 0.25, "limit": 19, "translate": 0.4, "squash": 0.15}},
    "thigh_back": {"anchor": ("thigh_l", 0.4, 0.0, 0.0, 180), "paired": True, "parent": "thigh_l", "region": (0.13, 0.3, 0.045, 0.6),
                   "physics": {"frequency": 2.3, "damping": 0.16, "inertia": 0.33, "gravity": 0.3, "limit": 19, "translate": 0.4, "squash": 0.15}},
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
    "braid_temple": {"physics": {"frequency": 2.8, "damping": 0.35, "inertia": 0.38, "gravity": 0.4, "limit": 20, "translate": 0.0, "squash": 0.0}},
    "braid_lock": {"physics": {"frequency": 2.8, "damping": 0.35, "inertia": 0.38, "gravity": 0.35, "limit": 16, "translate": 0.0, "squash": 0.0}},
}

COLLIDERS = ("spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r",
             "breast_l", "breast_r", "thigh_l", "thigh_r", "calf_l", "calf_r")

HAIR_LOOK = {"root": "#7d3419", "mid": "#9c4324", "tip": "#b95c2e", "tie": "#1b1514", "lash": "#1c0f0b"}

OUTFIT = {
    "top": {"segments": 56, "rows": 12, "bottom": ("torso", 0.44, 0.0), "top": ("torso", 0.66, 0.0), "dip": 0.03, "sag": 0.014, "lift": 0.007, "puff": 0.003, "tension": 0.5},
    "belt": {"segments": 48, "bottom": ("torso", 0.035, 0.0), "top": ("torso", 0.1, 0.0), "lift": 0.011},
    "skirt": {"panels": 10, "columns": 7, "gap": 3.0, "rows": 11, "top": ("torso", 0.07, 0.0), "length_front": 0.23, "length_back": 0.28, "lift": 0.007,
              "flare": 0.035},
    "mantle": {"segments": 48, "rows": 7, "collar": ("neck_01", 0.25, 0.0), "hem": ("torso", 0.8, 0.0), "lift": 0.013, "drape": 0.02, "jag": 0.018},
    "boots": {"segments": 32, "top": 0.38, "lift": 0.005, "cuff": 0.017},
    "bracers": {"segments": 20, "start": 0.35, "lift": 0.004},
    "helmet": {"segments": 56, "rows": 13, "band": 0.034, "lift": 0.014, "horn_radius": 0.013,
               "horn": [(0.075, 0.045, 0.07), (0.092, 0.042, 0.1), (0.103, 0.03, 0.13), (0.1, 0.015, 0.16)]},
    "axe": {"top": (0.78, -0.11), "bottom": (0.18, 0.1), "gap": 0.035, "blade": 0.1},
    "bottom": {"lift": 0.005, "relax": 30, "waist": 0.06, "dip": (0.015, 0.01), "band": 0.02, "side": 0.13, "gusset": 0.02,
               "crotch": (-0.075, -0.1), "curve": (1.0, 1.3), "floor": -0.13, "blend": 0.06},
    "underwear": {"segments": 48, "rows": 6, "lift": 0.003,
                  "bra": {"band": 0.035, "width": 0.025, "cup_angle": 24.0, "over": 0.03, "dip": 0.03, "puff": 0.005, "tension": 0.45},
                  "panties": {"lift": 0.003, "relax": 30, "waist": 0.05, "dip": (0.015, 0.0), "band": 0.018, "side": 0.13, "gusset": 0.018,
                              "crotch": (-0.075, -0.1), "curve": (1.0, 0.6), "floor": -0.13, "blend": 0.06}},
}

OUTFIT_LOOK = {"bra": "#4a2f1c", "panties": "#4a2f1c", "top": "#2e6e72", "trim": "#c9a043", "skirt": "#6e4526", "belt": "#3b2618", "boot": "#4a3020", "bracer": "#5c3a22",
               "fur": "#ece6dc", "fur_shade": "#a39a8e", "gold": "#d4a94a", "steel": "#9aa3ad", "horn": "#e9dfc8", "wood": "#6b4a2e"}

SKIN_MATERIAL = {"roughness": 0.58, "subsurface": 0.25, "radius": (1.0, 0.4, 0.22), "scale": 0.015}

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

GRADE = {"skin": {"hue": 0.008, "saturation": 1.18, "value": 0.94},
         "hair": {"hue": 0.006, "saturation": 1.2, "value": 0.88},
         "outfit": {"hue": 0.0, "saturation": 0.8, "value": 0.93}}

CLEARANCE = {"margin": 0.008, "garments": ("Top", "Belt", "Skirt", "Boots")}

OUTFIT_SOLID = {"Breastband": 0.0025, "Panties": 0.0025, "Bottom": 0.0025}

OUTFIT_BONES = {"Top": ("spine_01", "spine_02", "spine_03", "breast", "clavicle", "belly"),
                "Belt": ("pelvis", "spine_01", "belly", "glute"),
                "Skirt": ("pelvis", "spine_01", "belly", "glute", "thigh", "thigh_front", "thigh_back"),
                "Mantle": ("spine_02", "spine_03", "neck", "clavicle", "upperarm", "breast"),
                "Boots": ("calf", "foot", "ball", "calf_jiggle"),
                "Bracers": ("lowerarm", "hand"),
                "Helmet": ("head",),
                "Axe": ("spine_02",),
                "Breastband": ("spine_02", "spine_03", "breast", "clavicle"),
                "Panties": ("pelvis", "spine_01", "belly", "glute", "thigh", "hip"),
                "Bottom": ("pelvis", "spine_01", "belly", "glute", "thigh", "hip")}
