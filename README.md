# Corps humain XR — anatomie couche par couche

Modèle pédagogique interactif du **corps humain**, visible dans le navigateur, en
**réalité augmentée** (téléphone Android et Meta Quest 3 en WebXR, iPhone et iPad avec AR Quick Look)
et en **réalité virtuelle** (WebXR).

Le corps est construit **couche par couche** dans Blender, par script :

| Étape | Couche | État |
|---|---|---|
| 1 | **Squelette** (88 pièces : os seuls ou groupes de petits os) | ✅ disponible |
| 2 | **Système sanguin** (cœur, 51 vaisseaux : grandes artères et veines) | ✅ disponible |
| 3 | **Système nerveux** (encéphale en 4 lobes, cervelet, tronc cérébral, moelle, 33 pièces) | ✅ disponible |
| 4 | **Organes** (appareils respiratoire, digestif et urinaire, thyroïde, surrénales : 25 pièces) | ✅ disponible |
| 5 | **Muscles** (61 pièces : tête et cou, tronc, diaphragme, membres) | ✅ disponible |
| 6 | **Peau** (enveloppe découpée en 8 zones, semi-transparente par défaut (40 %) ; les clics la traversent tant qu’elle n’est pas presque opaque) | ✅ disponible |

![Squelette](rendus/squelette.png) ![Système sanguin](rendus/sanguin.png) ![Système nerveux](rendus/nerveux.png) ![Organes](rendus/organes.png) ![Muscles](rendus/muscles.png) ![Peau](rendus/peau.png)

**En ligne :** https://saidnajah.github.io/corps-humain-xr/

## Fonctionnalités

- **Couches** : chaque système est un fichier `.glb` séparé, affiché / masqué par une case à cocher,
  avec un curseur d'**opacité** (pour voir à travers la peau ou les muscles).
- **Système sanguin** : cœur qui bat (≈ 72 / min, bouton pour l'arrêter), filtre **Cœur / Artères / Veines**.
- **Système nerveux** : hémisphères à circonvolutions découpés en lobes colorés (frontal, pariétal, temporal,
  occipital), cervelet, tronc cérébral, nerfs optiques, moelle dans le canal vertébral, queue de cheval,
  nerfs vagues, intercostaux, plexus brachial (médian, ulnaire, radial), fémoral, sciatique, tibial,
  fibulaire ; filtre **Encéphale / Moelle / Nerfs**.
- **Organes** : larynx, trachée et bronches, poumons découpés en lobes (3 à droite, 2 à gauche, avec
  l'empreinte du cœur), thyroïde, œsophage, foie, vésicule biliaire, estomac, rate, pancréas, duodénum,
  intestin grêle, gros intestin avec appendice, rectum, reins, surrénales, uretères, vessie ; filtre
  **Respiratoire / Digestif / Urinaire / Glandes**. Astuce : baisser l'opacité des organes pour voir le cœur.
- **Muscles** : sterno-cléido-mastoïdien, masséter, grand pectoral, trapèze, grand dorsal, érecteurs du
  rachis, droit de l'abdomen, oblique externe, diaphragme, deltoïde, biceps, brachial, triceps,
  brachioradial, fléchisseurs et extenseurs de l'avant-bras, fessiers, quadriceps, sartorius, adducteurs,
  ischio-jambiers, triceps sural et tendon d'Achille, tibial antérieur, long fibulaire ; filtre
  **Superficiels / Profonds** pour retirer la couche superficielle et voir les muscles profonds.
  Convention des atlas : sang riche en oxygène en rouge, pauvre en oxygène en bleu (les artères
  pulmonaires sont donc bleues et les veines pulmonaires rouges).
- **Régions** : tête, colonne, thorax, abdomen, bassin, membres supérieurs, membres inférieurs (la caméra cadre la région).
- **Sélection** : cliquer (ou toucher) un os le met en surbrillance et ouvre sa **fiche**
  (nom, nom latin, nombre, rôle, description, anecdote). **Isoler** n'affiche que cet os.
- **Recherche** par nom (« fémur », « atlas », « aorte », « saphène »…).
- **Vue éclatée** progressive, **rotation automatique**, survol à la souris avec le nom de l'os.
- **Décor : laboratoire d'anatomie** (bouton « Laboratoire » dans la section Vue) : sol carrelé,
  affiches anatomiques (rendus des couches), tableau blanc, horloge, armoires vitrées avec flacons,
  paillasse avec évier, microscope et verrerie, table d'examen, chariot de soins, lave-mains. Affiché sur
  PC et en VR (le corps est au centre de la salle), masqué en AR pour laisser voir la caméra.
- **Animations** :
  - **battements du cœur** (environ 72 par minute) ;
  - **respiration** (15 cycles par minute) : les poumons se dilatent vers le bas pendant que le diaphragme
    descend et s'aplatit, et la peau du thorax et de l'abdomen se soulève ;
  - **contraction d'un muscle** : bouton « Contracter » dans la fiche d'un muscle ; il raccourcit le long de
    son grand axe et s'épaissit, en boucle, jusqu'à « Relâcher ». Les os ne bougent pas : c'est une
    illustration simplifiée.
  Les boutons « Battements du cœur » et « Respiration » (section Vue) les activent ou les arrêtent.
- **AR (téléphone / Quest)** : détection du sol (hit-test WebXR), réticule pour poser le squelette,
  **maquette** (échelle 0,3) ou **taille réelle** (1,75 m), **Replacer**. Sur téléphone, l'interface
  HTML reste affichée par-dessus la caméra (dom-overlay).
- **AR sur iPhone / iPad** : Safari ne gère pas l'AR en WebXR. Le bouton « AR » ouvre une liste de
  couches (corps sans peau, squelette, sang, nerfs, organes, muscles, peau) ; chacune s'ouvre dans
  **AR Quick Look** d'Apple (fichiers USDZ), à taille réelle, posée sur le sol. Pas de fiches ni
  d'animations dans ce mode.
- **Sur PC** : le bouton « AR » affiche un **QR code** pour ouvrir le site sur un téléphone.
- **VR (casque)** : on se trouve dans le laboratoire, le corps devant soi.
  - **Se déplacer** : joystick droit poussé vers l'avant = un arc vert vise le sol, relâcher = téléportation
    (arc rouge : endroit interdit, dans un meuble ou dans le corps) ; joystick droit gauche/droite = pivoter
    de 30°.
  - **Menu flottant** (≈ 60 cm de large), affiché devant soi à l'entrée en VR, un peu à gauche du regard ;
    boutons **X ou A** pour le masquer ou le rappeler devant soi ; on vise avec une manette + gâchette :
    couches (affichage, opacité par pas de 25 %), régions, animations (cœur, respiration, contraction du
    muscle choisi), vue éclatée, isoler, décor du laboratoire, revenir devant le corps, désélectionner.
  - **Saisir une pièce** : viser un os, un organe, un muscle… et serrer la poignée. La pièce vient dans la
    main pour être tournée et examinée ; sa fiche s'affiche. En lâchant la poignée, elle revient à sa place.
  - Gâchette = choisir une pièce (fiche dans le panneau 3D) ; joystick gauche = tourner le corps, vue éclatée.
  - **Tester sans casque** : ouvrir la page avec `?emulateur` (par exemple
    `http://localhost:8765/?emulateur`) installe un casque Meta Quest 3 simulé
    ([IWER](https://github.com/meta-quest/immersive-web-emulation-runtime)) ; le bouton « ENTER VR » apparaît.

## Lancer

```powershell
python -m http.server 8765
```

Puis ouvrir `http://localhost:8765`. (Double-cliquer sur `index.html` ne marche pas : le navigateur
bloque le chargement des fichiers.)

**Sur Meta Quest** (câble USB, mode développeur activé) :

```powershell
adb reverse tcp:8765 tcp:8765
```

Puis ouvrir `http://localhost:8765` dans le navigateur du casque et appuyer sur **START AR** ou **ENTER VR**.

**Sur téléphone Android** : WebXR exige HTTPS. Le plus simple est la version en ligne (GitHub Pages).
En Wi-Fi local (`http://<IP-du-PC>:8765`), dans Chrome : `chrome://flags/#unsafely-treat-insecure-origin-as-secure`
→ ajouter `http://<IP-du-PC>:8765` → **Enabled** → **Relaunch**.
iPhone / iPad : Safari ne gère pas WebXR ; la vue 3D fonctionne et le bouton « AR » propose AR Quick Look
(fichiers `modeles/ar/*.usdz`).

## Modèle 3D (Blender)

Tout le modèle est **généré par script** : rien n'est sculpté à la main, il se reconstruit à l'identique.

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b -P blender/construire_corps.py
```

| Fichier | Contenu |
|---|---|
| `blender/construire_corps.py` | point d'entrée : construit les systèmes demandés, exporte un `.glb` par système, rend un aperçu, enregistre le `.blend` |
| `blender/commun.py` | outils de modélisation : ellipsoïdes, tubes lissés, plaques, remaillage voxel + lissage + allègement, matériaux |
| `blender/systemes/squelette.py` | le squelette (≈ 1,75 m) |
| `blender/systemes/sanguin.py` | le cœur et les vaisseaux, calés sur les repères du squelette |
| `blender/systemes/peau.py` | enveloppe calculée à partir des autres couches : réunion, remaillage en volume, gonflement de l'épaisseur des tissus sous-cutanés, lissage, découpe par région |
| `blender/systemes/muscles.py` | muscles fusiformes tendus d'os en os et nappes posées sur le squelette par lancer de rayons, puis repoussés hors des os |
| `blender/systemes/organes.py` | organes placés dans les cavités du squelette et autour des vaisseaux ; poumons remplis dans la cage puis lissés |
| `blender/systemes/nerveux.py` | encéphale (relief de sillons par bruit, découpe en lobes), moelle dans le canal vertébral, nerfs |
| `modeles/squelette.glb` | squelette, glTF compressé Draco (≈ 0,8 Mo, ≈ 220 000 triangles) |
| `modeles/sanguin.glb` | système sanguin (≈ 0,2 Mo, ≈ 53 000 triangles) |
| `modeles/peau.glb` | peau (≈ 0,2 Mo, ≈ 70 000 triangles) |
| `modeles/muscles.glb` | muscles (≈ 0,5 Mo, ≈ 138 000 triangles) |
| `modeles/organes.glb` | organes (≈ 0,2 Mo, ≈ 49 000 triangles) |
| `modeles/nerveux.glb` | système nerveux (≈ 0,4 Mo, ≈ 121 000 triangles) |
| `blender/construire_labo.py` | décor du laboratoire (formes simples regroupées par matériau) |
| `modeles/labo.glb` | laboratoire (≈ 0,15 Mo, ≈ 12 700 triangles) |
| `modeles/ar/*.usdz` | une couche par fichier pour AR Quick Look (iPhone, iPad), allégée (0,7 à 2,4 Mo) |
| `modeles/source/corps_humain.blend` | scène Blender complète (Blender 5.3), à ouvrir et retoucher |
| `rendus/*.png` | aperçus |

Sans argument, le script construit tous les systèmes disponibles (`--systemes squelette,sanguin,nerveux,organes,muscles,peau`) ; la construction complète prend environ 6 minutes. La peau est calculée à partir des autres couches : construisez-la avec elles.

Décor du laboratoire (indépendant du corps ; ses affiches reprennent les rendus des couches) :

```
blender -b --factory-startup -P blender/construire_labo.py
```

Fichiers USDZ pour l'iPhone, à refaire après chaque construction :

```
blender -b modeles/source/corps_humain.blend -P blender/exporter_usdz.py
```

Méthode : chaque os est assemblé à partir de formes simples (ellipsoïdes, tubes à section elliptique,
plaques épaisses), puis fusionné par un **remaillage voxel**, creusé par des **booléens** (orbites,
ouverture nasale, cotyle), lissé et allégé pour rester fluide en XR.

Repère : mètres, sujet debout en position anatomique, regard vers −Y dans Blender (vers la caméra dans
la page), côté gauche du sujet = +X. Hiérarchie : `Squelette` → `Region_<région>` → os.
Chaque os porte des propriétés personnalisées exportées dans les `extras` glTF :
`systeme`, `id` (clé de la fiche), `nom`, `region`, `cote` (`G` / `D`), et pour le système sanguin
`type` (`coeur`, `artere`, `veine`) et `anim` (`battement`), pour le système nerveux `type` (`encephale`,
`moelle`, `nerf`), pour les organes `type` (`respiratoire`, `digestif`, `urinaire`, `endocrine`), pour les muscles
`type` (`superficiel`, `profond`). Vaisseaux et nerfs sont des tubes lissés le long de trajets anatomiques ; un contrôle
dans Blender a vérifié qu'ils ne traversent pas les os (les racines nerveuses sortent par les foramens
intervertébraux).

## Ajouter une couche (étapes suivantes)

1. Écrire `blender/systemes/<couche>.py` avec un dictionnaire `META` (`id`, `nom`, `fichier`) et une
   fonction `construire(collection_parent)` qui crée les objets (mêmes propriétés `systeme`, `id`, `nom`, `region`, `cote`).
2. L'ajouter à `SYSTEMES_CONNUS` dans `blender/construire_corps.py`, puis lancer
   `blender -b -P blender/construire_corps.py -- --systemes squelette,<couche>`.
3. Écrire les fiches dans `data/<couche>.json` (mêmes champs que `data/squelette.json`).
4. Dans `data/couches.json`, passer `"disponible": true` pour la couche (et, si besoin, une liste `types`
   pour afficher des filtres, comme Cœur / Artères / Veines).

L'application n'a pas besoin d'être modifiée : elle charge toutes les couches disponibles.

## Structure

```
index.html            page (three.js 0.160 via importmap)
css/style.css         interface
js/app.js             scène, couches, sélection, fiches, vue éclatée, WebXR (AR + VR)
data/couches.json     liste des couches (ordre : de la plus profonde à la plus superficielle)
data/squelette.json   fiches des os (28 fiches)
data/sanguin.json     fiches du cœur et des vaisseaux (31 fiches)
data/nerveux.json     fiches de l'encéphale, de la moelle et des nerfs (19 fiches)
data/organes.json     fiches des organes (19 fiches)
data/muscles.json     fiches des muscles et tendons (28 fiches)
data/peau.json        fiche de la peau
modeles/              fichiers .glb (un par couche) + source Blender
modeles/ar/           fichiers .usdz pour AR Quick Look (iPhone, iPad)
img/                  QR code du site, vignettes du menu AR
blender/              scripts de construction
rendus/               aperçus
```

## Tests (10 déc. 2026)

| Fonction | Statut |
|---|---|
| Chargement, couches, opacité, régions, recherche, sélection, fiche, isoler, vue éclatée | ✅ testé (Chrome PC) |
| Système sanguin : affichage, fiches, filtre cœur / artères / veines, recherche | ✅ testé (Chrome PC) |
| Système nerveux : affichage, fiches, filtre encéphale / moelle / nerfs, recherche | ✅ testé (Chrome PC) |
| Organes : affichage, fiches, filtre par appareil, recherche | ✅ testé (Chrome PC) |
| Muscles : affichage, fiches, filtre superficiels / profonds, recherche | ✅ testé (Chrome PC) |
| Peau : affichage transparent, opacité, fiche, régions | ✅ testé (Chrome PC) |
| Animations : respiration, contraction d'un muscle | ✅ testé (Chrome PC) |
| AR sur téléphone Android (hit-test, pose, maquette / taille réelle, sélection au doigt) | ⏳ à tester |
| AR / VR sur Meta Quest 3 (manettes, panneau 3D, joysticks) | ⏳ à tester |
| AR sur iPhone / iPad (AR Quick Look) | ⏳ à tester (fichiers USDZ vérifiés : axe Y, mètres, noms ASCII) |
| Menu AR sur PC (QR code) | ✅ testé (Chrome PC) |
| Décor laboratoire : affichage, bouton marche / arrêt | ✅ testé (Chrome PC) |
| VR : téléportation, rotation par crans, menu main gauche, saisie et retour des pièces | ✅ testé avec l'émulateur IWER (Quest 3 simulé) ; ⏳ à tester sur un vrai casque |

## Avertissement

Modèle pédagogique simplifié : formes et proportions sont approximatives. Les fiches sont un
contenu provisoire, à valider par l'enseignant.
