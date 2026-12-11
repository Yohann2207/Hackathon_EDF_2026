/**
 * Scène 3D de la Corse (three.js) : relief IGN drapé de la photographie aérienne, postes
 * lumineux (intensité selon leur puissance), lignes en arc parcourues par des particules dans
 * le sens du courant, éclairage de fin de journée et halo lumineux (bloom).
 *
 * Repère : le schéma (x vers l'est, y vers le sud) devient le plan horizontal X / Z de la
 * scène, centré sur l'île ; Y est l'altitude, exagérée pour que le relief se lise.
 * Ce module ne dépend pas de Svelte : Carte3D.svelte le crée, le pilote et le détruit.
 */

import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import type { Carte3D, Ligne3D, Poste3D } from './types';

// --- Réglages visuels (rendu uniquement : aucun paramètre métier) ----------------------------

/** Exagération verticale du relief (2 700 m seraient sinon à peine visibles). */
const EXAGERATION = 3.2;
/** Hauteur des lumières des postes au-dessus du sol (unités du schéma). */
const HAUTEUR_POSTE = 7;
/** Flèche des arcs : part de la longueur de la ligne. */
const FLECHE_ARC = 0.16;
/** Durée de l'animation d'arrivée de la caméra (ms). */
const DUREE_INTRO_MS = 3200;
const COULEUR_SOURCE = new THREE.Color('#ffb347');
const COULEUR_POSTE = new THREE.Color('#7fe8ff');
const COULEUR_COUPE = new THREE.Color('#ff4d4d');
const COULEUR_FLUX = new THREE.Color('#9ff7ff');
const COULEUR_SIMULE = new THREE.Color('#c9a2ff');
/** Ciel de crépuscule ; la brume a la même couleur : la mer s'y fond sans bord visible. */
const COULEUR_CIEL = new THREE.Color('#1d3c61');
const COULEUR_MER = new THREE.Color('#0b2d4f');
/** Bande côtière où l'on garde l'eau de la photographie (fonds clairs), en mailles de grille. */
const MAILLES_COTIERES = 3;

/**
 * Hiérarchie des lumières : la gravité commande, la puissance ne module qu'un peu.
 * Rouge (hors tension) éclatant et pulsant comme une alerte, orange (source) franc,
 * bleu (poste alimenté) calme ; violet pour les ouvrages simulés.
 */
const ECLAT = {
  coupe: { coeur: 5, halo: 3.2, taille: 64, pulsation: 0.35, vitesse: 5.5, lumiere: 2600 },
  source: { coeur: 2.6, halo: 1.6, taille: 40, pulsation: 0.1, vitesse: 2, lumiere: 1100 },
  simule: { coeur: 2.2, halo: 1.3, taille: 30, pulsation: 0.12, vitesse: 2.5, lumiere: 0 },
  poste: { coeur: 1.3, halo: 0.55, taille: 18, pulsation: 0.05, vitesse: 1.6, lumiere: 0 },
} as const;

export interface Survol {
  poste: Poste3D;
  x: number;
  y: number;
}

interface Flux {
  courbe: THREE.QuadraticBezierCurve3;
  points: THREE.Points;
  phases: Float32Array;
  vitesse: number;
}

/** Texture d'un point lumineux (dégradé radial), partagée par les halos et les particules. */
function textureHalo(): THREE.CanvasTexture {
  const taille = 128;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = taille;
  const contexte = canvas.getContext('2d')!;
  const degrade = contexte.createRadialGradient(
    taille / 2,
    taille / 2,
    0,
    taille / 2,
    taille / 2,
    taille / 2,
  );
  // Du blanc au noir opaque : en mélange additif le noir n'ajoute rien, le halo reste rond
  // (un fond transparent laissait deviner le carré de la texture à travers le bloom).
  degrade.addColorStop(0, '#ffffff');
  degrade.addColorStop(0.18, '#d9d9d9');
  degrade.addColorStop(0.42, '#3a3a3a');
  degrade.addColorStop(0.75, '#080808');
  degrade.addColorStop(1, '#000000');
  contexte.fillStyle = degrade;
  contexte.fillRect(0, 0, taille, taille);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/** Matière commune du sol et de la mer (même réponse à la lumière, donc aucun raccord visible). */
const MATIERE_SOL = { roughness: 0.92, metalness: 0.02 } as const;

/**
 * Masque terre / mer de chaque sommet du relief : 1 sur terre, puis décroissant sur
 * MAILLES_COTIERES mailles en mer (on y garde les fonds clairs de la photo), 0 au large.
 */
function masqueTerre(relief: NonNullable<Carte3D['relief']>): Float32Array {
  const { nx, ny, altitudes_m } = relief;
  const masque = new Float32Array(nx * ny);
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const k = j * nx + i;
      if (altitudes_m[k] > 0) {
        masque[k] = 1;
        continue;
      }
      let plusProche = Infinity;
      for (let dj = -MAILLES_COTIERES; dj <= MAILLES_COTIERES; dj++) {
        for (let di = -MAILLES_COTIERES; di <= MAILLES_COTIERES; di++) {
          const ii = i + di;
          const jj = j + dj;
          if (ii < 0 || jj < 0 || ii >= nx || jj >= ny || altitudes_m[jj * nx + ii] <= 0) continue;
          plusProche = Math.min(plusProche, Math.hypot(di, dj));
        }
      }
      masque[k] = Math.max(0, 1 - plusProche / (MAILLES_COTIERES + 1));
    }
  }
  return masque;
}

const lissage = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export class Scene3D {
  private readonly rendu: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controles: OrbitControls;
  private readonly composition: EffectComposer;
  private readonly horloge = new THREE.Clock();
  private readonly halo = textureHalo();
  private readonly flux: Flux[] = [];
  private readonly lumieres: {
    sprite: THREE.Sprite;
    base: number;
    phase: number;
    pulsation: number;
    vitesse: number;
  }[] = [];
  private readonly cibles: THREE.Mesh[] = [];
  private readonly rayon = new THREE.Raycaster();
  private readonly souris = new THREE.Vector2(2, 2);
  private readonly centre: { x: number; y: number };
  private altitude: (x: number, y: number) => number = () => 0;
  private intro: { debut: number; depart: THREE.Vector3; arrivee: THREE.Vector3 } | null = null;
  private animation = 0;
  private readonly etendue: number;
  private photo: { url: string; materiau: THREE.MeshStandardMaterial } | null = null;
  private observateur: ResizeObserver;

  constructor(
    private readonly conteneur: HTMLElement,
    private readonly donnees: Carte3D,
    private readonly onsurvol?: (survol: Survol | null) => void,
  ) {
    const postes = donnees.postes;
    const xs = postes.map((p) => p.x);
    const ys = postes.map((p) => p.y);
    this.centre = {
      x: (Math.min(...xs) + Math.max(...xs)) / 2,
      y: (Math.min(...ys) + Math.max(...ys)) / 2,
    };
    const etendue = Math.max(
      Math.max(...xs) - Math.min(...xs),
      Math.max(...ys) - Math.min(...ys),
      400,
    );

    this.rendu = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    this.rendu.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.rendu.toneMapping = THREE.ACESFilmicToneMapping;
    this.rendu.toneMappingExposure = 1.0;
    this.rendu.shadowMap.enabled = true;
    this.rendu.shadowMap.type = THREE.PCFSoftShadowMap;
    conteneur.appendChild(this.rendu.domElement);

    this.scene.background = COULEUR_CIEL;
    this.scene.fog = new THREE.FogExp2(COULEUR_CIEL, 0.00042);

    this.etendue = etendue;
    this.camera = new THREE.PerspectiveCamera(42, 1, 1, etendue * 40);
    this.camera.position.set(0, etendue * 1.9, 1);
    this.controles = new OrbitControls(this.camera, this.rendu.domElement);
    this.controles.enableDamping = true;
    this.controles.dampingFactor = 0.06;
    this.controles.minDistance = etendue * 0.12;
    this.controles.maxDistance = etendue * 2.4;
    this.controles.maxPolarAngle = 1.38;
    this.controles.enabled = false;

    this.eclairer(etendue);
    this.construireTerrain(etendue);
    this.construireLignes();
    this.construirePostes();

    this.composition = new EffectComposer(this.rendu);
    this.composition.addPass(new RenderPass(this.scene, this.camera));
    this.composition.addPass(new UnrealBloomPass(new THREE.Vector2(1, 1), 1.6, 0.6, 0.72));
    this.composition.addPass(new OutputPass());

    this.observateur = new ResizeObserver(() => this.redimensionner());
    this.observateur.observe(conteneur);
    this.redimensionner();
    this.rendu.domElement.addEventListener('pointermove', this.surMouvement);
    this.rendu.domElement.addEventListener('pointerleave', this.surSortie);
  }

  /**
   * Prépare tout avant le premier affichage : photographie aérienne chargée, matériaux
   * compilés sur la carte graphique, première image calculée. Rien ne s'affiche « en
   * construction » : la vue est dévoilée une fois cette promesse tenue.
   */
  async preparer(): Promise<void> {
    if (this.photo) {
      const texture = await new THREE.TextureLoader().loadAsync(this.photo.url);
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.anisotropy = this.rendu.capabilities.getMaxAnisotropy();
      this.photo.materiau.map = texture;
      this.photo.materiau.needsUpdate = true;
    }
    await this.rendu.compileAsync(this.scene, this.camera);
    this.composition.render();
  }

  /** Lance l'animation d'arrivée de la caméra et la boucle de rendu. */
  demarrer(): void {
    this.lancerIntro();
    this.horloge.start();
    this.boucle();
  }

  // --- Construction ------------------------------------------------------------------------

  /** Position dans la scène d'un point du schéma, à une hauteur donnée au-dessus du sol. */
  private vers3D(x: number, y: number, hauteur = 0): THREE.Vector3 {
    return new THREE.Vector3(x - this.centre.x, this.altitude(x, y) + hauteur, y - this.centre.y);
  }

  private eclairer(etendue: number): void {
    // Lumière d'ambiance froide (ciel) et soleil bas, doré, venu de l'ouest.
    this.scene.add(new THREE.HemisphereLight('#bcd6ff', '#3a2a18', 0.9));
    this.scene.add(new THREE.AmbientLight('#ffffff', 0.15));
    const soleil = new THREE.DirectionalLight('#ffe2b8', 2.6);
    soleil.position.set(-etendue, etendue * 0.55, -etendue * 0.35);
    soleil.castShadow = true;
    soleil.shadow.mapSize.set(2048, 2048);
    const ombre = soleil.shadow.camera;
    ombre.left = ombre.bottom = -etendue * 0.8;
    ombre.right = ombre.top = etendue * 0.8;
    ombre.far = etendue * 4;
    this.scene.add(soleil);
  }

  private construireTerrain(etendue: number): void {
    const relief = this.donnees.relief;
    if (!relief) {
      // Réseau sans géographie (démonstration) : un sol sombre et une grille.
      const sol = new THREE.Mesh(
        new THREE.PlaneGeometry(etendue * 3, etendue * 3),
        new THREE.MeshStandardMaterial({ color: '#0d1b2e', roughness: 1 }),
      );
      sol.rotation.x = -Math.PI / 2;
      sol.receiveShadow = true;
      this.scene.add(sol, new THREE.GridHelper(etendue * 3, 40, '#1d3a5c', '#13263d'));
      return;
    }
    const { nx, ny, pas_x, pas_y, x_min, y_min, altitudes_m } = relief;
    const echelle = relief.unites_par_metre * EXAGERATION;
    const hauteur = (i: number, j: number) =>
      altitudes_m[Math.min(ny - 1, Math.max(0, j)) * nx + Math.min(nx - 1, Math.max(0, i))] *
      echelle;
    // Altitude interpolée en un point du schéma (postes, arcs des lignes).
    this.altitude = (x, y) => {
      const fi = (x - x_min) / pas_x;
      const fj = (y - y_min) / pas_y;
      const i = Math.floor(fi);
      const j = Math.floor(fj);
      const u = fi - i;
      const v = fj - j;
      return (
        hauteur(i, j) * (1 - u) * (1 - v) +
        hauteur(i + 1, j) * u * (1 - v) +
        hauteur(i, j + 1) * (1 - u) * v +
        hauteur(i + 1, j + 1) * u * v
      );
    };

    const geometrie = new THREE.PlaneGeometry(1, 1, nx - 1, ny - 1);
    const positions = geometrie.attributes.position as THREE.BufferAttribute;
    const uv = geometrie.attributes.uv as THREE.BufferAttribute;
    const photo = relief.orthophoto;
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const k = j * nx + i;
        const x = x_min + i * pas_x;
        const y = y_min + j * pas_y;
        positions.setXYZ(k, x - this.centre.x, altitudes_m[k] * echelle, y - this.centre.y);
        if (photo) {
          uv.setXY(
            k,
            (x - photo.x_min) / (photo.x_max - photo.x_min),
            1 - (y - photo.y_min) / (photo.y_max - photo.y_min),
          );
        }
      }
    }
    // Les colonnes vont vers l'est (+X) et les lignes du nord (−Z) au sud : l'ordre des
    // triangles du plan d'origine les fait donc regarder vers le haut (+Y).
    geometrie.computeVertexNormals();
    geometrie.setAttribute('aTerre', new THREE.BufferAttribute(masqueTerre(relief), 1));

    const materiau = new THREE.MeshStandardMaterial({
      color: photo ? '#ffffff' : '#2a3b2a',
      roughness: MATIERE_SOL.roughness,
      metalness: MATIERE_SOL.metalness,
    });
    // Au large, l'eau de la photographie (rectangle bleu clair) passe en dégradé à la couleur
    // de la mer infinie : plus aucune césure entre la photo et la mer qui l'entoure.
    materiau.onBeforeCompile = (shader) => {
      shader.uniforms.uMer = { value: COULEUR_MER };
      shader.vertexShader = shader.vertexShader
        .replace(
          '#include <common>',
          '#include <common>\nattribute float aTerre;\nvarying float vTerre;',
        )
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvTerre = aTerre;');
      shader.fragmentShader = shader.fragmentShader
        .replace(
          '#include <common>',
          '#include <common>\nuniform vec3 uMer;\nvarying float vTerre;',
        )
        .replace(
          '#include <map_fragment>',
          '#include <map_fragment>\ndiffuseColor.rgb = mix(uMer, diffuseColor.rgb, smoothstep(0.0, 1.0, vTerre));',
        );
    };
    // La photographie est chargée par preparer(), avant le premier affichage.
    if (photo) this.photo = { url: photo.url, materiau };
    const terrain = new THREE.Mesh(geometrie, materiau);
    terrain.receiveShadow = true;
    terrain.castShadow = true;
    this.scene.add(terrain);

    // Mer « infinie » : bien au-delà de l'horizon, elle se fond dans la brume du ciel.
    const mer = new THREE.Mesh(
      new THREE.CircleGeometry(etendue * 30, 96),
      // Même matière que le sol : à couleur égale, la mer et le large de la photo se raccordent.
      new THREE.MeshStandardMaterial({ color: COULEUR_MER, ...MATIERE_SOL }),
    );
    mer.rotation.x = -Math.PI / 2;
    mer.position.y = -0.05;
    mer.receiveShadow = true;
    this.scene.add(mer);
  }

  private construireLignes(): void {
    const postes = new Map(this.donnees.postes.map((p) => [p.id, p]));
    for (const ligne of this.donnees.lignes) {
      const a = postes.get(ligne.poste_a);
      const b = postes.get(ligne.poste_b);
      if (!a || !b) continue;
      const depart = this.vers3D(a.x, a.y, HAUTEUR_POSTE);
      const arrivee = this.vers3D(b.x, b.y, HAUTEUR_POSTE);
      const milieu = depart.clone().add(arrivee).multiplyScalar(0.5);
      const longueur = depart.distanceTo(arrivee);
      // Arc au-dessus du relief : la flèche dépasse le sol sous le milieu de la ligne.
      const sol = this.altitude((a.x + b.x) / 2, (a.y + b.y) / 2);
      milieu.y = Math.max(milieu.y, sol + HAUTEUR_POSTE) + longueur * FLECHE_ARC;
      const courbe = new THREE.QuadraticBezierCurve3(depart, milieu, arrivee);

      const couleur = !ligne.en_service
        ? COULEUR_COUPE
        : ligne.simule
          ? COULEUR_SIMULE
          : new THREE.Color(ligne.couleur);
      const tube = new THREE.Mesh(
        new THREE.TubeGeometry(courbe, 48, ligne.en_service ? 0.5 : 0.8, 6, false),
        new THREE.MeshBasicMaterial({
          // Une ligne hors service est une alerte : rouge saturé qui déclenche le halo.
          color: ligne.en_service ? couleur : couleur.clone().multiplyScalar(3),
          transparent: true,
          opacity: ligne.en_service ? 0.45 : 0.95,
          depthWrite: false,
        }),
      );
      this.scene.add(tube);
      if (ligne.en_service && ligne.transit_mw) this.ajouterFlux(courbe, ligne);
    }
  }

  /** Particules lumineuses qui parcourent la ligne dans le sens du courant. */
  private ajouterFlux(courbe: THREE.QuadraticBezierCurve3, ligne: Ligne3D): void {
    const puissance = Math.abs(ligne.transit_mw ?? 0);
    const nombre = Math.round(4 + Math.min(18, puissance / 4));
    const phases = new Float32Array(nombre).map((_, k) => k / nombre);
    const geometrie = new THREE.BufferGeometry();
    geometrie.setAttribute('position', new THREE.BufferAttribute(new Float32Array(nombre * 3), 3));
    const points = new THREE.Points(
      geometrie,
      new THREE.PointsMaterial({
        map: this.halo,
        color: COULEUR_FLUX.clone().multiplyScalar(1.2),
        size: 5 + Math.min(7, Math.sqrt(puissance)),
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    this.scene.add(points);
    // Sens : positif de poste_a vers poste_b, comme la courbe ; sinon on la parcourt à l'envers.
    const sens = (ligne.transit_mw ?? 0) >= 0 ? 1 : -1;
    this.flux.push({
      courbe,
      points,
      phases,
      vitesse: sens * (0.05 + Math.sqrt(puissance) * 0.025),
    });
  }

  private construirePostes(): void {
    const puissances = this.donnees.postes.map((p) => p.puissance_mw ?? 0);
    const maximum = Math.max(1, ...puissances);
    for (const poste of this.donnees.postes) {
      const role = !poste.alimente
        ? 'coupe'
        : poste.simule
          ? 'simule'
          : poste.source
            ? 'source'
            : 'poste';
      const couleur = {
        coupe: COULEUR_COUPE,
        simule: COULEUR_SIMULE,
        source: COULEUR_SOURCE,
        poste: COULEUR_POSTE,
      }[role];
      const eclat = ECLAT[role];
      const intensite = Math.sqrt((poste.puissance_mw ?? 0) / maximum); // 0 → 1
      const position = this.vers3D(poste.x, poste.y, HAUTEUR_POSTE);

      // Pied lumineux : un trait vertical du sol jusqu'à la lumière.
      const pied = new THREE.Mesh(
        new THREE.CylinderGeometry(0.25, 0.25, HAUTEUR_POSTE, 6),
        new THREE.MeshBasicMaterial({ color: couleur, transparent: true, opacity: 0.6 }),
      );
      pied.position.copy(position).y -= HAUTEUR_POSTE / 2;
      this.scene.add(pied);

      // Cœur (cible du survol).
      const coeur = new THREE.Mesh(
        new THREE.SphereGeometry(role === 'poste' ? 2.2 : 3.2, 20, 14),
        new THREE.MeshBasicMaterial({ color: couleur.clone().multiplyScalar(eclat.coeur) }),
      );
      coeur.position.copy(position);
      coeur.userData.poste = poste;
      this.cibles.push(coeur);
      this.scene.add(coeur);

      // Halo : taille et éclat fixés par la gravité, à peine modulés par la puissance.
      const sprite = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: this.halo,
          color: couleur.clone().multiplyScalar(eclat.halo),
          transparent: true,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      const base = eclat.taille * (0.85 + 0.3 * intensite);
      sprite.scale.setScalar(base);
      sprite.position.copy(position);
      this.scene.add(sprite);
      this.lumieres.push({
        sprite,
        base,
        phase: Math.random() * Math.PI * 2,
        pulsation: eclat.pulsation,
        vitesse: eclat.vitesse,
      });

      // Vraie lumière sur le relief : alertes et sources seulement (le bleu reste discret).
      if (eclat.lumiere > 0) {
        const lumiere = new THREE.PointLight(couleur, eclat.lumiere, 170, 2);
        lumiere.position.copy(position);
        this.scene.add(lumiere);
      }
    }
  }

  // --- Animation -----------------------------------------------------------------------------

  /** Arrivée de la caméra : vue de dessus, puis bascule vers une vue inclinée sur l'île. */
  lancerIntro(): void {
    const etendue = this.etendue;
    this.intro = {
      debut: performance.now(),
      depart: new THREE.Vector3(0, etendue * 1.9, 1),
      arrivee: new THREE.Vector3(etendue * 0.18, etendue * 0.62, etendue * 0.78),
    };
    this.controles.enabled = false;
  }

  set rotationAuto(active: boolean) {
    this.controles.autoRotate = active;
    this.controles.autoRotateSpeed = 0.35;
  }

  private boucle = (): void => {
    this.animation = requestAnimationFrame(this.boucle);
    const dt = Math.min(this.horloge.getDelta(), 0.05);
    const temps = this.horloge.elapsedTime;

    if (this.intro) {
      const t = Math.min(1, (performance.now() - this.intro.debut) / DUREE_INTRO_MS);
      this.camera.position.lerpVectors(this.intro.depart, this.intro.arrivee, lissage(t));
      this.camera.lookAt(0, 0, 0);
      if (t >= 1) {
        this.intro = null;
        this.controles.target.set(0, 0, 0);
        this.controles.enabled = true;
      }
    } else {
      this.controles.update();
    }

    for (const { courbe, points, phases, vitesse } of this.flux) {
      const positions = points.geometry.attributes.position as THREE.BufferAttribute;
      for (let k = 0; k < phases.length; k++) {
        phases[k] = (phases[k] + vitesse * dt + 1) % 1;
        const p = courbe.getPointAt(phases[k]);
        positions.setXYZ(k, p.x, p.y, p.z);
      }
      positions.needsUpdate = true;
    }
    for (const { sprite, base, phase, pulsation, vitesse } of this.lumieres) {
      sprite.scale.setScalar(base * (1 + pulsation * Math.sin(temps * vitesse + phase)));
    }
    this.composition.render();
  };

  // --- Interaction ---------------------------------------------------------------------------

  private surMouvement = (evenement: PointerEvent): void => {
    const rect = this.rendu.domElement.getBoundingClientRect();
    this.souris.set(
      ((evenement.clientX - rect.left) / rect.width) * 2 - 1,
      -((evenement.clientY - rect.top) / rect.height) * 2 + 1,
    );
    this.rayon.setFromCamera(this.souris, this.camera);
    const touche = this.rayon.intersectObjects(this.cibles)[0];
    this.rendu.domElement.style.cursor = touche ? 'pointer' : '';
    this.onsurvol?.(
      touche
        ? {
            poste: touche.object.userData.poste as Poste3D,
            x: evenement.clientX,
            y: evenement.clientY,
          }
        : null,
    );
  };

  private surSortie = (): void => this.onsurvol?.(null);

  private redimensionner(): void {
    const { clientWidth: largeur, clientHeight: hauteur } = this.conteneur;
    if (!largeur || !hauteur) return;
    this.camera.aspect = largeur / hauteur;
    this.camera.updateProjectionMatrix();
    this.rendu.setSize(largeur, hauteur);
    this.composition.setSize(largeur, hauteur);
  }

  /** Libère la carte graphique : à appeler à la fermeture de la vue. */
  detruire(): void {
    cancelAnimationFrame(this.animation);
    this.observateur.disconnect();
    this.controles.dispose();
    this.rendu.domElement.removeEventListener('pointermove', this.surMouvement);
    this.rendu.domElement.removeEventListener('pointerleave', this.surSortie);
    this.scene.traverse((objet) => {
      const maillage = objet as THREE.Mesh;
      maillage.geometry?.dispose();
      const materiaux = maillage.material;
      for (const materiau of Array.isArray(materiaux) ? materiaux : materiaux ? [materiaux] : []) {
        (materiau as THREE.MeshStandardMaterial).map?.dispose();
        materiau.dispose();
      }
    });
    this.halo.dispose();
    this.composition.dispose();
    this.rendu.dispose();
    this.rendu.domElement.remove();
  }
}
