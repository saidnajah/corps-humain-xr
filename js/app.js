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
scene.environmentIntensity = 0.6;

const camera = new THREE.PerspectiveCamera(38, innerWidth / innerHeight, 0.01, 50);
const VUE_INITIALE = { pos: new THREE.Vector3(1.1, 1.35, 3.0), cible: new THREE.Vector3(0, 0.92, 0) };
camera.position.copy(VUE_INITIALE.pos);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(VUE_INITIALE.cible);
controls.enableDamping = true;
controls.minDistance = 0.15;
controls.maxDistance = 8;
controls.update();

scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x2a2118, 0.5));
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

// décor : laboratoire d'anatomie (modeles/labo.glb), affiché sur PC et en VR, masqué en AR
const labo = new THREE.Group();
labo.name = 'Labo';
scene.add(labo);
function majDecor() {
  const ar = etat.xr === 'ar';
  labo.visible = etat.labo && !ar;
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
});

// ------------------------------------------------------------------ pointage (souris / doigt)
const raycaster = new THREE.Raycaster();
const pointeur = new THREE.Vector2();
let appui = null;

function cibles() {
  return etat.meshes.filter((m) => m.visible && m.userData.couche.opacite > 0.25);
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
const vrBtn = VRButton.createButton(renderer, { optionalFeatures: ['local-floor', 'bounded-floor', 'hand-tracking'] });
const arBtn = ARButton.createButton(renderer, {
  optionalFeatures: ['hit-test', 'local-floor', 'dom-overlay', 'hand-tracking'],
  domOverlay: { root: ui },
});
arBtn.classList.add('primary');
xrbtns.append(arBtn, vrBtn);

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
  c.addEventListener('disconnected', () => { c.userData.source = null; rayon.visible = false; });
  c.addEventListener('select', () => surSelectXR(c));
  c.addEventListener('squeeze', () => surSqueezeXR());
  scene.add(c);
  const g = renderer.xr.getControllerGrip(i);
  g.add(factory.createControllerModel(g));
  scene.add(g);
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
  const m = toucher(raycaster);
  if (m) selectionner(m);
}
function surSqueezeXR() {
  if (!etat.selection) return;
  $('btnIsoler').click();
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
    y = lignes(ctx, 'Joystick gauche/droite : tourner le corps · haut/bas : vue éclatée · Poignée : isoler l’élément choisi.', 40, y + 30, 940, 42);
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
    placerPanneau3D();
  }
  panneau3D.visible = !domOverlay;
  majPanneau3D();
  hitTestDemande = false;
  sourceHitTest = null;
});

renderer.xr.addEventListener('sessionend', () => {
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
function majManettes(dt) {
  const session = renderer.xr.getSession();
  if (!session) return;
  for (const src of session.inputSources) {
    const gp = src.gamepad;
    if (!gp || gp.axes.length < 4) continue;
    const ax = gp.axes[2], ay = gp.axes[3];
    if (Math.abs(ax) > 0.2) { corps.rotation.y += ax * dt * 1.5; if (etat.xr === 'vr') placerPanneau3D(); }
    if (Math.abs(ay) > 0.2) {
      etat.eclateCible = THREE.MathUtils.clamp(etat.eclateCible - ay * dt * 0.8, 0, 1);
      $('eclate').value = Math.round(etat.eclateCible * 100);
    }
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
    const cam = renderer.xr.getCamera();
    panneau3D.lookAt(cam.position.x, panneau3D.position.y, cam.position.z);
  }
  renderer.render(scene, camera);
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

demarrer().catch((err) => {
  console.error(err);
  $('chargement').textContent = `Erreur de chargement : ${err.message}. Ouvrez la page via un serveur web (voir README).`;
});
