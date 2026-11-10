import numpy as np

MIRROR = np.diag([-1.0, 1.0, 1.0])


def mirror_name(name):
    if name.endswith("_l"):
        return name[:-2] + "_r"
    if name.endswith("_r"):
        return name[:-2] + "_l"
    return name


def _normalize(v):
    return v / np.linalg.norm(v)


class Frame:
    def __init__(self, head, tail):
        self.head = np.asarray(head, float)
        self.tail = np.asarray(tail, float)
        self.along = _normalize(self.tail - self.head)
        front_hint = np.array([0.0, -1.0, 0.0])
        if abs(self.along @ front_hint) > 0.8:
            front_hint = np.array([0.0, 0.0, 1.0]) if self.along[1] < 0 else np.array([0.0, 0.0, -1.0])
        self.lateral = _normalize(np.cross(front_hint, self.along))
        if self.lateral[0] < 0 and abs(self.lateral[0]) > 0.3:
            self.lateral = -self.lateral
        self.front = _normalize(np.cross(self.along, self.lateral))
        if self.front @ front_hint < 0:
            self.front = -self.front

    @property
    def basis(self):
        return np.stack([self.lateral, self.along, self.front], 1)

    def point(self, t, lateral=0.0, front=0.0, along=0.0):
        return self.head + t * (self.tail - self.head) + lateral * self.lateral + front * self.front + along * self.along

    def rotated(self, lateral_deg=0.0, front_deg=0.0):
        basis = self.basis
        a = np.radians(front_deg)
        roll_front = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        b = np.radians(lateral_deg)
        pitch = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
        return basis @ roll_front @ pitch
