"""Construit le décor : un laboratoire d'anatomie, exporté dans modeles/labo.glb.

Le corps est au centre de la salle, les pieds à l'origine, tourné vers −Y (vers la caméra).
Salle : x de −4 à 4 m, y de −5 à 3,5 m, hauteur 3 m.
  - mur du fond : affiches anatomiques (rendus du squelette et des muscles), tableau blanc,
    enseigne, horloge ;
  - mur gauche : armoires vitrées avec flacons ;
  - mur droit : paillasse (meubles bas, plan de travail noir, évier, microscope, verrerie),
    fenêtre dépolie ;
  - table d'examen, tabouret, chariot ; dalles lumineuses au plafond ; porte sur le mur avant.
Les pièces sont regroupées par matériau (peu d'objets, donc rapide à afficher).

Usage (depuis la racine du dépôt) :
    blender -b --factory-startup -P blender/construire_labo.py
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
SORTIE = os.path.join(RACINE, "modeles", "labo.glb")

X0, X1, Y0, Y1, H = -4.0, 4.0, -5.0, 3.5, 3.0


# ------------------------------------------------------------------ matériaux
def materiau(nom, couleur, rugosite=0.6, metal=0.0, alpha=1.0, emission=0.0, image=None):
    m = bpy.data.materials.new(nom)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*couleur, 1.0)
    b.inputs["Roughness"].default_value = rugosite
    b.inputs["Metallic"].default_value = metal
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
    if emission:
        b.inputs["Emission Color"].default_value = (*couleur, 1.0)
        b.inputs["Emission Strength"].default_value = emission
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
        if emission:
            nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    m.diffuse_color = (*couleur, alpha)
    return m


def image_carrelage():
    n = 128
    rng = np.random.default_rng(3)
    px = np.empty((n, n, 4), np.float32)
    px[..., :3] = 0.48 + rng.normal(0, 0.012, (n, n, 1))
    px[..., 2] += 0.015
    px[..., 3] = 1
    px[:2, :, :3] = px[:, :2, :3] = 0.33                 # joints
    im = bpy.data.images.new("Carrelage", n, n)
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


def image_horloge():
    n = 128
    y, x = np.mgrid[0:n, 0:n] / (n - 1) * 2 - 1
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    px = np.ones((n, n, 4), np.float32)
    px[(r > 0.92)] = (0.15, 0.15, 0.17, 1)
    for k in range(12):                                   # graduations
        ak = k * math.pi / 6
        px[(r > 0.72) & (r < 0.86) & (np.abs(np.angle(np.exp(1j * (a - ak)))) < 0.05)] = (0.1, 0.1, 0.1, 1)
    def aiguille(angle, longueur, largeur):
        dx, dy = math.cos(angle), math.sin(angle)
        t = x * dx + y * dy
        d = np.abs(-x * dy + y * dx)
        px[(t > -0.05) & (t < longueur) & (d < largeur)] = (0.08, 0.08, 0.1, 1)
    aiguille(math.radians(90 - 10 * 30 - 5), 0.5, 0.045)   # 10 h 10
    aiguille(math.radians(90 - 2 * 30), 0.75, 0.03)
    im = bpy.data.images.new("Horloge", n, n)
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


def image_affiche(nom, chemin, largeur=256):
    im = bpy.data.images.load(chemin)
    w, h = im.size
    im.scale(largeur, int(largeur * h / w))
    im.name = nom
    im.pack()
    return im


# ------------------------------------------------------------------ géométrie, groupée par matériau
GROUPES = {}


def bm_de(mat):
    if mat.name not in GROUPES:
        GROUPES[mat.name] = (mat, bmesh.new())
    return GROUPES[mat.name][1]


def _poser(bm, geom, m):
    verts = [g for g in geom if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.transform(bm, matrix=m, verts=verts)


def boite(mat, c, d, rz=0.0):
    bm = bm_de(mat)
    r = bmesh.ops.create_cube(bm, size=1.0)
    m = Matrix.Translation(Vector(c)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Diagonal((*d, 1))
    _poser(bm, r["verts"], m)


def cylindre(mat, c, r1, r2, h, seg=20, rot=None):
    """Cylindre (ou cône) d'axe Z centré en c ; rot = matrice de rotation 4×4 éventuelle."""
    bm = bm_de(mat)
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    m = Matrix.Translation(Vector(c)) @ (rot or Matrix.Identity(4))
    _poser(bm, res["verts"], m)


def sphere(mat, c, r, seg=16):
    bm = bm_de(mat)
    res = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    _poser(bm, res["verts"], Matrix.Translation(Vector(c)))


def quad(nom, mat, coins, uv=((0, 0), (1, 0), (1, 1), (0, 1)), coll=None):
    """Rectangle texturé (coins dans l'ordre bas-gauche, bas-droite, haut-droite, haut-gauche)."""
    me = bpy.data.meshes.new(nom)
    me.from_pydata([Vector(p) for p in coins], [], [(0, 1, 2, 3)])
    uvl = me.uv_layers.new()
    for i, l in enumerate(me.loops):
        uvl.data[l.index].uv = uv[i]
    me.materials.append(mat)
    ob = bpy.data.objects.new(nom, me)
    coll.objects.link(ob)
    return ob


def texte(nom, corps_texte, mat, c, taille, coll):
    cu = bpy.data.curves.new(nom, "FONT")
    cu.body = corps_texte
    cu.size = taille
    cu.align_x = "CENTER"
    cu.extrude = 0.004
    tmp = bpy.data.objects.new("_t", cu)
    coll.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    me.transform(Matrix.Translation(Vector(c)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    me.materials.clear()
    me.materials.append(mat)
    ob = bpy.data.objects.new(nom, me)
    coll.objects.link(ob)
    return ob


def construire():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    coll = bpy.data.collections.new("Labo")
    bpy.context.scene.collection.children.link(coll)

    mur = materiau("Mur", (0.50, 0.58, 0.60), 0.9)
    plinthe = materiau("Plinthe", (0.12, 0.42, 0.44), 0.6)
    plafond = materiau("Plafond", (0.70, 0.71, 0.72), 0.9)
    blanc = materiau("Meuble", (0.78, 0.80, 0.81), 0.45)
    noir = materiau("Plan_de_travail", (0.05, 0.05, 0.06), 0.3)
    verre = materiau("Verre", (0.75, 0.88, 0.90), 0.05, alpha=0.22)
    inox = materiau("Inox", (0.80, 0.81, 0.83), 0.3, metal=1.0)
    capiton = materiau("Capitonnage", (0.10, 0.36, 0.42), 0.55)
    papier = materiau("Papier", (0.96, 0.96, 0.94), 0.9)
    ambre = materiau("Flacon_ambre", (0.55, 0.28, 0.05), 0.15, alpha=0.75)
    bleu = materiau("Flacon_bleu", (0.12, 0.30, 0.65), 0.15, alpha=0.75)
    liquide = materiau("Liquide", (0.20, 0.65, 0.55), 0.1, alpha=0.6)
    lumiere = materiau("Dalle_lumineuse", (1.0, 0.98, 0.94), 0.5, emission=2.0)
    fenetre = materiau("Fenetre", (0.78, 0.88, 0.97), 0.3, emission=1.2)
    porte = materiau("Porte", (0.55, 0.62, 0.64), 0.5)
    tableau = materiau("Tableau_blanc", (0.97, 0.97, 0.97), 0.2)
    sombre = materiau("Plastique_noir", (0.08, 0.08, 0.09), 0.5)
    enseigne = materiau("Enseigne", (0.10, 0.38, 0.42), 0.5)

    # --- sol carrelé (dalles de 50 cm)
    sol = materiau("Sol", (1, 1, 1), 0.35, image=image_carrelage())
    quad("Sol", sol, [(X0, Y0, 0), (X1, Y0, 0), (X1, Y1, 0), (X0, Y1, 0)],
         uv=((0, 0), ((X1 - X0) / 0.5, 0), ((X1 - X0) / 0.5, (Y1 - Y0) / 0.5), (0, (Y1 - Y0) / 0.5)), coll=coll)

    # --- murs, plafond, plinthes, frise
    e = 0.1
    boite(mur, ((X0 + X1) / 2, Y1 + e / 2, H / 2), (X1 - X0, e, H))
    boite(mur, ((X0 + X1) / 2, Y0 - e / 2, H / 2), (X1 - X0, e, H))
    boite(mur, (X0 - e / 2, (Y0 + Y1) / 2, H / 2), (e, Y1 - Y0, H))
    boite(mur, (X1 + e / 2, (Y0 + Y1) / 2, H / 2), (e, Y1 - Y0, H))
    boite(plafond, ((X0 + X1) / 2, (Y0 + Y1) / 2, H + e / 2), (X1 - X0, Y1 - Y0, e))
    for z, hz in ((0.05, 0.10), (1.05, 0.06)):
        boite(plinthe, ((X0 + X1) / 2, Y1 - 0.01, z), (X1 - X0, 0.02, hz))
        boite(plinthe, ((X0 + X1) / 2, Y0 + 0.01, z), (X1 - X0, 0.02, hz))
        boite(plinthe, (X0 + 0.01, (Y0 + Y1) / 2, z), (0.02, Y1 - Y0, hz))
        boite(plinthe, (X1 - 0.01, (Y0 + Y1) / 2, z), (0.02, Y1 - Y0, hz))

    # --- lampe d'examen (scialytique) au-dessus du corps : elle « justifie » le projecteur de l'application
    lx, ly, lz = 0.0, -0.35, 2.55
    cylindre(inox, (lx, ly, (lz + H) / 2 + 0.06), 0.02, 0.02, H - lz - 0.1, 12)
    cylindre(inox, (lx, ly, lz + 0.06), 0.06, 0.06, 0.06, 16)
    cylindre(blanc, (lx, ly, lz), 0.34, 0.30, 0.08, 40)
    cylindre(lumiere, (lx, ly, lz - 0.042), 0.27, 0.27, 0.006, 40)
    for k in range(6):
        a = k * math.pi / 3
        cylindre(inox, (lx + 0.16 * math.cos(a), ly + 0.16 * math.sin(a), lz - 0.046), 0.05, 0.05, 0.004, 16)

    # --- dalles lumineuses
    for x in (-1.6, 1.6):
        for y in (-2.5, 0.0, 2.2):
            boite(inox, (x, y, H - 0.005), (1.24, 0.64, 0.01))
            boite(lumiere, (x, y, H - 0.012), (1.18, 0.58, 0.01))

    # --- mur du fond : affiches, tableau blanc, enseigne, horloge
    y = Y1 - 0.02
    for i, (nom, rendu) in enumerate((("Affiche_squelette", "squelette"), ("Affiche_muscles", "muscles"))):
        chemin = os.path.join(RACINE, "rendus", f"{rendu}.png")
        if not os.path.exists(chemin):
            continue
        im = image_affiche(nom, chemin)
        mat = materiau(nom, (1, 1, 1), 0.7, image=im)
        x = -1.35 + 2.7 * i
        w, h = 0.62, 0.62 * im.size[1] / im.size[0]
        boite(blanc, (x, y + 0.005, 1.65), (w + 0.06, 0.01, h + 0.06))
        quad(nom, mat, [(x - w / 2, y - 0.002, 1.65 - h / 2), (x + w / 2, y - 0.002, 1.65 - h / 2),
                        (x + w / 2, y - 0.002, 1.65 + h / 2), (x - w / 2, y - 0.002, 1.65 + h / 2)], coll=coll)
    boite(inox, (-3.0, y, 1.65), (1.5, 0.03, 1.0))
    boite(tableau, (-3.0, y - 0.016, 1.65), (1.44, 0.01, 0.94))
    boite(inox, (-3.0, y - 0.05, 1.13), (1.4, 0.06, 0.02))
    for k, coul in enumerate((sombre, enseigne, plinthe)):
        boite(coul, (-3.5 + 0.12 * k, y - 0.06, 1.15), (0.09, 0.018, 0.018))
    texte("Enseigne", "LABORATOIRE D'ANATOMIE", enseigne, (0, y - 0.01, 2.55), 0.16, coll)
    horloge = materiau("Horloge", (1, 1, 1), 0.4, image=image_horloge())
    cylindre(sombre, (2.9, y - 0.02, 2.35), 0.17, 0.17, 0.04, 32, Matrix.Rotation(math.pi / 2, 4, "X"))
    quad("Cadran", horloge, [(2.74, y - 0.045, 2.19), (3.06, y - 0.045, 2.19), (3.06, y - 0.045, 2.51),
                             (2.74, y - 0.045, 2.51)], coll=coll)

    # --- mur gauche : armoires vitrées et flacons
    x_mur = X0 + 0.01
    p = 0.45
    for k, yc in enumerate((-1.2, -0.15, 0.9, 1.95)):
        cx = x_mur + p / 2
        boite(blanc, (cx, yc, 1.0), (p, 1.0, 0.04))                 # fond meuble bas
        boite(blanc, (cx, yc, 0.47), (p, 1.0, 0.94))                # meuble bas
        boite(sombre, (cx + p / 2 + 0.005, yc, 0.80), (0.012, 0.18, 0.02))  # poignée
        boite(blanc, (cx, yc, 2.08), (p, 1.0, 0.04))                # haut
        boite(blanc, (cx, yc - 0.48, 1.54), (p, 0.04, 1.04))         # côtés
        boite(blanc, (cx, yc + 0.48, 1.54), (p, 0.04, 1.04))
        boite(verre, (cx + p / 2 - 0.01, yc, 1.54), (0.01, 0.92, 1.04))  # porte vitrée
        for z in (1.36, 1.72):
            boite(verre, (cx, yc, z), (p - 0.04, 0.92, 0.012))      # étagères
        for z in (1.02, 1.37, 1.73):
            for j in range(5):
                mat = (ambre, bleu, liquide)[(j + k + int(z * 10)) % 3]
                yb = yc - 0.34 + 0.17 * j
                hb = 0.16 + 0.05 * ((j + k) % 2)
                cylindre(mat, (cx - 0.03, yb, z + 0.012 + hb / 2), 0.04, 0.04, hb, 14)
                cylindre(sombre, (cx - 0.03, yb, z + 0.012 + hb + 0.02), 0.022, 0.022, 0.04, 10)

    # --- mur droit : fenêtre dépolie et paillasse
    boite(blanc, (X1 - 0.03, 0.5, 1.85), (0.04, 2.6, 1.1))
    boite(fenetre, (X1 - 0.055, 0.5, 1.85), (0.01, 2.5, 1.0))
    boite(blanc, (X1 - 0.06, 0.5, 1.85), (0.02, 0.04, 1.0))
    xb, pb = X1 - 0.35, 0.7
    boite(blanc, (xb, 0.3, 0.44), (pb, 4.6, 0.88))
    for yp in np.arange(-1.7, 2.6, 0.6):
        boite(sombre, (xb - pb / 2 - 0.005, yp, 0.78), (0.012, 0.16, 0.02))
        boite(plinthe, (xb - pb / 2 - 0.002, yp + 0.3, 0.44), (0.006, 0.006, 0.84))
    boite(noir, (xb, 0.3, 0.90), (pb + 0.04, 4.64, 0.04))
    # évier et robinet
    boite(inox, (xb, 1.9, 0.915), (0.45, 0.6, 0.012))
    boite(sombre, (xb, 1.9, 0.92), (0.38, 0.5, 0.004))
    cylindre(inox, (xb + 0.24, 1.9, 1.06), 0.015, 0.015, 0.28, 12)
    cylindre(inox, (xb + 0.13, 1.9, 1.2), 0.013, 0.013, 0.22, 12, Matrix.Rotation(math.pi / 2, 4, "Y"))
    cylindre(inox, (xb + 0.03, 1.9, 1.16), 0.013, 0.013, 0.08, 12)
    # microscope
    mx, my, z0 = xb - 0.05, 0.2, 0.92
    boite(sombre, (mx, my, z0 + 0.02), (0.16, 0.22, 0.04))
    boite(sombre, (mx + 0.05, my, z0 + 0.16), (0.04, 0.06, 0.26))
    boite(sombre, (mx - 0.01, my, z0 + 0.12), (0.12, 0.12, 0.015))
    cylindre(blanc, (mx - 0.03, my, z0 + 0.24), 0.022, 0.018, 0.12, 16, Matrix.Rotation(-0.5, 4, "Y"))
    cylindre(sombre, (mx - 0.07, my, z0 + 0.32), 0.016, 0.016, 0.08, 16, Matrix.Rotation(-0.5, 4, "Y"))
    cylindre(inox, (mx - 0.02, my, z0 + 0.155), 0.008, 0.008, 0.05, 10)
    # verrerie : erlenmeyers, béchers, portoir à tubes
    for k, (yy, mat) in enumerate(((-0.6, liquide), (-0.8, bleu), (-1.0, ambre))):
        cylindre(verre, (xb - 0.05, yy, 0.92 + 0.08), 0.06, 0.018, 0.16, 20)
        cylindre(mat, (xb - 0.05, yy, 0.92 + 0.035), 0.055, 0.04, 0.06, 20)
        cylindre(verre, (xb - 0.05, yy, 0.92 + 0.19), 0.018, 0.018, 0.06, 12)
    for yy in (-1.35, -1.55):
        cylindre(verre, (xb + 0.05, yy, 0.92 + 0.07), 0.045, 0.045, 0.14, 20)
        cylindre(liquide, (xb + 0.05, yy, 0.92 + 0.035), 0.042, 0.042, 0.06, 20)
    boite(blanc, (xb - 0.05, -0.15, 0.97), (0.08, 0.3, 0.1))
    for j in range(6):
        cylindre(verre, (xb - 0.05, -0.27 + 0.048 * j, 1.0), 0.008, 0.008, 0.14, 8)
        cylindre((liquide, ambre, bleu)[j % 3], (xb - 0.05, -0.27 + 0.048 * j, 0.96), 0.007, 0.007, 0.05, 8)
    # tabouret
    for xs, ys in ((xb - 0.75, -0.3), (xb - 0.75, 1.1)):
        cylindre(capiton, (xs, ys, 0.62), 0.18, 0.18, 0.06, 24)
        cylindre(inox, (xs, ys, 0.32), 0.025, 0.025, 0.56, 12)
        for k in range(5):
            a = k * 2 * math.pi / 5
            boite(inox, (xs + 0.12 * math.cos(a), ys + 0.12 * math.sin(a), 0.04), (0.26, 0.03, 0.025), a)

    # --- table d'examen (fond gauche)
    tx, ty, tz = -2.3, 2.55, 0.72
    boite(capiton, (tx, ty, tz), (1.9, 0.66, 0.1))
    boite(capiton, (tx - 0.75, ty, tz + 0.15), (0.45, 0.66, 0.1), 0)
    boite(papier, (tx + 0.2, ty, tz + 0.052), (1.4, 0.5, 0.004))
    cylindre(papier, (tx + 0.98, ty, tz + 0.05), 0.05, 0.05, 0.55, 16, Matrix.Rotation(math.pi / 2, 4, "X"))
    for dx in (-0.85, 0.85):
        for dy in (-0.27, 0.27):
            cylindre(inox, (tx + dx, ty + dy, tz / 2), 0.022, 0.022, tz - 0.05, 12)
    boite(inox, (tx, ty, 0.15), (1.7, 0.5, 0.03))

    # --- chariot de soins
    cx, cy = 2.2, 2.7
    for z in (0.15, 0.5, 0.85):
        boite(inox, (cx, cy, z), (0.7, 0.45, 0.02))
    for dx in (-0.33, 0.33):
        for dy in (-0.2, 0.2):
            cylindre(inox, (cx + dx, cy + dy, 0.5), 0.012, 0.012, 0.8, 10)
            sphere(sombre, (cx + dx, cy + dy, 0.04), 0.035, 10)
    boite(blanc, (cx - 0.15, cy, 0.9), (0.25, 0.18, 0.08))
    for k in range(3):
        cylindre((ambre, bleu, liquide)[k], (cx + 0.12 + 0.07 * k, cy, 0.93), 0.025, 0.025, 0.14, 12)

    # --- mur avant : affiches (vues de dos, depuis le corps) et lave-mains
    y = Y0 + 0.02
    for i, rendu in enumerate(("nerveux", "organes", "sanguin")):
        chemin = os.path.join(RACINE, "rendus", f"{rendu}.png")
        if not os.path.exists(chemin):
            continue
        nom = f"Affiche_{rendu}"
        im = image_affiche(nom, chemin)
        mat = materiau(nom, (1, 1, 1), 0.7, image=im)
        x = 0.9 - 1.25 * i
        w, h = 0.55, 0.55 * im.size[1] / im.size[0]
        boite(blanc, (x, y - 0.005, 1.65), (w + 0.06, 0.01, h + 0.06))
        # vu depuis +Y : la gauche de l'image est du côté +X
        quad(nom, mat, [(x + w / 2, y + 0.002, 1.65 - h / 2), (x - w / 2, y + 0.002, 1.65 - h / 2),
                        (x - w / 2, y + 0.002, 1.65 + h / 2), (x + w / 2, y + 0.002, 1.65 + h / 2)], coll=coll)
    boite(blanc, (-3.0, y + 0.2, 0.42), (0.6, 0.4, 0.84))
    boite(inox, (-3.0, y + 0.2, 0.86), (0.6, 0.42, 0.04))
    boite(sombre, (-3.0, y + 0.22, 0.875), (0.42, 0.28, 0.004))
    cylindre(inox, (-3.0, y + 0.05, 1.0), 0.014, 0.014, 0.26, 12)
    cylindre(inox, (-3.0, y + 0.14, 1.12), 0.012, 0.012, 0.18, 12, Matrix.Rotation(math.pi / 2, 4, "X"))
    boite(inox, (-3.0, y + 0.01, 1.55), (0.5, 0.01, 0.6))      # miroir
    boite(blanc, (-2.55, y + 0.06, 1.3), (0.14, 0.1, 0.22))    # distributeur de savon

    # --- porte (mur avant)
    boite(blanc, (2.6, Y0 + 0.02, 1.05), (1.06, 0.04, 2.12))
    boite(porte, (2.6, Y0 + 0.045, 1.03), (0.96, 0.03, 2.04))
    boite(inox, (2.2, Y0 + 0.08, 1.05), (0.14, 0.03, 0.025))
    boite(verre, (2.6, Y0 + 0.062, 1.6), (0.4, 0.005, 0.5))

    # --- objets par matériau
    for nom, (mat, bm) in GROUPES.items():
        me = bpy.data.meshes.new(nom)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        ob = bpy.data.objects.new(f"Labo_{nom}", me)
        coll.objects.link(ob)
    for ob in coll.objects:
        for poly in ob.data.polygons:
            poly.use_smooth = False
    return coll


def exporter(coll):
    for ob in bpy.context.scene.objects:
        ob.select_set(ob.name in coll.objects)
    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=SORTIE, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
        export_materials="EXPORT", export_cameras=False, export_lights=False,
        export_image_format="JPEG", export_jpeg_quality=85,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
    )
    n = sum(sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in coll.objects)
    print(f"[labo] {len(coll.objects)} objets, {n} triangles, {os.path.getsize(SORTIE) / 1e6:.2f} Mo")


exporter(construire())
