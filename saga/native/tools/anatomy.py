import json
import numpy as np
from gnmfit import *
from fit import part

T = z['template_vertex_positions'][idx]
eye = np.zeros(len(idx))
eye[G['left_eye']], eye[G['right_eye']] = 1, 2
parts = T, z['vertex_identity_basis'][:, idx], z['expression_basis'][:, idx], z['template_joint_positions'], z['joint_identity_basis'], part, eye
np.concatenate([a.astype('<f4').ravel() for a in parts]).tofile('../assets/mask/face.bin')
json.dump(names, open('../assets/mask/muscles.json', 'w'))
