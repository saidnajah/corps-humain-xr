"""Système nerveux : encéphale (lobes, cervelet, tronc cérébral), moelle spinale et grands nerfs.

L'encéphale est logé dans le crâne, la moelle dans le canal vertébral (calculé à partir
des vertèbres du squelette), les nerfs suivent les trajets anatomiques principaux.

Propriétés exportées (extras glTF) : systeme = "nerveux", id, nom, region, cote,
type ("encephale", "moelle" ou "nerf").
"""
import math

import bmesh
import bpy
from mathutils import Matrix, noise

from commun import ALLEGEMENT, V, Forme, collection, finaliser, materiau, vide
from squelette import COTE_CHUTE, COTES, VERT, cote_param, mx, y_colonne

META = {
    "id": "nerveux",
    "nom": "Système nerveux",
    "fichier": "nerveux.glb",
}

RF = {"C": 0.0095, "T": 0.0075, "L": 0.009}   # rayons du foramen vertébral (cf. squelette)


def foramen(nom):
    """Centre du canal vertébral au niveau d'une vertèbre."""
    for n, ty, r, h, d, z in VERT:
        if n == nom:
            return V((0, y_colonne(z) + r * 0.85 + RF[ty] * 0.8, z)), h
    raise KeyError(nom)


def P(x, y, z):
    return V((x, y, z))


def rayons(r0, r1, n):
    return [r0 + (r1 - r0) * i / max(n - 1, 1) for i in range(n)]


# ------------------------------------------------------------------ outils de maillage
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


def relief(ob, fonction):
    """Déplace chaque sommet le long de sa normale de fonction(position monde)."""
    me = ob.data
    loc = ob.location
    for v in me.vertices:
        v.co = v.co + v.normal * fonction(v.co + loc)
    me.update()


def sillons(echelle, profondeur, largeur=0.16):
    """Relief de circonvolutions : sillons étroits là où le bruit passe par zéro."""
    def f(p):
        n = abs(noise.noise(p * echelle))
        t = min(n / largeur, 1.0)
        return -profondeur * (1 - t * t * (3 - 2 * t)) + 0.3 * profondeur
    return f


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


# ------------------------------------------------------------------ construction
def construire(parent_coll):
    coll = collection("Nerveux", parent_coll)
    m_front = materiau("Lobe frontal", (0.33, 0.42, 0.78), rugosite=0.6)
    m_pari = materiau("Lobe pariétal", (0.80, 0.62, 0.20), rugosite=0.6)
    m_temp = materiau("Lobe temporal", (0.28, 0.62, 0.34), rugosite=0.6)
    m_occi = materiau("Lobe occipital", (0.78, 0.30, 0.36), rugosite=0.6)
    m_cerv = materiau("Cervelet", (0.62, 0.42, 0.52), rugosite=0.6)
    m_tronc = materiau("Tronc cérébral", (0.70, 0.52, 0.45), rugosite=0.55)
    m_moelle = materiau("Moelle spinale", (0.78, 0.68, 0.40), rugosite=0.5)
    m_nerf = materiau("Nerf", (0.86, 0.66, 0.10), rugosite=0.45)

    racine = vide("Nerveux", coll, props={"systeme": "nerveux"})
    reg = {}
    for cle in ("tete", "colonne", "thorax", "bassin", "membre_sup_G", "membre_sup_D",
                "membre_inf_G", "membre_inf_D"):
        reg[cle] = vide(f"Nerveux_{cle}", coll, racine, {"region": cle})

    def props(ident, nom, region, type_, cote=""):
        return {"systeme": "nerveux", "id": ident, "nom": nom, "type": type_, "cote": cote,
                "region": region[:-2] if region.endswith(("_G", "_D")) else region}

    def objet(forme, nom_obj, ident, nom, region, type_, cote="", mat=None, **kw):
        kw.setdefault("voxel", None)
        return finaliser(forme, nom_obj, coll, reg[region], mat or m_nerf,
                         props=props(ident, nom, region, type_, cote), **kw)

    def nerf(chemins, r0, r1=None):
        """Forme regroupant un ou plusieurs trajets de nerf (tubes fins)."""
        f = Forme()
        for pts in chemins:
            f.tube(pts, rayons(r0, r1 if r1 is not None else r0, len(pts)), n=8)
        return f

    # ============================================================ encéphale
    for s in (1, -1):
        G, nomc = COTES[s]
        f = Forme()
        f.ellipsoide(mx((0.0305, 0.012, 1.676), s), (0.0280, 0.073, 0.051), seg=32, anneaux=20)
        f.ellipsoide(mx((0.028, -0.034, 1.666), s), (0.024, 0.029, 0.037))     # pôle frontal
        f.ellipsoide(mx((0.037, 0.006, 1.643), s), (0.0150, 0.035, 0.019))     # lobe temporal
        f.ellipsoide(mx((0.026, 0.066, 1.664), s), (0.022, 0.020, 0.030))      # pôle occipital
        hemi = finaliser(f, f"_Hemisphere_{G}", coll, None, m_front, voxel=0.0012, lissage=6,
                         ratio=1.0 / ALLEGEMENT)
        relief(hemi, sillons(75, 0.0028))
        appliquer_allegement(hemi, 0.3)

        def frontal(p):
            return p.y < -0.020 + 0.43 * (p.z - 1.660) and not temporal(p)

        def temporal(p):
            # sous la scissure latérale, oblique (remonte vers l'arrière)
            return -0.034 < p.y < 0.050 and p.z < 1.652 + 0.22 * (p.y + 0.01) and abs(p.x) > 0.022

        def occipital(p):
            return p.y > 0.056

        nf = nomc
        decouper(hemi, [
            (f"Lobe_temporal_{G}", temporal, m_temp, props("lobe_temporal", f"Lobe temporal {nf}", "tete", "encephale", G)),
            (f"Lobe_occipital_{G}", occipital, m_occi, props("lobe_occipital", f"Lobe occipital {nf}", "tete", "encephale", G)),
            (f"Lobe_frontal_{G}", frontal, m_front, props("lobe_frontal", f"Lobe frontal {nf}", "tete", "encephale", G)),
            (f"Lobe_parietal_{G}", lambda p: True, m_pari, props("lobe_parietal", f"Lobe pariétal {nf}", "tete", "encephale", G)),
        ], coll, reg["tete"])

    # cervelet (lamelles horizontales)
    f = Forme()
    for s in (1, -1):
        f.ellipsoide(mx((0.020, 0.048, 1.627), s), (0.023, 0.019, 0.015))
    f.ellipsoide(P(0, 0.050, 1.628), (0.011, 0.018, 0.014))
    cerv = objet(f, "Cervelet", "cervelet", "Cervelet", "tete", "encephale", mat=m_cerv,
                 voxel=0.0012, lissage=6, ratio=1.0 / ALLEGEMENT)
    relief(cerv, lambda p: 0.0011 * math.sin(p.z * 900 + 0.5 * math.sin(p.x * 120)))
    appliquer_allegement(cerv, 0.35)

    # tronc cérébral (mésencéphale, pont, moelle allongée)
    c1, _ = foramen("C1")
    f = Forme()
    f.tube([P(0, 0.020, 1.662), P(0, 0.016, 1.632), P(0, 0.020, 1.606), P(0, 0.026, 1.588), c1 + V((0, 0, 0.012))],
           [0.0115, 0.011, 0.010, 0.0085, 0.0065])
    f.ellipsoide(P(0, 0.010, 1.626), (0.0145, 0.012, 0.012))             # pont (protubérance)
    objet(f, "Tronc_cerebral", "tronc_cerebral", "Tronc cérébral", "tete", "encephale", mat=m_tronc,
          voxel=0.0012, lissage=6, ratio=0.5)

    # nerfs optiques (II) et chiasma
    f = Forme()
    for s in (1, -1):
        f.tube([P(0, -0.012, 1.640), mx((0.018, -0.045, 1.632), s), mx((0.031, -0.062, 1.623), s)], [0.0022, 0.0022, 0.0024], n=8)
        f.tube([P(0, -0.012, 1.640), mx((0.010, 0.000, 1.645), s), mx((0.016, 0.012, 1.650), s)], [0.0018, 0.0017, 0.0016], n=8)
    objet(f, "Nerfs_optiques", "nerf_optique", "Nerfs optiques et chiasma", "tete", "nerf")

    # ============================================================ moelle spinale
    pts, rs = [P(0, 0.026, 1.588)], [0.0065]
    for n, ty, r, h, d, z in VERT:
        if n in ("L2", "L3", "L4", "L5"):
            continue
        F, _ = foramen(n)
        pts.append(F)
        if ty == "C":
            rs.append(0.0062 if n in ("C5", "C6", "C7") else 0.0057)
        elif n in ("T11", "T12"):
            rs.append(0.0050)
        elif ty == "T":
            rs.append(0.0045)
        else:
            rs.append(0.0042)
    F_l1, h_l1 = foramen("L1")
    pts.append(F_l1 - V((0, 0, h_l1 * 0.9)))
    rs.append(0.0018)                                                       # cône médullaire
    f = Forme()
    f.tube(pts, rs, n=12)
    objet(f, "Moelle_spinale", "moelle_spinale", "Moelle spinale", "colonne", "moelle", mat=m_moelle)

    # queue de cheval : racines lombaires et sacrées dans le canal
    f = Forme()
    chemin = [foramen(n)[0] for n in ("L1", "L2", "L3", "L4", "L5")] + [P(0, 0.060, 1.004)]
    for dx in (-0.0035, -0.0012, 0.0012, 0.0035):
        for dy in (-0.0015, 0.0015):
            f.tube([p + V((dx, dy, 0)) for p in chemin], 0.0009, n=6)
    objet(f, "Queue_de_cheval", "queue_de_cheval", "Queue de cheval", "colonne", "moelle", mat=m_nerf)

    # ============================================================ nerfs
    for s in (1, -1):
        G, nomc = COTES[s]
        nf = nomc.replace("droit", "droite")
        reg_sup, reg_inf = f"membre_sup_{G}", f"membre_inf_{G}"

        # --- nerf vague (X)
        if s == 1:
            thorax = [P(0.024, -0.018, 1.400), P(0.010, 0.010, 1.360)]
        else:
            thorax = [P(-0.030, -0.012, 1.410), P(-0.012, 0.012, 1.360)]
        z_th = (1.32, 1.26, 1.21)
        chemin = ([mx((0.012, 0.022, 1.590), s), mx((0.026, 0.008, 1.575), s), mx((0.027, 0.004, 1.500), s),
                   mx((0.028, -0.004, 1.460), s)] + thorax
                  + [P(s * 0.008, y_colonne(z) - 0.030, z) for z in z_th]
                  + [P(s * 0.008, y_colonne(1.18) - 0.050, 1.182)])
        objet(nerf([chemin], 0.0018, 0.0014), f"Nerf_vague_{G}", "nerf_vague", f"Nerf vague {nomc}", "thorax", "nerf", G)

        # --- nerfs intercostaux (T1 à T11) et subcostal (T12)
        chemins = []
        for i in range(1, 13):
            zt, ys, a, b, cy = cote_param(i)
            F, _ = foramen(f"T{i}")
            phi0 = math.asin(min(0.05 / a, 0.95))
            phi_fin = 0.72 * math.pi if i <= 10 else 0.5 * math.pi
            phi_cote = {11: 0.55 * math.pi, 12: 0.42 * math.pi}.get(i, 0.80 * math.pi if i <= 7 else 0.78 * math.pi)
            ch = [F + V((s * 0.006, 0, -0.004)), P(s * 0.020, F.y - 0.006, zt - 0.009), P(s * 0.036, ys + 0.022, zt - 0.009)]
            for k in range(1, 9):
                phi = phi0 + (phi_fin - phi0) * k / 8
                f_ = (max(phi - phi0, 0) / (phi_cote - phi0)) ** 1.4
                z = zt - COTE_CHUTE[i - 1] * f_ - 0.0095
                ch.append(P(s * a * 0.965 * math.sin(phi), cy + b * 0.965 * math.cos(phi), z))
            chemins.append(ch)
        objet(nerf(chemins, 0.0014, 0.0011), f"Nerfs_intercostaux_{G}", "nerfs_intercostaux",
              f"Nerfs intercostaux {nomc}s (T1 à T12)", "thorax", "nerf", G)

        # --- plexus brachial (racines C5 à T1)
        chemins = []
        plexus = mx((0.100, 0.008, 1.428), s)
        aisselle = mx((0.128, -0.030, 1.400), s)
        for n in ("C5", "C6", "C7", "C8", "T1"):
            if n == "C8":
                F7, h7 = foramen("C7")
                F = F7 - V((0, 0, h7 * 0.5 + 0.002))   # entre C7 et T1
            else:
                F, _ = foramen(n)
            dz = {"T1": 0.012, "C8": 0.0}.get(n, 0.008)
            chemins.append([F + V((s * 0.006, 0, -dz)), P(s * 0.020, F.y - 0.006, F.z - dz - 0.002),
                            P(s * 0.032, F.y - 0.014, F.z - dz - 0.002),
                            mx((0.062, 0.012, max(F.z - 0.006, 1.445)), s), plexus])
        chemins.append([plexus, aisselle])
        objet(nerf(chemins, 0.0024, 0.003), f"Plexus_brachial_{G}", "plexus_brachial", f"Plexus brachial {nomc}",
              reg_sup, "nerf", G)

        W = mx((0.228, 0.022, 0.830), s)
        # --- nerf médian
        tronc = [aisselle, mx((0.150, -0.005, 1.360), s), mx((0.162, 0.020, 1.300), s), mx((0.172, 0.024, 1.200), s),
                 mx((0.182, 0.022, 1.120), s), mx((0.195, 0.022, 1.090), s), mx((0.215, 0.020, 1.000), s),
                 mx((0.225, 0.012, 0.900), s), mx((0.228, 0.004, 0.850), s), mx((0.228, 0.004, 0.818), s)]
        doigts = [[tronc[-1], V((W.x + s * 0.020, -0.004, 0.800)), V((W.x + s * 0.028, -0.016, 0.778))],
                  [tronc[-1], V((W.x + s * 0.014, 0.008, 0.790)), V((W.x + s * 0.017, 0.008, 0.752))],
                  [tronc[-1], V((W.x + s * 0.003, 0.008, 0.790)), V((W.x + s * 0.005, 0.008, 0.750))]]
        f = nerf([tronc], 0.0028, 0.0024)
        for d in doigts:
            f.tube(d, [0.0016, 0.0013, 0.0011], n=8)
        objet(f, f"Nerf_median_{G}", "nerf_median", f"Nerf médian {nomc}", reg_sup, "nerf", G)

        # --- nerf ulnaire
        tronc = [aisselle, mx((0.150, 0.005, 1.360), s), mx((0.162, 0.050, 1.250), s), mx((0.165, 0.064, 1.150), s),
                 mx((0.170, 0.070, 1.112), s), mx((0.175, 0.055, 1.070), s), mx((0.188, 0.030, 0.950), s),
                 mx((0.200, 0.015, 0.860), s), mx((0.205, 0.004, 0.835), s)]
        f = nerf([tronc], 0.0026, 0.0022)
        for o in (-0.007, -0.018):
            f.tube([tronc[-1], V((W.x + s * o, 0.006, 0.792)), V((W.x + s * o, 0.007, 0.760))], [0.0014, 0.0012, 0.001], n=8)
        objet(f, f"Nerf_ulnaire_{G}", "nerf_ulnaire", f"Nerf ulnaire {nomc}", reg_sup, "nerf", G)

        # --- nerf radial
        f = nerf([[aisselle, mx((0.152, 0.010, 1.360), s), mx((0.170, 0.050, 1.300), s), mx((0.190, 0.065, 1.250), s), mx((0.215, 0.050, 1.170), s),
                   mx((0.225, 0.035, 1.100), s), mx((0.245, 0.030, 1.000), s), mx((0.255, 0.020, 0.900), s),
                   mx((0.250, 0.035, 0.840), s), mx((0.245, 0.032, 0.800), s)]], 0.0028, 0.0015)
        objet(f, f"Nerf_radial_{G}", "nerf_radial", f"Nerf radial {nomc}", reg_sup, "nerf", G)

        # --- nerf fémoral (L2 à L4)
        chemins = []
        jonction = mx((0.045, 0.010, 1.030), s)
        for n in ("L2", "L3", "L4"):
            F, h = foramen(n)
            zr = F.z - h / 2 - 0.004      # sortie par le foramen intervertébral, sous le pédicule
            chemins.append([P(s * 0.006, F.y, zr), P(s * 0.020, F.y - 0.004, zr - 0.002),
                            P(s * 0.032, F.y - 0.016, zr - 0.008), jonction])
        f = nerf(chemins, 0.0022, 0.0026)
        tronc = [jonction, mx((0.075, -0.015, 0.975), s), mx((0.100, -0.048, 0.935), s), mx((0.112, -0.050, 0.870), s)]
        f.tube(tronc, [0.0032, 0.0032, 0.003, 0.0028], n=8)
        for fin_ in ((0.124, -0.046, 0.780), (0.106, -0.042, 0.790), (0.115, -0.056, 0.760)):
            f.tube([tronc[-1], mx(fin_, s)], [0.0018, 0.0012], n=8)
        objet(f, f"Nerf_femoral_{G}", "nerf_femoral", f"Nerf fémoral {nomc}", reg_inf, "nerf", G)

        # --- nerf sciatique (L4 à S3)
        chemins = []
        convergence = mx((0.060, 0.060, 0.920), s)
        for n in ("L4", "L5"):
            F, h = foramen(n)
            zr = F.z - h / 2 - 0.004
            chemins.append([P(s * 0.006, F.y, zr), P(s * 0.020, F.y - 0.004, zr - 0.002),
                            P(s * 0.032, min(F.y - 0.016, 0.030), zr - 0.008), mx((0.034, 0.020, 0.990), s),
                            mx((0.045, 0.025, 0.965), s), mx((0.055, 0.045, 0.940), s), convergence])
        for z, ys in ((0.975, 0.051), (0.950, 0.064), (0.925, 0.078)):
            chemins.append([P(s * 0.020, ys - 0.016, z), P(s * 0.040, ys - 0.006, z - 0.01), convergence])
        f = nerf(chemins, 0.0024, 0.003)
        sciatique = [convergence, mx((0.080, 0.062, 0.900), s), mx((0.092, 0.055, 0.870), s),
                     mx((0.105, 0.040, 0.800), s), mx((0.100, 0.040, 0.650), s), mx((0.095, 0.045, 0.560), s)]
        f.tube(sciatique, rayons(0.0050, 0.0045, len(sciatique)), n=10)
        objet(f, f"Nerf_sciatique_{G}", "nerf_sciatique", f"Nerf sciatique {nomc}", reg_inf, "nerf", G)

        # --- nerf tibial
        f = nerf([[mx((0.095, 0.045, 0.560), s), mx((0.090, 0.058, 0.500), s), mx((0.090, 0.050, 0.440), s),
                   mx((0.085, 0.040, 0.300), s), mx((0.070, 0.025, 0.100), s), mx((0.056, 0.020, 0.062), s),
                   mx((0.070, -0.030, 0.010), s), mx((0.075, -0.090, 0.012), s)]], 0.0036, 0.0016)
        objet(f, f"Nerf_tibial_{G}", "nerf_tibial", f"Nerf tibial {nomc}", reg_inf, "nerf", G)

        # --- nerf fibulaire commun
        f = nerf([[mx((0.095, 0.045, 0.560), s), mx((0.115, 0.035, 0.480), s), mx((0.130, 0.020, 0.430), s),
                   mx((0.125, -0.005, 0.400), s), mx((0.114, -0.014, 0.300), s), mx((0.100, -0.025, 0.100), s),
                   mx((0.090, -0.060, 0.055), s), mx((0.085, -0.090, 0.040), s)]], 0.0030, 0.0014)
        objet(f, f"Nerf_fibulaire_{G}", "nerf_fibulaire_commun", f"Nerf fibulaire commun {nomc}", reg_inf, "nerf", G)
    return coll
