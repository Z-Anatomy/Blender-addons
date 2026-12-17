bl_info = {
    "name": "Z-Mirror",
    "author": "Gauthier Kervyn, Z-Anatomy",
    "version": (0, 0, 2),
    "blender": (2, 80, 0),
    "location": "View3D > Sidebar > Z-Anatomy",
    "description": "Activate or deactivate Mirror Modifiers on main collections",
    "warning": "",
    "category": "Interface",
}

import bpy


class ZANATOMY_PT_sync_panel(bpy.types.Panel):
    bl_label = "Z-Mirror"
    bl_idname = "VIEW3D_PT_Symmetrize"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Z-Anatomy'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout

        # Collections principales (enfants directs de la Scene Collection)
        main_collections = [
            col for col in context.scene.collection.children
            if not col.hide_viewport
            and any(
                any(mod.type == 'MIRROR' for mod in obj.modifiers)
                for obj in col.objects
            )
        ]

        # Affichage des collections contenant au moins un Mirror
        for collection in main_collections:
            row = layout.row()
            row.prop(collection, "zanatomy_mirror_enabled", text=collection.name)


def update_mirror_modifiers(collection, context):
    for obj in collection.objects:
        for modifier in obj.modifiers:
            if modifier.type == 'MIRROR':
                modifier.show_viewport = collection.zanatomy_mirror_enabled
                modifier.show_render = collection.zanatomy_mirror_enabled


def register():

    bpy.types.Collection.zanatomy_mirror_enabled = bpy.props.BoolProperty(
        name="Enable Mirror",
        description="Enable or disable all Mirror modifiers in this collection",
        default=True,
        update=lambda self, context: update_mirror_modifiers(self.id_data, context)
    )

    bpy.utils.register_class(ZANATOMY_PT_sync_panel)


def unregister():

    del bpy.types.Collection.zanatomy_mirror_enabled

    bpy.utils.unregister_class(ZANATOMY_PT_sync_panel)


if __name__ == "__main__":
    register()