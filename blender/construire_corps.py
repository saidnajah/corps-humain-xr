"""Construit le corps humain dans Blender, système par système, et exporte chaque
système dans son propre fichier glTF (.glb) pour l'application XR.

Usage (depuis la racine du dépôt) :
    blender -b -P blender/construire_corps.py -- --systemes squelette
    blender -b -P blender/construire_corps.py -- --systemes squelette --sans-rendu

Produit :
    modeles/<systeme>.glb            un fichier par système (chargé comme une couche)
    modeles/source/corps_humain.blend  scène Blender complète (à ouvrir / retoucher)
    rendus/<systeme>.png             aperçu
"""
import argparse
import importlib
import math
import os
import sys
import time

import bpy

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path[:0] = [ICI, os.path.join(ICI, "systemes")]

from commun import collection, nettoyer_scene  # noqa: E402

SYSTEMES_CONNUS = ["squelette", "sanguin", "nerveux", "organes", "muscles"]   # à venir : peau


def arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--systemes", default=",".join(SYSTEMES_CONNUS))
    p.add_argument("--sans-rendu", action="store_true")
    return p.parse_args(argv)


def exporter(coll, chemin):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in coll.all_objects:
        if not ob.name.startswith("_"):
            ob.select_set(True)
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=chemin, export_format="GLB", use_selection=True,
        export_extras=True, export_apply=True, export_yup=True,
        export_materials="EXPORT", export_cameras=False, export_lights=False,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )


def rendre_apercu(chemin):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    sh.show_shadows = False
    sc.render.resolution_x, sc.render.resolution_y = 800, 1300
    sc.render.film_transparent = False
    sc.world = sc.world or bpy.data.worlds.new("Monde")
    sh.background_type = "VIEWPORT"
    sh.background_color = (0.06, 0.07, 0.09)

    cam_d = bpy.data.cameras.new("Camera_apercu")
    cam_d.lens = 85
    cam = bpy.data.objects.new("_Camera_apercu", cam_d)
    sc.collection.objects.link(cam)
    ang = math.radians(25)
    dist = 4.7
    cam.location = (math.sin(ang) * dist, -math.cos(ang) * dist, 0.93)
    cam.rotation_euler = (math.radians(88), 0, ang)
    sc.camera = cam
    sc.render.filepath = chemin
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)


def main():
    args = arguments()
    t0 = time.time()
    nettoyer_scene()
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    corps = collection("Corps_humain")
    for nom in [s.strip() for s in args.systemes.split(",") if s.strip()]:
        mod = importlib.import_module(nom)
        print(f"[corps] construction : {nom}")
        coll = mod.construire(corps)
        n = sum(1 for o in coll.all_objects if o.type == "MESH")
        tri = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in coll.all_objects if o.type == "MESH")
        print(f"[corps] {nom} : {n} objets, {tri} triangles ({time.time() - t0:.0f} s)")
        exporter(coll, os.path.join(RACINE, "modeles", mod.META["fichier"]))
        if not args.sans_rendu:
            rendre_apercu(os.path.join(RACINE, "rendus", f"{nom}.png"))
    blend = os.path.join(RACINE, "modeles", "source", "corps_humain.blend")
    os.makedirs(os.path.dirname(blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    print(f"[corps] terminé en {time.time() - t0:.0f} s")


main()
