import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
import pyopenvdb as vdb

from . import sdf


class GridField(sdf.Node):
    def __init__(self, obj, voxel=0.003, half_width=30.0, margin=0.1):
        co = _vertices(obj)
        polys = [list(p.vertices) for p in obj.data.polygons]
        tris = np.array([p for p in polys if len(p) == 3], np.uint32).reshape(-1, 3)
        quads = np.array([p for p in polys if len(p) == 4], np.uint32).reshape(-1, 4)
        grid = vdb.FloatGrid.createLevelSetFromPolygons(co, triangles=tris, quads=quads,
                                                        transform=vdb.createLinearTransform(voxelSize=voxel),
                                                        halfWidth=half_width)
        self.voxel = voxel
        self.origin = np.floor((co.min(0) - margin) / voxel).astype(int)
        shape = np.ceil((co.max(0) + margin) / voxel).astype(int) - self.origin + 1
        self.values = np.zeros(tuple(shape), np.float32)
        grid.copyToArray(self.values, ijk=tuple(int(i) for i in self.origin))

    def eval(self, p):
        g = p / self.voxel - self.origin
        hi = np.array(self.values.shape) - 1.001
        g = np.clip(g, 0, hi)
        i = g.astype(int)
        f = g - i
        v = self.values
        out = 0.0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    out = out + w * v[i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz]
        return out


def _vertices(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def vertex_normals(obj):
    obj.data.update()
    normals = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("normal", normals)
    return normals.reshape(-1, 3)


def _set_vertices(obj, co):
    obj.data.vertices.foreach_set("co", np.asarray(co, float).ravel())
    obj.data.update()


def keep_apart(before, after, gap):
    side = np.sign(before[:, 0]) * (np.abs(before[:, 0]) > 1e-4)
    after[:, 0] = np.where(side == 0, after[:, 0], side * np.maximum(side * after[:, 0], np.minimum(np.abs(before[:, 0]), gap)))
    return after


def select(objects):
    for other in bpy.context.selected_objects:
        other.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def _corners(mesh):
    corners = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", corners)
    return corners


def facet_normals(obj):
    mesh = obj.data
    sizes = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    faces = np.empty(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("normal", faces)
    return np.repeat(faces.reshape(-1, 3), sizes, 0)


def plane_normals(obj, ratio, keep, agree=0.5):
    proxy = obj.copy()
    proxy.data = obj.data.copy()
    bpy.context.collection.objects.link(proxy)
    decimate(proxy, ratio, keep)
    tree = BVHTree.FromPolygons([tuple(v.co) for v in proxy.data.vertices], [tuple(p.vertices) for p in proxy.data.polygons])
    bpy.data.meshes.remove(proxy.data)
    planes = np.array([tree.find_nearest(v.co)[1] for v in obj.data.vertices])
    smooth = vertex_normals(obj)
    return np.where(((planes * smooth).sum(1) > agree)[:, None], planes, smooth)[_corners(obj.data)]


def soften(obj, facets, flat):
    mesh = obj.data
    facets = facets[_corners(mesh), None]
    blended = (1 - facets) * vertex_normals(obj)[_corners(mesh)] + facets * flat
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.normals_split_custom_set((blended / np.linalg.norm(blended, axis=1, keepdims=True)).tolist())


def edit_free(obj, keep, operation):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for face in bm.faces:
        face.select = not any(keep[v.index] for v in face.verts)
    bm.to_mesh(obj.data)
    bm.free()
    select([obj])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    operation()
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")


def subdivide(obj, keep):
    edit_free(obj, keep, bpy.ops.mesh.subdivide)


def decimate(obj, ratio, keep):
    edit_free(obj, keep, lambda: bpy.ops.mesh.decimate(ratio=ratio, use_symmetry=True, symmetry_axis="X"))
