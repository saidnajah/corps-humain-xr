"""Organes : appareils respiratoire, digestif et urinaire, glandes thyroïde et surrénales.

Les organes sont placés dans les cavités définies par le squelette (cage thoracique, colonne,
bassin) et autour des vaisseaux du système sanguin (cœur, aorte, veine cave, vaisseaux rénaux).
Les poumons sont construits tranche par tranche à l'intérieur de la cage, en évitant le cœur,
les gros vaisseaux et la colonne, et reposent sur les coupoles du diaphragme.

Propriétés exportées (extras glTF) : systeme = "organes", id, nom, region, cote,
type ("respiratoire", "digestif", "urinaire" ou "endocrine").
"""
import math

import bmesh
import bpy
from mathutils import Euler

from commun import ALLEGEMENT, V, Forme, appliquer_allegement, catmull, collection, coupeur_sphere, decouper, deformer, finaliser, materiau, supprimer, vide
from squelette import COTES, cote_param, mx, y_colonne

META = {
    "id": "organes",
    "nom": "Organes",
    "fichier": "organes.glb",
}


def P(x, y, z):
    return V((x, y, z))


# ------------------------------------------------------------------ repères anatomiques
COTES_P = [cote_param(i) for i in range(1, 13)]          # (zt, ys, a, b, cy)
STERNUM = [(1.40, -0.036), (1.30, -0.077), (1.23, -0.107)]  # face postérieure du sternum (z, y)


def cage(z):
    """Ellipse intérieure de la cage thoracique à la hauteur z : (a, b, cy)."""
    z = min(max(z, COTES_P[10][0]), COTES_P[0][0])
    for (z0, _, a0, b0, c0), (z1, _, a1, b1, c1) in zip(COTES_P[:-1], COTES_P[1:]):
        if z1 <= z <= z0:
            t = (z0 - z) / (z0 - z1)
            return a0 + (a1 - a0) * t, b0 + (b1 - b0) * t, c0 + (c1 - c0) * t
    return COTES_P[0][2:5]


def y_sternum(z):
    if z >= STERNUM[0][0]:
        return STERNUM[0][1]
    for (z0, y0), (z1, y1) in zip(STERNUM[:-1], STERNUM[1:]):
        if z1 <= z <= z0:
            return y0 + (y1 - y0) * (z0 - z) / (z0 - z1)
    return STERNUM[-1][1]


def diaphragme(x, y):
    """Hauteur de la face supérieure du diaphragme (coupole droite plus haute, sous le foie)."""
    haut = 1.250 if x < 0 else 1.236
    rx = (abs(x) - 0.050) / 0.085
    ry = (y + 0.005) / 0.085
    z = haut - 0.050 * (rx * rx + ry * ry) - 0.020 * max(0.0, y) / 0.09
    return max(z, 1.168)


# zones à éviter par les poumons (cœur et gros vaisseaux du système sanguin, colonne, trachée, œsophage)
def _seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length


def _capsules():
    caps = []

    def chaine(pts, r):
        pts = [V(q) for q in pts]
        for a, b in zip(pts[:-1], pts[1:]):
            caps.append((a, b, r))

    yc = lambda z, d: y_colonne(z) - d
    chaine([P(0.004, -0.045, 1.300), P(0.002, -0.042, 1.345), P(0.004, -0.022, 1.386), P(0.016, 0.000, 1.390),
            P(0.022, 0.018, 1.370)] + [P(0.022, yc(z, 0.034), z) for z in (1.345, 1.30, 1.25, 1.20)], 0.0145)   # aorte
    chaine([P(-0.031, -0.034, 1.300), P(-0.031, -0.032, 1.396)], 0.0105)                                       # VCS
    chaine([P(-0.031, -0.032, 1.396), P(0.022, -0.029, 1.418), P(0.042, -0.026, 1.434)], 0.008)                # TVBC
    chaine([P(-0.031, -0.032, 1.396), P(-0.042, -0.026, 1.434)], 0.008)
    chaine([P(-0.002, -0.022, 1.392), P(-0.018, -0.019, 1.422)], 0.0075)                                       # TABC
    chaine([P(0.010, -0.066, 1.288), P(0.028, -0.058, 1.322), P(0.026, -0.038, 1.348)], 0.012)                # tronc pulmonaire
    chaine([P(-0.026, -0.034, 1.240), P(-0.024, -0.020, 1.205)], 0.0115)                                       # VCI
    chaine([P(0, y_colonne(z), z) for z in (1.46, 1.40, 1.34, 1.28, 1.22, 1.16)], 0.031)                       # corps vertébraux
    chaine([P(-0.006, y_colonne(z) - 0.040, z) for z in (1.46, 1.40, 1.365)], 0.011)                           # trachée
    chaine([P(-0.003, y_colonne(z) - 0.026, z) for z in (1.46, 1.38, 1.30, 1.24)], 0.010)                      # œsophage
    return caps


ELLIPSOIDES_COEUR = [  # (centre, rayons) ; ventricules : ellipsoïde allongé traité à part
    (P(0.004, -0.060, 1.256), (0.031, 0.021, 0.034)),
    (P(-0.032, -0.036, 1.281), (0.026, 0.024, 0.030)),
    (P(0.012, -0.010, 1.290), (0.030, 0.020, 0.020)),
]
VENTR = (P(0.000, -0.030, 1.297), P(0.060, -0.066, 1.208), 0.041)


def interdit(p, caps, marge=0.007):
    for a, b, r in caps:
        if _seg_dist(p, a, b) < r + marge:
            return True
    for c, r in ELLIPSOIDES_COEUR:
        d = p - c
        if (d.x / (r[0] + marge)) ** 2 + (d.y / (r[1] + marge)) ** 2 + (d.z / (r[2] + marge)) ** 2 < 1:
            return True
    p0, p1, rt = VENTR
    ax = p1 - p0
    L = ax.length / 2
    u = ax.normalized()
    d = p - (p0 + p1) / 2
    t = d.dot(u)
    rad = (d - u * t).length
    return (t / (L + marge)) ** 2 + (rad / (rt + marge)) ** 2 < 1


def limites_poumon(z):
    """Contour disponible pour un poumon à la hauteur z : (cy, bi, y_av, y_ar, a_eff)."""
    a, b, cy = cage(max(z, 1.215))
    # les côtes descendent vers l'avant : sur les côtés et en avant, la cage est celle de côtes plus hautes
    marge = 0.017 + 0.012 * max(0.0, (z - 1.38) / 0.05)
    ai, bi = a - marge, b - marge
    ai_lat = min(ai, cage(max(z + 0.045, 1.215))[0] - marge)
    ai_av = min(ai_lat, cage(max(z + 0.080, 1.215))[0] - marge)

    def a_eff(y):
        t = (cy + 0.5 * bi - y) / (1.5 * bi)          # 0 en arrière, 1 en avant
        if t <= 0:
            return ai
        if t <= 0.333:
            return ai + (ai_lat - ai) * t / 0.333
        return ai_lat + (ai_av - ai_lat) * min(1.0, (t - 0.333) / 0.667)

    y_av = max(cy - bi + 0.008, y_sternum(z) + 0.010)
    y_ar = cy + bi - 0.006
    return cy, bi, y_av, y_ar, a_eff


def dedans_poumon(s, caps):
    """Test d'appartenance à l'espace disponible pour le poumon du côté s."""
    apex = P(s * 0.040, 0.020, 1.462)

    def f(p):
        x, y, z = s * p.x, p.y, p.z
        if x < 0.018:
            return False
        if z > apex.z - 9.0 * ((x - 0.040) ** 2 + (y - 0.020) ** 2) or z < diaphragme(s * x, y):
            return False
        cy, bi, y_av, y_ar, a_eff = limites_poumon(z)
        if not y_av <= y <= y_ar:
            return False
        t = (y - cy) / bi
        if x > a_eff(y) * math.sqrt(max(0.0, 1 - t * t)):
            return False
        if x < 0.040 and y > y_colonne(z) - 0.005:
            return False
        return not interdit(p, caps)
    return f


def lisser(ob, iterations, facteur=0.5, laplacien=False):
    if laplacien:
        sm = ob.modifiers.new("Lissage", "LAPLACIANSMOOTH")
        sm.iterations = iterations
        sm.lambda_factor = facteur
        sm.use_volume_preserve = True
    else:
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


def garder_plus_grand(ob):
    """Supprime les petits fragments isolés laissés par le remaillage."""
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
    parties.sort(key=len, reverse=True)
    for partie in parties[1:]:
        bmesh.ops.delete(bm, geom=list(partie), context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()


# ------------------------------------------------------------------ construction
def construire(parent_coll):
    coll = collection("Organes", parent_coll)
    M = {
        "poumon_sup": materiau("Poumon lobe supérieur", (0.86, 0.56, 0.58), rugosite=0.7),
        "poumon_moy": materiau("Poumon lobe moyen", (0.80, 0.48, 0.55), rugosite=0.7),
        "poumon_inf": materiau("Poumon lobe inférieur", (0.76, 0.44, 0.48), rugosite=0.7),
        "trachee": materiau("Trachée", (0.82, 0.78, 0.70), rugosite=0.5),
        "thyroide": materiau("Thyroïde", (0.62, 0.22, 0.24), rugosite=0.5),
        "oesophage": materiau("Œsophage", (0.78, 0.42, 0.38), rugosite=0.5),
        "foie": materiau("Foie", (0.42, 0.13, 0.10), rugosite=0.45),
        "vesicule": materiau("Vésicule biliaire", (0.28, 0.52, 0.22), rugosite=0.4),
        "estomac": materiau("Estomac", (0.86, 0.52, 0.46), rugosite=0.5),
        "rate": materiau("Rate", (0.42, 0.16, 0.30), rugosite=0.5),
        "pancreas": materiau("Pancréas", (0.90, 0.72, 0.46), rugosite=0.6),
        "grele": materiau("Intestin grêle", (0.90, 0.62, 0.54), rugosite=0.5),
        "colon": materiau("Gros intestin", (0.72, 0.52, 0.36), rugosite=0.55),
        "rein": materiau("Rein", (0.52, 0.18, 0.13), rugosite=0.45),
        "surrenale": materiau("Glande surrénale", (0.86, 0.64, 0.18), rugosite=0.5),
        "uretere": materiau("Uretère", (0.86, 0.76, 0.52), rugosite=0.5),
        "vessie": materiau("Vessie", (0.86, 0.68, 0.42), rugosite=0.5),
    }

    racine = vide("Organes", coll, props={"systeme": "organes"})
    reg = {cle: vide(f"Organes_{cle}", coll, racine, {"region": cle}) for cle in ("thorax", "abdomen", "bassin")}

    def props(ident, nom, region, type_, cote=""):
        return {"systeme": "organes", "id": ident, "nom": nom, "region": region, "type": type_, "cote": cote}

    def objet(forme, nom_obj, ident, nom, region, type_, mat, cote="", **kw):
        kw.setdefault("voxel", 0.003)
        kw.setdefault("lissage", 8)
        return finaliser(forme, nom_obj, coll, reg[region], M[mat],
                         props=props(ident, nom, region, type_, cote), **kw)

    def dans_cage(marge=0.014, z_min=1.13):
        """Ramène un point à l'intérieur de la cage et sous le diaphragme."""
        def f(p):
            q = p.copy()
            zd = diaphragme(q.x, q.y) - 0.004
            if q.z > zd:
                q.z = zd
            if q.z > z_min:
                a, b, cy = cage(max(q.z, 1.215))
                a, b = a - marge, b - marge
                e = math.sqrt((q.x / a) ** 2 + ((q.y - cy) / b) ** 2)
                if e > 1:
                    q.x /= e
                    q.y = cy + (q.y - cy) / e
            return q
        return f

    caps = _capsules()

    # ============================================================ appareil respiratoire
    ytr = lambda z: y_colonne(z) - 0.040
    trach = [P(0.0, ytr(1.505), 1.505), P(-0.002, ytr(1.47), 1.470), P(-0.005, ytr(1.43), 1.430),
             P(-0.006, ytr(1.395), 1.395), P(-0.006, ytr(1.365), 1.365)]
    bif = trach[-1]
    f = Forme()
    f.tube(trach, 0.0085, n=14)
    bd = [bif, P(-0.030, bif.y + 0.004, 1.352), P(-0.052, bif.y + 0.008, 1.336)]
    bg = [bif, P(0.022, bif.y + 0.006, 1.352), P(0.040, bif.y + 0.010, 1.342), P(0.056, bif.y + 0.012, 1.330)]
    f.tube(bd, [0.0068, 0.0062, 0.0058], n=12)
    f.tube(bg, [0.0062, 0.0056, 0.0054, 0.0052], n=12)
    # bronches lobaires (visibles en rendant les poumons transparents)
    for depart, fins in ((bd[-1], [(-0.080, 0.000, 1.380), (-0.088, -0.030, 1.305), (-0.085, 0.030, 1.260)]),
                         (bg[-1], [(0.082, 0.000, 1.385), (0.090, 0.030, 1.262)])):
        for fin in fins:
            fin = depart.lerp(V(fin), 0.75)
            mil = (depart + fin) / 2 + V((0, 0, 0.004))
            f.tube([depart, mil, fin], [0.0042, 0.0034, 0.0022], n=8)
    objet(f, "Trachee_bronches", "trachee", "Trachée et bronches", "thorax", "respiratoire", "trachee",
          voxel=None)

    # larynx (cartilages thyroïde et cricoïde)
    f = Forme()
    yl = ytr(1.520)
    for s in (1, -1):    # lames du cartilage thyroïde, en proue vers l'avant (pomme d'Adam)
        f.ellipsoide(P(s * 0.0085, yl - 0.004, 1.523), (0.0035, 0.013, 0.013), rot=Euler((0, 0, -s * 0.55)).to_matrix())
    f.ellipsoide(P(0.0, yl + 0.002, 1.518), (0.010, 0.009, 0.014))                # vestibule
    f.tube([P(0.0, ytr(1.500), 1.500), P(0.0, ytr(1.508), 1.508)], 0.0100, n=14)  # cartilage cricoïde
    objet(f, "Larynx", "larynx", "Larynx", "thorax", "respiratoire", "trachee", voxel=0.0018, lissage=6)

    # thyroïde
    f = Forme()
    for s in (1, -1):
        f.ellipsoide(P(s * 0.014, ytr(1.482) - 0.004, 1.484), (0.0065, 0.008, 0.017))
    f.ellipsoide(P(0.0, ytr(1.478) - 0.010, 1.476), (0.012, 0.0045, 0.005))
    objet(f, "Thyroide", "thyroide", "Glande thyroïde", "thorax", "endocrine", "thyroide", voxel=0.0016, lissage=6)

    # poumons
    for s in (1, -1):
        G, nomc = COTES[s]
        f = Forme()
        lo, hi = (0.0, 0.16) if s == 1 else (-0.16, 0.0)
        f.voxels(dedans_poumon(s, caps), (lo, -0.12, 1.14), (hi, 0.12, 1.47), 0.004)
        pou = finaliser(f, f"_Poumon_{G}", coll, None, M["poumon_sup"], voxel=0.003, lissage=0,
                        ratio=1.0 / ALLEGEMENT)
        lisser(pou, 45, 1.0)
        garder_plus_grand(pou)

        def oblique(p):
            return p.z < 1.300 + 1.15 * (p.y - 0.000)

        if s == -1:
            classes = [
                (f"Poumon_D_lobe_inferieur", oblique, M["poumon_inf"], props("poumon_droit", "Poumon droit · lobe inférieur", "thorax", "respiratoire", "D")),
                (f"Poumon_D_lobe_moyen", lambda p: p.z < 1.318, M["poumon_moy"], props("poumon_droit", "Poumon droit · lobe moyen", "thorax", "respiratoire", "D")),
                (f"Poumon_D_lobe_superieur", lambda p: True, M["poumon_sup"], props("poumon_droit", "Poumon droit · lobe supérieur", "thorax", "respiratoire", "D")),
            ]
        else:
            classes = [
                (f"Poumon_G_lobe_inferieur", oblique, M["poumon_inf"], props("poumon_gauche", "Poumon gauche · lobe inférieur", "thorax", "respiratoire", "G")),
                (f"Poumon_G_lobe_superieur", lambda p: True, M["poumon_sup"], props("poumon_gauche", "Poumon gauche · lobe supérieur", "thorax", "respiratoire", "G")),
            ]
        for lobe in decouper(pou, classes, coll, reg["thorax"]):
            appliquer_allegement(lobe, 0.22)

    # ============================================================ appareil digestif
    yo = lambda z, d=0.026: y_colonne(z) - d
    oeso = [P(0.0, yo(1.50), 1.50), P(-0.002, yo(1.44), 1.44), P(-0.004, yo(1.38), 1.38), P(-0.004, yo(1.30), 1.30),
            P(-0.002, yo(1.25), 1.25), P(0.006, 0.020, 1.222), P(0.018, 0.006, 1.203), P(0.030, -0.004, 1.192)]
    f = Forme()
    f.tube(oeso, [(0.0075, 0.0055)] * 5 + [(0.0075, 0.0075), (0.0085, 0.0085), (0.010, 0.010)], haut=(1, 0, 0), n=12)
    objet(f, "Oesophage", "oesophage", "Œsophage", "thorax", "digestif", "oesophage", voxel=None)

    # foie
    f = Forme()
    f.ellipsoide(P(-0.055, -0.005, 1.190), (0.080, 0.070, 0.055))                 # lobe droit
    f.ellipsoide(P(-0.080, 0.010, 1.180), (0.050, 0.060, 0.055))
    f.ellipsoide(P(0.000, -0.045, 1.200), (0.050, 0.035, 0.028))                 # lobe gauche
    f.ellipsoide(P(0.040, -0.050, 1.205), (0.030, 0.025, 0.014))
    foie = objet(f, "Foie", "foie", "Foie", "abdomen", "digestif", "foie", voxel=0.0035, lissage=10)

    def sous_le_coeur(q):
        for _ in range(25):
            if not interdit(q, [], marge=0.004):
                break
            q.z -= 0.003
        return q

    def face_inferieure(p):           # face viscérale : le lobe gauche est plus mince et plus haut
        q = dans_cage(z_min=1.10)(p)
        if abs(q.x) < 0.045:
            q.y = min(q.y, y_colonne(q.z) - 0.034)
        z_bas = 1.118 + 0.45 * max(0.0, q.x + 0.02)
        if q.z < z_bas:
            q.z = z_bas
        return sous_le_coeur(q)
    deformer(foie, face_inferieure)

    # vésicule biliaire
    f = Forme()
    f.ellipsoide_axe(P(-0.052, -0.040, 1.150), P(-0.070, -0.080, 1.118), 0.0115)
    objet(f, "Vesicule_biliaire", "vesicule_biliaire", "Vésicule biliaire", "abdomen", "digestif", "vesicule",
          voxel=0.002)

    # estomac
    f = Forme()
    chemin = [P(0.030, -0.004, 1.192), P(0.050, 0.004, 1.204), P(0.072, -0.008, 1.192), P(0.082, -0.030, 1.165),
              P(0.076, -0.055, 1.132), P(0.052, -0.072, 1.108), P(0.020, -0.072, 1.100), P(-0.004, -0.062, 1.108),
              P(-0.016, -0.054, 1.116)]
    f.tube(chemin, [0.010, 0.026, 0.033, 0.035, 0.032, 0.026, 0.020, 0.014, 0.010], n=16)
    f.ellipsoide(P(0.060, 0.004, 1.210), (0.026, 0.024, 0.024))                    # fundus
    est = objet(f, "Estomac", "estomac", "Estomac", "abdomen", "digestif", "estomac")
    deformer(est, lambda p: sous_le_coeur(dans_cage(marge=0.016)(p)))

    # rate
    f = Forme()
    f.ellipsoide_axe(P(0.098, 0.058, 1.212), P(0.112, 0.010, 1.160), (0.018, 0.026))
    rate = objet(f, "Rate", "rate", "Rate", "abdomen", "digestif", "rate", voxel=0.0025)
    deformer(rate, dans_cage(marge=0.016))

    # pancréas
    f = Forme()
    f.tube([P(-0.034, -0.030, 1.098), P(-0.020, -0.034, 1.115), P(0.004, -0.032, 1.124), P(0.040, -0.014, 1.140),
            P(0.075, 0.016, 1.156), P(0.094, 0.034, 1.166)],
           [(0.016, 0.013), (0.013, 0.012), (0.010, 0.010), (0.010, 0.009), (0.008, 0.008), (0.006, 0.006)],
           haut=(0, 0, 1), n=14)
    objet(f, "Pancreas", "pancreas", "Pancréas", "abdomen", "digestif", "pancreas", voxel=0.0025)

    # duodénum
    duo = [P(-0.016, -0.054, 1.116), P(-0.036, -0.046, 1.120), P(-0.052, -0.036, 1.106), P(-0.056, -0.034, 1.080),
           P(-0.044, -0.036, 1.060), P(-0.012, -0.038, 1.054), P(0.018, -0.040, 1.064), P(0.032, -0.044, 1.086)]
    f = Forme()
    f.tube(duo, 0.011, n=12)
    objet(f, "Duodenum", "duodenum", "Duodénum", "abdomen", "digestif", "grele", voxel=None)

    # intestin grêle : anses en couches successives
    pts = [duo[-1], P(0.040, -0.060, 1.060)]
    niveaux = [1.050, 1.030, 1.010, 0.990, 0.972]
    for i, z in enumerate(niveaux):
        for j, yv in enumerate((-0.072, -0.046) if i % 2 == 0 else (-0.046, -0.072)):
            xs = [0.048 - 0.016 * k for k in range(7)]
            if (i * 2 + j) % 2:
                xs.reverse()
            for k, x in enumerate(xs):
                ph = k * 1.9 + i * 2.3 + j * 1.1
                pts.append(P(x + 0.004 * math.sin(ph * 1.3), yv + 0.010 * math.sin(ph), z + 0.007 * math.cos(ph * 0.8 + j)))
    pts += [P(-0.050, -0.050, 0.978), P(-0.064, -0.040, 0.985)]
    f = Forme()
    f.tube(pts, 0.0105, n=10, densite=5)
    objet(f, "Intestin_grele", "intestin_grele", "Intestin grêle (jéjunum et iléon)", "abdomen", "digestif", "grele",
          voxel=None)

    # gros intestin : cæcum, côlons ascendant, transverse, descendant, sigmoïde (bosselures = haustrations)
    cadre = [P(-0.072, -0.034, 0.962), P(-0.078, -0.028, 1.000), P(-0.084, -0.024, 1.060), P(-0.082, -0.036, 1.102),
             P(-0.050, -0.072, 1.094), P(0.000, -0.086, 1.074), P(0.050, -0.078, 1.090), P(0.084, -0.034, 1.128),
             P(0.092, -0.006, 1.100), P(0.090, -0.004, 1.040), P(0.082, -0.010, 0.992), P(0.060, -0.040, 0.958),
             P(0.030, -0.036, 0.940), P(0.008, 0.006, 0.950), P(0.000, 0.030, 0.952)]
    rs = [0.024, 0.022, 0.021, 0.021, 0.022, 0.022, 0.022, 0.021, 0.019, 0.018, 0.017, 0.015, 0.015, 0.015, 0.016]
    dense, par = catmull(cadre, 10)
    ray = []
    for p_, u in zip(dense, par):
        i = min(int(u), len(rs) - 2)
        r = rs[i] + (rs[i + 1] - rs[i]) * (u - i)
        bosse = 0.13 * max(0.0, math.sin(u * 10 * math.pi / 3)) if u < 11 else 0.0
        ray.append(r * (0.92 + bosse))
    f = Forme()
    f.tube(dense, ray, n=14, densite=1)
    f.tube([P(-0.068, -0.040, 0.950), P(-0.062, -0.044, 0.930), P(-0.054, -0.040, 0.918)], [0.004, 0.0035, 0.003], n=8)  # appendice
    objet(f, "Gros_intestin", "gros_intestin", "Gros intestin (côlon)", "abdomen", "digestif", "colon",
          voxel=0.0028, lissage=4)

    # rectum et canal anal
    f = Forme()
    f.tube([P(0.000, 0.030, 0.952), P(0.000, 0.040, 0.925), P(0.000, 0.050, 0.895), P(0.000, 0.040, 0.868),
            P(0.000, 0.022, 0.850), P(0.000, 0.016, 0.832)], [0.016, 0.018, 0.020, 0.018, 0.010, 0.007], n=14)
    objet(f, "Rectum", "rectum", "Rectum et canal anal", "bassin", "digestif", "colon", voxel=0.0028, lissage=4)

    # ============================================================ appareil urinaire et surrénales
    for s in (1, -1):
        G, nomc = COTES[s]
        nf = nomc.replace("droit", "droite")
        dz = 0.0 if s == 1 else -0.012
        c = P(s * 0.074, 0.036, 1.128 + dz)
        rot = Euler((-0.15, -0.22 * s, 0.35 * s)).to_matrix()
        f = Forme()
        f.ellipsoide(c, (0.026, 0.017, 0.050), rot=rot, seg=24, anneaux=16)
        hile = coupeur_sphere("_hile", c + V((-s * 0.030, -0.006, 0.0)), 0.013, coll)
        objet(f, f"Rein_{G}", "rein", f"Rein {nomc}", "abdomen", "urinaire", "rein", cote=G, voxel=0.0022,
              coupeurs=[hile])
        supprimer([hile])

        f = Forme()
        f.ellipsoide(c + V((-s * 0.012, 0.002, 0.050)), (0.012, 0.006, 0.010), rot=rot)
        f.ellipsoide(c + V((-s * 0.016, 0.000, 0.040)), (0.008, 0.005, 0.012), rot=rot)
        objet(f, f"Glande_surrenale_{G}", "glande_surrenale", f"Glande surrénale {nf}", "abdomen", "endocrine",
              "surrenale", cote=G, voxel=0.0015, lissage=5)

        f = Forme()
        f.tube([c + V((-s * 0.024, -0.008, -0.010)), mx((0.052, 0.020, 1.080 + dz), s), mx((0.046, 0.012, 1.040), s),
                mx((0.044, 0.010, 1.000), s), mx((0.054, 0.020, 0.955), s), mx((0.048, 0.004, 0.905), s),
                mx((0.030, -0.022, 0.880), s), mx((0.018, -0.034, 0.874), s)], 0.0026, n=8)
        objet(f, f"Uretere_{G}", "uretere", f"Uretère {nomc}", "abdomen", "urinaire", "uretere", cote=G, voxel=None)

    f = Forme()
    f.ellipsoide(P(0.0, -0.042, 0.882), (0.032, 0.025, 0.026))
    f.ellipsoide(P(0.0, -0.040, 0.862), (0.012, 0.012, 0.010))                  # col vésical
    objet(f, "Vessie", "vessie", "Vessie", "bassin", "urinaire", "vessie", voxel=0.0025)
    return coll
