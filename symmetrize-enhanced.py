bl_info = {
    "name": "Symmetrize Enhanced",
    "version": (1, 1, 0),
    "blender": (2, 80, 0),
    "category": "Mesh",
}

import bmesh
import bpy
from bpy.types import Operator
from bpy.utils import register_class, unregister_class


def _get_active_element_local_origin(bm):
    """Return the local-space origin of the active BMesh element, or a warning."""
    active = bm.select_history.active
    if active is None or not active.is_valid:
        active_face = bm.faces.active
        if active_face is not None and active_face.is_valid and active_face.select:
            active = active_face
        else:
            return None, "No active element — falling back to Object Origin"

    if isinstance(active, bmesh.types.BMVert):
        return active.co.copy(), None
    if isinstance(active, bmesh.types.BMEdge):
        return (active.verts[0].co + active.verts[1].co) * 0.5, None
    if isinstance(active, bmesh.types.BMFace):
        return active.calc_center_median(), None

    return None, "Unsupported active element — falling back to Object Origin"


def _shift_edit_mesh(obj, delta, *, update_tessellation=True):
    """Translate all vertices of an edit-mode mesh by delta."""
    bm = bmesh.from_edit_mesh(obj.data)
    for v in bm.verts:
        v.co += delta
    bmesh.update_edit_mesh(
        obj.data,
        loop_triangles=update_tessellation,
        destructive=False,
    )


class MESH_OT_symmetrize_enhanced(Operator):
    bl_idname = "mesh.symmetrize_enhanced"
    bl_label = "Symmetrize Enhanced"
    bl_options = {'REGISTER', 'UNDO'}

    mirror_direction: bpy.props.EnumProperty(
        name="Mirror Direction",
        items=[
            ('NEGATIVE_X', "-X to +X", ""),
            ('POSITIVE_X', "+X to -X", ""),
            ('NEGATIVE_Y', "-Y to +Y", ""),
            ('POSITIVE_Y', "+Y to -Y", ""),
            ('NEGATIVE_Z', "-Z to +Z", ""),
            ('POSITIVE_Z', "+Z to -Z", ""),
        ],
        default='POSITIVE_X',
        description="Direction to mirror",
    )  # type: ignore

    mirror_origin_point: bpy.props.EnumProperty(
        name="Mirror Origin",
        items=[
            ('OBJECT_ORIGIN', "Object Origin", ""),
            ('CURSOR', "3D Cursor", ""),
            ('ACTIVE_ELEMENT', "Active Element", ""),
        ],
        default='ACTIVE_ELEMENT',
        description="Point to mirror around",
    )  # type: ignore

    merge_distance: bpy.props.FloatProperty(
        name="Merge Distance",
        description="Distance within which mirrored vertices are merged",
        default=0.0001,
        min=0.0,
        soft_max=0.1,
    )  # type: ignore

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == 'MESH' and obj.mode == 'EDIT'

    def _compute_offsets(self, context, active_obj, mesh_objects):
        """Return (obj, local_offset) pairs to shift each mesh around the mirror origin."""
        if self.mirror_origin_point == 'OBJECT_ORIGIN':
            return []

        if self.mirror_origin_point == 'CURSOR':
            world_origin = context.scene.cursor.location.copy()
            return [
                (ob, ob.matrix_world.inverted_safe() @ world_origin)
                for ob in mesh_objects
            ]

        bm = bmesh.from_edit_mesh(active_obj.data)
        local_origin, warning = _get_active_element_local_origin(bm)
        if local_origin is None:
            self.report({'WARNING'}, warning)
            return []

        world_origin = active_obj.matrix_world @ local_origin
        return [
            (
                ob,
                local_origin.copy()
                if ob is active_obj
                else ob.matrix_world.inverted_safe() @ world_origin,
            )
            for ob in mesh_objects
        ]

    def execute(self, context):
        active_obj = context.active_object
        if active_obj is None or active_obj.type != 'MESH' or active_obj.mode != 'EDIT':
            self.report({'ERROR'}, "Must be in Edit Mode with an active Mesh")
            return {'CANCELLED'}

        mesh_objects = [
            ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH'
        ]
        if not mesh_objects:
            mesh_objects = [active_obj]

        offsets = self._compute_offsets(context, active_obj, mesh_objects)

        shifted = []
        result = {'FINISHED'}
        try:
            for ob, offset in offsets:
                if offset.length_squared > 0.0:
                    _shift_edit_mesh(ob, -offset, update_tessellation=False)
                    shifted.append((ob, offset))

            result = bpy.ops.mesh.symmetrize(
                direction=self.mirror_direction,
                threshold=self.merge_distance,
            )
        finally:
            for ob, offset in shifted:
                _shift_edit_mesh(ob, offset, update_tessellation=True)

        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


def menu_func(self, context):
    self.layout.operator(MESH_OT_symmetrize_enhanced.bl_idname)

def register():
    register_class(MESH_OT_symmetrize_enhanced)
    bpy.types.VIEW3D_MT_edit_mesh.append(menu_func)

def unregister():
    unregister_class(MESH_OT_symmetrize_enhanced)
    bpy.types.VIEW3D_MT_edit_mesh.remove(menu_func)

if __name__ == "__main__":
    register()
