# Z-Export in the background (Blender without a window): prepares the .blend if needed, then exports every
# system in its own FBX, like the button '4. Export all'.
# Launched by 'Exporter en FBX (arrière-plan).bat': drag the .blend onto the .bat.
#   - original .blend: '2. Prepare export' (the original is saved, the work goes on in the _Export copy), then export
#   - _Export .blend already prepared: export only
# Folder: the one remembered by the last export (field 'Folder'), else 'Exported fbx' next to the .blend.
# Checked files: those of the last '4. Export all' window ('Plans de coupe' unchecked by default).
# Report: '<name of the blend> - rapport export.txt' next to the .blend.
import bpy
import importlib.util
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
lines = []


def say(text):
    print(text, flush=True)
    lines.append(text)


def zexport_module():
    """The Z-Export add-on enabled in Blender, else the one of this repository (../Z-Export/Z-Export.py)."""
    for name in ("Z-Export", "Z_Export", "zexport"):
        if name in sys.modules and hasattr(sys.modules[name], "export_collections"):
            return sys.modules[name]
    path = HERE.parent / "Z-Export" / "Z-Export.py"
    spec = importlib.util.spec_from_file_location("Z-Export", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["Z-Export"] = module
    spec.loader.exec_module(module)
    module.register()
    return module


start = time.time()
report_path = None
try:
    z = zexport_module()
    say(f"Z-Export {'.'.join(map(str, z.bl_info['version']))} - {bpy.data.filepath}")
    context = bpy.context
    if not context.scene.get(z.PREPARED_FLAG):
        say("Préparation (2. Prepare export)... quelques minutes")
        result = bpy.ops.zexport.prepare_export('EXEC_DEFAULT')
        say(f"   {result} ; travail dans {bpy.data.filepath} ({int(time.time() - start)} s)")
        if not context.scene.get(z.PREPARED_FLAG):
            raise RuntimeError("la préparation a échoué : voir le texte '0.Rapport export' du .blend")
    report_path = Path(bpy.data.filepath).with_name(Path(bpy.data.filepath).stem.replace("_Export", "") + " - rapport export.txt")

    folder = z.remembered_fbx_folder(context)
    say("Dossier : " + str(z.fbx_folder(folder)))
    off = context.scene.get(z.EXPORT_ALL_OFF)
    groups = z.export_groups(context)
    for n, (name, cols) in enumerate(groups):
        unchecked = (name in off) if off is not None else any(w in name.lower() for w in z.UNCHECKED_BY_DEFAULT)
        if unchecked:
            say(f"- {name}.fbx : décoché, pas exporté")
            continue
        t = time.time()
        say(f"Export {n + 1}/{len(groups)} : {name}.fbx ({' + '.join(c.name for c in cols)})...")
        try:
            level, msg = z.export_collections(context, cols, folder, name)
        except Exception as e:
            level, msg = 'ERROR', f"{name} : ÉCHEC ({e})"
        say(f"   {msg} ({int(time.time() - t)} s)")
    say(f"Terminé en {int(time.time() - start) // 60} min.")
except Exception:
    say("ERREUR :\n" + traceback.format_exc())
finally:
    if report_path is None and bpy.data.filepath:
        report_path = Path(bpy.data.filepath).with_name(Path(bpy.data.filepath).stem + " - rapport export.txt")
    if report_path:
        report_path.write_text("\n".join(lines), encoding="utf-8")
        print("Rapport : " + str(report_path), flush=True)
    os._exit(0)          # quit without saving anything more
