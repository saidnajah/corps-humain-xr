"""Exporte les couches en USDZ pour l'AR sur iPhone et iPad (AR Quick Look d'Apple).

Safari sur iOS ne gère pas l'AR en WebXR : la page propose donc, sur ces appareils, des liens
« rel=ar » vers ces fichiers. Chaque fichier contient une couche (ou le corps sans peau), allégée
pour rester légère à télécharger, en mètres, axe Y vers le haut, le sujet tourné vers +Z.

Lancer après construire_corps.py, depuis le dossier du projet :
  blender -b modeles/source/corps_humain.blend -P blender/exporter_usdz.py
"""
import os
import re
import unicodedata

import bpy

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(os.path.dirname(ICI), "modeles", "ar")

# fichier : (collections, triangles visés)
EXPORTS = {
    "squelette": (["Squelette"], 90000),
    "sanguin": (["Sanguin"], 50000),
    "nerveux": (["Nerveux"], 60000),
    "organes": (["Organes"], 50000),
    "muscles": (["Muscles"], 90000),
    "peau": (["Peau"], 60000),
    "corps": (["Squelette", "Sanguin", "Nerveux", "Organes"], 150000),
}


def triangles(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def copies_a_plat(collections, temp):
    """Copie chaque maillage avec sa transformation appliquée (plus de hiérarchie à exporter)."""
    objets = []
    for nom in collections:
        for ob in bpy.data.collections[nom].all_objects:
            if ob.type != "MESH":
                continue
            me = ob.data.copy()
            me.transform(ob.matrix_world)
            co = bpy.data.objects.new(ob.name, me)
            temp.objects.link(co)
            objets.append(co)
    return objets


def alleger(objets, cible):
    total = sum(triangles(o.data) for o in objets)
    ratio = min(1.0, cible / max(total, 1))
    if ratio >= 0.999:
        return total
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objets:
        m = o.modifiers.new("Alleger", "DECIMATE")
        m.ratio = ratio
        dg.update()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        o.modifiers.remove(m)
        ancien = o.data
        o.data = me
        bpy.data.meshes.remove(ancien)
    return sum(triangles(o.data) for o in objets)


def ascii(nom):
    nom = unicodedata.normalize("NFD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_]", "_", nom) or "x"


def exporter():
    os.makedirs(SORTIE, exist_ok=True)
    # noms ASCII : les anciennes versions d'AR Quick Look refusent les identifiants accentués
    # (le .blend n'est pas enregistré, les noms d'origine y restent)
    for bloc in (bpy.data.materials, bpy.data.objects, bpy.data.meshes):
        for d in bloc:
            d.name = ascii(d.name)
    scene = bpy.context.scene
    for fichier, (collections, cible) in EXPORTS.items():
        if not all(c in bpy.data.collections for c in collections):
            print(f"[usdz] {fichier} : collection absente, ignoré")
            continue
        temp = bpy.data.collections.new("_AR")
        scene.collection.children.link(temp)
        objets = copies_a_plat(collections, temp)
        n = alleger(objets, cible)
        for ob in scene.objects:
            ob.select_set(False)
        for o in objets:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objets[0]
        chemin = os.path.join(SORTIE, f"{fichier}.usdz")
        bpy.ops.wm.usd_export(
            filepath=chemin, selected_objects_only=True, export_materials=True,
            convert_orientation=True, export_global_forward_selection="NEGATIVE_Z",
            export_global_up_selection="Y", triangulate_meshes=True,
            export_animation=False, export_cameras=False, export_lights=False,
        )
        for o in objets:
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        bpy.data.collections.remove(temp)
        print(f"[usdz] {fichier} : {n} triangles, {os.path.getsize(chemin) / 1e6:.1f} Mo")


exporter()
