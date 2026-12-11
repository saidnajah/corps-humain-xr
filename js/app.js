// Corps humain XR — visualisation des couches anatomiques (three.js + WebXR)
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { VRButton } from 'three/addons/webxr/VRButton.js';
import { ARButton } from 'three/addons/webxr/ARButton.js';
import { XRControllerModelFactory } from 'three/addons/webxr/XRControllerModelFactory.js';

const $ = (id) => document.getElementById(id);

// outil de test : ?emulateur installe un casque Meta Quest 3 simulé (IWER) pour essayer la VR sans casque
if (new URLSearchParams(location.search).has('emulateur')) {
  const { XRDevice, metaQuest3 } = await import('https://unpkg.com/iwer@2.9.2/build/iwer.module.js');
  window.xrDevice = new XRDevice(metaQuest3);
  window.xrDevice.installRuntime({ forceInstall: true });
}

const REGIONS = [
  ['tout', 'Tout'], ['tete', 'Tête'], ['colonne', 'Colonne'], ['thorax', 'Thorax'],
  ['abdomen', 'Abdomen'], ['bassin', 'Bassin'], ['membre_sup', 'Membres sup.'], ['membre_inf', 'Membres inf.'],
];
const COULEUR_SELECTION = new THREE.Color(0x3d8bff);
const NOMS_TYPES = { coeur: 'Cœur', artere: 'Artère', veine: 'Veine', encephale: 'Encéphale', moelle: 'Moelle spinale', nerf: 'Nerf',
  respiratoire: 'Appareil respiratoire', digestif: 'Appareil digestif', urinaire: 'Appareil urinaire', endocrine: 'Glande endocrine',
  superficiel: 'Muscle superficiel', profond: 'Muscle profond', peau: 'Peau' };

// ------------------------------------------------------------------ état
const etat = {
  couches: [],            // {def, groupe, meshes[], visible, opacite, fiches}
  meshes: [],             // tous les maillages sélectionnables
  selection: null,
  region: 'tout',
  isole: false,
  eclate: 0, eclateCible: 0,
  rotationAuto: false,
  battements: true,       // animation du cœur
  respiration: true,      // poumons, diaphragme, peau du tronc
  labo: true,             // décor : laboratoire d'anatomie
  contraction: null,      // maillages du muscle en cours de contraction
  xr: null,               // null | 'vr' | 'ar'
  arPose: false,
  echelleAR: 0.3,
};

// ------------------------------------------------------------------ scène
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.85;
renderer.xr.enabled = true;
document.body.prepend(renderer.domElement);

const scene = new THREE.Scene();
const FOND = new THREE.Color(0x0d1117);
scene.background = FOND;
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(renderer), 0.04).texture;
scene.environmentIntensity = 0.5;

const camera = new THREE.PerspectiveCamera(38, innerWidth / innerHeight, 0.01, 50);
const VUE_INITIALE = { pos: new THREE.Vector3(1.1, 1.35, 3.0), cible: new THREE.Vector3(0, 0.92, 0) };
camera.position.copy(VUE_INITIALE.pos);
// en VR, la caméra et les manettes sont portées par le « joueur » : le déplacer téléporte l'utilisateur
const joueur = new THREE.Group();
joueur.name = 'Joueur';
joueur.add(camera);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(VUE_INITIALE.cible);
controls.enableDamping = true;
controls.minDistance = 0.15;
controls.maxDistance = 8;
controls.update();

scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x2a2118, 0.4));
const soleil = new THREE.DirectionalLight(0xffffff, 1.1);
soleil.position.set(1.5, 3, 2);
scene.add(soleil);

// sol (masqué en AR)
const sol = new THREE.Group();
const disque = new THREE.Mesh(new THREE.CircleGeometry(1.2, 64),
  new THREE.MeshStandardMaterial({ color: 0x161b22, roughness: 0.95 }));
disque.rotation.x = -Math.PI / 2;
sol.add(disque);
const grille = new THREE.PolarGridHelper(1.2, 8, 6, 64, 0x30363d, 0x30363d);
grille.position.y = 0.001;
sol.add(grille);
scene.add(sol);
scene.add(joueur);

// éclairage du corps (suit le corps) : projecteur d'examen, contre-jour bleuté qui détache la silhouette
// du décor, ombre douce au sol qui l'ancre dans la salle
const eclairage = new THREE.Group();
eclairage.name = 'Eclairage_corps';
const projecteur = new THREE.SpotLight(0xfff6ec, 7, 0, 0.55, 0.75, 1);
projecteur.position.set(0, 2.5, 0.35);
projecteur.target.position.set(0, 0.9, 0.05);
const contreJour = new THREE.DirectionalLight(0xcfe0ff, 0.9);
contreJour.position.set(-1.2, 2.4, -2.2);
contreJour.target.position.set(0, 1, 0);
const toileOmbre = document.createElement('canvas');
toileOmbre.width = toileOmbre.height = 128;
{
  const g = toileOmbre.getContext('2d');
  const d = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  d.addColorStop(0, 'rgba(0,0,0,0.55)');
  d.addColorStop(0.5, 'rgba(0,0,0,0.25)');
  d.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = d;
  g.fillRect(0, 0, 128, 128);
}
const ombre = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 0.8).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(toileOmbre), transparent: true, depthWrite: false }));
ombre.position.y = 0.004;
ombre.renderOrder = -1;
eclairage.add(projecteur, projecteur.target, contreJour, contreJour.target, ombre);
scene.add(eclairage);

// décor : laboratoire d'anatomie (modeles/labo.glb), affiché sur PC et en VR, masqué en AR
const labo = new THREE.Group();
labo.name = 'Labo';
scene.add(labo);
function majDecor() {
  const ar = etat.xr === 'ar';
  labo.visible = etat.labo && !ar;
  eclairage.visible = !ar;
  sol.visible = !etat.labo && !ar;
  scene.background = ar ? null : (etat.labo ? FOND_LABO : FOND);
  controls.maxDistance = etat.labo ? 4.2 : 8;   // rester dans la salle
}
const FOND_LABO = new THREE.Color(0xdfe5e4);

// le corps : contient une sous-scène par couche
const corps = new THREE.Group();
corps.name = 'Corps';
scene.add(corps);

// ------------------------------------------------------------------ chargement
const draco = new DRACOLoader().setDecoderPath('https://unpkg.com/three@0.160.0/examples/jsm/libs/draco/gltf/');
const loader = new GLTFLoader().setDRACOLoader(draco);

async function chargerJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} : ${r.status}`);
  return r.json();
}

async function demarrer() {
  const defs = await chargerJSON('data/couches.json');
  for (const def of defs) {
    const couche = { def, groupe: new THREE.Group(), meshes: [], visible: def.disponible, opacite: (def.opacite ?? 100) / 100, fiches: {},
      typesMasques: new Set() };
    couche.groupe.name = def.id;
    corps.add(couche.groupe);
    etat.couches.push(couche);
  }
  construireUICouches();
  construireRegions();
  await Promise.all(etat.couches.filter((c) => c.def.disponible).map(chargerCouche));
  preparerRespiration();
  loader.loadAsync('modeles/labo.glb').then((g) => { labo.add(g.scene); majDecor(); })
    .catch((e) => console.warn('décor non chargé', e));
  $('chargement').hidden = true;
  construireListe();
  appliquerVisibilite();
}

async function chargerCouche(couche) {
  const [gltf, fiches] = await Promise.all([
    loader.loadAsync(couche.def.fichier),
    chargerJSON(couche.def.fiches).catch(() => ({})),
  ]);
  couche.fiches = fiches;
  couche.groupe.add(gltf.scene);
  gltf.scene.updateMatrixWorld(true);
  const centre = new THREE.Vector3();
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    const info = trouverInfo(o);
    o.material = o.material.clone();
    o.userData.info = info;
    o.userData.couche = couche;
    o.userData.emissiveBase = o.material.emissive ? o.material.emissive.clone() : null;
    o.userData.posOrigine = o.position.clone();
    o.userData.echelleOrigine = o.scale.clone();
    o.userData.quatOrigine = o.quaternion.clone();
    // direction d'éclatement, calculée dans le repère du corps
    o.geometry.computeBoundingSphere();
    centre.copy(o.geometry.boundingSphere.center).applyMatrix4(o.matrixWorld);
    corps.worldToLocal(centre);
    const dir = new THREE.Vector3(centre.x * 1.4, (centre.y - 0.05) * 0.35, centre.z * 1.4); // les pieds restent au sol
    if (info.region === 'colonne' || info.id === 'sternum') dir.z += centre.z >= 0 ? 0.04 : -0.08;
    // convertir la direction dans le repère du parent du maillage
    const inv = new THREE.Matrix4().copy(o.parent.matrixWorld).invert();
    const m3 = new THREE.Matrix3().setFromMatrix4(inv);
    o.userData.dirEclate = dir.applyMatrix3(m3);
    couche.meshes.push(o);
    etat.meshes.push(o);
  });
}

function trouverInfo(o) {
  for (let p = o; p; p = p.parent) {
    if (p.userData && p.userData.id) return p.userData;
  }
  return { id: '', nom: o.name };
}

// ------------------------------------------------------------------ interface : couches
function construireUICouches() {
  const ul = $('couches');
  ul.innerHTML = '';
  for (const c of etat.couches) {
    const li = document.createElement('li');
    if (!c.def.disponible) li.className = 'indispo';
    li.innerHTML = `
      <div class="ligne">
        <span class="pastille" style="background:${c.def.couleur}"></span>
        <label><input type="checkbox" ${c.visible ? 'checked' : ''} ${c.def.disponible ? '' : 'disabled'}> ${c.def.nom}</label>
        ${c.def.disponible ? '' : '<span class="badge">à venir</span>'}
      </div>
      ${c.def.disponible ? `<input type="range" min="0" max="100" value="${c.def.opacite ?? 100}" title="Opacité">` : ''}
      ${c.def.disponible && c.def.types ? `<div class="puces types">${c.def.types.map((t) =>
        `<button class="on" data-type="${t.id}">${t.nom}</button>`).join('')}</div>` : ''}`;
    li.title = c.def.description || '';
    const cb = li.querySelector('input[type=checkbox]');
    cb.addEventListener('change', () => { c.visible = cb.checked; appliquerVisibilite(); });
    const rg = li.querySelector('input[type=range]');
    if (rg) rg.addEventListener('input', () => { c.opacite = rg.value / 100; appliquerVisibilite(); });
    for (const b of li.querySelectorAll('.types button')) {
      b.addEventListener('click', () => {
        const t = b.dataset.type;
        if (c.typesMasques.has(t)) c.typesMasques.delete(t); else c.typesMasques.add(t);
        b.classList.toggle('on', !c.typesMasques.has(t));
        appliquerVisibilite();
      });
    }
    ul.appendChild(li);
  }
}

function construireRegions() {
  const div = $('regions');
  for (const [id, nom] of REGIONS) {
    const b = document.createElement('button');
    b.textContent = nom;
    b.dataset.region = id;
    if (id === etat.region) b.classList.add('on');
    b.addEventListener('click', () => choisirRegion(id));
    div.appendChild(b);
  }
}

function choisirRegion(id) {
  etat.region = id;
  for (const b of $('regions').children) b.classList.toggle('on', b.dataset.region === id);
  appliquerVisibilite();
  construireListe();
  // cadrer la région choisie
  if (etat.xr) return;
  if (id === 'tout') { animerVue(VUE_INITIALE.pos.clone(), VUE_INITIALE.cible.clone()); return; }
  const boite = new THREE.Box3();
  for (const m of etat.meshes) if (m.visible) boite.expandByObject(m);
  if (!boite.isEmpty()) {
    const sphere = boite.getBoundingSphere(new THREE.Sphere());
    const dir = camera.position.clone().sub(controls.target).normalize();
    animerVue(sphere.center.clone().addScaledVector(dir, Math.max(0.4, sphere.radius * 3)), sphere.center.clone());
  }
}

function appliquerVisibilite() {
  for (const c of etat.couches) {
    for (const m of c.meshes) {
      const info = m.userData.info;
      let v = c.visible && c.opacite > 0.01 && !c.typesMasques.has(info.type);
      if (etat.region !== 'tout' && info.region !== etat.region) v = false;
      if (etat.isole && etat.selection && !memeOs(m, etat.selection)) v = false;
      m.visible = v;
      const mat = m.material;
      const transparent = c.opacite < 0.99;
      if (mat.transparent !== transparent) { mat.transparent = transparent; mat.needsUpdate = true; }
      mat.opacity = c.opacite;
      mat.depthWrite = !transparent;
    }
  }
}

// deux maillages « du même os » : même nom (ex. les 2 parties d'un même objet)
const memeOs = (a, b) => a === b || (a.userData.info.nom && a.userData.info.nom === b.userData.info.nom);

// ------------------------------------------------------------------ liste et recherche
function normaliser(t) {
  return t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/œ/g, 'oe').replace(/æ/g, 'ae');
}

function construireListe() {
  const q = normaliser($('recherche').value.trim());
  const ul = $('liste');
  ul.innerHTML = '';
  const vus = new Set();
  const items = etat.meshes
    .filter((m) => etat.region === 'tout' || m.userData.info.region === etat.region)
    .filter((m) => {
      const info = m.userData.info;
      if (vus.has(info.nom)) return false;
      vus.add(info.nom);
      const fiche = m.userData.couche.fiches[info.id] || {};
      return !q || normaliser(`${info.nom} ${fiche.titre || ''} ${fiche.latin || ''}`).includes(q);
    })
    .sort((a, b) => a.userData.info.nom.localeCompare(b.userData.info.nom, 'fr', { numeric: true }));
  for (const m of items.slice(0, 200)) {
    const li = document.createElement('li');
    li.textContent = m.userData.info.nom;
    if (etat.selection && memeOs(m, etat.selection)) li.classList.add('on');
    li.addEventListener('click', () => { selectionner(m); centrerSur(m); });
    ul.appendChild(li);
  }
  if (!items.length) ul.innerHTML = '<li><small>Aucun résultat</small></li>';
}
$('recherche').addEventListener('input', construireListe);

// ------------------------------------------------------------------ sélection et fiche
function surligner(m, actif) {
  const mat = m.material;
  if (!m.userData.couleurBase) m.userData.couleurBase = mat.color.clone();
  if (actif) {
    mat.color.copy(m.userData.couleurBase).lerp(COULEUR_SELECTION, 0.6);
    if (mat.emissive) { mat.emissive.copy(COULEUR_SELECTION); mat.emissiveIntensity = 0.25; }
  } else {
    mat.color.copy(m.userData.couleurBase);
    if (mat.emissive) { mat.emissive.copy(m.userData.emissiveBase); mat.emissiveIntensity = 1; }
  }
}

function selectionner(m) {
  if (etat.selection) etat.meshes.filter((x) => memeOs(x, etat.selection)).forEach((x) => surligner(x, false));
  etat.selection = m;
  if (!m) {
    $('fiche').hidden = true;
    majCadrage();
    arreterContraction();
    etat.isole = false;
    $('btnIsoler').classList.remove('on');
    appliquerVisibilite();
    majPanneau3D();
    construireListe();
    return;
  }
  etat.meshes.filter((x) => memeOs(x, m)).forEach((x) => surligner(x, true));
  const info = m.userData.info;
  const couche = m.userData.couche;
  const f = couche.fiches[info.id] || {};
  $('ficheCouche').textContent = couche.def.nom + (NOMS_TYPES[info.type] ? ` · ${NOMS_TYPES[info.type]}` : '');
  $('ficheTitre').textContent = info.nom;
  $('ficheLatin').textContent = f.latin || '';
  $('ficheNombre').textContent = f.nombre || '—';
  $('ficheRole').textContent = f.role || '—';
  $('ficheDetail').textContent = f.detail || '—';
  $('ficheAnecdote').textContent = f.anecdote || '—';
  $('btnContracter').hidden = !estContractile(m);
  arreterContraction();
  $('fiche').hidden = false;
  majCadrage();
  if (etat.isole) appliquerVisibilite();
  majPanneau3D();
  for (const li of $('liste').children) li.classList.toggle('on', li.textContent === info.nom);
}

$('ficheFermer').addEventListener('click', () => selectionner(null));
$('btnIsoler').addEventListener('click', () => {
  etat.isole = !etat.isole;
  $('btnIsoler').classList.toggle('on', etat.isole);
  $('btnIsoler').textContent = etat.isole ? 'Tout afficher' : 'Isoler';
  appliquerVisibilite();
});
$('btnCentrer').addEventListener('click', () => etat.selection && centrerSur(etat.selection));

// ------------------------------------------------------------------ caméra
let anim = null;
function animerVue(pos, cible, duree = 700) {
  anim = { t0: performance.now(), duree, p0: camera.position.clone(), c0: controls.target.clone(), p1: pos, c1: cible };
}
function centrerSur(m) {
  if (etat.xr) return;
  const sphere = new THREE.Box3().setFromObject(m).getBoundingSphere(new THREE.Sphere());
  const dist = Math.max(0.25, sphere.radius * 3.2);
  const dir = camera.position.clone().sub(controls.target).normalize();
  animerVue(sphere.center.clone().addScaledVector(dir, dist), sphere.center.clone());
}
$('btnRecentrer').addEventListener('click', () => animerVue(VUE_INITIALE.pos.clone(), VUE_INITIALE.cible.clone()));
$('btnRotation').addEventListener('click', () => {
  etat.rotationAuto = !etat.rotationAuto;
  $('btnRotation').classList.toggle('on', etat.rotationAuto);
});
$('btnBattements').addEventListener('click', () => {
  etat.battements = !etat.battements;
  $('btnBattements').classList.toggle('on', etat.battements);
});
$('btnLabo').addEventListener('click', () => {
  etat.labo = !etat.labo;
  $('btnLabo').classList.toggle('on', etat.labo);
  majDecor();
});
$('btnRespiration').addEventListener('click', () => {
  etat.respiration = !etat.respiration;
  $('btnRespiration').classList.toggle('on', etat.respiration);
});
$('btnContracter').addEventListener('click', () => {
  if (etat.contraction) { arreterContraction(); return; }
  if (!etat.selection || !estContractile(etat.selection)) return;
  etat.contraction = { meshes: etat.meshes.filter((x) => memeOs(x, etat.selection)), t0: performance.now() };
  for (const m of etat.contraction.meshes) { preparerAxe(m); m.matrixAutoUpdate = false; }
  $('btnContracter').classList.add('on');
  $('btnContracter').textContent = 'Relâcher';
});
$('eclate').addEventListener('input', (e) => { etat.eclateCible = e.target.value / 100; });
$('replier').addEventListener('click', () => {
  const p = $('panneau');
  p.classList.toggle('replie');
  $('replier').textContent = p.classList.contains('replie') ? '+' : '–';
  majCadrage();
});

// Cadrage : le corps est centré dans la partie de l'écran que ne couvrent ni le panneau (à gauche) ni la
// fiche (à droite) ; sur un petit écran, le panneau démarre replié.
function majCadrage() {
  if (etat.xr) return;
  const W = innerWidth, H = innerHeight;
  if (W <= 480) { camera.clearViewOffset(); return; }
  const p = $('panneau'), f = $('fiche');
  const gauche = p.classList.contains('replie') ? 0 : p.getBoundingClientRect().right;
  const droite = f.hidden ? W : f.getBoundingClientRect().left;
  const dx = Math.max(-W / 4, Math.min(W / 4, (gauche + droite) / 2 - W / 2));
  camera.setViewOffset(W, H, -dx, 0, W, H);
}
if (innerWidth < 720) {
  $('panneau').classList.add('replie');
  $('replier').textContent = '+';
}

// ------------------------------------------------------------------ pointage (souris / doigt)
const raycaster = new THREE.Raycaster();
const pointeur = new THREE.Vector2();
let appui = null;

// une couche très transparente ne bloque pas les clics ; la peau seulement quand elle est presque opaque,
// pour pouvoir choisir les organes à travers elle
function cibles() {
  return etat.meshes.filter((m) => m.visible && m.userData.couche.opacite > (m.userData.couche.def.id === 'peau' ? 0.6 : 0.25));
}
function toucher(rc) {
  const hit = rc.intersectObjects(cibles(), false)[0];
  return hit ? hit.object : null;
}
function rayonEcran(e) {
  pointeur.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  raycaster.setFromCamera(pointeur, camera);
}

renderer.domElement.addEventListener('pointerdown', (e) => { appui = { x: e.clientX, y: e.clientY }; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!appui || etat.xr) return;
  const d = Math.hypot(e.clientX - appui.x, e.clientY - appui.y);
  appui = null;
  if (d > 6) return; // c'était une rotation
  rayonEcran(e);
  const m = toucher(raycaster);
  selectionner(m);
});

let dernierSurvol = 0;
renderer.domElement.addEventListener('pointermove', (e) => {
  if (e.pointerType !== 'mouse' || etat.xr) return;
  const t = performance.now();
  if (t - dernierSurvol < 50) return;
  dernierSurvol = t;
  rayonEcran(e);
  const m = toucher(raycaster);
  const bulle = $('bulle');
  if (m) {
    bulle.textContent = m.userData.info.nom;
    bulle.style.left = `${e.clientX}px`;
    bulle.style.top = `${e.clientY}px`;
    bulle.hidden = false;
    renderer.domElement.style.cursor = 'pointer';
  } else {
    bulle.hidden = true;
    renderer.domElement.style.cursor = '';
  }
});
renderer.domElement.addEventListener('pointerleave', () => { $('bulle').hidden = true; });

// ------------------------------------------------------------------ WebXR
const ui = $('ui');
// un toucher sur l'interface HTML (dom-overlay) ne doit pas déclencher de « select » XR
for (const el of ui.querySelectorAll('.carte')) el.addEventListener('beforexrselect', (e) => e.preventDefault());

const xrbtns = $('xrbtns');
// Casque branché à un PC (HTC Vive, Index, Quest en Link… via SteamVR / OpenXR) : la résolution conseillée
// par SteamVR est très élevée pour un navigateur ; on rend à 75 % pour garder 90 images/s et une image stable.
// Le navigateur du Quest (autonome) garde sa résolution par défaut.
const VR_SUR_PC = /Windows NT|Macintosh/.test(navigator.userAgent) && !/OculusBrowser|Quest/.test(navigator.userAgent);
if (VR_SUR_PC) renderer.xr.setFramebufferScaleFactor(0.75);
const vrBtn = VRButton.createButton(renderer, { optionalFeatures: ['local-floor', 'bounded-floor', 'hand-tracking'] });
const arBtn = ARButton.createButton(renderer, {
  optionalFeatures: ['hit-test', 'local-floor', 'dom-overlay', 'hand-tracking'],
  domOverlay: { root: ui },
});
arBtn.classList.add('primary');
xrbtns.append(arBtn, vrBtn);

// Message à l'écran : sur un casque branché au PC (HTC, Index…), on ne voit pas la console ; on affiche
// l'avancement de l'entrée en VR et toute erreur, pour pouvoir la signaler.
const messageXR = document.createElement('div');
messageXR.id = 'messageXR';
messageXR.hidden = true;
document.body.append(messageXR);
let minuterieMessage = 0;
function afficherMessageXR(texte, erreur = false, duree = 0) {
  messageXR.textContent = texte;
  messageXR.classList.toggle('erreur', erreur);
  messageXR.hidden = false;
  clearTimeout(minuterieMessage);
  if (duree) minuterieMessage = setTimeout(() => { messageXR.hidden = true; }, duree);
}
let attenteVR = 0;
vrBtn.addEventListener('click', () => {
  if (renderer.xr.isPresenting) return;
  afficherMessageXR('Démarrage de la VR… mettez le casque.');
  clearTimeout(attenteVR);
  attenteVR = setTimeout(() => {
    if (!renderer.xr.isPresenting) afficherMessageXR("Le casque n'a pas répondu. Vérifiez que SteamVR est lancé, "
      + 'que le casque est réveillé (sur la tête) et que SteamVR est le runtime OpenXR, puis réessayez.', true);
  }, 12000);
});
const erreurXR = (e) => {
  const err = e.reason ?? e.error ?? e;
  const texte = `${err?.name ?? 'Erreur'} : ${err?.message ?? err}`;
  console.error(err);
  afficherMessageXR(`Erreur : ${texte}`, true);
};
addEventListener('unhandledrejection', erreurXR);
addEventListener('error', erreurXR);

// ------------------------------------------------------------------ AR sans WebXR
// iPhone / iPad : Safari ne gère pas l'AR en WebXR ; on propose AR Quick Look avec des fichiers USDZ.
// Autres appareils sans AR (PC) : un QR code pour ouvrir le site sur un téléphone.
const COUCHES_AR = [
  ['corps', 'Corps sans peau', 'organes'], ['squelette', 'Squelette', 'squelette'],
  ['sanguin', 'Système sanguin', 'sanguin'], ['nerveux', 'Système nerveux', 'nerveux'],
  ['organes', 'Organes', 'organes'], ['muscles', 'Muscles', 'muscles'], ['peau', 'Peau', 'peau'],
];
const quickLook = !!document.createElement('a').relList?.supports?.('ar');
for (const [fichier, nom, vignette] of COUCHES_AR) {
  const a = document.createElement('a');
  a.rel = 'ar';                                  // l'image doit être le premier enfant du lien
  a.href = `modeles/ar/${fichier}.usdz`;
  a.innerHTML = `<img src="img/${vignette}.jpg" alt=""><span>${nom}</span>`;
  $('arListe').append(a);
}
function ouvrirMenuAR() {
  $('arIOS').hidden = !quickLook;
  $('arPC').hidden = quickLook;
  $('arMenu').hidden = false;
}
$('arMenuFermer').addEventListener('click', () => { $('arMenu').hidden = true; });
(async () => {
  let webxrAR = false;
  try { webxrAR = !!(await navigator.xr?.isSessionSupported('immersive-ar')); } catch { /* non géré */ }
  if (webxrAR) return;                       // Android : le bouton AR WebXR reste
  const b = document.createElement('button');
  b.className = 'primary';
  b.id = 'btnARMenu';
  b.textContent = 'AR';
  b.style.cssText = vrBtn.style.cssText;   // même apparence que les boutons WebXR
  b.style.display = '';
  b.style.opacity = '1';
  b.style.cursor = 'pointer';
  b.style.background = 'rgba(31, 111, 235, 0.85)';
  b.addEventListener('click', ouvrirMenuAR);
  arBtn.replaceWith(b);
})();

// réticule de pose (AR)
const reticule = new THREE.Mesh(new THREE.RingGeometry(0.07, 0.09, 40).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ color: 0x58a6ff }));
reticule.matrixAutoUpdate = false;
reticule.visible = false;
scene.add(reticule);
let sourceHitTest = null;
let hitTestDemande = false;

// manettes
const factory = new XRControllerModelFactory();
const manettes = [];
const rayonGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 0, -1)]);
for (let i = 0; i < 2; i++) {
  const c = renderer.xr.getController(i);
  const rayon = new THREE.Line(rayonGeo, new THREE.LineBasicMaterial({ color: 0x58a6ff }));
  rayon.scale.z = 3;
  rayon.visible = false;
  c.add(rayon);
  c.userData.rayon = rayon;
  c.addEventListener('connected', (e) => {
    c.userData.source = e.data;
    rayon.visible = e.data.targetRayMode === 'tracked-pointer';
  });
  c.addEventListener('disconnected', () => {
    c.userData.source = null; rayon.visible = false;
  });
  c.addEventListener('select', () => surSelectXR(c));
  c.addEventListener('squeezestart', () => saisir(c));
  c.addEventListener('squeezeend', () => lacher(c));
  joueur.add(c);
  const g = renderer.xr.getControllerGrip(i);
  g.add(factory.createControllerModel(g));
  joueur.add(g);
  manettes.push(c);
}

const mat4 = new THREE.Matrix4();
function rayonManette(c) {
  mat4.identity().extractRotation(c.matrixWorld);
  raycaster.ray.origin.setFromMatrixPosition(c.matrixWorld);
  raycaster.ray.direction.set(0, 0, -1).applyMatrix4(mat4);
}

function surSelectXR(c) {
  if (etat.xr === 'ar' && !etat.arPose) { poserAR(); return; }
  rayonManette(c);
  if (etat.xr === 'vr' && cliquerMenuVR(c)) return;
  const m = toucher(raycaster);
  if (m) selectionner(m);
}

function poserAR() {
  if (reticule.visible) {
    corps.position.setFromMatrixPosition(reticule.matrix);
  } else { // pas de hit-test : poser 1 m devant l'utilisateur
    const cam = renderer.xr.getCamera();
    const dir = new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion);
    dir.y = 0; dir.normalize();
    corps.position.copy(cam.position).addScaledVector(dir, 1.0);
    corps.position.y = cam.position.y - 1.3;
  }
  // tourner le corps vers l'utilisateur
  const cam = renderer.xr.getCamera();
  corps.rotation.y = Math.atan2(cam.position.x - corps.position.x, cam.position.z - corps.position.z);
  corps.scale.setScalar(etat.echelleAR);
  corps.visible = true;
  etat.arPose = true;
  $('arTexte').textContent = 'Touchez un os ou un vaisseau pour afficher sa fiche.';
  placerPanneau3D();
}

$('btnEchelle').addEventListener('click', () => {
  etat.echelleAR = etat.echelleAR < 1 ? 1 : 0.3;
  $('btnEchelle').textContent = etat.echelleAR < 1 ? 'Taille réelle' : 'Maquette';
  if (etat.arPose) { corps.scale.setScalar(etat.echelleAR); placerPanneau3D(); }
});
$('btnReplacer').addEventListener('click', () => {
  etat.arPose = false;
  corps.visible = false;
  $('arTexte').textContent = "Visez le sol, puis touchez l'écran pour poser le corps.";
});

// panneau d'information 3D (casques sans interface HTML)
const toile = document.createElement('canvas');
toile.width = 1024; toile.height = 760;
const texture = new THREE.CanvasTexture(toile);
texture.colorSpace = THREE.SRGBColorSpace;
const panneau3D = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.46),
  new THREE.MeshBasicMaterial({ map: texture, transparent: true }));
panneau3D.visible = false;
scene.add(panneau3D);

function lignes(ctx, texte, x, y, largeur, hauteurLigne) {
  const mots = texte.split(' ');
  let ligne = '';
  for (const mot of mots) {
    const essai = ligne ? `${ligne} ${mot}` : mot;
    if (ctx.measureText(essai).width > largeur && ligne) {
      ctx.fillText(ligne, x, y); y += hauteurLigne; ligne = mot;
    } else ligne = essai;
  }
  if (ligne) { ctx.fillText(ligne, x, y); y += hauteurLigne; }
  return y;
}

function majPanneau3D() {
  const ctx = toile.getContext('2d');
  ctx.clearRect(0, 0, toile.width, toile.height);
  ctx.fillStyle = 'rgba(13,17,23,0.9)';
  ctx.strokeStyle = '#30363d';
  ctx.lineWidth = 4;
  ctx.beginPath(); ctx.roundRect(4, 4, toile.width - 8, toile.height - 8, 28); ctx.fill(); ctx.stroke();
  const m = etat.selection;
  ctx.fillStyle = '#58a6ff'; ctx.font = '600 30px system-ui, sans-serif';
  if (!m) {
    ctx.fillText('CORPS HUMAIN XR', 40, 70);
    ctx.fillStyle = '#e6edf3'; ctx.font = '36px system-ui, sans-serif';
    let y = lignes(ctx, 'Visez un élément avec la manette et appuyez sur la gâchette pour afficher sa fiche.', 40, 140, 940, 48);
    ctx.fillStyle = '#8b949e'; ctx.font = '30px system-ui, sans-serif';
    y = lignes(ctx, 'Joystick droit : pousser pour viser le sol et se téléporter, gauche/droite pour pivoter. Joystick gauche : tourner le corps, vue éclatée. Poignée : saisir une pièce (elle revient à sa place quand on la lâche). Boutons X ou A : afficher le menu devant soi.', 40, y + 30, 940, 42);
  } else {
    const info = m.userData.info;
    const f = m.userData.couche.fiches[info.id] || {};
    ctx.fillText(m.userData.couche.def.nom.toUpperCase(), 40, 70);
    ctx.fillStyle = '#e6edf3'; ctx.font = '600 50px system-ui, sans-serif';
    let y = lignes(ctx, info.nom, 40, 135, 940, 58);
    ctx.fillStyle = '#8b949e'; ctx.font = 'italic 32px system-ui, sans-serif';
    if (f.latin) y = lignes(ctx, f.latin, 40, y, 940, 40);
    ctx.fillStyle = '#c9d1d9'; ctx.font = '32px system-ui, sans-serif';
    if (f.nombre) y = lignes(ctx, `Nombre : ${f.nombre}`, 40, y + 16, 940, 42);
    if (f.role) y = lignes(ctx, f.role, 40, y + 16, 940, 42);
    if (f.anecdote) { ctx.fillStyle = '#8b949e'; lignes(ctx, f.anecdote, 40, y + 16, 940, 42); }
  }
  texture.needsUpdate = true;
}

function placerPanneau3D() {
  // à droite du corps, tourné comme lui
  const s = corps.scale.x;
  const decal = new THREE.Vector3(0.55 * Math.max(s, 0.5), 1.25 * s + (s < 1 ? 0.25 : 0), 0.1);
  decal.applyQuaternion(corps.quaternion);
  panneau3D.position.copy(corps.position).add(decal);
  panneau3D.quaternion.copy(corps.quaternion);
  panneau3D.rotateY(-0.35);
}

renderer.xr.addEventListener('sessionstart', () => {
  clearTimeout(attenteVR);
  if (!messageXR.classList.contains('erreur')) messageXR.hidden = true;
  const session = renderer.xr.getSession();
  const ar = session.environmentBlendMode && session.environmentBlendMode !== 'opaque';
  etat.xr = ar ? 'ar' : 'vr';
  const domOverlay = !!session.domOverlayState;
  $('panneau').classList.add('replie');
  $('replier').textContent = '+';
  $('bulle').hidden = true;
  majDecor();
  if (ar) {
    corps.visible = false;
    etat.arPose = false;
    $('arAide').hidden = !domOverlay;
  } else {
    corps.position.set(0, 0, -1.1);
    corps.rotation.set(0, 0, 0);
    corps.scale.setScalar(1);
    sol.position.copy(corps.position);
    labo.position.set(corps.position.x, 0, corps.position.z);
    joueur.position.set(0, 0, 0);
    joueur.rotation.set(0, 0, 0);
    placerPanneau3D();
    dessinerMenuVR();
  }
  menuVR.visible = !ar;
  menuAPlacer = !ar;   // placé devant l'utilisateur dès que la pose du casque est connue
  panneau3D.visible = !domOverlay;
  majPanneau3D();
  hitTestDemande = false;
  sourceHitTest = null;
});

renderer.xr.addEventListener('sessionend', () => {
  for (const c of [...saisies.keys()]) lacher(c);
  visee = null;
  arc.visible = marqueTP.visible = false;
  menuVR.visible = false;
  joueur.position.set(0, 0, 0);
  joueur.rotation.set(0, 0, 0);
  etat.xr = null;
  majDecor();
  sol.position.set(0, 0, 0);
  labo.position.set(0, 0, 0);
  corps.visible = true;
  corps.position.set(0, 0, 0);
  corps.rotation.set(0, 0, 0);
  corps.scale.setScalar(1);
  reticule.visible = false;
  panneau3D.visible = false;
  $('arAide').hidden = true;
  sourceHitTest = null;
});

function majHitTest(frame) {
  const session = renderer.xr.getSession();
  if (!hitTestDemande) {
    hitTestDemande = true;
    if (session.requestHitTestSource) {
      session.requestReferenceSpace('viewer')
        .then((ref) => session.requestHitTestSource({ space: ref }))
        .then((src) => { sourceHitTest = src; })
        .catch(() => { sourceHitTest = null; });
    }
    session.addEventListener('end', () => { hitTestDemande = false; sourceHitTest = null; });
  }
  if (sourceHitTest && !etat.arPose) {
    const res = frame.getHitTestResults(sourceHitTest);
    if (res.length) {
      const pose = res[0].getPose(renderer.xr.getReferenceSpace());
      reticule.visible = true;
      reticule.matrix.fromArray(pose.transform.matrix);
    } else reticule.visible = false;
  } else reticule.visible = false;
}

// joysticks (VR) : rotation du corps et vue éclatée
// En VR : main droite = déplacement (pousser vers l'avant : viser, relâcher : téléporter ;
// gauche/droite : tourner de 30°) ; main gauche = rotation du corps et vue éclatée ; X ou A = menu.
const boutonsAvant = new Map();
function majManettes(dt) {
  const session = renderer.xr.getSession();
  if (!session) return;
  for (const src of session.inputSources) {
    const gp = src.gamepad;
    if (!gp || gp.axes.length < 4) continue;
    const ax = gp.axes[2], ay = gp.axes[3];
    // boutons X (main gauche) ou A (main droite) : afficher le menu devant soi / le masquer
    const bx = !!gp.buttons[4]?.pressed;
    if (etat.xr === 'vr' && bx && !boutonsAvant.get(src)) basculerMenuVR();
    boutonsAvant.set(src, bx);
    if (etat.xr === 'vr' && src.handedness === 'right') {
      const c = manettes.find((m) => m.userData.source === src);
      if (ay < -0.6 && c) visee = c;
      else if (visee === c && ay > -0.3) { if (cibleValide) teleporter(marqueTP.position); visee = null; }
      if (Math.abs(ax) > 0.7 && cranPret) { tournerCran(-Math.sign(ax) * Math.PI / 6); cranPret = false; }
      else if (Math.abs(ax) < 0.3) cranPret = true;
      continue;
    }
    if (Math.abs(ax) > 0.2) { corps.rotation.y += ax * dt * 1.5; if (etat.xr === 'vr') placerPanneau3D(); }
    if (Math.abs(ay) > 0.2) {
      etat.eclateCible = THREE.MathUtils.clamp(etat.eclateCible - ay * dt * 0.8, 0, 1);
      $('eclate').value = Math.round(etat.eclateCible * 100);
      if (etat.xr === 'vr') dessinerMenuVR();
    }
  }
}

// ------------------------------------------------------------------ VR : déplacement dans le laboratoire
const _v = new THREE.Vector3();
const AXE_Y = new THREE.Vector3(0, 1, 0);
const arc = new THREE.Line(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 40 }, () => new THREE.Vector3())),
  new THREE.LineBasicMaterial({ color: 0x3fb950 }));
arc.frustumCulled = false;
arc.visible = false;
scene.add(arc);
const marqueTP = new THREE.Mesh(new THREE.RingGeometry(0.16, 0.22, 40).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ color: 0x3fb950, transparent: true, opacity: 0.85, depthTest: false }));
marqueTP.visible = false;
scene.add(marqueTP);
let visee = null;        // manette qui vise un point de téléportation
let cibleValide = false;
let cranPret = true;
// zone libre de la salle (repère du laboratoire) : hors des meubles et des murs
const ZONE = { x0: -3.3, x1: 3.15, z0: -3.1, z1: 4.6 };

function majArc() {
  arc.visible = marqueTP.visible = !!visee;
  if (!visee) return;
  const o = _v.setFromMatrixPosition(visee.matrixWorld).clone();
  const v = new THREE.Vector3(0, 0, -1).applyMatrix4(mat4.identity().extractRotation(visee.matrixWorld)).multiplyScalar(7);
  const pts = arc.geometry.attributes.position;
  let fin = null;
  const p = new THREE.Vector3();
  for (let i = 0; i < pts.count; i++) {
    const t = i * 0.035;
    if (!fin) {
      p.copy(o).addScaledVector(v, t);
      p.y += -4.9 * t * t;
      if (p.y <= 0) { p.y = 0; fin = p.clone(); }
    }
    pts.setXYZ(i, p.x, p.y, p.z);
  }
  pts.needsUpdate = true;
  cibleValide = false;
  if (fin) {
    const lx = fin.x - labo.position.x, lz = fin.z - labo.position.z;
    cibleValide = etat.labo ? (lx > ZONE.x0 && lx < ZONE.x1 && lz > ZONE.z0 && lz < ZONE.z1) : Math.hypot(lx, lz) < 6;
    // pas à l'intérieur du corps
    if (Math.hypot(fin.x - corps.position.x, fin.z - corps.position.z) < 0.35) cibleValide = false;
    marqueTP.position.copy(fin);
  }
  marqueTP.visible = !!fin;
  const coul = cibleValide ? 0x3fb950 : 0xf85149;
  arc.material.color.setHex(coul);
  marqueTP.material.color.setHex(coul);
}

// position du casque dans la scène : pose dans le repère du joueur, convertie par la transformation du joueur
// (ne dépend pas de la dernière image rendue)
function camMonde(cible = new THREE.Vector3()) {
  cible.setFromMatrixPosition(renderer.xr.getCamera().matrix);
  joueur.updateMatrixWorld();
  return cible.applyMatrix4(joueur.matrixWorld);
}

function teleporter(p) {
  const cam = camMonde(_v);
  if (!Number.isFinite(cam.x) || !Number.isFinite(p.x)) return;
  joueur.position.x += p.x - cam.x;
  joueur.position.z += p.z - cam.z;
  if (menuVR.visible) menuAPlacer = true;
}

function tournerCran(angle) {
  const cam = camMonde();
  if (!Number.isFinite(cam.x)) return;
  cam.y = 0;
  joueur.position.sub(cam).applyAxisAngle(AXE_Y, angle).add(cam);
  joueur.rotation.y += angle;
  if (menuVR.visible) menuAPlacer = true;
}

// ------------------------------------------------------------------ VR : menu flottant devant l'utilisateur
const MW = 1024, MH = 1180;
const toileMenu = document.createElement('canvas');
toileMenu.width = MW; toileMenu.height = MH;
const textureMenu = new THREE.CanvasTexture(toileMenu);
textureMenu.colorSpace = THREE.SRGBColorSpace;
const LARGEUR_MENU = 0.62;   // mètres
const menuVR = new THREE.Mesh(new THREE.PlaneGeometry(LARGEUR_MENU, LARGEUR_MENU * MH / MW),
  new THREE.MeshBasicMaterial({ map: textureMenu, transparent: true }));
menuVR.visible = false;
menuVR.renderOrder = 10;
scene.add(menuVR);
let menuAPlacer = false;

// à 85 cm devant le casque, à gauche du regard (≈ 30°), tourné vers l'utilisateur
function placerMenuVR() {
  const cam = camMonde();
  if (!Number.isFinite(cam.x) || cam.y < 0.3) return false;   // pose du casque pas encore connue
  const q = new THREE.Quaternion().setFromRotationMatrix(renderer.xr.getCamera().matrix).premultiply(joueur.quaternion);
  const avant = new THREE.Vector3(0, 0, -1).applyQuaternion(q);
  avant.y = 0;
  if (avant.lengthSq() < 1e-4) avant.set(0, 0, -1);
  avant.normalize().applyAxisAngle(AXE_Y, 0.55);
  const h = LARGEUR_MENU * MH / MW;
  menuVR.position.copy(cam).addScaledVector(avant, 0.85);
  menuVR.position.y = cam.y - h / 2 + 0.17;   // le haut un peu au-dessus des yeux
  menuVR.lookAt(cam.x, menuVR.position.y + 0.12, cam.z);   // légèrement incliné vers le haut
  return true;
}
function basculerMenuVR() {
  if (menuVR.visible) { menuVR.visible = false; return; }
  menuVR.visible = true;
  menuAPlacer = true;
  dessinerMenuVR();
}
let zonesMenu = [];
let survolMenu = -1;

function cliquer(id) { $(id).click(); }
function majCaseCouche(c, visible) {
  const i = etat.couches.indexOf(c);
  const cb = $('couches').children[i].querySelector('input[type=checkbox]');
  if (cb.checked !== visible) cb.click();
}
function majOpaciteCouche(c, delta) {
  const i = etat.couches.indexOf(c);
  const rg = $('couches').children[i].querySelector('input[type=range]');
  rg.value = THREE.MathUtils.clamp(Number(rg.value) + delta, 0, 100);
  rg.dispatchEvent(new Event('input'));
}

function dessinerMenuVR() {
  signatureAvant = signatureMenu();
  const ctx = toileMenu.getContext('2d');
  ctx.clearRect(0, 0, MW, MH);
  ctx.fillStyle = 'rgba(13,17,23,0.94)';
  ctx.strokeStyle = '#30363d'; ctx.lineWidth = 4;
  ctx.beginPath(); ctx.roundRect(4, 4, MW - 8, MH - 8, 30); ctx.fill(); ctx.stroke();
  zonesMenu = [];
  const bouton = (x, y, w, h, texte, on, action, couleur) => {
    const i = zonesMenu.length;
    zonesMenu.push({ x, y, w, h, action });
    ctx.fillStyle = i === survolMenu ? '#30496b' : on ? '#1f3a5f' : '#21262d';
    ctx.strokeStyle = on ? '#58a6ff' : '#30363d'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.roundRect(x, y, w, h, 14); ctx.fill(); ctx.stroke();
    let tx = x + w / 2;
    if (couleur) {
      ctx.fillStyle = couleur; ctx.beginPath(); ctx.arc(x + 30, y + h / 2, 12, 0, 7); ctx.fill();
      tx += 14;
    }
    ctx.fillStyle = on ? '#e6edf3' : '#8b949e';
    ctx.font = '600 30px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(texte, tx, y + h / 2 + 1);
  };
  const titre = (texte, y) => {
    ctx.fillStyle = '#58a6ff'; ctx.font = '600 28px system-ui, sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillText(texte, 36, y);
  };
  ctx.fillStyle = '#e6edf3'; ctx.font = '600 40px system-ui, sans-serif'; ctx.textAlign = 'left';
  ctx.fillText('Menu', 36, 64);
  ctx.fillStyle = '#8b949e'; ctx.font = '26px system-ui, sans-serif';
  ctx.fillText('visez avec une manette + gâchette · X ou A : masquer', 160, 62);

  let y = 120;
  titre('COUCHES', y); y += 18;
  for (const c of etat.couches.filter((k) => k.def.disponible)) {
    bouton(36, y, 560, 62, c.def.nom, c.visible, () => majCaseCouche(c, !c.visible), c.def.couleur);
    bouton(614, y, 90, 62, '−', true, () => majOpaciteCouche(c, -25));
    ctx.fillStyle = '#c9d1d9'; ctx.font = '30px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(`${Math.round(c.opacite * 100)} %`, 776, y + 32);
    bouton(848, y, 90, 62, '+', true, () => majOpaciteCouche(c, 25));
    y += 74;
  }
  y += 40; titre('RÉGIONS', y); y += 18;
  REGIONS.forEach(([id, nom], k) => {
    const col = k % 4, lig = Math.floor(k / 4);
    bouton(36 + col * 230, y + lig * 74, 216, 62, nom, etat.region === id, () => choisirRegion(id));
  });
  y += 148 + 40; titre('ANIMATIONS', y); y += 18;
  const contractile = etat.selection && estContractile(etat.selection);
  bouton(36, y, 296, 62, 'Cœur', etat.battements, () => cliquer('btnBattements'));
  bouton(346, y, 296, 62, 'Respiration', etat.respiration, () => cliquer('btnRespiration'));
  bouton(656, y, 296, 62, etat.contraction ? 'Relâcher' : 'Contracter', !!etat.contraction,
    () => { if (contractile) cliquer('btnContracter'); });
  y += 74 + 40; titre('VUE', y); y += 18;
  bouton(36, y, 90, 62, '−', true, () => { etat.eclateCible = Math.max(0, etat.eclateCible - 0.25); });
  ctx.fillStyle = '#c9d1d9'; ctx.font = '30px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(`Éclatée ${Math.round(etat.eclateCible * 100)} %`, 236, y + 32);
  bouton(346, y, 90, 62, '+', true, () => { etat.eclateCible = Math.min(1, etat.eclateCible + 0.25); });
  bouton(452, y, 240, 62, etat.isole ? 'Tout afficher' : 'Isoler', etat.isole, () => { if (etat.selection) cliquer('btnIsoler'); });
  bouton(706, y, 246, 62, 'Laboratoire', etat.labo, () => cliquer('btnLabo'));
  y += 74;
  bouton(36, y, 440, 62, 'Revenir devant le corps', true, () => {
    joueur.position.set(0, 0, 0); joueur.rotation.set(0, 0, 0); menuAPlacer = true;
  });
  bouton(490, y, 462, 62, 'Désélectionner', !!etat.selection, () => selectionner(null));
  textureMenu.needsUpdate = true;
}

const _hits = [];
function zoneMenu(c) {
  if (!menuVR.visible) return null;
  rayonManette(c);
  _hits.length = 0;
  menuVR.raycast(raycaster, _hits);
  if (!_hits.length) return null;
  const uv = _hits[0].uv;
  const px = uv.x * MW, py = (1 - uv.y) * MH;
  const i = zonesMenu.findIndex((z) => px >= z.x && px <= z.x + z.w && py >= z.y && py <= z.y + z.h);
  return { i, distance: _hits[0].distance };
}

function cliquerMenuVR(c) {
  const z = zoneMenu(c);
  if (!z) return false;          // le rayon ne touche pas le menu
  if (z.i >= 0) zonesMenu[z.i].action();
  dessinerMenuVR();
  return true;
}

// ------------------------------------------------------------------ VR : saisir une pièce et l'examiner
const saisies = new Map();   // manette -> {m, t0, de, vers}
const retours = [];          // pièces relâchées qui reviennent à leur place

function saisir(c) {
  if (etat.xr !== 'vr' || saisies.has(c)) return;
  rayonManette(c);
  if (zoneMenu(c)) return;
  const m = toucher(raycaster);
  if (!m || m.userData.saisi) return;
  if (etat.contraction) arreterContraction();
  const k = retours.findIndex((r) => r.m === m);
  if (k >= 0) retours.splice(k, 1);
  m.userData.saisi = true;
  m.userData.parentOrigine = m.parent;
  c.attach(m);
  // amener la pièce dans la main : son centre à quelques centimètres devant la manette
  m.geometry.computeBoundingSphere();
  const bs = m.geometry.boundingSphere;
  const centre = bs.center.clone().multiply(m.scale).applyQuaternion(m.quaternion).add(m.position);
  const rayon = bs.radius * m.scale.x;
  const vers = m.position.clone().add(new THREE.Vector3(0, 0, -(0.06 + rayon)).sub(centre));
  saisies.set(c, { m, t0: performance.now(), de: m.position.clone(), vers });
  selectionner(m);
  c.userData.source?.gamepad?.hapticActuators?.[0]?.pulse?.(0.4, 40);
}

function lacher(c) {
  const s = saisies.get(c);
  if (!s) return;
  saisies.delete(c);
  s.m.userData.parentOrigine.attach(s.m);
  retours.push({ m: s.m, t0: performance.now(), de: s.m.position.clone(), deQ: s.m.quaternion.clone() });
}

const lisse = (k) => (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2);
function animerSaisies() {
  const now = performance.now();
  for (const s of saisies.values()) {
    const k = Math.min(1, (now - s.t0) / 300);
    s.m.position.lerpVectors(s.de, s.vers, lisse(k));
  }
  for (let i = retours.length - 1; i >= 0; i--) {
    const r = retours[i], m = r.m;
    const k = Math.min(1, (now - r.t0) / 700);
    _v.copy(m.userData.posOrigine).addScaledVector(m.userData.dirEclate, etat.eclate);
    m.position.lerpVectors(r.de, _v, lisse(k));
    m.quaternion.slerpQuaternions(r.deQ, m.userData.quatOrigine, lisse(k));
    if (k >= 1) { m.userData.saisi = false; retours.splice(i, 1); }
  }
}

// ------------------------------------------------------------------ VR : mise à jour à chaque image
let horlogeMenu = 0, signatureAvant = '';
// ce qu'affiche le menu : il n'est redessiné (et la texture renvoyée à la carte graphique) que si cela change,
// pour éviter une saccade périodique dans le casque
function signatureMenu() {
  return [survolMenu, etat.region, etat.battements, etat.respiration, !!etat.contraction, etat.eclateCible,
    etat.isole, etat.labo, etat.selection ? etat.selection.uuid : '',
    ...etat.couches.map((c) => `${c.visible}${Math.round(c.opacite * 100)}`)].join('|');
}
function majVR() {
  if (menuAPlacer && placerMenuVR()) { menuAPlacer = false; dessinerMenuVR(); }
  majArc();
  animerSaisies();
  // survol du menu et longueur des rayons
  let survol = -1;
  for (const c of manettes) {
    const z = zoneMenu(c);
    if (z) survol = z.i;
    c.userData.rayon.scale.z = z ? z.distance : 3;
    c.userData.rayon.visible = !!c.userData.source && c.userData.source.targetRayMode === 'tracked-pointer' && visee !== c;
  }
  const now = performance.now();
  if (menuVR.visible && (survol !== survolMenu || now - horlogeMenu > 250)) {   // l'état peut aussi changer ailleurs
    survolMenu = survol;
    horlogeMenu = now;
    const sig = signatureMenu();
    if (sig !== signatureAvant) dessinerMenuVR();
  }
}

// ------------------------------------------------------------------ respiration
// 15 cycles / min : inspiration (40 %) puis expiration plus lente. Les poumons se dilatent depuis leur
// sommet (surtout vers le bas, à mesure que le diaphragme descend), la peau du tronc se soulève.
const RESPIRATION = []; // {m, ancre (repère du parent), etirement: Vector3 à pleine inspiration, descente}
function preparerRespiration() {
  const parCote = {};
  for (const m of etat.meshes) {
    const id = m.userData.info.id;
    if (id === 'poumon_droit' || id === 'poumon_gauche') (parCote[id] ||= []).push(m);
  }
  for (const lobes of Object.values(parCote)) {
    const boite = new THREE.Box3();
    for (const m of lobes) boite.expandByObject(m);
    const c = boite.getCenter(new THREE.Vector3());
    const sommet = new THREE.Vector3(c.x, boite.max.y, c.z);
    for (const m of lobes) {
      RESPIRATION.push({ m, ancre: m.parent.worldToLocal(sommet.clone()), etirement: new THREE.Vector3(0.035, 0.08, 0.045) });
    }
  }
  for (const m of etat.meshes) {
    const info = m.userData.info;
    if (info.id === 'diaphragme') RESPIRATION.push({ m, descente: 0.011, aplatir: 0.12 });
    if (info.id === 'peau' && (info.region === 'thorax' || info.region === 'abdomen')) {
      RESPIRATION.push({ m, etirement: new THREE.Vector3(info.region === 'thorax' ? 0.015 : 0.005, 0, 0.03) });
    }
  }
}

let souffle = 0;   // 0 = expiration complète, 1 = inspiration complète
function animerRespiration(t) {
  const ph = (t / 4) % 1;
  const cible = !etat.respiration ? 0
    : ph < 0.4 ? 0.5 - 0.5 * Math.cos(Math.PI * ph / 0.4)
    : 0.5 + 0.5 * Math.cos(Math.PI * (ph - 0.4) / 0.6);
  souffle += (cible - souffle) * 0.25;
  if (!etat.respiration && souffle < 1e-4) souffle = 0;
  const v = new THREE.Vector3();
  for (const r of RESPIRATION) {
    const m = r.m;
    if (m.userData.saisi) continue;
    m.position.copy(m.userData.posOrigine).addScaledVector(m.userData.dirEclate, etat.eclate);
    m.scale.copy(m.userData.echelleOrigine);
    if (r.etirement) {
      v.copy(r.etirement).multiplyScalar(souffle).addScalar(1);
      m.scale.multiply(v);
      if (r.ancre) {   // dilatation autour du sommet du poumon
        m.position.add(m.userData.posOrigine.clone().sub(r.ancre).multiply(v.subScalar(1)));
      }
    }
    if (r.descente) {
      m.position.y -= r.descente * souffle;
      m.scale.y *= 1 - r.aplatir * souffle;
    }
  }
}

// ------------------------------------------------------------------ contraction d'un muscle
// Le muscle raccourcit le long de son grand axe et s'épaissit (son volume reste à peu près constant).
const TENDONS = new Set(['ligament_patellaire', 'tendon_calcaneen']);
function estContractile(m) {
  const info = m.userData.info;
  return m.userData.couche.def.id === 'muscles' && !TENDONS.has(info.id);
}

function preparerAxe(m) {
  if (m.userData.axe) return;
  const pos = m.geometry.attributes.position;
  const pas = Math.max(1, Math.floor(pos.count / 3000));
  const c = new THREE.Vector3(), p = new THREE.Vector3();
  let n = 0;
  for (let i = 0; i < pos.count; i += pas) { c.add(p.fromBufferAttribute(pos, i)); n++; }
  c.divideScalar(n);
  const cov = [0, 0, 0, 0, 0, 0]; // xx xy xz yy yz zz
  for (let i = 0; i < pos.count; i += pas) {
    p.fromBufferAttribute(pos, i).sub(c);
    cov[0] += p.x * p.x; cov[1] += p.x * p.y; cov[2] += p.x * p.z;
    cov[3] += p.y * p.y; cov[4] += p.y * p.z; cov[5] += p.z * p.z;
  }
  const u = new THREE.Vector3(0.3, 1, 0.2).normalize();
  for (let k = 0; k < 30; k++) {   // itération de la puissance : direction de plus grande dispersion
    u.set(cov[0] * u.x + cov[1] * u.y + cov[2] * u.z,
          cov[1] * u.x + cov[3] * u.y + cov[4] * u.z,
          cov[2] * u.x + cov[4] * u.y + cov[5] * u.z).normalize();
  }
  m.userData.axe = { c, u };
}

const _mLoc = new THREE.Matrix4();
function animerContraction() {
  const ct = etat.contraction;
  if (!ct) return;
  const k = 0.5 - 0.5 * Math.cos(((performance.now() - ct.t0) / 2200) * 2 * Math.PI);  // cycle de 2,2 s
  const a = 1 - 0.10 * k, r = 1 + 0.12 * k;   // raccourcissement, épaississement
  for (const m of ct.meshes) {
    const { c, u } = m.userData.axe;
    // S = r·I + (a − r)·u·uᵀ, appliquée autour du centre c
    const d = a - r;
    const e = [r + d * u.x * u.x, d * u.x * u.y, d * u.x * u.z,
               d * u.y * u.x, r + d * u.y * u.y, d * u.y * u.z,
               d * u.z * u.x, d * u.z * u.y, r + d * u.z * u.z];
    const tx = c.x - (e[0] * c.x + e[1] * c.y + e[2] * c.z);
    const ty = c.y - (e[3] * c.x + e[4] * c.y + e[5] * c.z);
    const tz = c.z - (e[6] * c.x + e[7] * c.y + e[8] * c.z);
    _mLoc.set(e[0], e[1], e[2], tx, e[3], e[4], e[5], ty, e[6], e[7], e[8], tz, 0, 0, 0, 1);
    m.matrix.compose(m.position, m.quaternion, m.scale).multiply(_mLoc);
    m.matrixWorldNeedsUpdate = true;
  }
}

function arreterContraction() {
  if (!etat.contraction) return;
  for (const m of etat.contraction.meshes) m.matrixAutoUpdate = true;
  etat.contraction = null;
  $('btnContracter').classList.remove('on');
  $('btnContracter').textContent = 'Contracter';
}

// ------------------------------------------------------------------ boucle
const horloge = new THREE.Clock();
renderer.setAnimationLoop((t, frame) => {
  const dt = Math.min(horloge.getDelta(), 0.05);
  if (frame && etat.xr === 'ar') majHitTest(frame);
  if (etat.xr) majManettes(dt);

  // vue éclatée (interpolation douce)
  if (Math.abs(etat.eclate - etat.eclateCible) > 1e-4) {
    etat.eclate += (etat.eclateCible - etat.eclate) * Math.min(1, dt * 8);
    for (const m of etat.meshes) {
      if (m.userData.saisi) continue;
      m.position.copy(m.userData.posOrigine).addScaledVector(m.userData.dirEclate, etat.eclate);
    }
  }

  // battements du cœur (~72 / min) : contraction brève « boum-boum »
  const ph = (t / 1000 * 1.2) % 1;
  const pouls = etat.battements ? Math.exp(-(((ph - 0.08) / 0.05) ** 2)) + 0.6 * Math.exp(-(((ph - 0.3) / 0.05) ** 2)) : 0;
  for (const m of etat.meshes) {
    if (m.userData.info.anim === 'battement') m.scale.copy(m.userData.echelleOrigine).multiplyScalar(1 - 0.06 * pouls);
  }
  animerRespiration(t / 1000);
  animerContraction();
  if (etat.xr === 'vr') majVR();
  eclairage.position.copy(corps.position);

  if (!etat.xr) {
    if (anim) {
      const k = Math.min(1, (performance.now() - anim.t0) / anim.duree);
      const e = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
      camera.position.lerpVectors(anim.p0, anim.p1, e);
      controls.target.lerpVectors(anim.c0, anim.c1, e);
      if (k >= 1) anim = null;
    }
    if (etat.rotationAuto) corps.rotation.y += dt * 0.35;
    controls.update();
  } else if (panneau3D.visible) {
    // le panneau regarde l'utilisateur
    const cam = camMonde(_v);
    panneau3D.lookAt(cam.x, panneau3D.position.y, cam.z);
  }
  renderer.render(scene, camera);
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
  majCadrage();
});
majCadrage();

demarrer().catch((err) => {
  console.error(err);
  $('chargement').textContent = `Erreur de chargement : ${err.message}. Ouvrez la page via un serveur web (voir README).`;
});

// outil de test (mode émulateur uniquement) : accès aux objets de la scène depuis la console
if (window.xrDevice) {
  window.__corps = { THREE, etat, corps, joueur, menuVR, labo, marqueTP, zones: () => zonesMenu, MW, MH, manettes, renderer, teleporter };
}
