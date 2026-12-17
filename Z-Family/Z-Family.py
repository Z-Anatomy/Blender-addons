bl_info = {
    "name": "Z-Family",
    "author": "Marcin Zielinski, Gauthier Kervyn",
    "description": "Synchronise texte + sélection enfants + hide enfants",
    "blender": (4, 5, 0),
    "version": (0, 1, 5),
    "location": "View3D > Sidebar > Z-Anatomy",
    "category": "Interface"
}

import bpy
import os

def clean_name(name):
    return os.path.splitext(name)[0]

def get_all_children(obj):
    children = []
    for child in obj.children:
        children.append(child)
        children.extend(get_all_children(child))
    return children

def select_children_callback():
    try:
        if not bpy.context.scene.zanatomy_family.auto_select_children:
            return
        active_object = bpy.context.active_object
        if not active_object:
            return

        all_children = get_all_children(active_object)
        for child in all_children:
            child.select_set(True)
        bpy.context.view_layer.update()
        if all_children:
            print(f"Z-Family: {len(all_children)} enfant(s) sélectionné(s).")
    except Exception as e:
        print(f"Z-Family Error select: {str(e)}")

def hide_children_callback():
    try:
        if not bpy.context.scene.zanatomy_family.hide_children:
            return
        active_object = bpy.context.active_object
        if not active_object:
            return

        # Si parent caché, cacher enfants
        if active_object.hide_viewport or active_object.hide_get():
            all_children = get_all_children(active_object)
            for child in all_children:
                child.hide_viewport = True
                child.hide_set(True)
            bpy.context.view_layer.update()
            print(f"Z-Family: {len(all_children)} enfant(s) cachés.")
        # Si parent visible, ne rien faire (pas de force visible)
    except Exception as e:
        print(f"Z-Family Error hide: {str(e)}")

def msgbus_callback(*args):
    try:
        select_children_callback()
        hide_children_callback()

        if not bpy.context.scene.zanatomy_family.sync_text:
            return

        active_object = bpy.context.active_object
        if not active_object or not hasattr(active_object, "data"):
            return

        ta2id_name = active_object.get("TA2ID", active_object.data.name)
        basename = clean_name(ta2id_name)

        if basename not in bpy.data.texts:
            return

        text_editor_area = next((area for area in bpy.context.screen.areas if area.type == "TEXT_EDITOR"), None)
        if not text_editor_area:
            return

        current_text = text_editor_area.spaces[0].text
        if current_text and current_text.name != basename:
            text_editor_area.spaces[0].text = bpy.data.texts[basename]
            text_editor_area.spaces[0].top = 0
            text_editor_area.spaces[0].text.select_set(0, 0, 0, 0)
            text_editor_area.tag_redraw()
            print(f"Z-Family: Sync '{basename}'.")

    except Exception as e:
        print(f"Z-Family Error: {str(e)}")

class ZAnatomyFamilyProps(bpy.types.PropertyGroup):
    sync_text: bpy.props.BoolProperty(
        name="Sync Text Editor",
        description="Synchronise éditeur texte avec objet actif",
        default=True
    )
    auto_select_children: bpy.props.BoolProperty(
        name="Auto select children",
        description="Sélectionne enfants automatiquement",
        default=False
    )
    hide_children: bpy.props.BoolProperty(
        name="Hide children",
        description="Cache enfants quand parent caché",
        default=False,
        update=lambda self, context: hide_children_callback()
    )

class SYNCTEXT_PT_sync_text_panel(bpy.types.Panel):
    bl_label = "Show Definition"
    bl_idname = "VIEW3D_PT_sync_text"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Z-Anatomy'
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene.zanatomy_family, "sync_text")

class FAMILY_PT_panel(bpy.types.Panel):
    bl_label = "Family Controls"
    bl_idname = "VIEW3D_PT_family"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Z-Anatomy'
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        layout = self.layout
        props = context.scene.zanatomy_family
        layout.prop(props, "auto_select_children")
        layout.prop(props, "hide_children")

owner = object()
from bpy.app.handlers import persistent

@persistent
def load_handler(dummy):
    bpy.msgbus.clear_by_owner(owner)
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.LayerObjects, "active"),
        owner=owner,
        args=(),
        notify=msgbus_callback,
    )
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.Object, "hide_viewport"),
        owner=owner,
        args=(),
        notify=msgbus_callback,
    )

classes = (ZAnatomyFamilyProps, SYNCTEXT_PT_sync_text_panel, FAMILY_PT_panel)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.zanatomy_family = bpy.props.PointerProperty(type=ZAnatomyFamilyProps)
    load_handler(None)
    bpy.app.handlers.load_post.append(load_handler)

def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)
    bpy.app.handlers.load_post.remove(load_handler)
    bpy.msgbus.clear_by_owner(owner)
    del bpy.types.Scene.zanatomy_family

if __name__ == "__main__":
    register()