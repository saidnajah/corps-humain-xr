"""Muscles squelettiques principaux.

Deux familles de formes :
- muscles fusiformes (membres, cou) : tubes à ventre renflé tendus entre une origine et une
  terminaison osseuses ;
- muscles plats (tronc) : nappes épaisses posées sur le squelette par lancer de rayons, ou sur la
  paroi abdominale.
Après remaillage, chaque muscle est repoussé hors des os (il épouse leur surface) puis lissé.

Propriétés exportées (extras glTF) : systeme = "muscles", id, nom, region, cote,
type ("superficiel" ou "profond").
"""
import math

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from commun import ALLEGEMENT, V, Forme, appliquer_allegement, catmull, collection, finaliser, materiau, vide
from organes import diaphragme, interdit
from squelette import COTES, mx, y_colonne

META = {
    "id": "muscles",
    "nom": "Muscles",
    "fichier": "muscles.glb",
}


def P(x, y, z):
    return V((x, y, z))


def fuseau(n, r_ventre, r0, r1=None, pic=0.5):
    """Rayons le long d'un muscle : fins aux extrémités, renflés au ventre."""
    r1 = r0 if r1 is None else r1
    out = []
    for i in range(n):
        t = i / (n - 1)
        u = t / pic if t < pic else (1 - t) / (1 - pic)
        bout = r0 if t < pic else r1
        out.append(bout + (r_ventre - bout) * math.sin(u * math.pi / 2) ** 0.9)
    return out


def lisse(t, a, b):
    t = min(max((t - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ os : arbre de recherche
def arbre_os(autres=()):
    coll = bpy.data.collections.get("Squelette")
    if coll is None:
        return None
    verts, polys = [], []
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in list(coll.all_objects) + list(autres):
        if ob.type != "MESH":
            continue
        me = ob.evaluated_get(dg).to_mesh()
        mw = ob.matrix_world
        base = len(verts)
        verts.extend(mw @ v.co for v in me.vertices)
        polys.extend([base + i for i in p.vertices] for p in me.polygons)
        ob.evaluated_get(dg).to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys)


def repousser(ob, bvh, marge=0.0018):
    """Sort de l'os tout sommet qui y pénètre (le muscle épouse la surface osseuse)."""
    if bvh is None:
        return
    loc = ob.location
    for v in ob.data.vertices:
        p = v.co + loc
        hit, nrm, _, dist = bvh.find_nearest(p, 0.03)
        if hit is not None and (p - hit).dot(nrm) < marge:
            v.co = hit + nrm * marge - loc
    ob.data.update()


def lisser(ob, iterations, facteur=0.5):
    sm = ob.modifiers.new("Lissage", "SMOOTH")
    sm.iterations = iterations
    sm.factor = facteur
    dg = bpy.context.evaluated_depsgraph_get()
    nouveau = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ancien = ob.data
    ob.data = nouveau
    nouveau.name = ancien.name
    bpy.data.meshes.remove(ancien)


def coller(p, direction, bvh, ecart):
    """Pose le point p sur la face externe du squelette, en regardant depuis l'extérieur selon direction.
    Plusieurs rayons décalés évitent de passer entre deux côtes."""
    if bvh is None:
        return p
    d = direction.normalized()
    haut = V((0, 0, 1))
    lat = d.cross(haut)
    if lat.length < 1e-6:
        lat = V((1, 0, 0))
    lat.normalize()
    meilleur = None
    for dz in (-0.014, -0.007, 0.0, 0.007, 0.014):
        for dl in (-0.008, 0.0, 0.008):
            depart = p + d * 0.25 + haut * dz + lat * dl
            hit, _, _, _ = bvh.ray_cast(depart, -d, 0.4)
            if hit is not None:
                h = (hit - p).dot(d)
                if meilleur is None or h > meilleur:
                    meilleur = h
    if meilleur is None:
        return p
    return p + d * (meilleur + ecart)


def axe_tronc(z):
    return P(0.0, y_colonne(z) - 0.040, z)


def sortant(p):
    a = axe_tronc(p.z)
    d = V((p.x - a.x, p.y - a.y, 0.0))
    return d.normalized() if d.length > 1e-6 else V((0, 1, 0))


# ------------------------------------------------------------------ paroi abdominale
PROFIL_AVANT = [(0.875, -0.080), (0.92, -0.096), (0.98, -0.113), (1.05, -0.124), (1.15, -0.124),
                (1.22, -0.120), (1.27, -0.118)]


def y_avant(z):
    if z <= PROFIL_AVANT[0][0]:
        return PROFIL_AVANT[0][1]
    for (z0, y0), (z1, y1) in zip(PROFIL_AVANT[:-1], PROFIL_AVANT[1:]):
        if z0 <= z <= z1:
            return y0 + (y1 - y0) * (z - z0) / (z1 - z0)
    return PROFIL_AVANT[-1][1]


def paroi(theta, z, s):
    """Point de la paroi du tronc : theta = 0 en avant au milieu, pi/2 sur le côté."""
    a = 0.152
    b = -y_avant(z)
    bb = b if theta < math.pi / 2 else 0.11
    return P(s * a * math.sin(theta), -bb * math.cos(theta), z)


# ------------------------------------------------------------------ construction
def construire(parent_coll):
    coll = collection("Muscles", parent_coll)
    m_a = materiau("Muscle", (0.58, 0.13, 0.12), rugosite=0.55)
    m_b = materiau("Muscle (clair)", (0.68, 0.19, 0.16), rugosite=0.55)
    m_p = materiau("Muscle profond", (0.48, 0.12, 0.13), rugosite=0.6)
    m_t = materiau("Tendon", (0.86, 0.82, 0.72), rugosite=0.4)
    m_d = materiau("Diaphragme", (0.66, 0.24, 0.22), rugosite=0.55)

    racine = vide("Muscles", coll, props={"systeme": "muscles"})
    reg = {}
    for cle in ("tete", "colonne", "thorax", "abdomen", "bassin", "membre_sup_G", "membre_sup_D",
                "membre_inf_G", "membre_inf_D"):
        reg[cle] = vide(f"Muscles_{cle}", coll, racine, {"region": cle})

    bvh = arbre_os()
    alterne = [0]

    def objet(forme, nom_obj, ident, nom, region, type_="superficiel", cote="", mat=None, voxel=0.003,
              lissage=6, final=0.16, marge=0.0018):
        if mat is None:
            alterne[0] += 1
            mat = m_a if alterne[0] % 2 else m_b
            if type_ == "profond":
                mat = m_p
        r = region[:-2] if region.endswith(("_G", "_D")) else region
        ob = finaliser(forme, nom_obj, coll, reg[region], mat, voxel=voxel, lissage=lissage,
                       ratio=1.0 / ALLEGEMENT,
                       props={"systeme": "muscles", "id": ident, "nom": nom, "region": r, "type": type_,
                              "cote": cote})
        repousser(ob, bvh, marge)
        lisser(ob, 4, 0.5)
        repousser(ob, bvh, marge)
        appliquer_allegement(ob, final)
        return ob

    def tube_muscle(f, pts, r_ventre, r0, r1=None, pic=0.5, aplati=1.0, haut=None, n=14):
        """Muscle fusiforme ; aplati < 1 donne une section elliptique (largeur r, épaisseur r * aplati)."""
        dense, _ = catmull(pts, 6)
        rs = fuseau(len(dense), r_ventre, r0, r1, pic)
        if aplati != 1.0:
            rs = [(r, r * aplati) for r in rs]
        f.tube(dense, rs, haut=haut, n=n, densite=1)

    def nappe(fibres, epaisseur, m=14):
        """Muscle plat : fibres (listes de points) rééchantillonnées en grille, épaissies."""
        grille = []
        for fb in fibres:
            dense, _ = catmull(fb, 12)
            L = [0.0]
            for a, b in zip(dense[:-1], dense[1:]):
                L.append(L[-1] + (b - a).length)
            ligne = []
            for j in range(m):
                cible = L[-1] * j / (m - 1)
                k = max(i for i in range(len(L)) if L[i] <= cible + 1e-9)
                k = min(k, len(dense) - 2)
                t = (cible - L[k]) / max(L[k + 1] - L[k], 1e-9)
                ligne.append(dense[k].lerp(dense[k + 1], t))
            grille.append(ligne)
        f = Forme()
        f.plaque(grille, epaisseur)
        return f

    # ================================================================ tête et cou
    for s in (1, -1):
        G, nomc = COTES[s]
        f = Forme()
        tube_muscle(f, [mx((0.050, 0.032, 1.572), s), mx((0.044, 0.000, 1.510), s), mx((0.030, -0.034, 1.448), s),
                        mx((0.016, -0.050, 1.410), s)], 0.010, 0.006, 0.005, aplati=0.6, haut=(1, 0, 0))
        tube_muscle(f, [mx((0.040, -0.004, 1.500), s), mx((0.036, -0.040, 1.440), s), mx((0.040, -0.058, 1.408), s)],
                    0.007, 0.004, 0.004, aplati=0.6, haut=(1, 0, 0))
        objet(f, f"Sterno_cleido_mastoidien_{G}", "sterno_cleido_mastoidien", f"Sterno-cléido-mastoïdien {nomc}",
              "tete", cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.058, -0.050, 1.602), s), mx((0.060, -0.034, 1.565), s), mx((0.054, -0.012, 1.528), s)],
                    0.012, 0.009, 0.010, aplati=0.55, haut=(1, 0, 0))
        objet(f, f"Masseter_{G}", "masseter", f"Masséter {nomc}", "tete", cote=G)

    # ================================================================ tronc
    erecteurs = []
    for s in (1, -1):
        G, nomc = COTES[s]
        f = Forme()
        pts = [P(s * 0.024, 0.110, 0.960), P(s * 0.028, 0.108, 1.020)] + \
              [P(s * 0.028, y_colonne(z) + 0.046, z) for z in (1.10, 1.20, 1.30, 1.40)] + \
              [P(s * 0.020, y_colonne(1.46) + 0.036, 1.460)]
        tube_muscle(f, pts, 0.015, 0.008, 0.005, pic=0.35, aplati=1.1, haut=(1, 0, 0))
        erecteurs.append(objet(f, f"Erecteurs_rachis_{G}", "erecteurs_rachis", f"Muscles érecteurs du rachis ({nomc})",
                               "colonne", type_="profond", cote=G))
    bvh_dos = arbre_os(erecteurs)

    for s in (1, -1):
        G, nomc = COTES[s]

        # --- grand pectoral : de la clavicule, du sternum et des cartilages vers l'humérus
        origines = [(0.090, -0.060, 1.418), (0.060, -0.068, 1.408), (0.030, -0.062, 1.398),
                    (0.022, -0.058, 1.370), (0.022, -0.070, 1.335), (0.024, -0.088, 1.295),
                    (0.030, -0.103, 1.262), (0.052, -0.110, 1.238), (0.078, -0.105, 1.226)]
        fibres = []
        n_o = len(origines)
        for i, o in enumerate(origines):
            o = mx(o, s)
            ins = mx((0.182, 0.008, 1.385 - 0.050 * i / (n_o - 1)), s)
            fb = []
            for k in range(9):
                t = k / 8
                libre = o.lerp(ins, t) + V((0, -0.012 * math.sin(math.pi * t), 0))
                colle = coller(libre, sortant(libre), bvh, 0.006)
                fb.append(colle.lerp(libre, lisse(t, 0.62, 0.88)))
            fibres.append(fb)
        objet(nappe(fibres, 0.009), f"Grand_pectoral_{G}", "grand_pectoral", f"Grand pectoral {nomc}", "thorax",
              cote=G, voxel=0.0028)

        # --- trapèze : de l'occiput et des processus épineux vers la clavicule, l'acromion et l'épine
        repere_ins = [(0.0, (0.120, 0.004, 1.434)), (0.35, (0.162, 0.045, 1.446)), (0.6, (0.128, 0.075, 1.428)),
                      (1.0, (0.088, 0.086, 1.402))]

        def insertion(u):
            for (u0, a), (u1, b) in zip(repere_ins[:-1], repere_ins[1:]):
                if u0 <= u <= u1:
                    return mx(a, s).lerp(mx(b, s), (u - u0) / (u1 - u0))
            return mx(repere_ins[-1][1], s)

        fibres = []
        zs = [1.575, 1.548, 1.520, 1.480, 1.440, 1.400, 1.350, 1.300, 1.250, 1.195]
        for i, z in enumerate(zs):
            u = i / (len(zs) - 1)
            o = P(s * 0.004, 0.074 if z > 1.55 else y_colonne(z) + 0.056, z)
            ins = insertion(u)
            fb = []
            for k in range(9):
                t = k / 8
                q = o.lerp(ins, t)
                ecart = 0.006 + 0.010 * lisse(q.z, 1.44, 1.53) * (1 - t)
                fb.append(coller(q, sortant(q), bvh_dos, ecart))
            fibres.append(fb)
        objet(nappe(fibres, 0.006), f"Trapeze_{G}", "trapeze", f"Trapèze {nomc}", "thorax", cote=G, voxel=0.0028)

        # --- grand dorsal : des processus épineux bas et de la crête iliaque vers l'humérus
        origines = [P(s * 0.004, y_colonne(z) + 0.060, z) for z in (1.300, 1.250, 1.200, 1.150, 1.100, 1.050)]
        origines += [mx((0.050, 0.086, 1.045), s), mx((0.085, 0.082, 1.072), s), mx((0.115, 0.055, 1.092), s)]
        fibres = []
        for i, o in enumerate(origines):
            ins = mx((0.180, 0.022, 1.365 - 0.02 * i / len(origines)), s)
            pli = mx((0.150, 0.072 - 0.004 * i, 1.300 - 0.008 * i), s)
            fb = []
            dense, _ = catmull([o, o.lerp(pli, 0.55) + V((s * 0.01, 0.01, 0)), pli, ins], 3)
            n_d = len(dense)
            for k, q in enumerate(dense):
                t = k / (n_d - 1)
                colle = coller(q, sortant(q), bvh_dos, 0.006)
                fb.append(colle.lerp(q, lisse(t, 0.70, 0.92)))
            fibres.append(fb)
        objet(nappe(fibres, 0.006), f"Grand_dorsal_{G}", "grand_dorsal", f"Grand dorsal {nomc}", "thorax", cote=G,
              voxel=0.0028)

        # --- droit de l'abdomen (avec ses intersections tendineuses)
        fibres = []
        for i in range(5):
            x0 = 0.005 + 0.0065 * i
            x1 = 0.006 + 0.013 * i
            fb = []
            for k in range(14):
                t = k / 13
                z = 0.880 + (1.255 - 0.880) * t
                x = x0 + (x1 - x0) * t
                fb.append(P(s * x, y_avant(z) + 2.0 * x * x - 0.004, z))
            fibres.append(fb)
        f = nappe(fibres, 0.009, m=40)
        objet(f, f"Droit_abdomen_{G}", "droit_abdomen", f"Droit de l'abdomen {nomc}", "abdomen", cote=G)

        # --- oblique externe
        fibres = []
        th0, th1 = 0.30, 1.85
        for i in range(10):
            th = th0 + (th1 - th0) * i / 9
            x_rel = math.sin(th)
            if th < 1.05:
                z_bas = 0.905 + (1.045 - 0.905) * lisse(th, th0, 1.05)
            else:
                z_bas = 1.045 + 0.050 * lisse(th, 1.05, 1.6)
            z_haut = 1.200 + 0.090 * lisse(th, th0, 1.4) - 0.085 * lisse(th, 1.45, th1)
            fb = []
            for k in range(12):
                z = z_bas + (z_haut - z_bas) * k / 11
                q = paroi(th, z, s)
                if z > 1.15:
                    q = coller(q, sortant(q), bvh, 0.005)
                fb.append(q)
            fibres.append(fb)
        objet(nappe(fibres, 0.006), f"Oblique_externe_{G}", "oblique_externe", f"Oblique externe {nomc}",
              "abdomen", cote=G, voxel=0.0028)

    # --- diaphragme
    grille = []
    n, m = 18, 14
    a, b, cy = 0.128, 0.094, 0.004
    for i in range(n):
        x = -a + 2 * a * i / (n - 1)
        h = b * math.sqrt(max(0.0, 1 - (x / a) ** 2))
        ligne = []
        for j in range(m):
            y = cy - h + 2 * h * j / (m - 1)
            y = min(y, 0.026 + 0.9 * max(0.0, abs(x) - 0.030))    # en avant des corps vertébraux
            r = math.sqrt((x / a) ** 2 + ((y - cy) / b) ** 2)
            z = diaphragme(x, y) - 0.0025
            z = z + (1.150 - z) * lisse(r, 0.80, 1.0)
            q = P(x, y, z)
            for _ in range(25):
                if not interdit(q, [], marge=0.003):
                    break
                q.z -= 0.003
            ligne.append(q)
        grille.append(ligne)
    f = Forme()
    f.plaque(grille, 0.0035)
    objet(f, "Diaphragme", "diaphragme", "Diaphragme", "thorax", type_="profond", mat=m_d, voxel=0.0022,
          lissage=4)

    # ================================================================ membres supérieurs
    for s in (1, -1):
        G, nomc = COTES[s]
        R = f"membre_sup_{G}"

        f = Forme()
        for chemin in ([(0.128, -0.004, 1.432), (0.180, -0.004, 1.410), (0.204, 0.016, 1.360), (0.206, 0.036, 1.300)],
                       [(0.166, 0.044, 1.452), (0.200, 0.040, 1.420), (0.212, 0.040, 1.360), (0.208, 0.040, 1.300)],
                       [(0.128, 0.080, 1.428), (0.176, 0.078, 1.404), (0.204, 0.062, 1.355), (0.207, 0.046, 1.300)]):
            tube_muscle(f, [mx(p, s) for p in chemin], 0.017, 0.010, 0.005, pic=0.4)
        objet(f, f"Deltoide_{G}", "deltoide", f"Deltoïde {nomc}", R, cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.142, -0.012, 1.404), s), mx((0.165, -0.004, 1.360), s), mx((0.186, 0.010, 1.270), s),
                        mx((0.196, 0.016, 1.190), s), mx((0.208, 0.026, 1.120), s), mx((0.222, 0.040, 1.072), s)],
                    0.017, 0.004, 0.005, pic=0.6)
        tube_muscle(f, [mx((0.152, 0.030, 1.385), s), mx((0.172, 0.012, 1.330), s), mx((0.186, 0.010, 1.270), s)],
                    0.007, 0.004, 0.007)
        objet(f, f"Biceps_brachial_{G}", "biceps_brachial", f"Biceps brachial {nomc}", R, cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.194, 0.030, 1.240), s), mx((0.198, 0.028, 1.170), s), mx((0.200, 0.032, 1.120), s),
                        mx((0.196, 0.050, 1.086), s)], 0.014, 0.008, 0.005, pic=0.55)
        objet(f, f"Brachial_{G}", "brachial", f"Brachial {nomc}", R, type_="profond", cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.152, 0.056, 1.372), s), mx((0.170, 0.074, 1.330), s), mx((0.186, 0.080, 1.250), s),
                        mx((0.192, 0.082, 1.170), s), mx((0.190, 0.076, 1.112), s)], 0.020, 0.008, 0.007, pic=0.45)
        tube_muscle(f, [mx((0.200, 0.068, 1.320), s), mx((0.204, 0.074, 1.240), s), mx((0.194, 0.080, 1.150), s)],
                    0.014, 0.008, 0.008)
        objet(f, f"Triceps_brachial_{G}", "triceps_brachial", f"Triceps brachial {nomc}", R, cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.212, 0.040, 1.180), s), mx((0.230, 0.026, 1.090), s), mx((0.246, 0.022, 0.990), s),
                        mx((0.252, 0.020, 0.900), s), mx((0.254, 0.020, 0.862), s)], 0.012, 0.006, 0.003, pic=0.35)
        objet(f, f"Brachioradial_{G}", "brachioradial", f"Brachioradial {nomc}", R, cote=G)

        f = Forme()
        for dx, dy in ((0.0, 0.0), (0.010, -0.004), (-0.008, 0.006)):
            tube_muscle(f, [mx((0.170 + dx * 0.3, 0.052, 1.110), s), mx((0.190 + dx, 0.024 + dy, 1.040), s),
                            mx((0.208 + dx, 0.016 + dy, 0.960), s), mx((0.220 + dx, 0.014 + dy, 0.880), s),
                            mx((0.226 + dx * 0.6, 0.012, 0.850), s)], 0.010, 0.006, 0.003, pic=0.3)
        objet(f, f"Flechisseurs_avant_bras_{G}", "flechisseurs_avant_bras",
              f"Muscles fléchisseurs de l'avant-bras ({nomc})", R, cote=G)

        f = Forme()
        for dx, dy in ((0.0, 0.0), (-0.012, 0.010), (0.006, -0.008)):
            tube_muscle(f, [mx((0.226, 0.054, 1.100), s), mx((0.236 + dx, 0.056 + dy, 1.030), s),
                            mx((0.238 + dx, 0.052 + dy, 0.950), s), mx((0.234 + dx * 0.5, 0.042 + dy * 0.5, 0.870), s),
                            mx((0.230 + dx * 0.5, 0.036, 0.845), s)], 0.009, 0.006, 0.003, pic=0.3)
        objet(f, f"Extenseurs_avant_bras_{G}", "extenseurs_avant_bras", f"Muscles extenseurs de l'avant-bras ({nomc})",
              R, cote=G)

    # ================================================================ bassin et membres inférieurs
    for s in (1, -1):
        G, nomc = COTES[s]
        R = f"membre_inf_{G}"

        # --- grand fessier
        f = Forme()
        origines = [(0.050, 0.092, 1.050), (0.070, 0.092, 1.065), (0.040, 0.108, 0.990), (0.032, 0.112, 0.950),
                    (0.024, 0.110, 0.910), (0.014, 0.104, 0.875)]
        for i, o in enumerate(origines):
            o = mx(o, s)
            ins = mx((0.142, 0.024, 0.845), s)
            mil = P(s * (abs(o.x) * 0.35 + 0.105 * 0.65), 0.084 + 0.020 * math.sin(math.pi * i / 5),
                    o.z * 0.5 + 0.895 * 0.5)
            tube_muscle(f, [o, mil, ins], 0.021, 0.012, 0.009, pic=0.45)
        objet(f, f"Grand_fessier_{G}", "grand_fessier", f"Grand fessier {nomc}", "bassin", cote=G, voxel=0.0032)

        # --- moyen fessier
        f = Forme()
        for o in ((0.090, 0.078, 1.072), (0.122, 0.048, 1.094), (0.140, 0.000, 1.080), (0.132, -0.035, 1.050)):
            o = mx(o, s)
            ins = mx((0.150, 0.006, 0.930), s)
            mil = o.lerp(ins, 0.5) + V((s * 0.016, 0.004, 0))
            tube_muscle(f, [o, mil, ins], 0.016, 0.010, 0.008, pic=0.4)
        objet(f, f"Moyen_fessier_{G}", "moyen_fessier", f"Moyen fessier {nomc}", "bassin", type_="profond", cote=G)

        # --- quadriceps fémoral
        quad = [
            ("Droit_femoral", "Quadriceps · droit fémoral",
             [(0.112, -0.050, 0.985), (0.112, -0.060, 0.900), (0.104, -0.064, 0.780), (0.094, -0.054, 0.640),
              (0.088, -0.044, 0.565)], 0.022, "superficiel"),
            ("Vaste_lateral", "Quadriceps · vaste latéral",
             [(0.140, 0.004, 0.880), (0.150, -0.016, 0.800), (0.140, -0.030, 0.700), (0.122, -0.036, 0.610),
              (0.104, -0.040, 0.560)], 0.025, "superficiel"),
            ("Vaste_medial", "Quadriceps · vaste médial",
             [(0.104, -0.016, 0.850), (0.086, -0.036, 0.740), (0.070, -0.040, 0.640), (0.064, -0.036, 0.585),
              (0.074, -0.040, 0.555)], 0.021, "superficiel"),
        ]
        for nom_o, nom, chemin, rv, ty in quad:
            f = Forme()
            tube_muscle(f, [mx(p, s) for p in chemin], rv, 0.008, 0.006, pic=0.55 if "medial" not in nom_o else 0.75)
            objet(f, f"{nom_o}_{G}", "quadriceps", f"{nom} ({nomc})", R, type_=ty, cote=G)

        f = Forme()     # tendon quadricipital et ligament patellaire
        tube_muscle(f, [mx((0.090, -0.044, 0.570), s), mx((0.088, -0.040, 0.528), s), mx((0.088, -0.030, 0.490), s),
                        mx((0.088, -0.026, 0.444), s)], 0.008, 0.008, 0.005, aplati=0.45, haut=(0, 1, 0), pic=0.3)
        objet(f, f"Tendon_patellaire_{G}", "ligament_patellaire", f"Tendon quadricipital et ligament patellaire ({nomc})",
              R, mat=m_t, voxel=0.0018, marge=0.0012)

        # --- sartorius
        f = Forme()
        tube_muscle(f, [mx((0.126, -0.060, 1.036), s), mx((0.110, -0.078, 0.930), s), mx((0.080, -0.070, 0.790), s),
                        mx((0.060, -0.040, 0.650), s), mx((0.054, -0.010, 0.540), s), mx((0.064, -0.016, 0.450), s)],
                    0.010, 0.005, 0.004, aplati=0.5, pic=0.4)
        objet(f, f"Sartorius_{G}", "sartorius", f"Sartorius (couturier) {nomc}", R, cote=G)

        # --- adducteurs
        f = Forme()
        for chemin, rv in (([(0.028, -0.056, 0.868), (0.058, -0.030, 0.790), (0.086, -0.004, 0.700)], 0.022),
                           ([(0.032, -0.040, 0.848), (0.054, -0.008, 0.740), (0.066, 0.000, 0.620), (0.070, 0.000, 0.565)],
                            0.024),
                           ([(0.022, -0.060, 0.846), (0.038, -0.020, 0.700), (0.050, 0.004, 0.560), (0.062, 0.006, 0.470)],
                            0.011)):
            tube_muscle(f, [mx(p, s) for p in chemin], rv, 0.010, 0.006, pic=0.4)
        objet(f, f"Adducteurs_{G}", "adducteurs", f"Muscles adducteurs de la cuisse ({nomc})", R, cote=G)

        # --- ischio-jambiers
        f = Forme()
        tube_muscle(f, [mx((0.074, 0.030, 0.836), s), mx((0.096, 0.052, 0.720), s), mx((0.112, 0.048, 0.590), s),
                        mx((0.116, 0.030, 0.470), s)], 0.020, 0.008, 0.005, pic=0.45)
        objet(f, f"Biceps_femoral_{G}", "ischio_jambiers", f"Ischio-jambiers · biceps fémoral ({nomc})", R, cote=G)
        f = Forme()
        tube_muscle(f, [mx((0.068, 0.034, 0.832), s), mx((0.074, 0.056, 0.700), s), mx((0.068, 0.050, 0.570), s),
                        mx((0.062, 0.022, 0.462), s)], 0.021, 0.008, 0.005, pic=0.5)
        objet(f, f"Semi_tendineux_{G}", "ischio_jambiers", f"Ischio-jambiers · semi-tendineux et semi-membraneux ({nomc})",
              R, cote=G)

        # --- triceps sural : gastrocnémien, soléaire, tendon calcanéen
        f = Forme()
        for x0 in (0.068, 0.108):
            tube_muscle(f, [mx((x0, 0.034, 0.520), s), mx((x0 * 0.6 + 0.085 * 0.4, 0.060, 0.420), s),
                            mx((0.085, 0.058, 0.330), s), mx((0.085, 0.052, 0.255), s)], 0.025, 0.009, 0.006, pic=0.35)
        objet(f, f"Gastrocnemien_{G}", "gastrocnemien", f"Gastrocnémien (jumeaux) {nomc}", R, cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.108, 0.030, 0.430), s), mx((0.094, 0.044, 0.340), s), mx((0.086, 0.046, 0.220), s),
                        mx((0.085, 0.048, 0.150), s)], 0.024, 0.010, 0.007, aplati=0.65, haut=(1, 0, 0), pic=0.45)
        objet(f, f"Soleaire_{G}", "soleaire", f"Soléaire {nomc}", R, type_="profond", cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.085, 0.050, 0.260), s), mx((0.085, 0.050, 0.150), s), mx((0.085, 0.055, 0.080), s),
                        mx((0.085, 0.064, 0.036), s)], 0.0055, 0.007, 0.006, aplati=0.55, haut=(1, 0, 0))
        objet(f, f"Tendon_calcaneen_{G}", "tendon_calcaneen", f"Tendon calcanéen (d'Achille) {nomc}", R, mat=m_t,
              voxel=0.0018, marge=0.0012)

        # --- loge antérieure et latérale de la jambe
        f = Forme()
        tube_muscle(f, [mx((0.100, -0.010, 0.440), s), mx((0.100, -0.020, 0.330), s), mx((0.090, -0.022, 0.180), s),
                        mx((0.075, -0.024, 0.090), s), mx((0.064, -0.040, 0.050), s), mx((0.064, -0.050, 0.036), s)],
                    0.015, 0.007, 0.003, pic=0.3)
        objet(f, f"Tibial_anterieur_{G}", "tibial_anterieur", f"Tibial antérieur {nomc}", R, cote=G)

        f = Forme()
        tube_muscle(f, [mx((0.120, 0.014, 0.430), s), mx((0.126, 0.012, 0.320), s), mx((0.122, 0.018, 0.190), s),
                        mx((0.116, 0.024, 0.100), s), mx((0.114, 0.016, 0.050), s)], 0.013, 0.006, 0.003, pic=0.3)
        objet(f, f"Long_fibulaire_{G}", "long_fibulaire", f"Long fibulaire {nomc}", R, cote=G)
    return coll
