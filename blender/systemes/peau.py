"""Peau : enveloppe du corps, calculée à partir des couches déjà construites.

Méthode : on réunit squelette, muscles, organes, vaisseaux et nerfs (plus quelques volumes de la face :
yeux, nez, oreilles, lèvres) en un seul maillage, on le remaille en volume, on le gonfle de
l'épaisseur des tissus sous la peau (moins aux mains, aux pieds et au visage), puis on remaille,
on garde la surface extérieure et on lisse. L'enveloppe est enfin découpée par région pour que les
filtres de l'application et la vue éclatée continuent de fonctionner.

Propriétés exportées (extras glTF) : systeme = "peau", id = "peau", nom, region, cote, type = "peau".
"""
import bmesh
import bpy
from mathutils import Matrix

from commun import V, Forme, appliquer_allegement, collection, decouper, materiau, vide

META = {
    "id": "peau",
    "nom": "Peau",
    "fichier": "peau.glb",
}

SOURCES = ("Squelette", "Muscles", "Organes", "Sanguin", "Nerveux")
FINS = ("Phalanges", "Metacarpiens", "Metatarsiens", "Carpe")


def P(x, y, z):
    return V((x, y, z))


def _appliquer(ob, mod):
    dg = bpy.context.evaluated_depsgraph_get()
    nouveau = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.remove(mod)
    ancien = ob.data
    ob.data = nouveau
    nouveau.name = ancien.name
    bpy.data.meshes.remove(ancien)


def remailler(ob, voxel):
    m = ob.modifiers.new("Remesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0.0
    _appliquer(ob, m)


def garder_exterieur(ob):
    """Garde les surfaces extérieures ; supprime les cavités internes et les petits fragments."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    restants = set(bm.verts)
    parties = []
    while restants:
        v0 = restants.pop()
        partie, pile = {v0}, [v0]
        while pile:
            v = pile.pop()
            for e in v.link_edges:
                w = e.other_vert(v)
                if w in restants:
                    restants.discard(w)
                    partie.add(w)
                    pile.append(w)
        parties.append(partie)
    # une cavité interne a ses normales tournées vers l'intérieur : son volume orienté est négatif
    a_supprimer = []
    for partie in parties:
        faces = {f for v in partie for f in v.link_faces}
        vol = sum(f.calc_center_median().dot(f.normal) * f.calc_area() for f in faces) / 3
        if vol < 2e-6:
            a_supprimer.extend(partie)
    bmesh.ops.delete(bm, geom=a_supprimer, context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()


def epaisseur(p):
    """Épaisseur des tissus sous-cutanés (fraction de l'épaisseur maximale)."""
    x, z = abs(p.x), p.z
    if z > 1.50:                       # visage et crâne
        return 0.45
    if x > 0.19 and z < 0.87:          # mains
        return 0.50
    if z < 0.10:                       # pieds
        return 0.50
    if z < 0.55:                       # jambes
        return 0.80
    return 1.0


def construire(parent_coll):
    coll = collection("Peau", parent_coll)
    m_peau = materiau("Peau", (0.60, 0.33, 0.21), rugosite=0.55, sss=0.15)   # teinte chair (linéaire)
    racine = vide("Peau", coll, props={"systeme": "peau"})
    reg = {cle: vide(f"Peau_{cle}", coll, racine, {"region": cle})
           for cle in ("tete", "thorax", "abdomen", "bassin", "membre_sup", "membre_inf")}

    # --- volumes de la face (absents des autres couches)
    face = Forme()
    face.ellipsoide(P(0.0, -0.058, 1.590), (0.056, 0.042, 0.072))               # masque du visage
    face.ellipsoide_axe(P(0.0, -0.096, 1.626), P(0.0, -0.110, 1.590), (0.009, 0.009))   # nez
    face.ellipsoide(P(0.0, -0.094, 1.562), (0.022, 0.008, 0.010))               # lèvres
    for s in (1, -1):
        face.ellipsoide(P(s * 0.074, 0.012, 1.610), (0.006, 0.014, 0.028))      # oreilles
    # tissus sous-cutanés : cou et tronc arrondis
    face.tube([P(0.0, 0.006, 1.440), P(0.0, 0.010, 1.500), P(0.0, 0.016, 1.555)], [0.046, 0.044, 0.040], n=20)
    face.ellipsoide(P(0.0, -0.004, 1.300), (0.138, 0.108, 0.120))
    face.ellipsoide(P(0.0, -0.008, 1.085), (0.132, 0.112, 0.140))
    face.ellipsoide(P(0.0, 0.012, 0.935), (0.140, 0.098, 0.085))

    # --- réunion de toutes les couches en un seul maillage
    me_face = bpy.data.meshes.new("_face")
    face.bm.to_mesh(me_face)
    face.bm.free()
    sommets = [v.co.copy() for v in me_face.vertices]
    faces = [tuple(p.vertices) for p in me_face.polygons]
    bpy.data.meshes.remove(me_face)
    n_sources = 0
    for nom in SOURCES:
        c = bpy.data.collections.get(nom)
        if c is None:
            continue
        for ob in c.all_objects:
            if ob.type != "MESH":
                continue
            mw = ob.matrix_world
            base = len(sommets)
            # les pièces fines (vaisseaux, doigts, orteils) sont épaissies pour ne pas être perdues au remaillage
            gonfle = 0.004 if nom in ("Sanguin", "Nerveux") else (0.006 if ob.name.startswith(FINS) else 0.0)
            sommets.extend(mw @ (v.co + v.normal * gonfle) for v in ob.data.vertices)
            faces.extend(tuple(base + k for k in p.vertices) for p in ob.data.polygons)
            n_sources += 1
    me = bpy.data.meshes.new("_Peau")
    me.from_pydata([tuple(v) for v in sommets], [], faces)
    me.update()
    ob = bpy.data.objects.new("_Peau", me)
    coll.objects.link(ob)

    # --- volume, gonflement, surface extérieure, lissage
    remailler(ob, 0.004)
    garder_exterieur(ob)
    groupe = ob.vertex_groups.new(name="epaisseur")
    for v in ob.data.vertices:
        groupe.add([v.index], epaisseur(v.co), "REPLACE")
    d = ob.modifiers.new("Gonfler", "DISPLACE")
    d.direction = "NORMAL"
    d.mid_level = 0.0
    d.strength = 0.014
    d.vertex_group = "epaisseur"
    _appliquer(ob, d)
    remailler(ob, 0.0045)
    garder_exterieur(ob)
    lis = ob.vertex_groups.new(name="lissage")
    for v in ob.data.vertices:
        lis.add([v.index], 1.0 if epaisseur(v.co) > 0.6 else (0.75 if v.co.z > 1.50 else 0.35), "REPLACE")
    sm = ob.modifiers.new("Lissage", "SMOOTH")
    sm.factor = 0.7
    sm.iterations = 24
    sm.vertex_group = "lissage"
    _appliquer(ob, sm)
    n_tri = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    appliquer_allegement(ob, min(1.0, 70000 / max(n_tri, 1)))
    if hasattr(ob.data, "shade_smooth"):
        ob.data.shade_smooth()
    ob.data.materials.append(m_peau)

    # origine au centre, puis découpe par région
    c = sum((v.co for v in ob.data.vertices), V()) / len(ob.data.vertices)
    ob.data.transform(Matrix.Translation(-c))
    ob.location = c

    def props(nom, region, cote=""):
        return {"systeme": "peau", "id": "peau", "nom": nom, "region": region, "type": "peau", "cote": cote}

    classes = [
        ("Peau_main_bras_G", lambda p: p.x > 0.172 and 0.70 < p.z < 1.47, m_peau, props("Peau · membre supérieur gauche", "membre_sup", "G")),
        ("Peau_main_bras_D", lambda p: p.x < -0.172 and 0.70 < p.z < 1.47, m_peau, props("Peau · membre supérieur droit", "membre_sup", "D")),
        ("Peau_tete_cou", lambda p: p.z >= 1.48, m_peau, props("Peau · tête et cou", "tete")),
        ("Peau_jambe_G", lambda p: p.z < 0.84 and p.x > 0, m_peau, props("Peau · membre inférieur gauche", "membre_inf", "G")),
        ("Peau_jambe_D", lambda p: p.z < 0.84, m_peau, props("Peau · membre inférieur droit", "membre_inf", "D")),
        ("Peau_bassin", lambda p: p.z < 1.02, m_peau, props("Peau · bassin", "bassin")),
        ("Peau_abdomen", lambda p: p.z < 1.20, m_peau, props("Peau · abdomen", "abdomen")),
        ("Peau_thorax", lambda p: True, m_peau, props("Peau · thorax", "thorax")),
    ]
    morceaux = decouper(ob, classes, coll, racine)
    for mo in morceaux:
        mo.parent = reg[mo["region"]]
    print(f"[peau] {n_sources} objets réunis, {len(morceaux)} morceaux")
    return coll
