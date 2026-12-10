"""Système sanguin : cœur, grandes artères et grandes veines (≈ 1,75 m).

Les trajets sont calés sur les repères du squelette (colonne, côtes, os des membres)
pour que les vaisseaux passent entre les os sans les traverser.

Convention de couleurs des atlas : sang riche en oxygène en rouge, sang pauvre en
oxygène en bleu. Les artères pulmonaires sont donc bleues et les veines pulmonaires rouges.

Propriétés exportées (extras glTF) : systeme = "sanguin", id, nom, region, cote,
type ("coeur", "artere" ou "veine"), anim ("battement" pour le cœur).
"""
from commun import V, Forme, collection, finaliser, materiau, vide
from squelette import COTES, mx, y_colonne

META = {
    "id": "sanguin",
    "nom": "Système sanguin",
    "fichier": "sanguin.glb",
}


def rayons(r0, r1, n):
    """Rayons décroissant linéairement de r0 à r1 sur n points."""
    return [r0 + (r1 - r0) * i / max(n - 1, 1) for i in range(n)]


def P(x, y, z):
    return V((x, y, z))


def construire(parent_coll):
    coll = collection("Sanguin", parent_coll)
    m_coeur = materiau("Myocarde", (0.42, 0.045, 0.04), rugosite=0.45, sss=0.15)
    m_art = materiau("Sang artériel", (0.62, 0.025, 0.02), rugosite=0.35)
    m_vei = materiau("Sang veineux", (0.05, 0.11, 0.48), rugosite=0.35)

    racine = vide("Sanguin", coll, props={"systeme": "sanguin"})
    reg = {}
    for cle in ("tete", "thorax", "abdomen", "bassin", "membre_sup_G", "membre_sup_D",
                "membre_inf_G", "membre_inf_D"):
        reg[cle] = vide(f"Sanguin_{cle}", coll, racine, {"region": cle})

    def objet(forme, nom_obj, ident, nom, region, type_, cote="", mat=None, **kw):
        props = {"systeme": "sanguin", "id": ident, "nom": nom, "type": type_, "cote": cote,
                 "region": region[:-2] if region.endswith(("_G", "_D")) else region}
        if mat is None:
            mat = m_art if type_ == "artere" else m_vei
        kw.setdefault("voxel", None)
        return finaliser(forme, nom_obj, coll, reg[region], mat, props=props, **kw)

    def vaisseau(pts, r0, r1=None, n=10):
        f = Forme()
        f.tube(pts, rayons(r0, r1 if r1 is not None else r0, len(pts)), n=n)
        return f

    def yc(z, d):
        """Profondeur juste devant la colonne (d = distance en avant de l'axe des corps vertébraux)."""
        return y_colonne(z) - d

    # ================================================================ cœur
    f = Forme()
    f.ellipsoide_axe(P(0.000, -0.030, 1.297), P(0.060, -0.066, 1.208), (0.041, 0.035))  # ventricules
    f.ellipsoide(P(0.004, -0.060, 1.256), (0.031, 0.021, 0.034))       # ventricule droit (face avant)
    f.ellipsoide(P(-0.032, -0.036, 1.281), (0.026, 0.024, 0.030))      # atrium droit
    f.ellipsoide(P(0.012, -0.010, 1.290), (0.030, 0.020, 0.020))       # atrium gauche
    f.ellipsoide(P(0.036, -0.052, 1.300), (0.012, 0.010, 0.008))       # auricule gauche
    f.ellipsoide(P(-0.040, -0.058, 1.300), (0.011, 0.012, 0.008))      # auricule droite
    coeur = objet(f, "Coeur", "coeur", "Cœur", "thorax", "coeur", mat=m_coeur, voxel=0.0022, lissage=8, ratio=0.5)
    coeur["anim"] = "battement"

    # ================================================================ circulation pulmonaire
    f = Forme()
    f.tube([P(0.010, -0.066, 1.288), P(0.028, -0.058, 1.322), P(0.026, -0.038, 1.348)], [0.012, 0.0115, 0.011])
    f.tube([P(0.026, -0.038, 1.348), P(0.055, -0.016, 1.342), P(0.082, 0.002, 1.330)], rayons(0.009, 0.007, 3))
    f.tube([P(0.026, -0.038, 1.348), P(-0.008, -0.014, 1.346), P(-0.048, 0.000, 1.336), P(-0.080, 0.006, 1.325)],
           rayons(0.009, 0.007, 4))
    objet(f, "Tronc_pulmonaire", "tronc_pulmonaire", "Tronc pulmonaire et artères pulmonaires",
          "thorax", "artere", mat=m_vei)
    f = Forme()
    for s in (1, -1):
        for dz in (0.012, -0.014):
            depart = P(0.012 + s * 0.016, -0.006, 1.290 + dz * 0.6)
            f.tube([depart, P(s * 0.045, 0.000, 1.290 + dz), P(s * 0.075, 0.004, 1.288 + dz * 1.4)],
                   rayons(0.0055, 0.0045, 3))
    objet(f, "Veines_pulmonaires", "veines_pulmonaires", "Veines pulmonaires (4)", "thorax", "veine", mat=m_art)

    # ================================================================ aorte
    desc = [P(0.022, yc(z, 0.034), z) for z in (1.345, 1.30, 1.25, 1.20)]
    abdo = [P(0.016 - 0.011 * (1.16 - z) / 0.10, yc(z, 0.034), z) for z in (1.16, 1.12, 1.08, 1.06)]
    aorte = [P(0.004, -0.045, 1.300), P(0.002, -0.042, 1.345), P(0.004, -0.022, 1.386),
             P(0.016, 0.000, 1.390), P(0.022, 0.018, 1.370)] + desc + abdo
    f = vaisseau(aorte, 0.0145, 0.0085)
    objet(f, "Aorte", "aorte", "Aorte", "thorax", "artere")
    bifur = abdo[-1]

    # --- branches de la crosse
    f = Forme()
    f.tube([P(-0.002, -0.022, 1.392), P(-0.014, -0.020, 1.410), P(-0.018, -0.019, 1.422)], rayons(0.0075, 0.0068, 3))
    objet(f, "Tronc_brachiocephalique", "tronc_brachiocephalique", "Tronc artériel brachiocéphalique",
          "thorax", "artere")

    for s in (1, -1):
        G, nomc = COTES[s]
        nomf = nomc.replace("droit", "droite")
        # carotide commune puis bifurcation (interne + externe)
        depart = P(0.009, -0.013, 1.394) if s == 1 else P(-0.018, -0.019, 1.422)
        f = Forme()
        f.tube([depart, mx((0.022, -0.016, 1.460), s), mx((0.022, -0.013, 1.520), s)], rayons(0.0055, 0.005, 3))
        f.tube([mx((0.022, -0.013, 1.520), s), mx((0.024, 0.002, 1.556), s), mx((0.023, 0.008, 1.574), s)],
               rayons(0.0042, 0.0035, 3))                                         # carotide interne
        f.tube([mx((0.022, -0.013, 1.520), s), mx((0.032, -0.022, 1.552), s), mx((0.046, -0.026, 1.575), s),
                mx((0.058, -0.010, 1.600), s)], rayons(0.0036, 0.0025, 4))          # carotide externe
        objet(f, f"Carotide_{G}", "carotide_commune", f"Artère carotide commune {nomf}", "tete", "artere", G)

        # subclavière + axillaire
        depart = P(0.016, 0.002, 1.392) if s == 1 else P(-0.018, -0.019, 1.422)
        sub = [depart, mx((0.032, -0.002, 1.420), s), mx((0.060, -0.006, 1.426), s), mx((0.100, -0.004, 1.416), s),
               mx((0.130, -0.014, 1.392), s), mx((0.150, 0.004, 1.352), s), mx((0.165, 0.034, 1.310), s)]
        f = vaisseau(sub, 0.0058, 0.0048)
        objet(f, f"Subclaviere_{G}", "subclaviere", f"Artères subclavière et axillaire {nomf}s",
              f"membre_sup_{G}", "artere", G)

        # brachiale
        f = vaisseau([mx((0.165, 0.034, 1.310), s), mx((0.168, 0.028, 1.300), s), mx((0.176, 0.032, 1.200), s),
                      mx((0.185, 0.030, 1.120), s), mx((0.200, 0.030, 1.092), s)], 0.0045, 0.0040)
        objet(f, f"Brachiale_{G}", "brachiale", f"Artère brachiale {nomf}", f"membre_sup_{G}", "artere", G)

        # radiale / ulnaire / arcade palmaire
        f = vaisseau([mx((0.200, 0.030, 1.092), s), mx((0.226, 0.030, 1.050), s), mx((0.238, 0.018, 0.950), s),
                      mx((0.248, 0.012, 0.875), s), mx((0.245, 0.008, 0.840), s)], 0.0030, 0.0025)
        objet(f, f"Radiale_{G}", "radiale", f"Artère radiale {nomf}", f"membre_sup_{G}", "artere", G)
        f = vaisseau([mx((0.200, 0.030, 1.092), s), mx((0.196, 0.030, 1.030), s), mx((0.200, 0.025, 0.950), s),
                      mx((0.205, 0.012, 0.870), s), mx((0.212, 0.006, 0.835), s)], 0.0032, 0.0026)
        objet(f, f"Ulnaire_{G}", "ulnaire", f"Artère ulnaire {nomf}", f"membre_sup_{G}", "artere", G)
        f = Forme()
        arc = [mx((0.212, 0.006, 0.835), s), mx((0.213, -0.005, 0.815), s), mx((0.215, 0.000, 0.796), s),
               mx((0.226, 0.000, 0.784), s), mx((0.240, 0.000, 0.790), s), mx((0.245, -0.005, 0.815), s),
               mx((0.245, 0.008, 0.840), s)]
        f.tube(arc, 0.0019, n=8)
        for x in (0.214, 0.222, 0.231, 0.240):      # artères digitales communes
            f.tube([mx((x, 0.002, 0.788), s), mx((x + 0.001, 0.004, 0.752), s)], [0.0013, 0.0010], n=8)
        objet(f, f"Arcade_palmaire_{G}", "arcade_palmaire", f"Arcade palmaire — main {nomf}",
              f"membre_sup_{G}", "artere", G)

        # iliaque commune + externe (+ interne)
        f = Forme()
        f.tube([bifur, mx((0.012, bifur.y, 1.052), s), mx((0.035, 0.002, 1.000), s), mx((0.046, 0.008, 0.985), s),
                mx((0.060, -0.004, 0.968), s), mx((0.080, -0.040, 0.950), s), mx((0.090, -0.054, 0.925), s)],
               [0.0062, 0.0058, 0.0055, 0.0052, 0.0048, 0.0046, 0.0045])
        f.tube([mx((0.046, 0.008, 0.985), s), mx((0.050, 0.038, 0.952), s), mx((0.055, 0.050, 0.930), s)],
               rayons(0.0035, 0.0028, 3))
        objet(f, f"Iliaque_{G}", "iliaque_commune", f"Artères iliaques {nomf}s (commune, interne, externe)",
              "bassin", "artere", G)

        # fémorale
        f = vaisseau([mx((0.090, -0.054, 0.925), s), mx((0.095, -0.040, 0.850), s), mx((0.100, -0.022, 0.750), s),
                      mx((0.085, 0.012, 0.640), s), mx((0.088, 0.026, 0.570), s)], 0.0045, 0.0040)
        objet(f, f"Femorale_{G}", "femorale", f"Artère fémorale {nomf}", f"membre_inf_{G}", "artere", G)
        # poplitée
        f = vaisseau([mx((0.088, 0.026, 0.570), s), mx((0.088, 0.036, 0.540), s), mx((0.088, 0.040, 0.500), s),
                      mx((0.089, 0.040, 0.470), s), mx((0.090, 0.035, 0.440), s)], 0.0040, 0.0036)
        objet(f, f"Poplitee_{G}", "poplitee", f"Artère poplitée {nomf}", f"membre_inf_{G}", "artere", G)
        # tibiale antérieure + dorsale du pied
        f = vaisseau([mx((0.090, 0.035, 0.440), s), mx((0.1105, 0.014, 0.415), s), mx((0.108, -0.006, 0.380), s),
                      mx((0.100, -0.012, 0.200), s), mx((0.090, -0.020, 0.095), s), mx((0.080, -0.040, 0.066), s),
                      mx((0.075, -0.072, 0.052), s)], 0.0026, 0.0018)
        objet(f, f"Tibiale_ant_{G}", "tibiale_anterieure", f"Artère tibiale antérieure {nomf}",
              f"membre_inf_{G}", "artere", G)
        # tibiale postérieure + plantaire
        f = vaisseau([mx((0.090, 0.035, 0.440), s), mx((0.080, 0.030, 0.420), s), mx((0.075, 0.022, 0.250), s),
                      mx((0.066, 0.018, 0.100), s), mx((0.056, 0.014, 0.060), s), mx((0.064, -0.020, 0.013), s),
                      mx((0.072, -0.080, 0.012), s)], 0.0028, 0.0018)
        objet(f, f"Tibiale_post_{G}", "tibiale_posterieure", f"Artère tibiale postérieure {nomf}",
              f"membre_inf_{G}", "artere", G)

    # --- artères des viscères et des reins
    f = Forme()
    f.tube([P(0.006, yc(1.168, 0.034), 1.168), P(0.006, yc(1.168, 0.060), 1.170)], [0.0035, 0.0032])
    f.tube([P(0.006, yc(1.168, 0.060), 1.170), P(0.032, yc(1.17, 0.066), 1.172), P(0.050, yc(1.17, 0.058), 1.168)],
           rayons(0.0028, 0.0022, 3))                                              # artère splénique
    f.tube([P(0.006, yc(1.168, 0.060), 1.170), P(-0.020, yc(1.17, 0.068), 1.168), P(-0.040, yc(1.17, 0.070), 1.175)],
           rayons(0.0026, 0.0022, 3))                                              # artère hépatique
    f.tube([P(0.005, yc(1.150, 0.034), 1.150), P(0.006, yc(1.14, 0.068), 1.125), P(0.002, yc(1.10, 0.080), 1.080),
            P(-0.006, yc(1.08, 0.080), 1.050)], rayons(0.0034, 0.0024, 4))        # mésentérique supérieure
    objet(f, "Arteres_viscerales", "branches_visceres", "Tronc cœliaque et artère mésentérique supérieure",
          "abdomen", "artere")
    f = Forme()
    for s in (1, -1):
        x0 = 0.016 - 0.011 * (1.16 - 1.135) / 0.10
        f.tube([P(x0, yc(1.135, 0.034), 1.135), P(s * 0.040, yc(1.13, 0.024), 1.132), P(s * 0.062, yc(1.13, 0.012), 1.128)],
               rayons(0.0034, 0.0030, 3))
    objet(f, "Arteres_renales", "arteres_renales", "Artères rénales", "abdomen", "artere")

    # ================================================================ veines
    # veine cave supérieure et troncs veineux brachiocéphaliques
    f = vaisseau([P(-0.031, -0.034, 1.300), P(-0.031, -0.033, 1.350), P(-0.031, -0.032, 1.396)], 0.0105, 0.0095)
    objet(f, "Veine_cave_sup", "veine_cave_superieure", "Veine cave supérieure", "thorax", "veine")
    f = Forme()
    f.tube([P(-0.031, -0.032, 1.396), P(-0.030, -0.029, 1.418), P(-0.042, -0.026, 1.434)], rayons(0.0085, 0.008, 3))
    f.tube([P(-0.031, -0.032, 1.396), P(-0.008, -0.0285, 1.408), P(0.022, -0.029, 1.418), P(0.042, -0.026, 1.434)],
           rayons(0.0065, 0.0065, 4))
    objet(f, "Veines_brachiocephaliques", "veines_brachiocephaliques", "Troncs veineux brachiocéphaliques",
          "thorax", "veine")

    # veine cave inférieure
    vci = [P(-0.026, -0.034, 1.240), P(-0.024, -0.020, 1.205)] + \
          [P(-0.022, yc(z, 0.028), z) for z in (1.17, 1.13, 1.09, 1.05)]
    f = vaisseau(vci, 0.0115, 0.0105)
    objet(f, "Veine_cave_inf", "veine_cave_inferieure", "Veine cave inférieure", "abdomen", "veine")
    bas_vci = vci[-1]
    f = Forme()
    f.tube([P(-0.022, yc(1.14, 0.028), 1.140), P(-0.045, yc(1.14, 0.020), 1.141), P(-0.064, yc(1.14, 0.010), 1.140)],
           rayons(0.0045, 0.004, 3))
    f.tube([P(-0.022, yc(1.14, 0.028), 1.140), P(0.000, yc(1.142, 0.052), 1.142), P(0.035, yc(1.14, 0.030), 1.143),
            P(0.064, yc(1.14, 0.010), 1.142)], rayons(0.0042, 0.004, 4))
    objet(f, "Veines_renales", "veines_renales", "Veines rénales", "abdomen", "veine")

    for s in (1, -1):
        G, nomc = COTES[s]
        nomf = nomc.replace("droit", "droite")
        # jugulaire interne
        f = vaisseau([mx((0.042, -0.026, 1.434), s), mx((0.036, -0.012, 1.465), s), mx((0.033, -0.002, 1.520), s),
                      mx((0.032, 0.006, 1.560), s), mx((0.031, 0.010, 1.572), s)], 0.0068, 0.0052)
        objet(f, f"Jugulaire_{G}", "jugulaire_interne", f"Veine jugulaire interne {nomf}", "tete", "veine", G)

        # subclavière + axillaire
        f = vaisseau([mx((0.042, -0.026, 1.434), s), mx((0.070, -0.020, 1.420), s), mx((0.100, -0.012, 1.408), s),
                      mx((0.126, -0.022, 1.385), s), mx((0.146, -0.006, 1.350), s), mx((0.155, 0.025, 1.330), s)],
                     0.0068, 0.0058)
        objet(f, f"Veine_subclaviere_{G}", "veine_subclaviere", f"Veines subclavière et axillaire {nomf}s",
              f"membre_sup_{G}", "veine", G)
        # basilique (face médiale)
        f = vaisseau([mx((0.155, 0.025, 1.330), s), mx((0.152, 0.040, 1.250), s), mx((0.158, 0.035, 1.150), s),
                      mx((0.175, 0.018, 1.110), s), mx((0.183, 0.020, 1.000), s), mx((0.195, 0.018, 0.880), s)],
                     0.0040, 0.0026)
        objet(f, f"Basilique_{G}", "veine_basilique", f"Veine basilique {nomf}", f"membre_sup_{G}", "veine", G)
        # céphalique (face latérale)
        f = vaisseau([mx((0.100, -0.012, 1.408), s), mx((0.130, -0.008, 1.395), s), mx((0.165, -0.010, 1.370), s),
                      mx((0.212, 0.016, 1.310), s), mx((0.225, 0.030, 1.250), s), mx((0.226, 0.024, 1.150), s),
                      mx((0.229, 0.015, 1.090), s), mx((0.240, 0.015, 1.000), s), mx((0.252, 0.012, 0.880), s)],
                     0.0034, 0.0024)
        objet(f, f"Cephalique_{G}", "veine_cephalique", f"Veine céphalique {nomf}", f"membre_sup_{G}", "veine", G)
        # médiane du coude
        f = vaisseau([mx((0.228, 0.016, 1.095), s), mx((0.202, 0.015, 1.106), s), mx((0.176, 0.018, 1.115), s)],
                     0.0028, 0.0028)
        objet(f, f"Mediane_coude_{G}", "veine_mediane_coude", f"Veine médiane du coude {nomf}",
              f"membre_sup_{G}", "veine", G)

        # iliaques (commune + externe)
        f = Forme()
        if s == 1:
            debut = [bas_vci, P(0.000, 0.006, 1.034), P(0.028, 0.010, 0.996)]
        else:
            debut = [bas_vci, P(-0.026, 0.008, 1.010), P(-0.030, 0.010, 0.996)]
        f.tube(debut + [mx((0.050, 0.008, 0.968), s), mx((0.070, -0.040, 0.948), s), mx((0.078, -0.060, 0.918), s)],
               rayons(0.0075, 0.0055, len(debut) + 3))
        objet(f, f"Veine_iliaque_{G}", "veine_iliaque", f"Veines iliaques {nomf}s (commune et externe)",
              "bassin", "veine", G)
        # fémorale
        f = vaisseau([mx((0.078, -0.060, 0.918), s), mx((0.081, -0.050, 0.850), s), mx((0.088, -0.020, 0.750), s),
                      mx((0.078, 0.020, 0.640), s), mx((0.088, 0.040, 0.570), s)], 0.0055, 0.0048)
        objet(f, f"Veine_femorale_{G}", "veine_femorale", f"Veine fémorale {nomf}", f"membre_inf_{G}", "veine", G)
        # poplitée + tibiale postérieure
        f = vaisseau([mx((0.088, 0.040, 0.570), s), mx((0.090, 0.045, 0.540), s), mx((0.091, 0.047, 0.500), s),
                      mx((0.092, 0.043, 0.455), s), mx((0.085, 0.037, 0.420), s), mx((0.080, 0.031, 0.250), s),
                      mx((0.070, 0.027, 0.100), s), mx((0.063, 0.022, 0.068), s)], 0.0048, 0.0026)
        objet(f, f"Veine_poplitee_{G}", "veine_poplitee", f"Veines poplitée et tibiale postérieure {nomf}s",
              f"membre_inf_{G}", "veine", G)
        # grande veine saphène (superficielle)
        f = vaisseau([mx((0.052, -0.060, 0.058), s), mx((0.054, -0.022, 0.085), s), mx((0.058, -0.002, 0.250), s),
                      mx((0.050, 0.012, 0.400), s), mx((0.045, 0.018, 0.500), s), mx((0.052, 0.004, 0.700), s),
                      mx((0.066, -0.052, 0.860), s), mx((0.075, -0.062, 0.898), s), mx((0.078, -0.060, 0.912), s)],
                     0.0028, 0.0034)
        objet(f, f"Grande_saphene_{G}", "grande_saphene", f"Grande veine saphène {nomf}",
              f"membre_inf_{G}", "veine", G)
    return coll
