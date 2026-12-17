import bpy
import bmesh
from mathutils import Vector

bl_info = {
    "name": "Z-Label",
    "blender": (2, 80, 0),
    "category": "Object",
    "description": "Convert selected meshes to labels, managing hierarchy and children.",
    "author": "Gauthier KERVYN",
    "version": (2, 0),
    "blender": (2, 80, 0),
    "location": "View3D > Sidebar > Z-Anatomy",
    "warning": "",
    "wiki_url": "",
    "tracker_url": "",
}

_last_active_name = None

def clean_name(name):
    for ending in ('.r', '.l', '.t', '.j', '.o', '.e', ''):
        if ending == '':
            return name, ending
        elif name.endswith(ending):
            clean_name = name[:-len(ending)]
            return clean_name, ending

def update_lines_selectability(self, context):
    toggle = context.scene.z_label_lines_selectable
    for obj in bpy.data.objects:
        if obj.name.endswith('.j'):
            obj.hide_select = not toggle

def update_hide_others_labels(self, context):
    hide = context.scene.zlabel_hide_others
    active = context.view_layer.objects.active
    visible_set = set()
    if active:
        visible_set.add(active)
        def add_descendants(obj):
            for child in obj.children:
                visible_set.add(child)
                add_descendants(child)
        add_descendants(active)
    for obj in bpy.data.objects:
        if obj.type == 'FONT' or obj.name.endswith('.j'):
            obj.hide_viewport = hide and (obj not in visible_set)

def depsgraph_update(scene, depsgraph):
    global _last_active_name
    context = bpy.context
    current_active = context.view_layer.objects.active
    if current_active is None:
        return
    if _last_active_name != current_active.name:
        _last_active_name = current_active.name
        if context.scene.zlabel_hide_others:
            update_hide_others_labels(None, context)

class OBJECT_OT_place_label_above_vertex(bpy.types.Operator):
    bl_idname = "object.place_label_above_vertex"
    bl_label = "Position label + hook automatically"
    bl_options = {'REGISTER', 'UNDO'}

    offset: bpy.props.FloatProperty(
        name="Z Offset (mm)",
        description="Distance above the selected vertex",
        default=50.0,
        min=0.0,
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.type == 'MESH' and context.mode == 'EDIT_MESH' and len(context.selected_objects) >= 2

    def execute(self, context):
        selected = [obj for obj in context.selected_objects if obj != context.active_object]
        if not selected or selected[0].type != 'FONT':
            self.report({'ERROR'}, "Select the label text first, then the active mesh.")
            return {'CANCELLED'}
        label_obj = selected[0]
        mesh_obj = context.active_object

        bm = bmesh.from_edit_mesh(mesh_obj.data)
        verts = [v for v in bm.verts if v.select]
        if len(verts) != 1:
            self.report({'ERROR'}, "Select exactly one vertex in Edit Mode.")
            return {'CANCELLED'}
        v_co = mesh_obj.matrix_world @ verts[0].co
        
        # Positionner le label 2 unités plus haut
        new_label_pos = v_co + Vector((0, 0, 2.0))
        delta = new_label_pos - label_obj.matrix_world.to_translation()

        label_obj.location += delta
        
        # La ligne suit automatiquement car elle est enfant du label
        for child in label_obj.children:
            if child.name.endswith('.j'):
                # Réinitialiser la position locale de la ligne
                child.location = Vector((0, 0, 0))

        bpy.ops.object.mode_set(mode='OBJECT')

        label_obj.select_set(False)

        bpy.ops.object.select_all(action='DESELECT')
        mesh_obj.select_set(True)
        bpy.context.view_layer.objects.active = mesh_obj

        line_obj = None
        for child in label_obj.children:
            if child.name.endswith('.j'):
                line_obj = child
                break

        if line_obj is None:
            self.report({'WARNING'}, "No '.j' line child found to add hook.")
            return {'FINISHED'}

        # Hooker le VERTEX 0 (le bas de la ligne)
        line_obj.select_set(True)
        bpy.context.view_layer.objects.active = line_obj

        bpy.ops.object.mode_set(mode='EDIT')

        bpy.ops.mesh.select_all(action='DESELECT')
        # Sélectionner le vertex 0 (bas de la ligne)
        line_obj.data.vertices[0].select = True

        bpy.ops.object.mode_set(mode='OBJECT')
        mod_hook = line_obj.modifiers.new(name="Hook", type='HOOK')
        mod_hook.object = mesh_obj
        mod_hook.vertex_indices_set([0])  # Vertex 0

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')

        label_obj.select_set(True)
        bpy.context.view_layer.objects.active = label_obj

        self.report({'INFO'}, "Label positioned, hook added, selections and modes updated.")
        return {'FINISHED'}

class OBJECT_OT_make_label_from_mesh(bpy.types.Operator):
    bl_idname = "object.make_label_from_mesh"
    bl_label = "Convert Selected to Labels"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and len(context.selected_objects) > 0

    def execute(self, context):
        selected_objects = context.selected_objects[:]
        bpy.ops.object.select_all(action='DESELECT')

        for mesh_object in selected_objects:
            if mesh_object.type != 'MESH':
                continue

            parent = mesh_object.parent
            children = mesh_object.children[:]
            collections = mesh_object.users_collection[:]
            original_mesh_data_name = mesh_object.data.name
            
            mesh_object.select_set(True)
            context.view_layer.objects.active = mesh_object

            base_name, _ = clean_name(mesh_object.name)

            # Label exactement 2 unités au-dessus
            text_location = mesh_object.location + Vector((0, 0, 2.0))

            if mesh_object.data and mesh_object.data.vertices:
                try:
                    highest_point = max((mesh_object.matrix_world @ v.co).z for v in mesh_object.data.vertices)
                    text_location = mesh_object.matrix_world @ Vector((0, 0, highest_point)) + Vector((0, 0, 2.0))
                except:
                    pass

            bpy.ops.object.text_add(
                radius=0.003 * 100,
                enter_editmode=False,
                align='WORLD',
                location=text_location,
                rotation=(1.5708, 0, 0),
                scale=(1, 1, 1)
            )
            font_object = context.object
            font_object.name = f"{base_name}.t"
            font_object.data.name = original_mesh_data_name
            font_object.data.body = base_name.upper()
            font_object.data.align_x = 'CENTER'

            # SUPPRESSION : Plus de tentative de charger une police spécifique
            # La police par défaut de Blender sera utilisée

            mat = bpy.data.materials.get("Text")
            if mat is None:
                mat = bpy.data.materials.new(name="Text")
                mat.use_nodes = True
                nodes = mat.node_tree.nodes
                links = mat.node_tree.links
                nodes.clear()
                emission_node = nodes.new(type='ShaderNodeEmission')
                emission_node.inputs['Strength'].default_value = 5.0
                emission_node.location = (0, 0)
                output_node = nodes.new(type='ShaderNodeOutputMaterial')
                output_node.location = (200, 0)
                links.new(emission_node.outputs['Emission'], output_node.inputs['Surface'])
            font_object.data.materials.append(mat)

            bpy.context.view_layer.update()
            
            # Ligne du vertex (0) vers 1.95 unités (1)
            line_bottom_position = mesh_object.location  # Vertex 0 (bas au vertex)
            line_top_position = mesh_object.location + Vector((0, 0, 1.95))  # Vertex 1 (1.95 unités plus haut)
            
            verts = [line_bottom_position, line_top_position]  # [0] = bas (vertex), [1] = haut (+1.95Z)
            edges = [[0, 1]]
            
            # Simplifié - juste ajouter '.j' dans le nom du maillage
            line_mesh_name = f"{original_mesh_data_name}.j"
            
            mesh = bpy.data.meshes.new(line_mesh_name)
            mesh.from_pydata(verts, edges, [])
            mesh.update()

            line_object = bpy.data.objects.new(f"{base_name}.j", mesh)

            # Les objets ne doivent être que dans la collection de l'objet converti
            # Vider toutes les collections actuelles du label et de la ligne
            for collection in list(font_object.users_collection):
                collection.objects.unlink(font_object)
            for collection in list(line_object.users_collection):
                collection.objects.unlink(line_object)
            
            # Ajouter uniquement dans les collections de l'objet original
            for collection in collections:
                collection.objects.link(font_object)
                collection.objects.link(line_object)

            line_object.parent = font_object
            line_object.matrix_parent_inverse = font_object.matrix_world.inverted()
            line_object.location = Vector((0, 0, 0))

            if parent:
                font_object.parent = parent
                font_object.matrix_parent_inverse = parent.matrix_world.inverted()

            for child in children:
                child.parent = font_object
                child.matrix_parent_inverse = font_object.matrix_world.inverted()

            # Supprimer l'objet original
            bpy.ops.object.select_all(action='DESELECT')
            mesh_object.select_set(True)
            context.view_layer.objects.active = mesh_object
            bpy.data.objects.remove(mesh_object, do_unlink=True)
            
            bpy.ops.object.select_all(action='DESELECT')
            font_object.select_set(True)
            context.view_layer.objects.active = font_object

        return {"FINISHED"}

class OBJECT_OT_convert_location_to_delta(bpy.types.Operator):
    bl_idname = "object.convert_location_to_delta"
    bl_label = "Convert location to delta"
    bl_description = "For all selected labels, convert location to delta_location and reset location to zero."
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any(obj.type == 'FONT' and obj.name.endswith('.t') for obj in context.selected_objects)

    def execute(self, context):
        count = 0
        for obj in context.selected_objects:
            if obj.type == 'FONT' and obj.name.endswith('.t'):
                obj.delta_location = obj.location.copy()
                obj.location = Vector((0, 0, 0))
                count += 1
        self.report({'INFO'}, f"Converted location to delta_location on {count} labels.")
        return {'FINISHED'}

class VIEW3D_PT_z_label_panel(bpy.types.Panel):
    bl_label = "Z-Label"
    bl_idname = "VIEW3D_PT_z_label_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Z-Anatomy'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout

        layout.operator("object.make_label_from_mesh", text="Convert Selected to Labels")
        layout.operator("object.place_label_above_vertex", text="Position label + hook automatically")
        layout.operator("object.convert_location_to_delta", text="Convert location to delta")

        scene = context.scene
        row = layout.row()
        row.prop(scene, "z_label_lines_selectable")
        row = layout.row()
        row.prop(scene, "zlabel_hide_others", icon='HIDE_ON' if scene.zlabel_hide_others else 'HIDE_OFF')

def register():
    bpy.types.Scene.z_label_lines_selectable = bpy.props.BoolProperty(
        name="Lines Selectable",
        description="Toggle selectability of all line (.j) objects",
        default=True,
        update=update_lines_selectability
    )
    bpy.types.Scene.zlabel_hide_others = bpy.props.BoolProperty(
        name="Hide Other Labels",
        description="Hide all labels and lines except the active object and its descendants",
        default=False,
        update=lambda self, context: update_hide_others_labels(self, context)
    )

    classes = [
        OBJECT_OT_make_label_from_mesh,
        OBJECT_OT_place_label_above_vertex,
        OBJECT_OT_convert_location_to_delta,
        VIEW3D_PT_z_label_panel,
    ]

    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.app.handlers.depsgraph_update_post.append(depsgraph_update)

def unregister():
    bpy.app.handlers.depsgraph_update_post.remove(depsgraph_update)

    classes = [
        OBJECT_OT_make_label_from_mesh,
        OBJECT_OT_place_label_above_vertex,
        OBJECT_OT_convert_location_to_delta,
        VIEW3D_PT_z_label_panel,
    ]
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.z_label_lines_selectable
    del bpy.types.Scene.zlabel_hide_others

if __name__ == "__main__":
    try:
        unregister()
    except:
        pass
    register()