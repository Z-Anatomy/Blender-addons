bl_info = {
    "name": "Z-Export",
    "author": "Marcin Zielinski, Morgan Le Chénéchal, Gauthier Kervyn",
    "description": "Preparatory operations for FBX export",
    "blender": (5, 0, 0),
    "version": (1, 22, 0),
    "location": "View3D > Sidebar > Z-Anatomy",
    "category": "Interface"
}

import bpy
import bmesh
import os
import re
from pathlib import Path
from math import radians
from mathutils import Matrix
import collections
from datetime import datetime

# ============================================================================
# Z-TRANSLATE PART (integrated)
# ============================================================================

_translations_cache = None
_last_modified_hash = None

def clean_name(name):
    """Clean name by separating suffix (.r, .l, etc.)"""
    match = re.search(r'(\.[rlojstei])', name)
    if match:
        suffix = match.group(1)
        parts = name.split(suffix, 1)
        return parts[0], suffix + parts[1]
    return name, ''

def fbx_default_name(collection_name):
    """'Skeletal system' for '1: Skeletal system': the number only serves the Blender shortcuts."""
    return safe_filename(re.sub(r"^\s*\d+\s*[:.\-_)]\s*", "", collection_name) or collection_name)


def safe_filename(name):
    """Name usable as a Windows file name (characters : ? * < > | " / and backslash replaced by _)."""
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip() or "_"

def first_n_bytes(string, n=63):
    """Truncate string to n UTF-8 bytes"""
    encoded = string.encode('utf-8', errors='replace')
    if len(encoded) <= n:
        return string
    return encoded[:n].decode('utf-8', errors='replace')

def decode_text_safely(text_block):
    """Decode a text block trying multiple encodings"""
    encodings = ['utf-8', 'latin1', 'windows-1252', 'iso-8859-1']
    for encoding in encodings:
        try:
            return text_block.as_string().encode(encoding).decode('utf-8', errors='replace')
        except UnicodeError:
            continue
    return text_block.as_string()

def get_translations():
    """Load and cache translations from '0.Translations'"""
    global _translations_cache, _last_modified_hash
    translations_text = bpy.data.texts.get('0.Translations')
    if not translations_text:
        return None, []

    current_hash = hash(translations_text.as_string())
    if _translations_cache is not None and current_hash == _last_modified_hash:
        return _translations_cache

    try:
        content = decode_text_safely(translations_text)
        lines = content.splitlines()
        if not lines:
            return None, []

        languages = [lang.strip() for lang in lines[0].split(';') if lang.strip()]
        trans_dict = {}

        for line in lines[1:]:
            if not line.strip():
                continue
            values = line.split(';')
            if len(values) == len(languages):
                key = values[0]
                trans_dict[key] = dict(zip(languages[1:], values[1:]))

        _translations_cache = trans_dict, languages
        _last_modified_hash = current_hash
        return trans_dict, languages
    except Exception as e:
        print(f"Error reading: {e}")
        return None, []

def get_available_languages(self, context):
    """Dynamically get available languages from '0.Translations'"""
    trans_dict, languages = get_translations() or ({}, [])
    available = [('NAVID', 'NAVID', '', 0)]
    for i, lang in enumerate(languages, start=1):
        available.append((lang, lang, '', i))
    return available

class OBJECT_OT_translate_atlas(bpy.types.Operator):
    bl_idname = "object.translate_atlas"
    bl_label = "Translate all"
    bl_description = "Translate objects and collections based on 'NAVID'"
    bl_options = {'REGISTER', 'UNDO'}

    lang: bpy.props.EnumProperty(
        items=get_available_languages,
        name="Language"
    )

    def execute(self, context):
        if self.lang == "NAVID":
            self._reset_to_navid()
            return {"FINISHED"}

        trans_dict, _ = get_translations() or ({}, [])
        if not trans_dict:
            self.report({"ERROR"}, message="Translation file not found or invalid.")
            return {"CANCELLED"}

        bpy.context.preferences.edit.use_global_undo = False
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=0)

        objects_translated = self._translate_objects(trans_dict)
        collections_translated = self._translate_collections(trans_dict)

        bpy.context.preferences.edit.use_global_undo = True
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)

        self.report({"INFO"}, message=f"Translated {objects_translated} objects and {collections_translated} collections to {self.lang}")
        return {"FINISHED"}

    def _reset_to_navid(self):
        objects_processed = 0
        collections_processed = 0

        bpy.context.preferences.edit.use_global_undo = False
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=0)

        for ob in bpy.data.objects:
            if ob.type in {"MESH", "CURVE", "FONT"}:
                navid, _ = clean_name(ob.data.name)
                base_name, ending = clean_name(ob.name)
                ob.name = navid + ending
                if ob.type == "FONT":
                    ob.data.body = ob.data.name.upper()
                objects_processed += 1

        for col in bpy.data.collections:
            if "NAVID" in col:
                col.name = col["NAVID"]
                collections_processed += 1

        bpy.context.preferences.edit.use_global_undo = True
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)

        self.report({"INFO"}, message=f"Reset {objects_processed} objects and {collections_processed} collections to NAVID")

    def _translate_objects(self, trans_dict):
        objects_translated = 0
        for ob in bpy.data.objects:
            if ob.type in {"MESH", "FONT", "CURVE"}:
                navid, _ = clean_name(ob.data.name)
                base_name, ending = clean_name(ob.name)
                if navid in trans_dict and self.lang in trans_dict[navid]:
                    new_name = trans_dict[navid][self.lang]
                    new_name = first_n_bytes(new_name)
                    ob.name = new_name + ending
                    if ob.type == "FONT":
                        ob.data.body = new_name.upper()
                    objects_translated += 1
        return objects_translated

    def _translate_collections(self, trans_dict):
        collections_translated = 0
        for col in bpy.data.collections:
            if not col.name.startswith('Collection') and "NAVID" in col:
                navid_name = col["NAVID"]
                has_apostrophe = navid_name.endswith("'")
                clean_navid = navid_name.rstrip("'") if has_apostrophe else navid_name
                if clean_navid in trans_dict and self.lang in trans_dict[clean_navid]:
                    new_name = trans_dict[clean_navid][self.lang]
                    new_name = first_n_bytes(new_name)
                    col.name = new_name + ("'" if has_apostrophe else "")
                    collections_translated += 1
        return collections_translated

    def invoke(self, context, event):
        wm = context.window_manager
        return wm.invoke_props_dialog(self)


# ============================================================================
# MIRROR IT FUNCTION
# ============================================================================
# Works for both models: the side is read from the end of each name.
#   .l <-> .r   lines .i <-> .j   labels .s <-> .t   origins/insertions .ol <-> .or, .e5l <-> .e5r ...
# Vet (cat) models are built on the left side and mirrored to the right,
# human models are built on the right side and mirrored to the left.
# The mirror is computed in world space across the mirror object ("0.Mirror", or the
# legacy name "0.Miroir"; world X = 0 if there is none), whatever the parents are.

MIRROR_OBJECT_NAMES = ("0.Mirror", "0.Miroir")
MIRROR_COLLECTION_PREFIX = "mirrorit"
SIDE_SWAP = {"l": "r", "r": "l", "i": "j", "j": "i", "s": "t", "t": "s"}


def mirror_name(name):
    """Name of the same structure on the other side, or None when the name has no side suffix.
    .l/.r, .i/.j, .s/.t, and .ol/.or, .el/.er, .o5l/.o5r, .e10l/.e10r ..."""
    base, dot, suffix = name.rpartition(".")
    if not dot or not base or not suffix:
        return None
    if suffix in SIDE_SWAP or re.fullmatch(r"[a-z]\d*[lr]", suffix):
        return base + "." + suffix[:-1] + SIDE_SWAP[suffix[-1]]
    return None


def find_mirror_object():
    for name in MIRROR_OBJECT_NAMES:
        ob = bpy.data.objects.get(name)
        if ob is not None:
            return ob
    return None


def find_mirror_collection():
    """The 'MirrorIt (delete modifier)' collection, whatever its exact spelling."""
    for col in bpy.data.collections:
        if col.name.replace(" ", "").lower().startswith(MIRROR_COLLECTION_PREFIX):
            return col
    return None


def world_mirror_matrix():
    """Reflection across the YZ plane of the mirror object."""
    ob = find_mirror_object()
    base = ob.matrix_world.normalized() if ob else Matrix.Identity(4)
    return base @ Matrix.Scale(-1, 4, (1, 0, 0)) @ base.inverted()


class ZEXPORT_OT_mirror_it(bpy.types.Operator):
    """Mirror selected objects to the other side and rename them"""
    bl_idname = "zexport.mirror_it"
    bl_label = "Mirror it"
    bl_description = ("Mirror selected objects to the other side and rename them "
                      "(.l <-> .r, .i <-> .j, .s <-> .t). Left to right for vet models, right to left for human")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        selected = list(context.selected_objects)
        if not selected:
            self.report({'WARNING'}, "No objects selected")
            return {'CANCELLED'}

        def depth(ob):
            d, p = 0, ob.parent
            while p is not None:
                d, p = d + 1, p.parent
            return d

        selected.sort(key=depth)            # parents are mirrored before their children
        mirror = world_mirror_matrix()
        flip_x = Matrix.Scale(-1, 4, (1, 0, 0))

        # Shapes deformed by hooks (lines) are baked before anything changes
        dg = context.evaluated_depsgraph_get()
        baked = {}
        for ob in selected:
            if ob.type == 'MESH' and any(m.type == 'HOOK' for m in ob.modifiers):
                ev = ob.evaluated_get(dg)
                me = ev.to_mesh()
                if len(me.vertices) == len(ob.data.vertices):
                    baked[ob] = [v.co.copy() for v in me.vertices]
                ev.to_mesh_clear()
        world = {ob: ob.matrix_world.copy() for ob in selected}

        duplicates = {}
        conflicts, no_side = [], []
        for ob in selected:
            for m in [m for m in ob.modifiers if m.type == 'MIRROR']:
                ob.modifiers.remove(m)

            dup = ob.copy()
            is_label = ob.type == 'FONT'
            if ob in baked or is_label:
                dup.data = ob.data.copy()
            for col in ob.users_collection:
                col.objects.link(dup)

            if ob in baked:
                for m in [m for m in dup.modifiers if m.type == 'HOOK']:
                    dup.modifiers.remove(m)
                for v, co in zip(dup.data.vertices, baked[ob]):
                    v.co = co
                dup.data.update()

            if ob.parent in duplicates:
                dup.parent = duplicates[ob.parent]

            target = mirror @ world[ob]
            if is_label:
                # keep the text readable: no mirrored letters, the text still grows outwards
                target = target @ flip_x
                align = dup.data.align_x
                if align in ('LEFT', 'RIGHT'):
                    dup.data.align_x = 'RIGHT' if align == 'LEFT' else 'LEFT'
            dup.matrix_world = target

            new_name = mirror_name(ob.name)
            if new_name:
                dup.name = new_name
                if dup.name != new_name:
                    conflicts.append(new_name)
            else:
                no_side.append(ob.name)
            duplicates[ob] = dup

        context.view_layer.update()

        msg = f"Mirrored {len(duplicates)} objects"
        if conflicts:
            msg += f" | {len(conflicts)} names already taken (got .001)"
            print("[Mirror it] names already taken:", conflicts)
        if no_side:
            msg += f" | {len(no_side)} names without side suffix"
            print("[Mirror it] names without side suffix:", no_side)
        self.report({'WARNING'} if conflicts else {'INFO'}, msg)
        return {'FINISHED'}


# ============================================================================
# THICKEN LINES FUNCTION (ORIGINAL Line2Mesh)
# ============================================================================

LINE_RADIUS_RATIO = 0.0015  # tube radius = 0.15 % of the line length (cat: ~0.005 as before)


class ZEXPORT_OT_thicken_lines(bpy.types.Operator):
    """Convert .i/.j lines to thick mesh with skin modifier"""
    bl_idname = "zexport.thicken_lines"
    bl_label = "Thicken lines"
    bl_description = "Convert .i/.j lines to thick mesh. Clears text from .s/.t labels (does NOT delete them)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        selected = context.selected_objects

        if not selected:
            self.report({'WARNING'}, "No objects selected")
            return {'CANCELLED'}

        if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')

        context.view_layer.objects.active = None
        
        line_objs = []

        dg = context.evaluated_depsgraph_get()
        
        for obj in selected:
            if '.i' in obj.name or '.j' in obj.name:
                print(obj.name)
                
                context.view_layer.objects.active = obj
                obj.select_set(True)
                
                hooks = [m for m in obj.modifiers if m.type == 'HOOK']
                if hooks:
                    # bake the shape given by ALL the hooks, then remove them
                    evaled = obj.evaluated_get(dg)
                    orig_mesh = evaled.to_mesh()
                    coords = [v.co.copy() for v in orig_mesh.vertices]
                    evaled.to_mesh_clear()
                    for m in hooks:
                        obj.modifiers.remove(m)
                    if len(coords) == len(obj.data.vertices):
                        for v, co in zip(obj.data.vertices, coords):
                            v.co = co
                    obj.data.update()

                # thickness proportional to the line length: same look on every model size,
                # and the line ends read by Unity (two corners of the tube) stay accurate
                length = sum((obj.data.vertices[e.vertices[0]].co - obj.data.vertices[e.vertices[1]].co).length
                             for e in obj.data.edges)
                radius = max(length * LINE_RADIUS_RATIO, 1e-6)
                skin = obj.modifiers.new('SkinMod', 'SKIN')
                for v in obj.data.skin_vertices[0].data:
                    v.radius = (radius, radius)
                
                line_objs.append(obj)
                obj.select_set(False)
                
            elif '.s' in obj.name or '.t' in obj.name:
                print(f"Clearing text from: {obj.name}")
                # Vérifier que c'est bien un objet texte (FONT)
                if obj.type == 'FONT':
                    obj.data.body = ''
                else:
                    print(f"Warning: {obj.name} has .s/.t suffix but is not a FONT object (type: {obj.type})")
        
        # reduce vertices number generated by the skin modifier    
        dg = context.evaluated_depsgraph_get()
        bm = bmesh.new()
        for obj in line_objs:
            # save current modified mesh                    
            evaled = obj.evaluated_get(dg)
            orig_mesh = evaled.to_mesh()
            
            # remove the skin
            for modifier in obj.modifiers:
                if modifier.type == 'SKIN':
                    obj.modifiers.remove(modifier)

            bm.from_mesh(orig_mesh)
            bmesh.ops.dissolve_limit(bm, angle_limit=radians(1.7), verts=bm.verts, edges=bm.edges)
            bm.to_mesh(obj.data)
            obj.data.update()
            bm.clear()

        bm.free()
        
        self.report({'INFO'}, f"Processed {len(line_objs)} lines")
        return {'FINISHED'}

# ============================================================================
# TENDONS TO MESH FUNCTION
# ============================================================================

class ZEXPORT_OT_tendons_to_mesh(bpy.types.Operator):
    """Convert selected curves to mesh and join with parent"""
    bl_idname = "zexport.tendons_to_mesh"
    bl_label = "Tendons to Mesh"
    bl_description = "Convert selected curves to mesh and join with parent"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        selected = context.selected_objects

        if not selected:
            self.report({'WARNING'}, "No objects selected")
            return {'CANCELLED'}

        if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        context.view_layer.objects.active = None

        converted_count = 0
        
        for obj in selected:
            if obj.type == "CURVE":
                obj.select_set(True)
                context.view_layer.objects.active = obj
                bpy.ops.object.convert(target='MESH')
                
                if obj.parent:
                    parent = obj.parent
                    parent.select_set(True)
                    context.view_layer.objects.active = obj.parent
                    bpy.ops.object.join()
                    converted_count += 1
                    
                    parent.select_set(False)
                    context.view_layer.objects.active = None
        
        self.report({'INFO'}, f"Converted {converted_count} curve objects to mesh")
        return {'FINISHED'}


# ============================================================================
# FIND CUCKOOS FUNCTION (OPTIMIZED)
# ============================================================================

class ZEXPORT_OT_find_cuckoos(bpy.types.Operator):
    """Find and select objects with inconsistent suffixes"""
    bl_idname = "zexport.find_cuckoos"
    bl_label = "Find cuckoos"
    bl_description = "Find objects with inconsistent suffixes"
    bl_options = {'REGISTER', 'UNDO'}

    SUFFIXES = (".t", ".s", ".i", ".j")

    def has_valid_suffix(self, name):
        """Return True if name ends with one of the suffixes."""
        return name.endswith(self.SUFFIXES)

    def get_object_suffix(self, name):
        """Return the suffix if found, else empty string."""
        for suffix in self.SUFFIXES:
            if name.endswith(suffix):
                return suffix
        return ''

    def execute(self, context):
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")

        # --- PRE-CALCULATE PARENT SUFFIX STATUS (optimization) ---
        # First pass: determine which objects have a suffix
        has_suffix = {}
        for obj in bpy.data.objects:
            has_suffix[obj] = self.has_valid_suffix(obj.name)
        
        # Second pass: determine which objects have a suffix in their ancestry
        # Use caching to avoid repeated parent traversal
        ancestor_has_suffix_cache = {}
        
        def has_suffix_in_ancestry(obj):
            if obj in ancestor_has_suffix_cache:
                return ancestor_has_suffix_cache[obj]
            
            current = obj.parent
            while current is not None:
                if has_suffix.get(current, False):
                    ancestor_has_suffix_cache[obj] = True
                    return True
                current = current.parent
            
            ancestor_has_suffix_cache[obj] = False
            return False

        # --- FIND CANDIDATES ---
        candidates = []
        
        for obj in bpy.data.objects:
            # Only check relevant object types
            if obj.type not in {"MESH", "CURVE", "FONT"}:
                continue
            
            # Skip if object has a suffix
            if has_suffix.get(obj, False):
                continue
            
            # Check if parent has suffix (using cache)
            if has_suffix_in_ancestry(obj):
                candidates.append(obj)
                continue
            
            # CRITERION: Inconsistent suffixes between object and data
            if hasattr(obj, 'data') and obj.data is not None:
                if hasattr(obj.data, 'name'):
                    obj_suffix = self.get_object_suffix(obj.name)
                    data_suffix = self.get_object_suffix(obj.data.name)
                    
                    # EXCEPTION: If object has .s and data has .t, it's NOT a cuckoo
                    if obj_suffix == '.s' and data_suffix == '.t':
                        continue
                    
                    # Inconsistent: one has suffix, the other doesn't, or they differ
                    if obj_suffix and data_suffix and obj_suffix != data_suffix:
                        candidates.append(obj)
                    elif obj_suffix and not data_suffix:
                        candidates.append(obj)
                    elif not obj_suffix and data_suffix:
                        candidates.append(obj)

        if not candidates:
            self.report({'INFO'}, "No cuckoos found")
            return {'CANCELLED'}

        # --- SELECT THE CANDIDATES ---
        bpy.ops.object.select_all(action='DESELECT')
        for obj in candidates:
            obj.select_set(True)
        if candidates:
            context.view_layer.objects.active = candidates[0]

        self.report({'INFO'}, f"Found {len(candidates)} cuckoos")
        return {'FINISHED'}


# ============================================================================
# FIND CROOKS FUNCTION
# ============================================================================

class ZEXPORT_OT_find_crooks(bpy.types.Operator):
    """Find objects with invalid mirror modifiers"""
    bl_idname = "zexport.find_crooks"
    bl_label = "Find crooks"
    bl_description = "Find objects with mirror modifier where mirror object is empty or not '0.Mirror' / '0.Miroir'"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")

        candidates = []

        for obj in bpy.data.objects:
            for modifier in obj.modifiers:
                if modifier.type == 'MIRROR':
                    # Check if mirror object is invalid
                    if modifier.mirror_object is None:
                        candidates.append(obj)
                        break
                    elif modifier.mirror_object.name not in MIRROR_OBJECT_NAMES:
                        candidates.append(obj)
                        break

        if not candidates:
            self.report({'INFO'}, "No crooks found")
            return {'CANCELLED'}

        # --- SELECT THE CANDIDATES ---
        bpy.ops.object.select_all(action='DESELECT')
        for obj in candidates:
            obj.select_set(True)
        if candidates:
            context.view_layer.objects.active = candidates[0]

        self.report({'INFO'}, f"Found {len(candidates)} crooks with invalid mirror modifiers")
        return {'FINISHED'}


# ============================================================================
# DIRECT ACTION BUTTONS
# ============================================================================

class ZEXPORT_OT_create_copy(bpy.types.Operator):
    """Save current file, then rename it with _Export suffix"""
    bl_idname = "zexport.create_copy"
    bl_label = "Create copy_export"
    bl_description = "Save the file, then rename it with _Export suffix"
    bl_options = {'REGISTER'}

    def execute(self, context):
        if not bpy.data.is_saved:
            self.report({'ERROR'}, "Please save the .blend file first")
            return {'CANCELLED'}

        src = Path(bpy.data.filepath)
        target = src.with_name(f"{src.stem}_Export{src.suffix}")

        if src == target:
            self.report({'WARNING'}, "File already has _Export suffix")
            return {'CANCELLED'}

        try:
            bpy.ops.wm.save_mainfile()
            bpy.ops.wm.save_as_mainfile(filepath=str(target), check_existing=False)
            self.report({'INFO'}, f"File saved and renamed: {target.name}")
        except Exception as e:
            self.report({'ERROR'}, f"Error: {str(e)[:100]}")
            return {'CANCELLED'}

        return {'FINISHED'}


class ZEXPORT_OT_export_lists(bpy.types.Operator):
    """Generate .txt files for bonus collections and sliders"""
    bl_idname = "zexport.export_lists"
    bl_label = "Export Sliders and Bonus lists"
    bl_description = "Generate text files for bonus collections and sliders"
    bl_options = {'REGISTER'}

    def execute(self, context):
        if not bpy.data.is_saved:
            self.report({'ERROR'}, "Please save the .blend file first")
            return {'CANCELLED'}

        try:
            self._export_bonus_collections()
        except Exception as e:
            self.report({'ERROR'}, f"Bonus collections error: {str(e)[:100]}")
            return {'CANCELLED'}

        try:
            self._export_sliders()
        except Exception as e:
            self.report({'ERROR'}, f"Sliders error: {str(e)[:100]}")
            return {'CANCELLED'}

        self.report({'INFO'}, "Lists exported successfully")
        return {'FINISHED'}

    def _export_bonus_collections(self):
        ROOT_COLLECTION_NAME = "Collections bonus"

        base_dir = Path(bpy.path.abspath("//")).resolve()
        output_dir = base_dir / ROOT_COLLECTION_NAME
        output_dir.mkdir(exist_ok=True)

        root_col = bpy.data.collections.get(ROOT_COLLECTION_NAME)
        if root_col is None:
            raise RuntimeError(f"Collection not found: {ROOT_COLLECTION_NAME}")

        mirror_col = find_mirror_collection()
        mirror_objs = set(mirror_col.all_objects) if mirror_col else set()

        def collect_objects_recursive(collection, seen_cols=None, ordered=None):
            if seen_cols is None:
                seen_cols = set()
            if ordered is None:
                ordered = []

            if collection in seen_cols:
                return ordered

            seen_cols.add(collection)

            for obj in collection.objects:
                if obj not in ordered:
                    ordered.append(obj)

            for child in collection.children:
                collect_objects_recursive(child, seen_cols, ordered)

            return ordered

        def generate_file_for_collection(col, output_dir):
            objs = collect_objects_recursive(col)
            lines = []

            for obj in objs:
                name = final_name(obj)        # the name the object has in the FBX (code + suffix)
                lines.append(name)
                if obj in mirror_objs:
                    alt = mirror_name(name)
                    if alt:
                        lines.append(alt)

            unique_lines = list(dict.fromkeys(lines))
            txt_path = output_dir / f"{safe_filename(col.name)}.txt"
            txt_path.write_text("\n".join(unique_lines) + ("\n" if unique_lines else ""), encoding="utf-8")

        def process_all_subcollections(col, output_dir):
            for child in col.children:
                generate_file_for_collection(child, output_dir)
                process_all_subcollections(child, output_dir)

        process_all_subcollections(root_col, output_dir)

    def _export_sliders(self):
        blend_file_path = bpy.data.filepath
        output_dir = os.path.join(os.path.dirname(blend_file_path), "Sliders")
        os.makedirs(output_dir, exist_ok=True)

        sliders_file = os.path.join(output_dir, "Sliders.txt")

        with open(sliders_file, 'w', encoding='utf-8') as f_sliders:
            for collection in bpy.data.collections:
                if 'Slider' in collection.name:
                    f_sliders.write(f"\n\n{collection.name.upper()}\n\n")

                    for child_collection in collection.children:
                        output_file = os.path.join(output_dir, f"{safe_filename(child_collection.name)}.txt")
                        objects_in_child = list(child_collection.objects)
                        names_to_write = set()

                        for obj in objects_in_child:
                            names_to_write.add(final_name(obj))   # name in the FBX (code + suffix)

                        mirror_col = find_mirror_collection()
                        mirror_objs = set(mirror_col.all_objects) if mirror_col else set()
                        for obj in objects_in_child:
                            if obj in mirror_objs:
                                alt = mirror_name(final_name(obj))
                                if alt:
                                    names_to_write.add(alt)

                        with open(output_file, 'w', encoding='utf-8') as f:
                            for name in sorted(names_to_write):
                                f.write(f"{name}\n")

                        f_sliders.write(f"{child_collection.name}:\n")
                        for name in sorted(names_to_write):
                            f_sliders.write(f"{name}\n")
                        f_sliders.write("\n")


class ZEXPORT_OT_list_objects_and_defs(bpy.types.Operator):
    """Generate object and definition lists (0.Obj_list and 0.DefList)"""
    bl_idname = "zexport.list_objects_and_defs"
    bl_label = "List Objects and Defs"
    bl_description = "Generate 0.Obj_list (vertices/points) and 0.DefList (definition lines -5)"
    bl_options = {'REGISTER'}

    TRANSLATIONS_NAME = "0.Translations"
    OBJ_LIST_NAME = "0.Obj_list"
    DEF_LIST_NAME = "0.DefList"

    def count_curve_points(self, curve_data):
        total_points = 0
        for spline in curve_data.splines:
            total_points += len(spline.bezier_points) if spline.type == 'BEZIER' else len(spline.points)
        return total_points

    def data_name_matches(self, data_name, navid):
        return data_name in {navid, f"{navid}.j", f"{navid}.l", f"{navid}.i"}

    def get_or_create_cleared_text(self, name):
        if name in bpy.data.texts:
            txt = bpy.data.texts[name]
            txt.clear()
        else:
            txt = bpy.data.texts.new(name)
        return txt

    def update_obj_list(self, translations_text):
        obj_list = self.get_or_create_cleared_text(self.OBJ_LIST_NAME)
        content = []
        
        for line in translations_text.lines:
            navid = line.body.split(';')[0].strip()
            if not navid:
                content.append(" ")
                continue
                
            mesh_obj = next((o for o in bpy.data.objects 
                            if o.type == 'MESH' and o.data and self.data_name_matches(o.data.name, navid)), None)
            if mesh_obj:
                content.append(str(len(mesh_obj.data.vertices)))
                continue
                
            curve_obj = next((o for o in bpy.data.objects 
                             if o.type == 'CURVE' and o.data and self.data_name_matches(o.data.name, navid)), None)
            if curve_obj:
                content.append(f"${self.count_curve_points(curve_obj.data)}")
                continue
                
            content.append(" ")
        
        obj_list.write("\n".join(content))

    def update_def_list(self, translations_text):
        def_list = self.get_or_create_cleared_text(self.DEF_LIST_NAME)
        content = []
        
        for line in translations_text.lines:
            navid = line.body.split(';')[0].strip()
            if not navid:
                content.append(" ")
                continue
                
            def_text = bpy.data.texts.get(navid)
            if def_text:
                line_count = len(def_text.lines) - 5
                content.append(str(max(0, line_count)))
            else:
                content.append(" ")
        
        def_list.write("\n".join(content))

    def execute(self, context):
        translations_text = bpy.data.texts.get(self.TRANSLATIONS_NAME)
        if not translations_text:
            self.report({'ERROR'}, f"'{self.TRANSLATIONS_NAME}' not found.")
            return {'CANCELLED'}
        
        try:
            self.update_obj_list(translations_text)
            self.update_def_list(translations_text)
            self.report({'INFO'}, f"✓ {self.OBJ_LIST_NAME} → vertices/points | {self.DEF_LIST_NAME} → definition lines - 5")
        except Exception as e:
            self.report({'ERROR'}, f"Error: {str(e)[:100]}")
            return {'CANCELLED'}
        
        return {'FINISHED'}


# ============================================================================
# EXPORT PIPELINE: CHECK BEFORE EXPORT / PREPARE EXPORT / EXPORT FBX
# ============================================================================
# Automates the steps of 'Exporter_en_fbx.txt' (E:\3D\Anatomy\Tutorials).
#   1. Check before export: read only, writes the text '0.Rapport export'.
#   2. Prepare export: lists, _Export copy, show all, Mirror it, Thicken lines,
#      Tendons to Mesh, objects renamed to their codes (TA2ID / NAVID).
#   3. Export FBX (Outliner > right click on the selected collections): one FBX named
#      after the first selected collection, the previous one moved to 'Archives'.

REPORT_TEXT_NAME = "0.Rapport export"
EXPORT_DIR_NAME = "Exported fbx"
EXPORT_DIR_PROP = "zexport_fbx_folder"     # destination folder remembered in the .blend (scene property)
PREPARED_FLAG = "zexport_prepared"
PRODUCTION_COLLECTION = "Production collections"
TENDONS_COLLECTION = "Tendons"
EXPORTED_TYPES = {"MESH", "CURVE", "FONT"}
CODE_RE = re.compile(r"\d+(\*\d+)?'?")
SUFFIX_RE = re.compile(r"[a-z]\d*[a-z]?")

# Settings of the FBX export window used for Z-Anatomy (same for human and vet models)
FBX_SETTINGS = dict(
    use_selection=True, use_visible=False, use_active_collection=False,
    object_types={'EMPTY', 'CAMERA', 'LIGHT', 'ARMATURE', 'MESH', 'OTHER'},
    use_custom_props=False,
    global_scale=1.0, apply_scale_options='FBX_SCALE_ALL',
    axis_forward='-Z', axis_up='Y', apply_unit_scale=True,
    use_space_transform=True, bake_space_transform=False,
    mesh_smooth_type='OFF', use_subsurf=False, use_mesh_modifiers=True,
    use_mesh_edges=False, use_triangles=False, use_tspace=False,
    path_mode='AUTO', batch_mode='OFF',
)


def split_suffix(name):
    """('1234', 't') for '1234.t'; (name, '') when the name has no suffix."""
    base, dot, suffix = name.rpartition(".")
    if dot and base and SUFFIX_RE.fullmatch(suffix):
        return base, suffix
    return name, ""


def name_kind(name):
    suffix = split_suffix(name)[1]
    if suffix in ("i", "j"):
        return "line"
    if suffix in ("s", "t"):
        return "label"
    return "structure"


BLENDER_NUMBER_RE = re.compile(r"\.\d{3,}$")      # ".001" added by Blender to make a name unique


def final_name(ob):
    """Name the object will have after the renaming to codes: code of the mesh (without the '.001' Blender adds
    when two meshes have the same name) + side/kind suffix of the object (or of the mesh when the object has none)."""
    if ob.type in EXPORTED_TYPES and ob.data is not None:
        code, data_ending = clean_name(ob.data.name)
        code = BLENDER_NUMBER_RE.sub("", code)
        _, ending = clean_name(ob.name)
        return code + (ending or BLENDER_NUMBER_RE.sub("", data_ending))
    return ob.name


def base_name(name):
    """Object name without its side/kind suffix and without Blender's '.001'."""
    return BLENDER_NUMBER_RE.sub("", clean_name(BLENDER_NUMBER_RE.sub("", name))[0]).strip()


def side_x(ob):
    """X of the object's geometry (vertices, curve points, or origin) in the frame of the mirror object,
    without modifiers: < 0 or > 0 tells the side of the body."""
    mirror = find_mirror_object()
    inv = mirror.matrix_world.inverted() if mirror else Matrix.Identity(4)
    pts = []
    if ob.type == 'MESH' and len(ob.data.vertices):
        pts = [v.co for v in ob.data.vertices]
    elif ob.type == 'CURVE':
        for sp in ob.data.splines:
            pts += [p.co for p in sp.bezier_points] + [p.co.xyz for p in sp.points]
    if pts:
        n = len(pts)
        center = sum((p for p in pts), pts[0] * 0) / n
        return (inv @ (ob.matrix_world @ center)).x
    return (inv @ ob.matrix_world.translation).x


def right_sign(objs, final):
    """-1 when the structures named .r lie at x < 0 of the mirror object (Blender convention), else +1."""
    xs = sorted(side_x(ob) for ob in objs if split_suffix(final[ob])[1] == "r" and ob.type in ('MESH', 'CURVE'))
    if not xs:
        return -1
    return -1 if xs[len(xs) // 2] < 0 else 1


def has_mirror_modifier(ob):
    return any(m.type == 'MIRROR' for m in ob.modifiers)


def collection_tree(col):
    """The collection and all its sub-collections, in Outliner order."""
    out = [col]
    for child in col.children:
        out += collection_tree(child)
    return out


BONUS_COLLECTION = "Collections bonus"
EXCLUDED_FLAG = "zexport_excluded_collections"


def excluded_collections(context):
    """Collections excluded from the view layer (hidden bonus collections...). Remembered by 'Prepare export',
    which includes everything, so that the report made afterwards still leaves them out."""
    saved = context.scene.get(EXCLUDED_FLAG)
    if saved is not None:
        return {bpy.data.collections.get(n) for n in saved} - {None}
    out = set()

    def walk(lc, excluded):
        excluded = excluded or lc.exclude
        if excluded:
            out.add(lc.collection)
        for child in lc.children:
            walk(child, excluded)
    walk(context.view_layer.layer_collection, False)
    return out


def scope_objects(scene, context=None):
    """Objects that end up in the exports: everything except what lives only in 'Production collections',
    in 'Collections bonus' (exported as lists only) or in collections excluded from the view layer."""
    context = context or bpy.context
    skip = set()
    for name in (PRODUCTION_COLLECTION, BONUS_COLLECTION):
        col = bpy.data.collections.get(name)
        if col:
            skip |= set(collection_tree(col))
    skip |= excluded_collections(context)
    mirror_col = find_mirror_collection()
    mirrored = set(mirror_col.all_objects) if mirror_col else set()
    result = []
    for ob in scene.objects:
        if ob.type not in EXPORTED_TYPES:
            continue
        cols = set(ob.users_collection)
        if cols and cols <= skip and ob not in mirrored:
            continue
        result.append(ob)
    return result


def slider_steps():
    """Step collections of the sliders: children of the collections whose name contains 'Slider'
    (directly, or through an intermediate collection such as '10 steps')."""
    steps = set()
    for col in bpy.data.collections:
        if "Slider" in col.name:
            for child in col.children:
                if child.objects or not child.children:
                    steps.add(child)
                else:
                    steps |= set(child.children)
    return steps


def translation_codes():
    """Codes of the first column of the text '0.Translations' (empty set if there is none)."""
    txt = bpy.data.texts.get("0.Translations")
    if txt is None:
        return set()
    lines = txt.as_string().splitlines()[1:]
    return {line.split(";")[0].strip() for line in lines if line.strip()}


def line_label_suffixes(objs, final):
    """Suffixes used in this file for lines and labels of the modelled side: ('j', 't') for the human (built on
    the right), ('i', 's') for the vet models (built on the left); read from the lines already named."""
    counts = collections.Counter(split_suffix(final[ob])[1] for ob in objs)
    return ("i", "s") if counts["i"] > counts["j"] else ("j", "t")


def self_named_labels(objs, final):
    """[(label, line or None, structure, named object)]: labels that name the structure they point to, or one of
    its parents ('Sacrum.t' on the line of the sacrum). They make no sense in the hierarchy and are removed."""
    in_scope = set(objs)
    code = lambda ob: split_suffix(final.get(ob) or final_name(ob))[0]
    found = []
    for label in objs:
        if name_kind(final[label]) != "label":
            continue
        line = label.parent if label.parent in in_scope and name_kind(final[label.parent]) == "line" else None
        structure = line.parent if line else label.parent
        p = structure
        while p:
            if code(p) == code(label):
                found.append((label, line, structure, p))
                break
            p = p.parent
    return found


def classify_same_names(objs, final):
    """Groups of objects that would get the same name, sorted into:
    old_labels: (label, line) - label (text) parent of its line, both without suffix: old hierarchy
    pairs:      (a, b) - two objects of the same kind on both sides of the midline, without side suffix
    others:     list of objects"""
    groups = collections.defaultdict(list)
    for ob in objs:
        groups[final[ob]].append(ob)
    old_labels, pairs, others = [], [], []
    for name, group in groups.items():
        if len(group) < 2:
            continue
        if len(group) == 2:
            a, b = group
            label = a if a.type == 'FONT' else b if b.type == 'FONT' else None
            line = b if label is a else a
            if (label is not None and line.type == 'MESH' and line.parent is label
                    and len(line.data.vertices) == 2 and not split_suffix(final[line])[1]):
                old_labels.append((label, line))
                continue
            if (a.type == b.type and a.type in ('MESH', 'CURVE') and not split_suffix(name)[1]
                    and not has_mirror_modifier(a) and not has_mirror_modifier(b)):
                xa, xb = side_x(a), side_x(b)
                if xa * xb < 0 and min(abs(xa), abs(xb)) > 1e-4:
                    pairs.append((a, b))
                    continue
        others.append(group)
    return old_labels, pairs, others


def top_collections_map():
    """Collection -> name of the collection directly under the scene collection that contains it (its 'system')."""
    out = {}
    for top in bpy.context.scene.collection.children:
        for col in collection_tree(top):
            out.setdefault(col, top.name)
    return out


def top_collection(ob, tops):
    for col in ob.users_collection:
        if col in tops:
            return tops[col]
    return ob.users_collection[0].name if ob.users_collection else "-"


def missing_sides(objs, final, produced, mirrored):
    """Structures (and their lines/labels) with a side suffix whose other side does not exist after 'Mirror it'.
    Those of the modelled side that are not in MirrorIt can be added to it."""
    missing = [ob for ob in objs if split_suffix(final[ob])[1][-1:] in ("l", "r")
               and mirror_name(final[ob]) and mirror_name(final[ob]) not in produced]
    sides = collections.Counter(split_suffix(final[ob])[1][-1:] for ob in mirrored if ob in final)
    modelled = sides.most_common(1)[0][0] if sides else "r"
    # an object with a mirror modifier already holds both sides: median structure (suffix to remove) or bilateral
    # one (to put in MirrorIt): that is an anatomical choice, left to the user
    fixable = [ob for ob in missing if split_suffix(final[ob])[1][-1:] == modelled and ob not in mirrored
               and not has_mirror_modifier(ob)]
    return missing, fixable, modelled


def build_report(context):
    """Returns (number of problems, report text)."""
    scene = context.scene
    prepared = bool(scene.get(PREPARED_FLAG))
    objs = scope_objects(scene, context)
    mirror_col = find_mirror_collection()
    mirrored = set() if prepared or not mirror_col else set(mirror_col.all_objects)
    final = {ob: final_name(ob) for ob in objs}
    by_final = {}
    produced = collections.defaultdict(list)          # name in the FBX -> objects giving it
    for ob in objs:
        produced[final[ob]].append(ob.name)
        by_final[final[ob]] = ob
        if ob in mirrored:
            other = mirror_name(final[ob]) or final[ob] + ".001"
            produced[other].append(ob.name + " (copie miroir)")

    def show(ob):
        return ob.name if ob.name == final[ob] else f"{ob.name}  (deviendra {final[ob]})"

    sections = []

    def section(title, explanation, items):
        if items:
            sections.append((title, explanation, sorted(items)))

    tops = top_collections_map()
    old_labels, pairs, others = classify_same_names(objs, final)
    line_suf, label_suf = line_label_suffixes(objs, final)
    section("Label et ligne à l'ancienne [corrigé par « Fix small errors »]",
            f"Le label (texte) est le parent de sa ligne et aucun des deux n'a de suffixe. « Fix small errors » "
            f"renomme la ligne .{line_suf} et le label .{label_suf}, met la ligne sous la structure et le label sous la ligne.",
            [f"{final[label]} : {label.name} (label) > {line.name} (ligne)  [{top_collection(label, tops)}]"
             for label, line in old_labels])
    section("Label qui porte le nom de sa propre structure [supprimé par « Fix small errors »]",
            "Un label nomme une partie de la structure : celui qui répète le nom de la structure (ou d'un de ses "
            "parents) n'a pas de sens dans la hiérarchie. « Fix small errors » le supprime, avec sa ligne si elle ne "
            "porte rien d'autre.",
            [f"{final[label]} : {label.name}" + (f" (ligne {line.name})" if line else " (sans ligne)") +
             f" sous {structure.name if structure else 'rien'}" + (f", nom de {named.name}" if named is not structure else "") +
             f"  [{top_collection(label, tops)}]" for label, line, structure, named in self_named_labels(objs, final)])
    sign = right_sign(objs, final)
    section("Paire gauche/droite sans suffixe [corrigé par « Fix small errors »]",
            "Deux objets du même code, un de chaque côté : « Fix small errors » leur ajoute .r / .l selon leur position.",
            [f"{final[a]} : {a.name} + {b.name}  [{top_collection(a, tops)}]" for a, b in pairs])
    section("Même nom deux fois dans l'export",
            "Ces objets recevraient le même nom : Blender en renommerait un en « .001 ». "
            "Paire gauche/droite : ajouter .l / .r. Doublon : supprimer. Structures différentes : corriger le code.",
            [f"{final[g[0]]} : " + " + ".join(f"{ob.name} ({ob.type.lower()}, {top_collection(ob, tops)}"
                                               + (", miroir" if has_mirror_modifier(ob) else "") + ")" for ob in g)
             for g in others]
            + [f"{name} : {' + '.join(srcs)}" for name, srcs in produced.items()
               if len(srcs) > 1 and any("(copie miroir)" in s for s in srcs)])
    section("Copie miroir sans suffixe de côté",
            "Ces objets de la collection MirrorIt n'ont pas de suffixe .l/.r : leur copie s'appellerait « .001 ».",
            [show(ob) for ob in mirrored if ob in final and mirror_name(final[ob]) is None])
    section("Nom qui n'est pas un code",
            "Le maillage de ces objets ne porte pas un code TA2ID / NAVID : renommer le maillage (ou l'objet) avec son code.",
            [show(ob) for ob in objs if not CODE_RE.fullmatch(split_suffix(final[ob])[0])])
    known = translation_codes()
    if known:
        section("Code absent de 0.Translations",
                "Ces codes ne figurent pas dans la première colonne du texte 0.Translations.",
                [show(ob) for ob in objs if CODE_RE.fullmatch(split_suffix(final[ob])[0])
                 and split_suffix(final[ob])[0] not in known and split_suffix(final[ob])[0].rstrip("'") not in known])
    section("Suffixe en double",
            "Le nom se termine par deux suffixes (ex. 1129.t.t).",
            [show(ob) for ob in objs if re.search(r"\.[a-z]\d*[a-z]?\.[a-z]\d*[a-z]?$", final[ob])])
    missing, fixable, modelled = missing_sides(objs, final, produced, mirrored)
    section(f"Côté manquant, ajouté à MirrorIt [corrigé par « Fix small errors »]",
            f"Structure .{modelled} sans l'autre côté et hors de MirrorIt : « Fix small errors » l'ajoute à MirrorIt "
            "(avec ses lignes et labels) sans la retirer de ses autres collections.",
            [show(ob) for ob in fixable])
    section("Côté manquant, avec modificateur miroir",
            "Les deux côtés sont dans un seul objet (modificateur miroir) mais le nom porte un côté. Structure médiane "
            "(ex. processus xiphoïde, corps calleux) : retirer le suffixe. Structure paire (ex. artère iliaque) : "
            "mettre l'objet dans MirrorIt (le modificateur sera supprimé et l'autre côté créé).",
            [show(ob) for ob in missing if ob not in fixable and has_mirror_modifier(ob)])
    section("Côté manquant",
            "Il existe un côté (.r ou .l) sans l'autre, même après « Mirror it » : côté à créer, "
            "ou structure médiane qui ne doit pas porter de suffixe.",
            [show(ob) for ob in missing if ob not in fixable and not has_mirror_modifier(ob)])

    expected = 8 if prepared else 2
    lines = [ob for ob in objs if name_kind(final[ob]) == "line"]
    labels = [ob for ob in objs if name_kind(final[ob]) == "label"]
    section(f"Ligne qui n'a pas {expected} sommets",
            "L'appli lit les extrémités d'une ligne sur ses sommets : une ligne doit être un simple segment de 2 points "
            "(8 sommets après « Thicken lines »).",
            [f"{show(ob)}  ({len(ob.data.vertices)} sommets)" for ob in lines
             if ob.type == 'MESH' and len(ob.data.vertices) != expected])
    section("Ligne sans label",
            "Chaque ligne (.i/.j) doit avoir son label (.s/.t) comme enfant.",
            [show(ob) for ob in lines if not any(c in final and name_kind(final[c]) == "label" for c in ob.children)])
    section("Label sans ligne",
            "Chaque label (.s/.t) doit être l'enfant d'une ligne (.i/.j).",
            [show(ob) for ob in labels if not (ob.parent in final and name_kind(final[ob.parent]) == "line")])
    section("Ligne hors structure",
            "Chaque ligne doit être l'enfant de la structure qu'elle désigne.",
            [show(ob) for ob in lines if not (ob.parent in final and name_kind(final[ob.parent]) == "structure")])

    # sliders: each structure with geometry, or one of its parents, in exactly one step of a slider
    steps = slider_steps()
    if steps:
        def chain_steps(ob):
            found = set()
            while ob is not None:
                found |= {c for c in ob.users_collection if c in steps}
                ob = ob.parent
            return found
        structures = [ob for ob in objs if name_kind(final[ob]) == "structure"
                      and ((ob.type == 'MESH' and len(ob.data.vertices)) or ob.type == 'CURVE')]
        per = {ob: chain_steps(ob) for ob in structures}
        if not any(per.values()):
            section("Sliders", "", [f"Les étapes des sliders ({len(steps)} collections) ne contiennent encore aucun objet."])
        else:
            none = collections.Counter(top_collection(ob, tops) for ob, s in per.items() if not s)
            section("Dans aucune étape de slider",
                    "Chaque structure visible, ou un de ses parents, doit être dans une et une seule étape d'un slider "
                    "(il suffit de mettre le parent : l'appli masque ses enfants avec lui).",
                    [f"{show(ob)}  [{top_collection(ob, tops)}]" for ob, s in per.items() if not s])
            section("Dans plusieurs étapes de slider",
                    "La structure ou ses parents sont dans plusieurs étapes : n'en garder qu'une.",
                    [f"{show(ob)} : " + ", ".join(sorted(c.name for c in s)) for ob, s in per.items() if len(s) > 1])

    setup = []
    if find_mirror_object() is None:
        setup.append("Aucun objet miroir nommé « 0.Mirror ».")
    elif find_mirror_object().name != MIRROR_OBJECT_NAMES[0]:
        setup.append(f"L'objet miroir s'appelle « {find_mirror_object().name} » : le renommer « 0.Mirror ».")
    if mirror_col is None:
        setup.append("Aucune collection « MirrorIt (delete modifier) ».")
    elif mirror_col.name != "MirrorIt (delete modifier)":
        setup.append(f"La collection miroir s'appelle « {mirror_col.name} » : la renommer « MirrorIt (delete modifier) ».")
    no_target = [ob.name for ob in objs for m in ob.modifiers if m.type == 'MIRROR' and m.mirror_object is None]
    if no_target:
        setup.append(f"{len(no_target)} modificateurs miroir sans objet miroir : " + ", ".join(sorted(no_target)))
    if not known:
        setup.append("Pas de texte « 0.Translations » : les codes n'ont pas pu être comparés au lexique.")
    section("Réglages du fichier", "", setup)

    count = sum(len(items) for title, _, items in sections if title != "Réglages du fichier")
    head = [f"RAPPORT AVANT EXPORT - {Path(bpy.data.filepath).name or 'fichier non enregistré'}",
            f"{datetime.now():%d/%m/%Y %H:%M} - {len(objs)} objets vérifiés"
            + (" (fichier déjà préparé)" if prepared else f", dont {len(mirrored)} à copier en miroir"),
            f"{count} problème(s) à corriger." if count else "Aucun problème trouvé.", ""]
    body = []
    for title, explanation, items in sections:
        body += [f"== {title} ({len(items)}) ==", *( [explanation] if explanation else [] ), *items, ""]
    return count, "\n".join(head + body)


def write_report_text(text, name=REPORT_TEXT_NAME):
    txt = bpy.data.texts.get(name) or bpy.data.texts.new(name)
    txt.clear()
    txt.write(text)
    return txt


def show_everything(context):
    """Include and show every collection and object of the view layer, make them selectable."""
    def walk(lc):
        lc.exclude = False
        lc.hide_viewport = False
        for child in lc.children:
            walk(child)
    walk(context.view_layer.layer_collection)
    for col in bpy.data.collections:
        col.hide_viewport = False
        col.hide_select = False
    for ob in context.view_layer.objects:
        ob.hide_viewport = False
        ob.hide_select = False
        ob.hide_set(False)


def rename_objects_to_codes():
    """Same result as 'Translate all > NAVID', in two passes so that no object gets a '.001'
    only because another one still had the name at that moment. Returns the names Blender had to change."""
    obs = [ob for ob in bpy.data.objects if ob.type in EXPORTED_TYPES and ob.data is not None]
    targets = {ob: final_name(ob) for ob in obs}
    for i, ob in enumerate(obs):
        ob.name = f"__zexport_tmp_{i}"
    clashes = []
    for ob in obs:
        ob.name = targets[ob]
        if ob.name != targets[ob]:
            clashes.append(f"{targets[ob]} -> {ob.name}")
        if ob.type == 'FONT':
            ob.data.body = ob.data.name.upper()
    for col in bpy.data.collections:
        if "NAVID" in col:
            col.name = col["NAVID"]
    return clashes


def run_on(context, objs, op):
    """Runs an operator with 'objs' as the selection."""
    if not objs:
        return {'CANCELLED'}
    with context.temp_override(selected_objects=objs, selected_editable_objects=objs,
                               active_object=objs[0], object=objs[0]):
        return op()


class ZEXPORT_OT_check_export(bpy.types.Operator):
    """Check the file before export (changes nothing)"""
    bl_idname = "zexport.check_export"
    bl_label = "Check before export"
    bl_description = "Check names, codes, sides, lines and labels before export. Changes nothing; writes the text '0.Rapport export'"
    bl_options = {'REGISTER'}

    def execute(self, context):
        count, text = build_report(context)
        write_report_text(text)
        print(text)
        self.report({'WARNING'} if count else {'INFO'},
                    (f"{count} problem(s)" if count else "No problem found") + f" - see the text '{REPORT_TEXT_NAME}'")
        return {'FINISHED'}


FIX_REPORT_NAME = "0.Rapport corrections"


def normalize_term(s):
    s = re.sub(r"[\"'’*]", "", s.lower())
    return " ".join(s.split()).strip(" .")


def translation_lookup():
    """Normalised name (any language of '0.Translations') -> set of codes."""
    txt = bpy.data.texts.get("0.Translations")
    out = collections.defaultdict(set)
    if txt is None:
        return out
    for line in txt.as_string().splitlines()[1:]:
        cells = line.split(";")
        if len(cells) < 2 or not cells[0].strip():
            continue
        for cell in cells[1:]:
            if cell.strip():
                out[normalize_term(cell)].add(cells[0].strip())
    return out


def set_parent_keep_world(ob, parent):
    world = ob.matrix_world.copy()
    ob.parent = parent
    ob.matrix_world = world


# ----------------------------------------------------------------------------
# Clean group transforms: groups at rotation 0 and scale 1, nothing moves
# ----------------------------------------------------------------------------

def is_group_object(ob):
    """An object that only holds others: an empty, or a mesh without vertices."""
    return ob.type == 'EMPTY' or (ob.type == 'MESH' and len(ob.data.vertices) == 0)


def referenced_objects():
    """Objects used by a modifier or a constraint (mirror object...): their transform matters."""
    refs = set()
    for ob in bpy.data.objects:
        for m in ob.modifiers:
            for attr in ("mirror_object", "offset_object", "object", "start_cap", "end_cap", "curve", "target"):
                v = getattr(m, attr, None)
                if isinstance(v, bpy.types.Object):
                    refs.add(v)
        for c in ob.constraints:
            v = getattr(c, "target", None)
            if isinstance(v, bpy.types.Object):
                refs.add(v)
    return refs


def has_local_mess(ob):
    """Delta transforms, quaternion rotation or parent inverse matrix: leftovers of old FBX imports."""
    return (any(abs(v) > 1e-6 for v in ob.delta_location) or any(abs(v) > 1e-6 for v in ob.delta_rotation_euler)
            or any(abs(a - b) > 1e-6 for a, b in zip(ob.delta_rotation_quaternion, (1, 0, 0, 0)))
            or any(abs(v - 1) > 1e-6 for v in ob.delta_scale) or ob.rotation_mode in ('QUATERNION', 'AXIS_ANGLE')
            or ob.matrix_parent_inverse != Matrix.Identity(4))


def reset_deltas(ob):
    """Delta transforms back to neutral and rotation in XYZ degrees (the matrix is set again just after)."""
    ob.delta_location = (0, 0, 0)
    ob.delta_rotation_euler = (0, 0, 0)
    ob.delta_rotation_quaternion = (1, 0, 0, 0)
    ob.delta_scale = (1, 1, 1)
    if ob.rotation_mode in ('QUATERNION', 'AXIS_ANGLE'):
        ob.rotation_mode = 'XYZ'


def world_matrices(objects):
    """World matrix of each object computed from its parents (independent of what is visible or evaluated)."""
    world = {}

    def w(ob):
        m = world.get(ob)
        if m is None:
            m = ob.matrix_basis.copy()
            if ob.parent:
                m = w(ob.parent) @ ob.matrix_parent_inverse @ m
            world[ob] = m
        return m
    for ob in objects:
        w(ob)
    return world


def clean_group_transforms(scene):
    """Groups get rotation 0 and scale 1 (only their position is kept); their children are recomputed so that
    their place in the scene does not change. Returns (cleaned groups, skipped groups with reason, max shift)."""
    objs = list(scene.objects)
    world = world_matrices(objs)
    refs = referenced_objects()
    skipped = {}
    cleaned = []
    for ob in objs:
        if not is_group_object(ob):
            continue
        loc, rot, sca = world[ob].decompose()
        if ob in refs:
            skipped[ob.name] = "used by a modifier or constraint"
        elif ob.constraints:
            skipped[ob.name] = "has constraints"
        elif ob.parent and ob.parent_type != 'OBJECT':
            skipped[ob.name] = "parent type " + ob.parent_type
        elif any(c.parent_type != 'OBJECT' or c.constraints for c in ob.children):
            skipped[ob.name] = "a child has constraints or a vertex/bone parent"
        elif (abs(rot.angle) > 1e-6 or any(abs(s - 1) > 1e-6 for s in sca)      # not aligned with the world
              or has_local_mess(ob)):                                         # or deltas, quaternion...
            cleaned.append(ob)
    cleaned_set = set(cleaned)
    target = {ob: (Matrix.Translation(world[ob].translation) if ob in cleaned_set else world[ob]) for ob in objs}
    to_set = set(cleaned)
    for g in cleaned:
        to_set.update(g.children)
    # parents first, so that each basis is computed from final values
    depth = lambda ob: 0 if ob.parent is None else 1 + depth(ob.parent)
    for ob in sorted(to_set, key=depth):
        reset_deltas(ob)
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = (target[ob.parent].inverted() @ target[ob]) if ob.parent else target[ob].copy()
    after = world_matrices(objs)
    shift = 0.0
    for ob in objs:
        if ob in cleaned_set:
            continue
        d = after[ob] - world[ob]
        shift = max(shift, max(abs(d[i][j]) for i in range(4) for j in range(4)))
    return cleaned, skipped, shift


class ZEXPORT_OT_clean_group_transforms(bpy.types.Operator):
    """Groups (objects without geometry) at rotation 0 and scale 1, without moving anything"""
    bl_idname = "zexport.clean_group_transforms"
    bl_label = "Clean group transforms"
    bl_description = ("Groups (empties and meshes without vertices) get rotation 0 and scale 1; their children are "
                      "recomputed so that nothing moves in the scene. Removes the 90° rotations and odd scales left by "
                      "old imports. Report in the text '0.Rapport groupes'")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.scene.get(PREPARED_FLAG):
            self.report({'ERROR'}, "Use it in the original .blend, not in the _Export copy")
            return {'CANCELLED'}
        if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        cleaned, skipped, shift = clean_group_transforms(context.scene)
        lines = [f"NETTOYAGE DES GROUPES - {Path(bpy.data.filepath).name} - {datetime.now():%d/%m/%Y %H:%M}",
                 f"{len(cleaned)} groupes remis à rotation 0 et échelle 1 (enfants recalculés).",
                 f"Plus grand déplacement d'un objet non-groupe : {shift:.2e} (0 = rien n'a bougé).", ""]
        if skipped:
            lines.append(f"{len(skipped)} groupes laissés tels quels :")
            lines += [f"  {n} : {why}" for n, why in sorted(skipped.items())]
            lines.append("")
        lines.append("Groupes nettoyés :")
        lines += ["  " + g.name for g in sorted(cleaned, key=lambda o: o.name)]
        txt = bpy.data.texts.get("0.Rapport groupes") or bpy.data.texts.new("0.Rapport groupes")
        txt.clear()
        txt.write("\n".join(lines))
        level = 'INFO' if shift < 1e-4 else 'WARNING'
        self.report({level}, f"{len(cleaned)} groups cleaned, max shift {shift:.1e} - see '0.Rapport groupes'")
        return {'FINISHED'}


class ZEXPORT_OT_fix_small_errors(bpy.types.Operator):
    """Fix automatically the errors of the report that have only one possible fix"""
    bl_idname = "zexport.fix_small_errors"
    bl_label = "Fix small errors"
    bl_description = ("Fix what the check can fix with certainty: old label/line pairs, labels named like their "
                      "own structure (removed), left/right pairs without "
                      "suffix, missing sides added to MirrorIt, double suffixes, mesh names found in 0.Translations, "
                      "mirror object of mirror modifiers. Every change is listed in '0.Rapport corrections'. Ctrl+Z undoes")
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        scene = context.scene
        if scene.get(PREPARED_FLAG):
            self.report({'ERROR'}, "This is a prepared '_Export' file: fix the original file instead")
            return {'CANCELLED'}
        if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        log = collections.defaultdict(list)
        objs = scope_objects(scene, context)

        def rename(ob, new, title):
            old = ob.name
            ob.name = new
            log[title].append(f"{old} -> {ob.name}" + ("   (nom déjà pris : Blender a ajouté un numéro)"
                                                       if ob.name != new else ""))

        # 1. double suffix: 1129.t.t -> 1129.t
        for ob in objs:
            m = re.search(r"(\.[a-z]\d*[a-z]?)\1$", ob.name)
            if m:
                rename(ob, ob.name[:-len(m.group(1))], "Suffixe en double retiré")

        # 2. mesh names that are not a code: found in 0.Translations (name of the mesh, else of the object)
        lookup = translation_lookup()
        if lookup:
            for ob in objs:
                if ob.data is None:
                    continue
                code = split_suffix(final_name(ob))[0]
                if CODE_RE.fullmatch(code):
                    continue
                for candidate in (clean_name(ob.data.name)[0], base_name(ob.name)):
                    codes = lookup.get(normalize_term(BLENDER_NUMBER_RE.sub("", candidate)), set())
                    if len(codes) == 1:
                        users = [o for o in bpy.data.objects if o.data is ob.data]
                        if len({normalize_term(base_name(o.name)) for o in users}) > 1 and ob.data.users > 1:
                            log["Maillage partagé par des objets de noms différents (non corrigé)"].append(
                                f"{ob.data.name} : " + ", ".join(o.name for o in users))
                            break
                        old = ob.data.name
                        ob.data.name = next(iter(codes))
                        log["Maillage renommé avec son code (trouvé dans 0.Translations)"].append(
                            f"{ob.name} : maillage « {old} » -> {ob.data.name}")
                        break
                    if len(codes) > 1:
                        log["Plusieurs codes possibles (non corrigé)"].append(
                            f"{ob.name} : {candidate} -> {', '.join(sorted(codes))}")
                        break

        final = {ob: final_name(ob) for ob in objs}
        line_suf, label_suf = line_label_suffixes(objs, final)
        old_labels, pairs, _ = classify_same_names(objs, final)

        # 3. old label/line pairs: line under the structure, label under the line, suffixes .j/.t (.i/.s)
        for label, line in old_labels:
            structure = label.parent
            set_parent_keep_world(line, structure)
            set_parent_keep_world(label, line)
            base = base_name(label.name)
            line_old, label_old = line.name, label.name
            line.name = f"{base}.{line_suf}"
            label.name = f"{base}.{label_suf}"
            log["Label et ligne remis dans l'ordre structure > ligne > label"].append(
                f"{line_old} -> {line.name} (sous {structure.name if structure else 'rien'}), "
                f"{label_old} -> {label.name} (sous la ligne)")

        # 3b. labels named like their own structure: removed, with their line when it holds nothing else
        final = {ob: final_name(ob) for ob in objs}
        doomed = []
        for label, line, structure, named in self_named_labels(objs, final):
            with_line = line is not None and len(line.children) == 1
            log["Label au nom de sa propre structure supprimé"].append(
                label.name + (f" et sa ligne {line.name}" if with_line else "") +
                f" (sous {structure.name if structure else 'rien'}" + (f", nom de {named.name})" if named is not structure else ")"))
            doomed += [label] + ([line] if with_line else [])
        if doomed:
            gone = set(doomed)
            objs = [ob for ob in objs if ob not in gone]
            for ob in doomed:
                bpy.data.objects.remove(ob, do_unlink=True)
            final = {ob: final_name(ob) for ob in objs}
        # 4. left/right pairs without suffix: .r / .l from the position
        sign = right_sign(objs, final)
        for a, b in pairs:
            for ob in (a, b):
                side = "r" if side_x(ob) * sign > 0 else "l"
                rename(ob, f"{base_name(ob.name)}.{side}", "Paire gauche/droite : côté ajouté selon la position")

        # 5. missing sides: structures of the modelled side (with their lines/labels) linked to MirrorIt
        mirror_col = find_mirror_collection()
        if mirror_col:
            final = {ob: final_name(ob) for ob in objs}
            mirrored = set(mirror_col.all_objects)
            produced = set(final.values()) | {mirror_name(final[o]) for o in mirrored if o in final and mirror_name(final[o])}
            _, fixable, _ = missing_sides(objs, final, produced, mirrored)
            for ob in fixable:
                for o in [ob] + [c for c in ob.children_recursive if c in final and name_kind(final[c]) != "structure"]:
                    if o not in mirrored and o.name not in mirror_col.objects:
                        mirror_col.objects.link(o)
                        mirrored.add(o)
                        log["Ajouté à MirrorIt (sans quitter ses autres collections)"].append(o.name)

        # 6. mirror modifiers without mirror object, when the result does not change
        mirror = find_mirror_object()
        if mirror:
            mx = (mirror.matrix_world.to_3x3().normalized() @ Matrix.Identity(3)[0]).normalized()
            inv = mirror.matrix_world.inverted()
            for ob in objs:
                for m in ob.modifiers:
                    if m.type != 'MIRROR' or m.mirror_object is not None:
                        continue
                    ox = (ob.matrix_world.to_3x3().normalized() @ Matrix.Identity(3)[0]).normalized()
                    same = (tuple(m.use_axis) == (True, False, False) and abs((inv @ ob.matrix_world.translation).x) < 1e-5
                            and abs(ox.dot(mx)) > 0.99999)
                    if same:
                        m.mirror_object = mirror
                        log["Objet miroir ajouté au modificateur (résultat identique)"].append(ob.name)
                    else:
                        log["Modificateur miroir sans objet miroir laissé tel quel (l'ajouter changerait la forme)"].append(ob.name)

        lines = [f"CORRECTIONS AUTOMATIQUES - {Path(bpy.data.filepath).name} - {datetime.now():%d/%m/%Y %H:%M}",
                 "Ctrl+Z annule tout. Relancer ensuite « 1. Check before export ».", ""]
        total = 0
        for title, items in log.items():
            lines += [f"== {title} ({len(items)}) ==", *items, ""]
            if "non corrigé" not in title and "laissé" not in title:
                total += len(items)
        txt = bpy.data.texts.get(FIX_REPORT_NAME) or bpy.data.texts.new(FIX_REPORT_NAME)
        txt.clear()
        txt.write("\n".join(lines))
        self.report({'INFO'}, f"{total} correction(s) - see the text '{FIX_REPORT_NAME}'")
        return {'FINISHED'}


class ZEXPORT_OT_prepare_export(bpy.types.Operator):
    """Export lists, save a _Export copy and prepare it for the FBX export"""
    bl_idname = "zexport.prepare_export"
    bl_label = "Prepare export"
    bl_description = ("Export the lists, save the file and continue in a '_Export' copy: show everything, Mirror it, "
                      "Thicken lines, Tendons to Mesh, rename objects to their codes. The original file is not changed")
    bl_options = {'REGISTER'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        if not bpy.data.is_saved:
            self.report({'ERROR'}, "Save the .blend file first")
            return {'CANCELLED'}
        if context.scene.get(PREPARED_FLAG):
            self.report({'ERROR'}, "This file is already prepared: export the collections")
            return {'CANCELLED'}
        if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
            bpy.ops.object.mode_set(mode='OBJECT')

        log = []
        src = Path(bpy.data.filepath)
        if not src.stem.endswith("_Export"):
            try:
                bpy.ops.zexport.export_lists()
                log.append("Listes Sliders et Collections bonus exportées")
            except RuntimeError as e:
                log.append(f"ÉCHEC de l'export des listes Sliders / Collections bonus : {e}")
            bpy.ops.wm.save_mainfile()
            target = src.with_name(f"{src.stem}_Export{src.suffix}")
            bpy.ops.wm.save_as_mainfile(filepath=str(target), check_existing=False)
            log.append(f"Original enregistré ; travail dans la copie {target.name}")
        scene = context.scene
        scene[EXCLUDED_FLAG] = [c.name for c in excluded_collections(context)]

        show_everything(context)
        if hasattr(scene, "z_display_only_active_labels"):
            scene.z_display_only_active_labels = False
        log.append("Tout est affiché ; « Only labels of active object » décoché")

        mirror_col = find_mirror_collection()
        if mirror_col:
            objs = list(mirror_col.all_objects)
            run_on(context, objs, bpy.ops.zexport.mirror_it)
            log.append(f"Mirror it : {len(objs)} objets copiés en miroir")
        else:
            log.append("Pas de collection MirrorIt : étape miroir sautée")

        everything = list(context.view_layer.objects)
        run_on(context, everything, bpy.ops.zexport.thicken_lines)
        log.append("Thicken lines : fait")

        prod = bpy.data.collections.get(PRODUCTION_COLLECTION)
        tendons = next((c for c in collection_tree(prod) if c.name == TENDONS_COLLECTION), None) if prod else None
        curves = [ob for ob in tendons.all_objects if ob.type == 'CURVE'] if tendons else []
        if curves:
            run_on(context, curves, bpy.ops.zexport.tendons_to_mesh)
            log.append(f"Tendons to Mesh : {len(curves)} courbes fusionnées")
        else:
            log.append("Pas de courbes dans la collection Tendons : étape sautée")

        clashes = rename_objects_to_codes()
        log.append("Objets renommés avec leur code" + (f" ; {len(clashes)} noms déjà pris" if clashes else ""))

        scene[PREPARED_FLAG] = True
        count, report = build_report(context)
        write_report_text("PRÉPARATION\n" + "\n".join("- " + line for line in log)
                          + ("\n\nNoms déjà pris (Blender a ajouté .001) :\n" + "\n".join(clashes) if clashes else "")
                          + "\n\n" + report)
        try:
            bpy.ops.wm.save_mainfile()
        except RuntimeError:
            self.report({'ERROR'}, "Export prepared but the file could not be saved (disk full?). Save it with Ctrl+S")
            return {'FINISHED'}
        self.report({'WARNING'} if (count or clashes) else {'INFO'},
                    f"Export prepared ({count} problem(s)) - see '{REPORT_TEXT_NAME}'. Now export the collections")
        return {'FINISHED'}


def selected_collections(context):
    """Collections selected in the Outliner (or the active one), in Outliner order."""
    ids = getattr(context, "selected_ids", None) or []
    chosen = [i for i in ids if isinstance(i, bpy.types.Collection)]
    if not chosen:
        active = context.view_layer.active_layer_collection.collection
        if active is not context.scene.collection:
            chosen = [active]
    order = collection_tree(context.scene.collection)
    return sorted(chosen, key=lambda c: order.index(c) if c in order else len(order))


class ZEXPORT_Preferences(bpy.types.AddonPreferences):
    bl_idname = __name__

    fbx_folder: bpy.props.StringProperty(
        name="Last FBX folder", subtype='DIR_PATH',
        description="Folder of the last FBX export, proposed for .blend files that have none")

    def draw(self, context):
        self.layout.prop(self, "fbx_folder")


def addon_prefs(context):
    addon = context.preferences.addons.get(__name__)
    return addon.preferences if addon else None


def remembered_fbx_folder(context):
    """Folder of this .blend, else the last one used, else '' ('Exported fbx' next to the .blend)."""
    folder = context.scene.get(EXPORT_DIR_PROP, "")
    if not folder:
        prefs = addon_prefs(context)
        folder = prefs.fbx_folder if prefs else ""
    return folder


def remember_fbx_folder(context, folder):
    context.scene[EXPORT_DIR_PROP] = folder
    prefs = addon_prefs(context)
    if prefs and folder:
        prefs.fbx_folder = folder


def fbx_folder(folder):
    folder = folder.strip()
    return Path(bpy.path.abspath(folder)) if folder else Path(bpy.path.abspath("//")) / EXPORT_DIR_NAME


class ZEXPORT_OT_export_fbx(bpy.types.Operator):
    """Export the selected collections into one FBX"""
    bl_idname = "zexport.export_fbx"
    bl_label = "Export FBX"
    bl_description = ("Export the collections selected in the Outliner into one FBX named after the first one, "
                      "in 'Exported fbx'. The previous FBX of the same name is moved to 'Exported fbx/Archives'")
    bl_options = {'REGISTER'}

    file_name: bpy.props.StringProperty(name="File name", description="Name of the FBX file (without .fbx)")
    folder: bpy.props.StringProperty(
        name="Folder", subtype='DIR_PATH',
        description="Destination folder, remembered in the .blend and by the add-on (for example the Models folder "
                    "of the Unity project). Empty: 'Exported fbx' next to the .blend")
    collection_names: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        cols = selected_collections(context)
        if not cols:
            self.report({'ERROR'}, "Select one or more collections in the Outliner")
            return {'CANCELLED'}
        self.file_name = fbx_default_name(cols[0].name)
        self.folder = remembered_fbx_folder(context)
        self.collection_names = ", ".join(c.name for c in cols)
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        self.layout.label(text="Collections: " + self.collection_names)
        self.layout.prop(self, "folder")
        self.layout.prop(self, "file_name")

    def execute(self, context):
        if not context.scene.get(PREPARED_FLAG):
            self.report({'ERROR'}, "Run 'Prepare export' first")
            return {'CANCELLED'}
        cols = selected_collections(context)
        if not cols:
            self.report({'ERROR'}, "Select one or more collections in the Outliner")
            return {'CANCELLED'}

        level, msg = export_collections(context, cols, self.folder, self.file_name)
        self.report({level}, msg)
        return {'FINISHED'} if level != 'ERROR' else {'CANCELLED'}


def export_collections(context, cols, folder_text, file_name=""):
    """Export the objects of the collections into one FBX. Returns (report level, message)."""
    objs = []
    for col in cols:
        for ob in col.all_objects:
            if ob not in objs:
                objs.append(ob)
    if context.mode != 'OBJECT' and context.view_layer.objects.active is not None:
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in context.view_layer.objects:
        ob.select_set(False)
    missing = 0
    for ob in objs:
        try:
            ob.hide_set(False)
            ob.select_set(True)
        except RuntimeError:            # object not in the view layer (excluded collection)
            missing += 1

    name = safe_filename(file_name.strip() or fbx_default_name(cols[0].name))
    folder = fbx_folder(folder_text)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return 'ERROR', f"Folder not usable: {folder} ({e})"
    remember_fbx_folder(context, folder_text.strip())
    path = folder / f"{name}.fbx"
    archived = None
    if path.exists():
        # Unity ignores folders ending with "~": old FBX kept in a Unity project are not imported
        archive_dir = folder / ("Archives~" if "Assets" in folder.parts else "Archives")
        archive_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%d%m%y")
        archived = archive_dir / f"{name}{stamp}.fbx"
        n = 2
        while archived.exists():
            archived = archive_dir / f"{name}{stamp}_{n}.fbx"
            n += 1
        path.rename(archived)

    bpy.ops.export_scene.fbx(filepath=str(path), **FBX_SETTINGS)
    msg = f"{path}: {len(objs) - missing} objects from {len(cols)} collection(s)"
    if archived:
        msg += f" | previous file archived as {archived.name}"
    if missing:
        msg += f" | {missing} objects not exported (collection excluded from the view layer)"
    return ('WARNING' if missing else 'INFO'), msg


# ----------------------------------------------------------------------------
# Export all: one FBX per top collection of the scene
# ----------------------------------------------------------------------------

NOT_EXPORTED_TOP = {PRODUCTION_COLLECTION, BONUS_COLLECTION, "Lowpoly version"}
# collections exported in the FBX of another one: (words of the collection, words of its host)
EXPORTED_WITH = [(("insertion",), ("skelet", "ostéo", "osteo"))]
# proposed unchecked (helpers of the .blend, not part of the model)
UNCHECKED_BY_DEFAULT = ("plans de coupe", "cross section")
EXPORT_ALL_OFF = "zexport_export_all_off"      # groups unchecked by the user, remembered in the .blend


def export_groups(context):
    """[(file name, [collections])]: one per top collection holding exported objects, the muscular insertions
    joined to the skeleton, in Outliner order."""
    skip = excluded_collections(context)
    tops = [c for c in context.scene.collection.children
            if c.name not in NOT_EXPORTED_TOP and c not in skip
            and any(ob.type in EXPORTED_TYPES for ob in c.all_objects)]
    groups = [[c] for c in tops]
    for words, host_words in EXPORTED_WITH:
        for group in list(groups):
            col = group[0]
            if len(group) == 1 and any(w in col.name.lower() for w in words):
                host = next((g for g in groups if g is not group
                             and any(w in g[0].name.lower() for w in host_words)), None)
                if host:
                    host.append(col)
                    groups.remove(group)
    return [(fbx_default_name(g[0].name), g) for g in groups]


class ZEXPORT_ExportGroup(bpy.types.PropertyGroup):
    file_name: bpy.props.StringProperty(name="File name")
    collections: bpy.props.StringProperty()
    use: bpy.props.BoolProperty(name="Export", default=True)


class ZEXPORT_OT_export_all(bpy.types.Operator):
    """Export every system in its own FBX"""
    bl_idname = "zexport.export_all"
    bl_label = "Export all"
    bl_description = ("One FBX per top collection of the scene (muscular insertions with the skeleton), "
                      "in the chosen folder. Not exported: Production collections, Collections bonus, "
                      "Lowpoly version and collections excluded from the view layer")
    bl_options = {'REGISTER'}

    folder: bpy.props.StringProperty(
        name="Folder", subtype='DIR_PATH',
        description="Destination folder (empty: 'Exported fbx' next to the .blend)")
    groups: bpy.props.CollectionProperty(type=ZEXPORT_ExportGroup)

    def invoke(self, context, event):
        if not context.scene.get(PREPARED_FLAG):
            self.report({'ERROR'}, "Run 'Prepare export' first")
            return {'CANCELLED'}
        self.folder = remembered_fbx_folder(context)
        off = set(context.scene.get(EXPORT_ALL_OFF, []))
        self.groups.clear()
        for name, cols in export_groups(context):
            item = self.groups.add()
            item.file_name = name
            item.collections = SEP.join(c.name for c in cols)
            item.use = (name not in off if off or EXPORT_ALL_OFF in context.scene
                        else not any(w in name.lower() for w in UNCHECKED_BY_DEFAULT))
        if not self.groups:
            self.report({'ERROR'}, "No collection to export")
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=560)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "folder")
        layout.label(text="Files (collections):")
        for item in self.groups:
            row = layout.row()
            row.prop(item, "use", text=f"{item.file_name}.fbx")
            row.label(text=item.collections.replace(SEP, " + "))
        layout.label(text="Blender is blocked during the export (several minutes per system).", icon='INFO')

    def execute(self, context):
        if not context.scene.get(PREPARED_FLAG):
            self.report({'ERROR'}, "Run 'Prepare export' first")
            return {'CANCELLED'}
        context.scene[EXPORT_ALL_OFF] = [i.file_name for i in self.groups if not i.use]
        chosen = [i for i in self.groups if i.use]
        lines, worst = [], 'INFO'
        wm = context.window_manager
        wm.progress_begin(0, len(chosen))
        for n, item in enumerate(chosen):
            cols = [bpy.data.collections.get(c) for c in item.collections.split(SEP)]
            cols = [c for c in cols if c]
            print(f"Z-Export: export {n + 1}/{len(chosen)} {item.file_name}.fbx ...")
            start = datetime.now()
            try:
                level, msg = export_collections(context, cols, self.folder, item.file_name)
            except Exception as e:      # one failed file must not stop the others
                level, msg = 'ERROR', f"{item.file_name}: FAILED ({e})"
            lines.append(f"{msg} ({(datetime.now() - start).seconds} s)")
            print("   " + lines[-1])
            if level == 'ERROR' or (level == 'WARNING' and worst == 'INFO'):
                worst = level
            wm.progress_update(n + 1)
        wm.progress_end()
        write_report_text(f"EXPORT FBX - {datetime.now():%d/%m/%Y %H:%M}\n" + "\n".join("- " + l for l in lines),
                          name="0.Rapport export FBX")
        self.report({worst}, f"{len(chosen)} FBX exported - see the text '0.Rapport export FBX'")
        return {'FINISHED'}


SEP = "\x1f"     # separator of collection names (cannot appear in a name typed in Blender)


def outliner_export_menu(self, context):
    self.layout.separator()
    self.layout.operator(ZEXPORT_OT_export_fbx.bl_idname, text="Z-Export: export to FBX", icon='EXPORT')


# ============================================================================
# PANEL
# ============================================================================

class VIEW3D_PT_ZExport(bpy.types.Panel):
    bl_label = "Z-Export"
    bl_idname = "VIEW3D_PT_ZExport"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Z-Anatomy'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout

        box = layout.box()
        box.label(text="Export pipeline", icon='EXPORT')
        box.operator("zexport.check_export", text="1. Check before export", icon='VIEWZOOM')
        row = box.row()
        row.enabled = not context.scene.get(PREPARED_FLAG)
        row.operator("zexport.fix_small_errors", text="1b. Fix small errors", icon='TOOL_SETTINGS')
        row = box.row()
        row.enabled = not context.scene.get(PREPARED_FLAG)
        row.operator("zexport.clean_group_transforms", text="1c. Clean group transforms", icon='ORIENTATION_GLOBAL')
        prepared = bool(context.scene.get(PREPARED_FLAG))
        row = box.row()
        row.enabled = not prepared
        row.operator("zexport.prepare_export", text="2. Prepare export" + (" (done)" if prepared else ""), icon='MODIFIER')
        row = box.row()
        row.enabled = prepared
        row.operator("zexport.export_fbx", text="3. Export active collection", icon='EXPORT')
        row = box.row()
        row.enabled = prepared
        row.operator("zexport.export_all", text="4. Export all", icon='EXPORT')
        box.label(text="Several collections: Outliner > right click")
        box.label(text="FBX -> " + str(fbx_folder(remembered_fbx_folder(context))), icon='FILE_FOLDER')

        box = layout.box()
        box.label(text="Actions", icon='FILE_SCRIPT')
        
        row = box.row()
        row.operator("zexport.create_copy", text="Create copy_export", icon='FILE_BLEND')
        
        row = box.row()
        row.operator("zexport.export_lists", text="Export Sliders and Bonus lists", icon='TEXT')
        
        row = box.row()
        row.operator("zexport.list_objects_and_defs", text="List Objects and Defs", icon='LINENUMBERS_ON')
        
        # Find cuckoos button (4th position)
        row = box.row()
        row.operator("zexport.find_cuckoos", text="Find cuckoos", icon='SHADERFX')
        
        # Find crooks button (5th position)
        row = box.row()
        row.operator("zexport.find_crooks", text="Find crooks", icon='ERROR')
        
        row = box.row()
        row.operator("zexport.mirror_it", text="Mirror it", icon='MOD_MIRROR')
        
        row = box.row()
        row.operator("zexport.thicken_lines", text="Thicken lines", icon='MOD_SKIN')
        
        row = box.row()
        row.operator("zexport.tendons_to_mesh", text="Tendons to Mesh", icon='OUTLINER_OB_CURVE')
        
        row = box.row()
        row.operator("object.translate_atlas", text="Translate all", icon='FORWARD')


# ============================================================================
# REGISTRATION
# ============================================================================

classes = [
    ZEXPORT_Preferences,
    ZEXPORT_OT_clean_group_transforms,
    ZEXPORT_ExportGroup,
    ZEXPORT_OT_export_all,
    OBJECT_OT_translate_atlas,
    ZEXPORT_OT_mirror_it,
    ZEXPORT_OT_thicken_lines,
    ZEXPORT_OT_tendons_to_mesh,
    ZEXPORT_OT_create_copy,
    ZEXPORT_OT_export_lists,
    ZEXPORT_OT_list_objects_and_defs,
    ZEXPORT_OT_find_cuckoos,
    ZEXPORT_OT_find_crooks,
    ZEXPORT_OT_check_export,
    ZEXPORT_OT_fix_small_errors,
    ZEXPORT_OT_prepare_export,
    ZEXPORT_OT_export_fbx,
    VIEW3D_PT_ZExport,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.OUTLINER_MT_collection.append(outliner_export_menu)

def unregister():
    bpy.types.OUTLINER_MT_collection.remove(outliner_export_menu)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()