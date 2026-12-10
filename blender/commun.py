"""Outils communs pour construire les systèmes du corps humain dans Blender.

Principe : chaque organe / os est assemblé à partir de formes simples
(ellipsoïdes, tubes, plaques) dans un bmesh, puis fusionné par un remaillage
voxel, lissé et allégé. Le résultat est un maillage organique, étanche,
léger, adapté à l'XR.

Repère : mètres, Z vers le haut, le sujet regarde vers -Y, son côté gauche est +X.
(L'export glTF convertit en Y vers le haut.)
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

V = Vector


# ---------------------------------------------------------------- courbes
def catmull(points, n=8):
    """Échantillonne une courbe de Catmull-Rom passant par les points.
    Renvoie (points, paramètres) ; le paramètre vaut i + t sur le segment i."""
    P = [V(p) for p in points]
    if len(P) == 1:
        return P, [0.0]
    ext = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out, par = [], []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t
                              + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
            par.append(i - 1 + t)
    out.append(P[-1])
    par.append(len(P) - 1)
    return out, par


def interp_liste(valeurs, u):
    """Interpolation linéaire d'une liste de valeurs (scalaires ou tuples) au paramètre u."""
    i = min(int(math.floor(u)), len(valeurs) - 2)
    i = max(i, 0)
    t = u - i
    a, b = valeurs[i], valeurs[min(i + 1, len(valeurs) - 1)]
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * t for x, y in zip(a, b))
    return a + (b - a) * t


def lerp(a, b, t):
    return V(a) + (V(b) - V(a)) * t


# ---------------------------------------------------------------- formes
class Forme:
    """Accumule des primitives dans un bmesh."""

    def __init__(self):
        self.bm = bmesh.new()

    # ellipsoïde ; rot = Matrix 3x3 optionnelle
    def ellipsoide(self, c, r, rot=None, seg=16, anneaux=10):
        if isinstance(r, (int, float)):
            r = (r, r, r)
        M = Matrix.Translation(V(c))
        if rot is not None:
            M = M @ rot.to_4x4()
        M = M @ Matrix.Diagonal((r[0], r[1], r[2], 1.0))
        bmesh.ops.create_uvsphere(self.bm, u_segments=seg, v_segments=anneaux,
                                  radius=1.0, matrix=M)

    def ellipsoide_axe(self, p0, p1, r_travers):
        """Ellipsoïde allongé entre p0 et p1 (rayon transversal r_travers)."""
        p0, p1 = V(p0), V(p1)
        d = p1 - p0
        rot = V((0, 0, 1)).rotation_difference(d.normalized()).to_matrix()
        if isinstance(r_travers, (int, float)):
            r_travers = (r_travers, r_travers)
        self.ellipsoide((p0 + p1) / 2, (r_travers[0], r_travers[1], d.length / 2), rot)

    def tube(self, points, rayons, haut=None, n=12, densite=8, bouchons=True):
        """Tube lissé passant par `points`.
        rayons : un rayon, ou une liste (un par point) de scalaires ou de couples (a, b) :
        a suit la direction `haut` projetée, b la direction perpendiculaire."""
        pts, par = catmull(points, densite)
        # un scalaire ou un tuple (a, b) = même rayon partout ; une liste = un rayon par point
        if not isinstance(rayons, list):
            rayons = [rayons] * len(points)
        rays = []
        for u in par:
            r = interp_liste(rayons, u)
            rays.append((r, r) if isinstance(r, (int, float)) else r)
        # repères le long de la courbe
        m = len(pts)
        tang = []
        for i in range(m):
            a = pts[max(i - 1, 0)]
            b = pts[min(i + 1, m - 1)]
            t = (b - a)
            tang.append(t.normalized() if t.length > 1e-9 else V((0, 0, 1)))
        normales = []
        if haut is not None:
            h = V(haut)
            for t in tang:
                nn = h - t * h.dot(t)
                if nn.length < 1e-6:
                    nn = t.orthogonal()
                normales.append(nn.normalized())
        else:  # transport parallèle
            nn = tang[0].orthogonal().normalized()
            for t in tang:
                nn = (nn - t * nn.dot(t))
                nn = nn.normalized() if nn.length > 1e-9 else t.orthogonal().normalized()
                normales.append(nn)
        bm = self.bm
        anneaux = []
        for p, t, nn, (ra, rb) in zip(pts, tang, normales, rays):
            bb = t.cross(nn).normalized()
            anneau = []
            for k in range(n):
                th = 2 * math.pi * k / n
                anneau.append(bm.verts.new(p + nn * (math.cos(th) * ra) + bb * (math.sin(th) * rb)))
            anneaux.append(anneau)
        for a, b in zip(anneaux[:-1], anneaux[1:]):
            for k in range(n):
                k2 = (k + 1) % n
                bm.faces.new((a[k], a[k2], b[k2], b[k]))
        if bouchons:
            c0 = bm.verts.new(pts[0] - tang[0] * min(rays[0]) * 0.6)
            c1 = bm.verts.new(pts[-1] + tang[-1] * min(rays[-1]) * 0.6)
            for k in range(n):
                k2 = (k + 1) % n
                bm.faces.new((anneaux[0][k2], anneaux[0][k], c0))
                bm.faces.new((anneaux[-1][k], anneaux[-1][k2], c1))
        return pts

    def segment(self, p0, p1, r0, r1=None):
        """Os long simple : tube droit entre p0 et p1, extrémités arrondies."""
        r1 = r0 if r1 is None else r1
        self.tube([p0, p1], [r0, r1], densite=6)
        self.ellipsoide(p0, r0)
        self.ellipsoide(p1, r1)

    def loft(self, anneaux):
        """Volume fermé passant par une suite d'anneaux (listes de points de même longueur)."""
        bm = self.bm
        A = [[bm.verts.new(V(p)) for p in an] for an in anneaux]
        n = len(A[0])
        for a, b in zip(A[:-1], A[1:]):
            for k in range(n):
                k2 = (k + 1) % n
                bm.faces.new((a[k], a[k2], b[k2], b[k]))
        for an, sens in ((A[0], -1), (A[-1], 1)):
            c = bm.verts.new(sum((v.co for v in an), V()) / n)
            for k in range(n):
                k2 = (k + 1) % n
                bm.faces.new((an[k], an[k2], c) if sens < 0 else (an[k2], an[k], c))

    def voxels(self, dedans, mini, maxi, pas):
        """Volume formé des cellules d'une grille où dedans(point) est vrai (surface en marches,
        à remailler et lisser ensuite)."""
        nx, ny, nz = (int(math.ceil((maxi[k] - mini[k]) / pas)) for k in range(3))
        plein = set()
        for i in range(nx):
            for j in range(ny):
                for k in range(nz):
                    if dedans(V((mini[0] + (i + 0.5) * pas, mini[1] + (j + 0.5) * pas, mini[2] + (k + 0.5) * pas))):
                        plein.add((i, j, k))
        bm = self.bm
        sommets = {}

        def sv(i, j, k):
            cle = (i, j, k)
            if cle not in sommets:
                sommets[cle] = bm.verts.new(V((mini[0] + i * pas, mini[1] + j * pas, mini[2] + k * pas)))
            return sommets[cle]

        faces = (((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
                 ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
                 ((0, 1, 0), [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)]),
                 ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
                 ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
                 ((0, 0, -1), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]))
        for (i, j, k) in plein:
            for (di, dj, dk), coins in faces:
                if (i + di, j + dj, k + dk) not in plein:
                    try:
                        bm.faces.new([sv(i + a, j + b, k + c) for a, b, c in coins])
                    except ValueError:
                        pass
        return len(plein)

    def plaque(self, grille, epaisseur):
        """Plaque fermée épaisse à partir d'une grille de points [i][j] (surface médiane)."""
        nu, nv = len(grille), len(grille[0])
        G = [[V(p) for p in ligne] for ligne in grille]
        bm = self.bm
        hautv, basv = [], []
        for i in range(nu):
            lh, lb = [], []
            for j in range(nv):
                du = G[min(i + 1, nu - 1)][j] - G[max(i - 1, 0)][j]
                dv = G[i][min(j + 1, nv - 1)] - G[i][max(j - 1, 0)]
                nn = du.cross(dv)
                nn = nn.normalized() if nn.length > 1e-12 else V((0, 0, 1))
                lh.append(bm.verts.new(G[i][j] + nn * epaisseur / 2))
                lb.append(bm.verts.new(G[i][j] - nn * epaisseur / 2))
            hautv.append(lh)
            basv.append(lb)

        def face(vs):
            try:
                bm.faces.new(vs)
            except ValueError:
                pass

        for i in range(nu - 1):
            for j in range(nv - 1):
                face((hautv[i][j], hautv[i + 1][j], hautv[i + 1][j + 1], hautv[i][j + 1]))
                face((basv[i][j], basv[i][j + 1], basv[i + 1][j + 1], basv[i + 1][j]))
        bord = ([(i, 0) for i in range(nu)] + [(nu - 1, j) for j in range(1, nv)]
                + [(i, nv - 1) for i in range(nu - 2, -1, -1)] + [(0, j) for j in range(nv - 2, 0, -1)])
        for (i, j), (k, l) in zip(bord, bord[1:] + bord[:1]):
            face((hautv[i][j], hautv[k][l], basv[k][l], basv[i][j]))


# ---------------------------------------------------------------- scène
def nettoyer_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for bloc in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for d in list(bloc):
            bloc.remove(d)


def collection(nom, parent=None):
    coll = bpy.data.collections.get(nom) or bpy.data.collections.new(nom)
    par = parent or bpy.context.scene.collection
    if coll.name not in par.children:
        par.children.link(coll)
    return coll


def vide(nom, coll, parent=None, props=None):
    ob = bpy.data.objects.new(nom, None)
    ob.empty_display_size = 0.05
    coll.objects.link(ob)
    if parent:
        ob.parent = parent
    for k, v in (props or {}).items():
        ob[k] = v
    return ob


def materiau(nom, couleur, rugosite=0.5, sss=0.0, metal=0.0):
    m = bpy.data.materials.get(nom)
    if m:
        return m
    m = bpy.data.materials.new(nom)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*couleur, 1.0)
    bsdf.inputs["Roughness"].default_value = rugosite
    bsdf.inputs["Metallic"].default_value = metal
    if sss and "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = sss
    m.diffuse_color = (*couleur, 1.0)
    return m


def coupeur_sphere(nom, c, r, coll):
    """Objet sphère servant d'outil booléen (supprimé après usage)."""
    f = Forme()
    f.ellipsoide(c, r, seg=24, anneaux=16)
    me = bpy.data.meshes.new(nom)
    f.bm.to_mesh(me)
    f.bm.free()
    ob = bpy.data.objects.new(nom, me)
    coll.objects.link(ob)
    ob.hide_render = True
    ob.display_type = "WIRE"
    return ob


# facteur global d'allègement (proportion de faces conservées après remaillage)
ALLEGEMENT = 0.4


def finaliser(forme, nom, coll, parent=None, mat=None, voxel=0.003, lissage=6,
              ratio=0.5, coupeurs=(), props=None):
    """Transforme la forme en objet : remaillage voxel, booléens, lissage, allègement."""
    me = bpy.data.meshes.new(nom)
    forme.bm.to_mesh(me)
    forme.bm.free()
    ob = bpy.data.objects.new(nom, me)
    coll.objects.link(ob)

    if voxel is None:   # formes déjà propres (vaisseaux) : pas de remaillage
        coupeurs, lissage, ratio = (), 0, 1.0 / ALLEGEMENT
    else:
        rm = ob.modifiers.new("Remesh", "REMESH")
        rm.mode = "VOXEL"
        rm.voxel_size = voxel
        rm.adaptivity = 0.0
    for c in coupeurs:
        b = ob.modifiers.new("Creux", "BOOLEAN")
        b.operation = "DIFFERENCE"
        b.object = c
        try:
            b.solver = "EXACT"
        except TypeError:
            pass
    if lissage:
        sm = ob.modifiers.new("Lissage", "SMOOTH")
        sm.factor = 0.6
        sm.iterations = lissage
    if ratio * ALLEGEMENT < 1.0:
        dc = ob.modifiers.new("Allegement", "DECIMATE")
        dc.ratio = ratio * ALLEGEMENT

    dg = bpy.context.evaluated_depsgraph_get()
    nouveau = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ancien = ob.data
    ob.data = nouveau
    bpy.data.meshes.remove(ancien)
    nouveau.name = nom

    # origine au centre de l'objet
    if len(nouveau.vertices):
        c = sum((v.co for v in nouveau.vertices), V()) / len(nouveau.vertices)
        nouveau.transform(Matrix.Translation(-c))
        ob.location = c
    if hasattr(nouveau, "shade_smooth"):
        nouveau.shade_smooth()
    else:
        for p in nouveau.polygons:
            p.use_smooth = True
    if mat:
        nouveau.materials.clear()   # le booléen peut laisser un emplacement vide
        nouveau.materials.append(mat)
        for p in nouveau.polygons:
            p.material_index = 0
    if parent:
        ob.parent = parent
    for k, v in (props or {}).items():
        ob[k] = v
    return ob


def supprimer(objets):
    for ob in objets:
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)


def appliquer_allegement(ob, ratio):
    if ratio >= 1:
        return
    dc = ob.modifiers.new("Allegement", "DECIMATE")
    dc.ratio = ratio
    dg = bpy.context.evaluated_depsgraph_get()
    nouveau = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ancien = ob.data
    ob.data = nouveau
    nouveau.name = ancien.name
    bpy.data.meshes.remove(ancien)


def decouper(ob, classes, coll, parent):
    """Sépare un objet en plusieurs objets selon une fonction de classement des faces.
    classes : liste de (nom_objet, test(centre_monde) -> bool, materiau, propriétés)."""
    loc = ob.location.copy()
    sortie = []
    deja = set()
    for nom, test, mat, props in classes:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.faces.ensure_lookup_table()
        a_garder = []
        for f in bm.faces:
            if f.index in deja:
                continue
            if test(f.calc_center_median() + loc):
                a_garder.append(f.index)
        garder = set(a_garder)
        deja |= garder
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in garder], context="FACES")
        if not bm.faces:
            bm.free()
            continue
        me = bpy.data.meshes.new(nom)
        bm.to_mesh(me)
        bm.free()
        c = sum((v.co for v in me.vertices), V()) / len(me.vertices)
        me.transform(Matrix.Translation(-c))
        if hasattr(me, "shade_smooth"):
            me.shade_smooth()
        me.materials.append(mat)
        o = bpy.data.objects.new(nom, me)
        o.location = loc + c
        coll.objects.link(o)
        o.parent = parent
        for k, v in props.items():
            o[k] = v
        sortie.append(o)
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    return sortie


def deformer(ob, fonction):
    """Remplace chaque sommet (en coordonnées monde) par fonction(position)."""
    loc = ob.location
    for v in ob.data.vertices:
        v.co = fonction(v.co + loc) - loc
    ob.data.update()
