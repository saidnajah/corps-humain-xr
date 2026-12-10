"""Système squelettique : construction procédurale d'un squelette adulte (≈ 1,75 m).

Chaque os (ou groupe de petits os) est un objet Blender portant les propriétés
personnalisées exportées dans les `extras` glTF :
    systeme = "squelette", id = clé de fiche (data/squelette.json),
    nom = nom affiché, region, cote ("G", "D" ou "").
"""
import math

from commun import (V, Forme, catmull, collection, coupeur_sphere, finaliser, lerp,
                    materiau, supprimer, vide)

META = {
    "id": "squelette",
    "nom": "Squelette",
    "fichier": "squelette.glb",
}

COTES = {1: ("G", "gauche"), -1: ("D", "droit")}


def mx(p, s):
    """Symétrie gauche / droite : s = +1 (gauche, +X) ou -1 (droite)."""
    return V((p[0] * s, p[1], p[2]))


# ------------------------------------------------------------------ colonne
COURBE_COLONNE = [(1.555, 0.012), (1.46, 0.030), (1.32, 0.062),
                  (1.19, 0.050), (1.09, 0.025), (1.03, 0.035)]
_ech, _ = catmull([(0, y, z) for z, y in COURBE_COLONNE], 24)


def y_colonne(z):
    """Profondeur (Y) de l'axe des corps vertébraux à la hauteur z."""
    pts = _ech
    if z >= pts[0].z:
        return pts[0].y
    if z <= pts[-1].z:
        return pts[-1].y
    for a, b in zip(pts, pts[1:]):
        if a.z >= z >= b.z:
            t = (a.z - z) / max(a.z - b.z, 1e-9)
            return a.y + (b.y - a.y) * t
    return pts[-1].y


def vertebres():
    """Liste des vertèbres : (nom, type, rayon corps, hauteur corps, disque dessous, z)."""
    liste = []
    for i in range(7):
        liste.append((f"C{i + 1}", "C", 0.0085 + 0.0003 * i, 0.009 + 0.0003 * i, 0.004))
    for i in range(12):
        t = i / 11
        liste.append((f"T{i + 1}", "T", 0.0115 + 0.0045 * t, 0.0135 + 0.0055 * t, 0.0042))
    for i in range(5):
        t = i / 4
        liste.append((f"L{i + 1}", "L", 0.0185 + 0.0035 * t, 0.021 + 0.003 * t, 0.008))
    z = [0.0]
    for (_, _, _, h, d), (_, _, _, h2, _) in zip(liste, liste[1:]):
        z.append(z[-1] - (h / 2 + d + h2 / 2))
    haut, bas = 1.545, 1.03
    k = (haut - bas) / -z[-1]
    return [(n, ty, r, h * k, d * k, haut + zz * k) for (n, ty, r, h, d), zz in zip(liste, z)]


VERT = vertebres()
Z_VERT = {v[0]: v[5] for v in VERT}

# ------------------------------------------------------------------ thorax
# demi-largeur (X) et demi-profondeur (Y) de chaque paire de côtes
COTE_A = [0.058, 0.085, 0.104, 0.118, 0.128, 0.135, 0.139, 0.140, 0.137, 0.130, 0.120, 0.106]
COTE_B = [0.060, 0.072, 0.082, 0.090, 0.096, 0.100, 0.103, 0.103, 0.100, 0.095, 0.088, 0.078]
COTE_CHUTE = [0.035, 0.06, 0.08, 0.095, 0.105, 0.115, 0.12, 0.12, 0.115, 0.105, 0.08, 0.06]
Z_STERNUM = [1.398, 1.372, 1.344, 1.318, 1.293, 1.268, 1.247]  # attaches des côtes 1 à 7


def cote_param(i):
    """Paramètres de l'ellipse de la côte i (1..12)."""
    zt = Z_VERT[f"T{i}"]
    ys = y_colonne(zt)
    a, b = COTE_A[i - 1], COTE_B[i - 1]
    cy = ys + 0.04 - b
    return zt, ys, a, b, cy


def y_dos(x, z):
    """Surface postérieure du thorax à (x, z) (pour poser la scapula)."""
    rangs = [cote_param(i) for i in range(1, 13)]
    if z >= rangs[0][0]:
        r0 = r1 = rangs[0]
        t = 0
    elif z <= rangs[-1][0]:
        r0 = r1 = rangs[-1]
        t = 0
    else:
        for r0, r1 in zip(rangs, rangs[1:]):
            if r0[0] >= z >= r1[0]:
                t = (r0[0] - z) / (r0[0] - r1[0])
                break
    a = r0[2] + (r1[2] - r0[2]) * t
    b = r0[3] + (r1[3] - r0[3]) * t
    cy = r0[4] + (r1[4] - r0[4]) * t
    q = min(abs(x) / a, 1.0)
    return cy + b * math.sqrt(1 - q * q) + 0.004


# ------------------------------------------------------------------ construction
def construire(parent_coll):
    coll = collection("Squelette", parent_coll)
    os_ = materiau("Os", (0.56, 0.49, 0.37), rugosite=0.6)
    cart = materiau("Cartilage", (0.40, 0.56, 0.66), rugosite=0.35)
    disque = materiau("Disque", (0.34, 0.46, 0.60), rugosite=0.4)
    dent = materiau("Email dentaire", (0.80, 0.78, 0.70), rugosite=0.25)

    racine = vide("Squelette", coll, props={"systeme": "squelette"})
    reg = {}
    for cle, nom in [("tete", "Tête"), ("colonne", "Colonne vertébrale"),
                     ("thorax", "Cage thoracique"), ("bassin", "Bassin"),
                     ("membre_sup_G", "Membre supérieur gauche"),
                     ("membre_sup_D", "Membre supérieur droit"),
                     ("membre_inf_G", "Membre inférieur gauche"),
                     ("membre_inf_D", "Membre inférieur droit")]:
        reg[cle] = vide(f"Region_{cle}", coll, racine, {"region": cle, "nom": nom})

    def fin(forme, nom_obj, ident, nom, region, cote="", mat=os_, **kw):
        props = {"systeme": "squelette", "id": ident, "nom": nom,
                 "region": region[:-2] if region.endswith(("_G", "_D")) else region,
                 "cote": cote}
        return finaliser(forme, nom_obj, coll, reg[region], mat, props=props, **kw)

    construire_tete(coll, fin, dent)
    construire_colonne(fin, disque)
    construire_thorax(fin, cart)
    construire_bassin(coll, fin)
    for s in (1, -1):
        construire_membre_sup(fin, s)
        construire_membre_inf(fin, s)
    return coll


# ------------------------------------------------------------------ tête
def arcade(y_avant, demi_largeur, y_arriere, n):
    """Points d'une arcade dentaire parabolique (de droite à gauche)."""
    k = (y_arriere - y_avant) / demi_largeur ** 2
    pts = []
    # répartition à abscisse curviligne à peu près régulière
    fin_ = [(-demi_largeur + 2 * demi_largeur * j / 400) for j in range(401)]
    cour = [V((x, y_avant + k * x * x, 0)) for x in fin_]
    long = [0.0]
    for a, b in zip(cour, cour[1:]):
        long.append(long[-1] + (b - a).length)
    for j in range(n):
        cible = long[-1] * (j + 0.5) / n
        for idx, l in enumerate(long):
            if l >= cible:
                pts.append(cour[idx])
                break
    return pts


def construire_tete(coll, fin, mat_dent):
    # --- crâne (neurocrâne + massif facial)
    f = Forme()
    f.ellipsoide((0, 0.016, 1.674), (0.070, 0.090, 0.074), seg=32, anneaux=20)   # voûte
    f.ellipsoide((0, -0.022, 1.664), (0.066, 0.062, 0.058), seg=24, anneaux=14)  # os frontal
    f.ellipsoide((0, 0.025, 1.606), (0.056, 0.056, 0.030))          # base du crâne
    FACE_C, FACE_R = V((0, -0.050, 1.612)), (0.064, 0.040, 0.042)
    f.ellipsoide(FACE_C, FACE_R)                                    # étage moyen (autour des orbites)

    def y_face(x, z):
        q = 1 - (x / FACE_R[0]) ** 2 - ((z - FACE_C.z) / FACE_R[2]) ** 2
        return FACE_C.y - FACE_R[1] * math.sqrt(max(q, 0.0))
    f.ellipsoide((0, -0.063, 1.577), (0.039, 0.030, 0.026))         # maxillaires
    f.tube([(0, -0.087, 1.624), (0, -0.095, 1.606)], [0.005, 0.004])  # os nasaux
    f.tube([(-0.026, -0.045, 1.560), (-0.018, -0.068, 1.559), (0, -0.081, 1.558),
            (0.018, -0.068, 1.559), (0.026, -0.045, 1.560)], (0.006, 0.007), haut=(0, 0, 1))  # arcade alvéolaire
    for s in (1, -1):
        # rebord de l'orbite : anneau fermé autour de l'œil
        co = mx((0.033, -0.083, 1.622), s)
        anneau = []
        for k in range(17):
            t = 2 * math.pi * k / 16
            p = co + V((math.cos(t) * 0.0195, 0, math.sin(t) * 0.0175))
            p.y = y_face(p.x, p.z) + 0.0015
            anneau.append(p)
        f.tube(anneau, (0.0032, 0.0032))
        f.ellipsoide(mx((0.050, -0.068, 1.600), s), (0.013, 0.012, 0.014))   # os zygomatique
        f.tube([mx((0.053, -0.062, 1.600), s), mx((0.064, -0.030, 1.598), s),
                mx((0.064, -0.002, 1.597), s)], (0.0048, 0.0026), haut=(0, 0, 1))  # arcade zygomatique
        f.ellipsoide(mx((0.052, 0.026, 1.588), s), (0.008, 0.009, 0.013))  # processus mastoïde
    f.ellipsoide((0, 0.103, 1.640), (0.016, 0.008, 0.010))          # protubérance occipitale
    coupeurs = [coupeur_sphere("_orbite_G", (0.033, -0.098, 1.622), (0.0168, 0.040, 0.0155), coll),
                coupeur_sphere("_orbite_D", (-0.033, -0.098, 1.622), (0.0168, 0.040, 0.0155), coll),
                coupeur_sphere("_nez", (0, -0.099, 1.589), (0.0095, 0.024, 0.015), coll)]
    fin(f, "Crane", "crane", "Crâne", "tete", voxel=0.0020, coupeurs=coupeurs, ratio=0.4, lissage=10)
    supprimer(coupeurs)

    # --- mandibule
    f = Forme()
    arc = arcade(-0.082, 0.049, -0.004, 13)
    n = len(arc)
    pts = [V((p.x, p.y, 1.524 - 0.004 * (1 - abs(2 * k / (n - 1) - 1)))) for k, p in enumerate(arc)]
    rayons = [(0.0105 + 0.002 * (1 - abs(2 * k / (n - 1) - 1)), 0.0052) for k in range(n)]
    f.tube(pts, rayons, haut=(0, 0, 1))                             # corps
    f.ellipsoide((0, -0.083, 1.512), (0.012, 0.006, 0.008))         # protubérance mentonnière
    for s in (1, -1):
        angle = mx((0.049, -0.003, 1.519), s)
        f.tube([angle, mx((0.053, 0.000, 1.552), s), mx((0.057, 0.004, 1.584), s)],
               [(0.012, 0.0045), (0.011, 0.0042), (0.0065, 0.004)], haut=(0, 1, 0))  # branche montante
        f.tube([mx((0.053, -0.010, 1.552), s), mx((0.051, -0.024, 1.583), s)],
               [(0.006, 0.0035), (0.0035, 0.003)], haut=(0, 1, 0))  # processus coronoïde
        f.ellipsoide(mx((0.058, 0.004, 1.589), s), (0.010, 0.0055, 0.005))  # condyle
    fin(f, "Mandibule", "mandibule", "Mandibule", "tete", voxel=0.0016, ratio=0.5)

    # --- dents (32)
    f = Forme()
    for z, yav in ((1.5505, -0.080), (1.5395, -0.076)):
        for j, p in enumerate(arcade(yav, 0.028, -0.040, 16)):
            rang = min(j, 15 - j)          # 0 = molaire du fond ... 7 = incisive centrale
            if rang >= 6:
                r = (0.0032, 0.0022, 0.0052)
            elif rang == 5:
                r = (0.0030, 0.0030, 0.0058)
            elif rang >= 3:
                r = (0.0034, 0.0036, 0.0048)
            else:
                r = (0.0046, 0.0048, 0.0045)
            f.ellipsoide((p.x, p.y, z), r, seg=10, anneaux=6)
    fin(f, "Dents", "dents", "Dents (32)", "tete", mat=mat_dent, voxel=0.0010, lissage=3, ratio=0.4)


# ------------------------------------------------------------------ colonne
def construire_colonne(fin, mat_disque):
    noms_type = {"C": "cervicale", "T": "thoracique", "L": "lombaire"}
    disques = Forme()
    for k, (nom, ty, r, h, d, z) in enumerate(VERT):
        y = y_colonne(z)
        c = V((0, y, z))
        f = Forme()
        rf = {"C": 0.0095, "T": 0.0075, "L": 0.009}[ty]
        ra = {"C": 0.003, "T": 0.0035, "L": 0.0045}[ty]
        if nom == "C1":   # atlas : un anneau, pas de corps
            f.ellipsoide(c + V((0, -0.002, 0)), (0.006, 0.004, 0.005))
        else:
            f.tube([c - V((0, 0, h / 2)), c + V((0, 0, h / 2))],
                   (r * 1.15, r * 0.85), haut=(1, 0, 0), densite=3)
        if nom == "C2":   # dent de l'axis
            f.tube([c + V((0, 0, h / 2)), c + V((0, 0, h / 2 + 0.012))], [0.004, 0.003])
        F = c + V((0, r * 0.85 + rf * 0.8, 0))   # centre du foramen vertébral
        arc = []
        for th in range(-60, 241, 20):
            t = math.radians(th)
            arc.append(F + V((math.cos(t) * (rf + ra * 0.5), math.sin(t) * (rf + ra * 0.5), 0)))
        f.tube(arc, (ra * 1.3, ra), haut=(0, 0, 1))
        dos = F + V((0, rf + ra * 0.5, 0))
        if ty == "C":
            L = 0.026 if nom == "C7" else 0.014
            f.tube([dos, dos + V((0, L, -L * 0.35))], [(ra * 1.2, ra), (ra * 0.9, ra * 0.8)], haut=(0, 0, 1))
        elif ty == "T":
            L = 0.03
            f.tube([dos, dos + V((0, L * 0.65, -L * 0.75))], [(ra * 1.1, ra), (ra * 0.8, ra * 0.7)], haut=(1, 0, 0))
        else:
            L = 0.026
            f.tube([dos, dos + V((0, L, -0.004))], [(0.008, 0.003), (0.009, 0.0035)], haut=(0, 0, 1))
        Lt = {"C": 0.012, "T": 0.021, "L": 0.028}[ty]
        for s in (1, -1):
            pied = F + V((s * rf * 0.9, -rf * 0.2, 0))
            bout = pied + V((s * Lt, {"C": 0.0, "T": 0.012, "L": 0.004}[ty], 0))
            f.tube([pied, bout], [(ra, ra), (ra * 0.8, ra * 0.8)], haut=(0, 0, 1))
        voxel = {"C": 0.0016, "T": 0.0018, "L": 0.0022}[ty]
        nom_long = f"Vertèbre {noms_type[ty]} {nom}"
        if nom == "C1":
            nom_long += " (atlas)"
        elif nom == "C2":
            nom_long += " (axis)"
        fin(f, f"Vertebre_{nom}", f"vertebre_{noms_type[ty]}", nom_long, "colonne", voxel=voxel, ratio=0.5)
        # disque intervertébral sous la vertèbre (pas entre C1 et C2)
        if nom != "C1":
            zb = z - h / 2
            zs = (VERT[k + 1][5] + VERT[k + 1][3] / 2) if k + 1 < len(VERT) else 1.012
            if zb - zs > 0.001:
                yb = y_colonne((zb + zs) / 2)
                disques.tube([V((0, yb, zs)), V((0, yb, zb))], (r * 1.1, r * 0.82), haut=(1, 0, 0), densite=2)
    fin(disques, "Disques_intervertebraux", "disques", "Disques intervertébraux", "colonne",
        mat=mat_disque, voxel=0.0022, lissage=3, ratio=0.4)

    # --- sacrum
    f = Forme()
    centres, _ = catmull([(0, 0.042, 0.998), (0, 0.058, 0.965), (0, 0.075, 0.935), (0, 0.088, 0.905)], 1)
    f.tube(centres + [V((0, 0.092, 0.893))], [(0.046, 0.012), (0.040, 0.011), (0.030, 0.010),
                                               (0.020, 0.009), (0.012, 0.007)], haut=(1, 0, 0))
    for s in (1, -1):
        f.ellipsoide(mx((0.038, 0.052, 0.990), s), (0.024, 0.018, 0.022))   # ailerons
    f.tube([(0, 0.060, 0.99), (0, 0.078, 0.95), (0, 0.095, 0.91)], (0.003, 0.004), haut=(1, 0, 0))
    fin(f, "Sacrum", "sacrum", "Sacrum", "bassin", voxel=0.0022, ratio=0.5)

    # --- coccyx
    f = Forme()
    for c, r in [((0, 0.093, 0.882), 0.0065), ((0, 0.092, 0.872), 0.0055),
                 ((0, 0.089, 0.863), 0.0045), ((0, 0.085, 0.856), 0.0035)]:
        f.ellipsoide(c, (r * 1.3, r, r))
    fin(f, "Coccyx", "coccyx", "Coccyx", "bassin", voxel=0.0012, ratio=0.5)


# ------------------------------------------------------------------ thorax
def construire_thorax(fin, mat_cart):
    cartilages = Forme()
    attaches = {}
    pts_cart = {}
    y_sternum = []
    for i in range(1, 13):
        zt, ys, a, b, cy = cote_param(i)
        phi0 = math.asin(min(0.05 / a, 0.95))
        phi_fin = {11: 0.55 * math.pi, 12: 0.42 * math.pi}.get(i, 0.80 * math.pi if i <= 7 else 0.78 * math.pi)
        if i <= 7:
            ya = cy - b * math.sqrt(1 - (0.022 / a) ** 2)
            y_sternum.append((Z_STERNUM[i - 1], ya))
        for s in (1, -1):
            pts = [V((s * 0.017, ys + 0.006, zt + 0.003)), V((s * 0.034, ys + 0.024, zt + 0.002))]
            n = 14
            for k in range(n + 1):
                phi = phi0 + (phi_fin - phi0) * k / n
                f_ = (k / n) ** 1.4
                pts.append(V((s * a * math.sin(phi), cy + b * math.cos(phi), zt - COTE_CHUTE[i - 1] * f_)))
            f = Forme()
            rayons = [(0.0045, 0.004)] + [(0.0065, 0.0035)] * (len(pts) - 2) + [(0.0068, 0.0032)]
            f.tube(pts, rayons, haut=(0, 0, 1), densite=4)
            G, nomc = COTES[s]
            sorte = "vraie côte" if i <= 7 else ("fausse côte" if i <= 10 else "côte flottante")
            fin(f, f"Cote_{i}_{G}", "cote", f"Côte {i} {nomc.replace('droit', 'droite')} ({sorte})",
                "thorax", G, voxel=0.0018, ratio=0.5)
            bout = pts[-1]
            if i <= 7:
                cible = V((s * 0.022, y_sternum[i - 1][1], Z_STERNUM[i - 1]))
                chemin = [bout, lerp(bout, cible, 0.5) + V((0, -0.006, 0.004 * (i - 3))), cible]
                cartilages.tube(chemin, (0.0055, 0.0035), haut=(0, 0, 1), densite=6)
                pts_cart[(i, s)] = chemin
            elif i <= 10:
                ch = pts_cart[(i - 1, s)]
                cible = lerp(ch[0], ch[1], 0.6) + V((0, 0, -0.004))
                chemin = [bout, lerp(bout, cible, 0.5) + V((0, -0.004, 0)), cible]
                cartilages.tube(chemin, (0.005, 0.0035), haut=(0, 0, 1), densite=6)
                pts_cart[(i, s)] = chemin
            else:
                cartilages.ellipsoide(bout + (bout - pts[-2]).normalized() * 0.0015, (0.006, 0.0045, 0.006))
    fin(cartilages, "Cartilages_costaux", "cartilages_costaux", "Cartilages costaux", "thorax",
        mat=mat_cart, voxel=0.0016, ratio=0.5)

    # --- sternum (manubrium, corps, processus xiphoïde)
    attaches = y_sternum
    pente = (attaches[-1][1] - attaches[0][1]) / (attaches[-1][0] - attaches[0][0])

    def ys(z):
        return attaches[0][1] + (z - attaches[0][0]) * pente - 0.003

    zs = [1.410, 1.385, 1.360, 1.345, 1.300, 1.255, 1.235, 1.212]
    larg = [0.026, 0.030, 0.022, 0.014, 0.017, 0.018, 0.010, 0.006]
    f = Forme()
    f.tube([V((0, ys(z), z)) for z in zs], [(l, 0.0055) for l in larg], haut=(1, 0, 0), densite=4)
    fin(f, "Sternum", "sternum", "Sternum", "thorax", voxel=0.0018, ratio=0.5)


# ------------------------------------------------------------------ bassin
def construire_bassin(coll, fin):
    for s in (1, -1):
        G, nomc = COTES[s]
        f = Forme()
        crete = [(0.045, 0.075, 1.035), (0.085, 0.078, 1.075), (0.125, 0.038, 1.097),
                 (0.140, -0.015, 1.082), (0.125, -0.055, 1.040)]
        base = [(0.046, 0.058, 0.972), (0.066, 0.044, 0.953), (0.085, 0.015, 0.946),
                (0.100, -0.020, 0.953), (0.110, -0.048, 0.982)]
        C, _ = catmull([mx(p, s) for p in crete], 3)
        B, _ = catmull([mx(p, s) for p in base], 3)
        grille = []
        nu, nv = len(C), 7
        for i in range(nu):
            u = i / (nu - 1)
            ligne = []
            for j in range(nv):
                v = j / (nv - 1)
                p = lerp(C[i], B[i], v)
                p.x += s * 0.012 * math.sin(math.pi * u) * math.sin(math.pi * v)
                ligne.append(p)
            grille.append(ligne)
        f.plaque(grille, 0.0075)                                         # aile iliaque
        f.tube([mx(p, s) for p in crete], 0.0065)                       # crête iliaque
        f.tube([mx(p, s) for p in base], 0.0095)                        # ligne arquée
        f.ellipsoide(mx((0.080, -0.008, 0.920), s), (0.030, 0.031, 0.031))  # cotyle
        anneau = [(0.080, -0.035, 0.905), (0.050, -0.065, 0.895), (0.014, -0.075, 0.875),
                  (0.015, -0.068, 0.850), (0.040, -0.040, 0.830), (0.066, 0.000, 0.828),
                  (0.076, 0.024, 0.853), (0.080, 0.020, 0.890), (0.085, 0.000, 0.910)]
        rayons = [0.012, 0.009, 0.011, 0.009, 0.008, 0.014, 0.013, 0.012, 0.014]
        f.tube([mx(p, s) for p in anneau], rayons)                       # pubis + ischion
        cot = coupeur_sphere("_cotyle", mx((0.095, -0.010, 0.920), s), 0.0245, coll)
        fin(f, f"Os_coxal_{G}", "os_coxal", f"Os coxal {nomc}", "bassin", G,
            voxel=0.0024, ratio=0.5, coupeurs=[cot])
        supprimer([cot])


# ------------------------------------------------------------------ membre supérieur
def construire_membre_sup(fin, s):
    G, nomc = COTES[s]
    region = f"membre_sup_{G}"

    # --- clavicule
    y0 = cote_param(1)[4] - cote_param(1)[3] - 0.008
    f = Forme()
    f.tube([mx((0.024, y0, 1.403), s), mx((0.060, y0 - 0.012, 1.410), s),
            mx((0.110, y0 + 0.004, 1.424), s), mx((0.148, 0.020, 1.432), s), mx((0.168, 0.036, 1.436), s)],
           [(0.0078, 0.0078), (0.0065, 0.0065), (0.0055, 0.0065), (0.005, 0.0085), (0.0048, 0.011)],
           haut=(0, 0, 1))
    fin(f, f"Clavicule_{G}", "clavicule", f"Clavicule {nomc.replace('droit', 'droite')}", region, G,
        voxel=0.0018, ratio=0.5)

    # --- scapula
    f = Forme()
    med = [(0.086, 0, 1.412), (0.078, 0, 1.330), (0.096, 0, 1.236)]
    lat = [(0.138, 0, 1.378), (0.128, 0, 1.300), (0.096, 0, 1.236)]
    M, _ = catmull([mx(p, s) for p in med], 5)
    L, _ = catmull([mx(p, s) for p in lat], 5)
    grille = []
    for i in range(len(M)):
        ligne = []
        for j in range(6):
            p = lerp(M[i], L[i], j / 5)
            p.y = y_dos(p.x, p.z) + 0.010 - 0.02 * (j / 5) ** 2
            ligne.append(p)
        grille.append(ligne)
    f.plaque(grille, 0.005)
    f.tube([grille[i][0] for i in range(len(M))], 0.004)            # bord médial
    f.tube([grille[i][-1] for i in range(len(M))], 0.0055)          # bord latéral
    glen = mx((0.150, 0.036, 1.392), s)
    f.tube([grille[0][-1], glen], 0.009)                            # col
    f.ellipsoide(glen, (0.007, 0.013, 0.018))                       # cavité glénoïdale
    epine0 = grille[3][0] + V((0, 0.004, 0))
    acromion = mx((0.168, 0.048, 1.436), s)
    f.tube([epine0, lerp(epine0, acromion, 0.5) + V((0, 0.014, 0.01)), acromion],
           [(0.008, 0.003), (0.01, 0.004), (0.006, 0.004)], haut=(0, 0, 1))  # épine
    f.ellipsoide(acromion + V((s * 0.006, -0.006, 0)), (0.014, 0.018, 0.005))  # acromion
    f.tube([mx((0.132, 0.022, 1.402), s), mx((0.138, 0.000, 1.412), s), mx((0.142, -0.016, 1.405), s)],
           [0.005, 0.0045, 0.004])                                  # processus coracoïde
    fin(f, f"Scapula_{G}", "scapula", f"Scapula (omoplate) {nomc.replace('droit', 'droite')}", region, G,
        voxel=0.0018, ratio=0.5)

    # --- humérus
    f = Forme()
    tete = mx((0.172, 0.036, 1.395), s)
    f.ellipsoide(tete, 0.0235)
    f.ellipsoide(mx((0.190, 0.026, 1.388), s), 0.013)              # tubercule majeur
    f.tube([tete, mx((0.186, 0.040, 1.360), s), mx((0.193, 0.045, 1.250), s), mx((0.200, 0.050, 1.135), s)],
           [0.014, 0.0135, 0.011, 0.0125])
    f.ellipsoide(mx((0.200, 0.052, 1.116), s), (0.030, 0.013, 0.012))   # palette humérale
    f.ellipsoide(mx((0.168, 0.056, 1.113), s), 0.0085)              # épicondyle médial
    f.ellipsoide(mx((0.200, 0.045, 1.104), s), (0.021, 0.013, 0.0105))  # trochlée + capitulum
    fin(f, f"Humerus_{G}", "humerus", f"Humérus {nomc}", region, G, voxel=0.0022, ratio=0.5)

    # --- ulna
    f = Forme()
    f.ellipsoide(mx((0.190, 0.068, 1.108), s), (0.010, 0.010, 0.016))  # olécrâne
    f.tube([mx((0.190, 0.060, 1.092), s), mx((0.198, 0.040, 0.970), s), mx((0.207, 0.026, 0.862), s)],
           [0.011, 0.0068, 0.0058])
    f.ellipsoide(mx((0.207, 0.026, 0.856), s), 0.0078)
    f.ellipsoide(mx((0.203, 0.032, 0.846), s), 0.0035)              # processus styloïde
    fin(f, f"Ulna_{G}", "ulna", f"Ulna (cubitus) {nomc}", region, G, voxel=0.0016, ratio=0.5)

    # --- radius
    f = Forme()
    f.ellipsoide(mx((0.222, 0.046, 1.090), s), (0.011, 0.011, 0.006))  # tête radiale
    f.tube([mx((0.222, 0.046, 1.085), s), mx((0.232, 0.035, 0.970), s), mx((0.242, 0.023, 0.866), s)],
           [0.0068, 0.0078, 0.011])
    f.ellipsoide(mx((0.240, 0.022, 0.858), s), (0.016, 0.011, 0.009))
    f.ellipsoide(mx((0.254, 0.022, 0.849), s), 0.0045)              # processus styloïde
    fin(f, f"Radius_{G}", "radius", f"Radius {nomc}", region, G, voxel=0.0016, ratio=0.5)

    # --- main
    W = mx((0.228, 0.022, 0.830), s)
    f = Forme()
    for z in (0.839, 0.823):
        for o in (-0.018, -0.006, 0.006, 0.018):
            f.ellipsoide(V((W.x + s * o, 0.022, z)), (0.0068, 0.0090, 0.0072), seg=12, anneaux=8)
    fin(f, f"Carpe_{G}", "carpe", f"Os du carpe (8) — main {nomc.replace('droit', 'droite')}", region, G,
        voxel=0.0012, ratio=0.5)

    meta = Forme()
    phal = Forme()
    ecarts = [0.030, 0.017, 0.005, -0.007, -0.018]
    rayons = [0.0055, 0.0048, 0.0048, 0.0042, 0.0038]
    z_tetes = [0.780, 0.749, 0.745, 0.750, 0.758]
    for d in range(5):
        if d == 0:
            base = V((W.x + s * 0.022, 0.014, 0.814))
            tete_ = V((W.x + s * 0.034, -0.004, z_tetes[0]))
        else:
            base = V((W.x + s * ecarts[d] * 0.75, 0.021, 0.812))
            tete_ = V((W.x + s * ecarts[d] * 1.05, 0.019, z_tetes[d]))
        meta.tube([base, tete_], [rayons[d] * 1.1, rayons[d] * 0.85], densite=4)
        meta.ellipsoide(base, rayons[d] * 1.15)
        meta.ellipsoide(tete_, rayons[d] * 1.2)
        direction = (tete_ - base).normalized()
        if d == 0:
            longueurs = [0.030, 0.024]
            direction = V((s * 0.22, -0.30, -1.0)).normalized()
        else:
            k = [0, 1.0, 1.08, 1.0, 0.8][d]
            longueurs = [0.044 * k, 0.027 * k, 0.019 * k]
            direction = (direction + V((0, -0.08, 0))).normalized()
        p = tete_ + direction * (rayons[d] * 1.2 + 0.0035)
        for n, l in enumerate(longueurs):
            r = rayons[d] * (0.92 - 0.14 * n)
            q = p + direction * l
            phal.tube([p, q], [r * 1.05, r * 0.85], densite=4)
            phal.ellipsoide(p, r * 1.05)
            phal.ellipsoide(q, r * (0.95 if n < len(longueurs) - 1 else 0.7))
            p = q + direction * (r + 0.0035)
            direction = (direction + V((0, -0.06, 0))).normalized()
    fin(meta, f"Metacarpiens_{G}", "metacarpiens", f"Métacarpiens (5) — main {nomc.replace('droit', 'droite')}",
        region, G, voxel=0.0011, ratio=0.5)
    fin(phal, f"Phalanges_main_{G}", "phalanges_main",
        f"Phalanges (14) — main {nomc.replace('droit', 'droite')}", region, G, voxel=0.0011, ratio=0.5)


# ------------------------------------------------------------------ membre inférieur
def construire_membre_inf(fin, s):
    G, nomc = COTES[s]
    region = f"membre_inf_{G}"

    # --- fémur
    f = Forme()
    H = mx((0.095, -0.010, 0.920), s)
    f.ellipsoide(H, 0.0232)
    f.tube([H, mx((0.112, -0.006, 0.905), s), mx((0.126, -0.002, 0.892), s)], [0.015, 0.0135, 0.016])
    f.ellipsoide(mx((0.136, 0.004, 0.910), s), (0.016, 0.020, 0.026))   # grand trochanter
    f.ellipsoide(mx((0.112, 0.012, 0.862), s), 0.0095)                 # petit trochanter
    f.tube([mx((0.130, 0.000, 0.885), s), mx((0.116, -0.006, 0.700), s), mx((0.090, 0.000, 0.550), s)],
           [0.0145, 0.0125, 0.0145])
    f.ellipsoide(mx((0.088, 0.000, 0.527), s), (0.034, 0.025, 0.030))
    for o in (0.021, -0.021):
        f.ellipsoide(mx((0.088 + o, 0.006, 0.503), s), (0.019, 0.030, 0.022))  # condyles
    fin(f, f"Femur_{G}", "femur", f"Fémur {nomc}", region, G, voxel=0.0026, ratio=0.5)

    # --- patella
    f = Forme()
    f.ellipsoide(mx((0.088, -0.031, 0.526), s), (0.021, 0.0095, 0.025))
    fin(f, f"Patella_{G}", "patella", f"Patella (rotule) {nomc.replace('droit', 'droite')}", region, G,
        voxel=0.0015, ratio=0.5)

    # --- tibia
    f = Forme()
    f.ellipsoide(mx((0.088, 0.003, 0.466), s), (0.038, 0.028, 0.014))   # plateau tibial
    f.ellipsoide(mx((0.088, -0.022, 0.440), s), (0.012, 0.010, 0.014))  # tubérosité
    f.tube([mx((0.088, 0.000, 0.455), s), mx((0.086, -0.004, 0.300), s), mx((0.082, 0.000, 0.115), s)],
           [0.020, 0.0115, 0.014])
    f.ellipsoide(mx((0.082, 0.000, 0.094), s), (0.021, 0.019, 0.016))
    f.ellipsoide(mx((0.062, 0.000, 0.076), s), (0.007, 0.009, 0.014))   # malléole médiale
    fin(f, f"Tibia_{G}", "tibia", f"Tibia {nomc}", region, G, voxel=0.0024, ratio=0.5)

    # --- fibula
    f = Forme()
    f.ellipsoide(mx((0.114, 0.020, 0.450), s), 0.0105)
    f.tube([mx((0.114, 0.020, 0.448), s), mx((0.118, 0.014, 0.300), s), mx((0.111, 0.008, 0.095), s)],
           [0.0062, 0.0055, 0.0065])
    f.ellipsoide(mx((0.111, 0.008, 0.068), s), (0.008, 0.010, 0.018))   # malléole latérale
    fin(f, f"Fibula_{G}", "fibula", f"Fibula (péroné) {nomc}", region, G, voxel=0.0014, ratio=0.5)

    # --- pied : tarse
    cx = 0.082
    f = Forme()
    f.ellipsoide(mx((cx, 0.004, 0.058), s), (0.020, 0.028, 0.0145))          # talus
    f.ellipsoide_axe(mx((0.085, 0.058, 0.026), s), mx((0.084, -0.012, 0.040), s), (0.018, 0.021))  # calcanéus
    f.ellipsoide(mx((0.072, -0.031, 0.050), s), (0.014, 0.008, 0.012))       # naviculaire
    f.ellipsoide(mx((0.100, -0.036, 0.031), s), (0.012, 0.016, 0.012))       # cuboïde
    for o in (-0.022, -0.010, 0.002):
        f.ellipsoide(mx((cx + o, -0.050, 0.041 - 0.002 * o * 100), s), (0.0065, 0.012, 0.011))  # cunéiformes
    fin(f, f"Tarse_{G}", "tarse", f"Os du tarse (7) — pied {nomc}", region, G, voxel=0.0016, ratio=0.5)

    meta = Forme()
    phal = Forme()
    ecarts = [-0.024, -0.010, 0.002, 0.013, 0.024]
    longueurs_m = [0.064, 0.072, 0.066, 0.062, 0.056]
    rayons = [0.0078, 0.0050, 0.0048, 0.0047, 0.0047]
    for d in range(5):
        base = V((s * (cx + ecarts[d] * 0.8), -0.062 + 0.004 * d, 0.040 - 0.003 * d))
        direction = V((s * ecarts[d] * 0.25, -1.0, -0.33)).normalized()
        tete_ = base + direction * longueurs_m[d]
        meta.tube([base, tete_], [rayons[d] * 1.15, rayons[d] * 0.8], densite=4)
        meta.ellipsoide(base, rayons[d] * 1.15)
        meta.ellipsoide(tete_, rayons[d] * 1.15)
        lp = [0.030, 0.024] if d == 0 else [x * (1.0 - 0.08 * d) for x in (0.024, 0.012, 0.009)]
        direction = V((direction.x, -1.0, -0.05)).normalized()
        p = tete_ + direction * (rayons[d] * 1.15 + 0.0035)
        for n, l in enumerate(lp):
            r = rayons[d] * (0.95 - 0.12 * n)
            q = p + direction * l
            phal.tube([p, q], [r, r * 0.85], densite=4)
            phal.ellipsoide(p, r)
            phal.ellipsoide(q, r * 0.85)
            p = q + direction * (r + 0.0035)
    fin(meta, f"Metatarsiens_{G}", "metatarsiens", f"Métatarsiens (5) — pied {nomc}", region, G,
        voxel=0.0013, ratio=0.5)
    fin(phal, f"Phalanges_pied_{G}", "phalanges_pied", f"Phalanges (14) — pied {nomc}", region, G,
        voxel=0.0012, ratio=0.5)
