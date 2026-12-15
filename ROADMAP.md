# Feuille de route — MediaLibrary

Carte des **priorités**, rien d'autre. Les récits de travaux terminés vivent
dans **git** ; les rejets dans `eval/DECISIONS.md` (photothèque),
`eval/DECISIONS_UI.md` (écran), `eval/DECISIONS_TAGGING.md` (ce que le modèle
écrit) et `docs/DECISIONS_OUTILLAGE.md` (canaux, pilotage, livraison) ; la
méthode dans `eval/METHODE.md` ; le chantier performance dans
`PERFORMANCE.md` ; l'éphémère dans `PROMPT_NOUVELLE_SESSION.md`.

> **Ce fichier se relit en entier en début de session.** Un jalon qui porte
> « FAIT » n'est plus une priorité : il sort d'ici et reste dans git. Ménagé
> les 05/09, 09/09, 13/09 et **13/12** — ce dernier en REVÉRIFIANT chaque
> point sur la machine, pas en recopiant : trois échéances étaient passées
> sans que personne ne regarde.

> **`N:\Photos` se connecte à chaque session** — règle dans `CLAUDE.md`
> (« Tester en réel »), depuis le 29/08.

---

## 1. EN COURS — la cohérence des tags (12–13/12)

Le 6ᵉ axe (les mots écrits) a rendu le tagueur cherchable, et donc ses
incohérences visibles. Page **`/coherence`** : les groupes du même sujet qui
se contredisent, la bête à choisir (ou « aucun de ces animaux » + mot libre),
*Corriger*, l'extension au même sujet, « C'est juste », *Annuler*. Un
verdict SURVIT au re-tagging et la recherche oublie le mot retiré. Verdicts
et récit : `eval/DECISIONS_TAGGING.md`.

**Fait** : les 19 groupes traités par Mike (31 photos, XMP vérifiés 31/31,
contre-épreuve 30/31), *Annuler* vu de bout en bout, les accords.

**Reste** :
- **15/12 au matin** : Mike a passé les accords et 6 des 8 photos « Le nom
  dit autre chose » (5 chats rendus à « chat », Google Dream en
  « insectes ») — XMP **39/39** conformes, contre-épreuve 38/39. Les 2 lapins
  de Norvège ont révélé que l'espèce d'une fiche animal était une
  SUPPOSITION de YOLO (Pins, lapin en peluche, « chien ») : table « Les
  animaux nommés » sur `/coherence`, Pins confirmé « pas un animal vivant ».
  **Les 16 autres fiches attendent la confirmation de Mike** (une ligne
  chacune) ; « C'est juste » attend toujours son premier vrai cas ;
- « C'est juste » sur un VRAI groupe — à la première fausse alerte ;
- le seuil « même sujet » **0,78** n'est mesuré que sur le mur de Sissi ;
- la **prévention** des représentations — § 2.

## 2. EN COURS — prévenir les erreurs d'espèce (13/12)

**Mesuré le 13/12** (`mesure_sources_erreurs_especes.py`, verdict dans
`eval/DECISIONS_TAGGING.md`) : le mot de représentation est un signal
maigre (4 erreurs) ; **YOLO prend les chats de la famille pour des chiens**
(63 détections NOMMÉES par Mike) ; le signal sûr est **l'animal nommé par un
humain contre les mots du tagueur** — 10 photos, dont 7 chats écrits
« chien ». **Livré le 15/12 (choix de Mike : une file de revue)** : 8 photos
« Le nom dit autre chose » sur `/coherence`, et le nom humain remplace YOLO
comme second regard de l'arbitre. Mike en a corrigé 6 le jour même.

---

## 3. Ce qui attend Mike — vérifié sur la machine le 13/12

- **2 dépôts dans `/tri` depuis le 01/11** (41 jours) — les siens, deux
  photos du 01/11. C'est la lampe orange « 2 » de l'en-tête.
- **`_A TRIER`** : les 14 doublons vidéo sont partis ; restent **4 voisins**
  (même durée, 0,4–0,7 % d'écart de taille : à regarder, pas à jeter) et
  **`20260731_232718.mp4` à RENOMMER** (35,81 s ici, 37,24 s dans le fonds :
  deux films distincts). `verifier_plan_annee.py` le redit à chaque passage ;
  le bat 26 ne bouge rien tant que les 5 cibles sont prises.
- **La corbeille des photos** : 256 entrées, 603 Mo, rétention 180 jours —
  les premières expirent vers le **04/03/2027**, les dernières le 16/03.
  Purger plus tôt est irréversible : bat 24, son geste.
- **Prouver la vue d'un NON-admin** à l'écran (chantier 19) : un compte
  d'essai, et `verifier_non_fuite.py` qui veut deux comptes.
- **L'e-mail d'invitation** pour Flo et Papa : l'adresse, le prénom + mot de
  passe (que Mike donne), un renvoi vers `/aide`. À écrire en dernier — et
  `/aide`, c'est sa famille qui la lira : un jugement, pas une tâche.
- **D1 — la copie HORS SITE. Le risque le plus lourd du projet.** Le NAS est
  le SEUL exemplaire des ~40 000 photos et de tout ce qui a été écrit dessus
  (40 000 XMP réécrits en septembre, des corrections encore le 13/12). Un NAS
  chez soi ne protège ni du feu, ni du vol, ni d'une fausse manœuvre.
  Repoussée par Mike le 09/09 ; le jour où elle se rouvre, deux choses vont
  ENSEMBLE : choisir le fournisseur, et écrire le banc qui prouve que la
  copie distante contient ce que le NAS contient.

## 4. Travail ordinaire, sans urgence

- **C3 — le chargement à la demande** (décidé par Mike) : la page du fonds
  ENTIER coûte encore ~3,5 s serveur (C3 bis, 22/09 : 7,3 → 3,5 s) ; la vraie
  pagination reste à faire. **C4** : ~2,5 s au premier chargement après un
  redémarrage (caches froids — la nature d'un cache). Détail : `PERFORMANCE.md`.
- **La PROCHAINE campagne de tagging** — B1·B2·B3·B4 ne se tranchent
  qu'ensemble, et rien ne presse. Ce qu'il faut poser sur la table avant :
  le coût réel (une campagne est une SEMAINE : 16 s/photo mesurés ; plancher
  9,6 s pour `qwen3.5:4b`, 3,2 s pour `qwen3-vl:2b`) ; ce qu'un autre modèle
  donnerait, **en aveugle** sur un A/B (`qwen3.5:4b` a été retenu sur 8 photos
  ciblées, pas en aveugle) ; et **B4**, la cicatrice SQLite « another row
  available » sur `20180805_095733.jpg` (photo saine, défaut de LECTURE
  concurrente sous charge) — à chercher à froid AVANT de la revoir de nuit.
  Le verrou : `mesure_copie_base.py` d'abord. B3 (les documents dans le
  prompt) est tranché : pas de campagne (04/10).
- **Les files de revue de `/sensibles`** : Documents 87, Captures 443,
  Ressemblances 400 — rien n'y est masqué d'office (choix de Mike, 22/09), à
  son rythme. Les photos EN ATTENTE de verdict : **0** (13/12).
- **8 photos illisibles** (`failed` : image tronquée, 0 octet traité) — dont
  4 PNG de `Photos Mike\2018\04 Avril\Weekend Ju-Jitsu Chateau d'Oex` et 2
  de `Photos Flo\Friends`. Probablement des fichiers abîmés à la source ;
  rien à faire tant qu'une meilleure copie ne réapparaît pas (comme D2, les
  633 photos sans copie connue, `docs/photos_perdues.md`).
- **Le recensement** (hebdomadaire, ~30–40 min, lecture seule) : dernier
  abouti le **07/12** (29 min 32 s), prochain dû vers le 14/12. Chaque
  redémarrage du serveur le TUE : ne pas livrer de `server.py` pendant qu'il
  tourne (`maint.lourde` le dit). Le rendre reprenable reste une piste.
- **2 Motion Photos `google` de plus de 8 Mo** que le bat 42 a sautées
  (16/09) : la vidéo embarquée y est encore. Le vrai correctif reste le
  réglage « Photo animée » du téléphone.
- **Le tri des dépôts** (B8) s'éprouve à l'usage.
- **Tirer plus du LLM local à matériel constant** (piste de Mike, 22/08) :
  sortie contrainte, auto-cohérence, petits modèles récents. Se renseigner à
  l'ouverture de toute session qui touche au tagging — le domaine bouge
  vite. Rien ne se câble sans banc **en aveugle** (`eval/METHODE.md`).

## 5. Clos depuis la relecture du 13/09 — une ligne chacun, le détail dans git

- **Windows / KB5124008 (A5)** : machine en 26300.**10251** (UBR 9278 en
  septembre), pause expirée le 12/11, le KB absent des paquets CBS,
  `device_bash` fonctionne (`mesure_windows_maj.py`, 13/12).
- **Photo sensible en attente (A2)** : 0.
- **Le ménage (A4)**, les gestes git (A6), les 14 doublons vidéo (A7), les
  vignettes orphelines (bat 51, 16/09, 90 Mo).
- **Chantier 19, la vie privée à la demande** : six briques livrées
  (`docs/CHANTIER_19_VIE_PRIVEE.md`) ; il absorbe la piste « ouvrir la
  médiathèque à toute la famille ». Reste la preuve non-admin (§ 3).
- **La campagne de tagging** (05→13/09) et ses deux garde-fous (gel FR→EN,
  `exiftool -P`) ; **la veille** (P1) ; **la démo de bienvenue** = `/aide`
  enrichie (P2, reste l'e-mail, § 3) ; **le 6ᵉ axe** (12/12).
- **Les fenêtres d'annulation du 14/09** (`_corbeille_doublons_atrier.jsonl`,
  « Google porte mieux ») se sont refermées vers le 13/10 sans geste : les
  décisions de l'outil restent. **La question des 9 vidéos longues** n'est
  plus ouverte (`QUESTIONS_MIKE.md` : aucune question, 12/12).

---

## Acquis — ne pas reproposer (détail : git + `eval/DECISIONS.md`)

- **Le chip est FINI (26/08)** : `.chip` vit dans `components.css` seul,
  `font:` compris. `.pchip` n'existe plus. Ce qui reste local doit DIFFÉRER et
  se dire (`subjects` : `padding` ; `gallery` : `user-select` et l'état `.on`).
- **Cibles tactiles (26/08)** : les **221** cibles des onze pages sont
  comptées — **0 manquement prouvé**. `verifier_cibles.py` lit l'imbrication
  du HTML, ce que `createElement` bâtit et la cascade à quatre étages. Ne pas
  re-parcourir à l'œil, et ne pas proposer de lire la LARGEUR : angle mort
  assumé, dit dans le rapport.
- **Accessibilité des contrôles (26/08)** : les **154** gestionnaires de clic
  sont posés sur des contrôles — 138 natifs, 3 opérables à la main, 13
  déclarés redondants, **0 grief de niveau A** (`verifier_controles.py`).
- **`[hidden]` gagne contre `display:` depuis le 12/09** (`ui/base.css`, sans
  `!important`). Ne pas reposer une rustine locale par page.
- **UNE seule règle lit la date dans un nom de fichier, UNE seule lit les
  années du dossier** (12/09) : `server._fname_time` et `server._path_years`
  délèguent à `faits_vue.epoch_du_nom` et `renommage_facts.path_years`, toutes
  deux mémoïsées. Les lecteurs étaient déclarés miroirs sans jamais avoir été
  comparés. `mesure_miroir_dates.py`, deux couples, **0 désaccord sur 44 966
  fichiers** — mais un cas limite réel côté nom (une heure impossible
  basculait au jour SUIVANT), tranché en faveur de la règle STRICTE.
- **`git_agent.tests_pour` lance aussi les bancs qui CITENT un module touché**
  (12/09) : l'appariement par NOM seul laissait **63 bancs** invisibles, dont
  59 citent `server.py` — **cinq étaient ROUGES**, tous accrochés à une
  ORTHOGRAPHE du source qu'une correction avait changée ; réécrits sur
  l'arbre. Une **règle 3** a suivi le jour même : le GRAPHE des imports, parce
  que la 2 ne voyait pas le banc qui fait `import x` (`renommage_facts.py`
  livré avec 1 banc sur 11). Large par construction : c'est un filet, pas un
  filtre. Son seul trou est NOMMÉ (`BANCS_A_LA_MAIN`) : `test_tagging.py`
  tague pour de vrai et veut le serveur arrêté.
- **Stockage** : SQLite local WAL (**44 665 entrées**, 119 772 vecteurs),
  embeddings BLOB, backup NAS snapshot + `backup_verify`.
- **Reconnaissance** : SigLIP 2 (90 % r1) ; animaux 97,4 % r1 ; prototypes
  multiples ; vérif d'espèce.
- **Nommage** : attribution unifiée personnes+animaux (multi-noms, annulation
  10 s), rejets réversibles, reclassement `personne:`→`animal:` réversible.
- **Fichiers / rangement** : `/browse` réversible, dédoublonnage (8,4 Go),
  rangement par année, orchestrateur de maintenance.
- **Renommage** : cœur + plan + applicateur réversibles ; **7 058 renommages
  appliqués et observés** (0 sauté, noms humains intacts) ; garde-fou date de
  SCAN (asymétrique, toléré à un an).
- **Un nom de fichier se trompe à ~7 %** (06/09, 40 canoniques vérifiées au
  sha256, 3 étaient une AUTRE photo). Toute purge ou tout rapprochement qui
  s'appuie sur le NOM seul détruirait des originaux à cette échelle.
- **UI** : design system « chambre noire » (tokens, plancher a11y), planche
  contact, `/reglages`, `/people`, `/sujets` guichet unique ; faits
  `date · lieu · noms` sous chaque vignette et dans la visionneuse, avec leur
  SOURCE, produits par la VUE et par un seul rendu partagé.
- **Vignettes côté client** : `window.Vignettes` (`ui/global.js`) —
  IntersectionObserver à 400 px **et** file unique plafonnée à 4 requêtes en
  vol. `loading="lazy"` natif **ne borne rien** : il pose N requêtes d'un coup
  et un navigateur n'ouvre que six connexions par hôte (mesuré au navigateur
  le 06/09 : 585 tuiles demandées d'un coup bloquaient un AUTRE onglet).
- **Correction** : faux positifs « Corriger »/« Nettoyer », retrait SÛR
  (`untag`→`exclude`), `exclude` autorité partout + auto-guérison.
- **Perf acquise** : scoring vectorisé (156 s → qq s) ; `/api/thumb` (−98 %
  d'octets NAS) ; `_send_file` Range/streaming ; workers sous ordonnanceur ;
  GpuArbiter 27/27 ; compression HTTP (O11) ; `flush()` au lieu de `save()`
  (O14, 627 ms sous verrou → 0,1) ; HTTP/1.1 et `Last-Modified` (12/09) ;
  ramasse-miettes gelé et espacé (×3,8).
- **Tagging** : `qwen3.5:4b`, prompt v3fr ; Knowledge Builder : faits
  noms/date/lieu structurés et sourcés (`faits`), noms JAMAIS via le prompt ;
  `TAGGING_PIPELINE_VERSION` estampillée (`pipe`) ; 1 lecture exiftool/photo ;
  **`exiftool -P` depuis le 12/09** — le tagueur ne détruit plus la date des
  fichiers. **Le fonds ENTIER porte `qwen3.5:4b|v3fr|kb1` depuis la nuit du
  12 au 13/09** : 40 525 photos, 1 abandon.
- **Les vignettes de grille sont à 100 %** (13/09, `mesure_couverture_
  vignettes.py` sur les quatre fonds) — elles manquaient sur 98 % du fonds le
  11/09. Le tagueur en a posé une au passage ; le fil de fond n'a pas eu à
  rattraper quoi que ce soit. Les **4 133 vidéos** sont hors de ce compte.
- **Le gel du dictionnaire FR→EN a tenu** (posé le 05/09, observé le 13/09) :
  le retag FR seul a vidé `kw_en` sur **40 525 photos sur 40 525**, le
  dictionnaire appris est tombé à **0 paire**, et l'élargissement sert
  désormais les **3 862 paires GELÉES** (`source: gelé`). Sans ce garde-fou la
  recherche élargie serait morte sans une ligne d'erreur. **Ne pas « nettoyer »
  `dico_fr_en.json`** : c'est la seule copie de cette matière.
- **Index / vecteurs** : cascade `forget_everywhere` au scan — pilotée par
  l'index, donc aveugle à une clé déjà oubliée (21/08) ; re-clé complet
  (22/08) : `rekey_everywhere` transporte les DÉCISIONS humaines des fiches
  `PEOPLE`/`PETS` ; **2 374 vecteurs orphelins purgés et observés**,
  quarantaine réversible.
- **Observabilité** : boucle scan/backup (O5), `backup_verify`, trois tâches
  de fond EXIF dans `/reglages` ; comptes de l'index au goulot ; horloge des
  routes et des PHASES (`_perf_routes.json`, `/api/perf`).
- **Recherche** : quatre dimensions (noms · lieux · période · sens) ; **une
  seule règle de date**, **une seule règle de LIEU** (`faits_vue`) et **une
  seule autorité des NOMS** (`_autorite_des_noms`), partagées par le
  renommage, le KB, `/sujets` et la recherche.
- **Mesure** : les bancs `mesure_*` lisent une COPIE, jamais `photos.db` ;
  `mesure_copie_base.py` fabrique cette copie (API `backup`, source en
  `mode=ro`) — plus un geste de Mike avant de mesurer.
- **Pilotage** : trois canaux-fichiers, une seule façon de les lire
  (`canal.py`) — `_commande_serveur.txt`, `_commande_git.txt`,
  `_commande_banc.txt`. Les superviseurs se retirent quand la **génération**
  change. `GET /api/serveur` dit `demarre_a` et `code_a_jour`.
- **Hygiène et livraison** : nettoyage réversible (bat 29) ; `27 - Git.bat`
  reste le guichet des gestes de Mike ; `git_agent.py` livre pour la sandbox
  **après contrôles** (serveur à jour, tests des modules touchés, `.bat` ASCII
  pur, lint). L'ordre ne s'inverse pas : **observer AVANT de commiter**.

---

## Réserve — futur, non prioritaire

- **Vidéo → audio** : coût élevé, valeur incertaine, aucun déclencheur.
- **Bibliothèque Figma** : le design system vit dans le code ; un miroir
  serait de la doc à double entretien.
- **Récits LLM auto** : écartés (hallucination).

**Vision** : une mémoire familiale à provenance. Deux tests — « PC mort lundi,
tout revit vendredi » et « aucun fait affirmé sans provenance ».
