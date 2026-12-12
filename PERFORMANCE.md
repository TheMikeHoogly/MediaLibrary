# Performance — ce qui est mesuré, et ce qui reste à faire

> Ouvert le **10/09/2026 au soir**, pendant la campagne de retag. Tout ce qui
> est chiffré ici a été **observé sur la machine de Mike**, pas estimé. Quand un
> chiffre manque, c'est écrit en toutes lettres — une performance supposée n'est
> pas une performance.

---

## 0. La règle de ce chantier

**Mesurer d'abord, sur la vraie machine, sous la vraie charge.**

Ce projet a déjà payé pour l'avoir oublié. Le 09/09, un instrument aveugle a
annoncé 136 Ko de ménage là où il y en avait 349,8 Mo. Le 10/09, une correction
de cache posée sur deux chemins d'écriture sur trois est passée verte parce que
le banc listait les chemins connus au lieu de compter les absents. Un chiffre
qu'on n'a pas vu tomber n'est pas un chiffre.

D'où l'ordre, non négociable :

1. une **horloge** dit quelle route coûte ;
2. un **banc** dit pourquoi, en comparant deux écritures sur la même donnée ;
3. la correction est écrite, **testée contre l'ancienne écriture prise pour
   oracle**, livrée, puis **réobservée en réel** ;
4. la même horloge dit si le chiffre a bougé.

Sans l'étape 4, on n'a pas optimisé : on a espéré.

---

## 1. L'horloge des routes — l'instrument

Livrée le 10/09 (`feat/horloge-des-routes`, fusionnée en `743fef9`).

Elle se pose dans les enveloppes de `do_GET` / `do_POST`, jamais dans le
routeur de 250 lignes : une horloge qui oblige à toucher chaque branche finit
par ne mesurer que les branches qu'on a pensé à instrumenter.

- `_route_perf(methode, chemin)` replie les routes à argument —
  `/media/`, `/uploads/`, `/face_thumbs/`, `/animal_thumbs/` deviennent
  `préfixe + '*'`. Sans ce repliage, `/api/thumb?key=…` ferait 44 604 lignes de
  tableau et aucune information.
- `_perf_note` **ne lève jamais**. Un instrument qui fait tomber la requête
  qu'il mesure est pire que pas d'instrument.
- Six seaux : `< 30 ms`, `30–100`, `100–300`, `300–1 000`, `1 000–3 000`,
  `> 3 000`. Le total dit où part le temps de la machine ; les seaux disent ce
  que **ressent** celui qui attend. Les deux vues sont nécessaires et ne
  désignent pas le même coupable.
- `_perf_routes.json` est déposé à chaque cycle de maintenance (~5 min) et
  `/api/perf` le rend à la demande.

> Le 10/09 à 22:56, le fichier a d'abord semblé absent : le banc l'a cherché
> **2 min 40 avant** le premier cycle. Ce n'était pas une panne. Un instrument
> qui écrit périodiquement doit dire *quand* il écrira — celui-ci le dit
> maintenant dans son message d'absence.

### Le premier relevé — 10 min de trafic réel, 10/09 22:56 → 23:06

| Route | n | total | pire | ce que ça dit |
|---|---:|---:|---:|---|
| `GET /files` | 2 | 32,7 s | **31,4 s** | la page la plus utilisée du site |
| `GET /api/corbeille` | 2 | 8,2 s | 4,88 s | **sous `FILE_OPS_LOCK`** |
| `GET /api/pets/list` | 1 | 2,87 s | 2,87 s | boucle imbriquée |
| `GET /api/geo` | 2 | 1,95 s | 993 ms | tout l'index à chaque ouverture de la carte |
| `GET /api/maint/status` | 4 | 1,68 s | 532 ms | **les quatre** entre 300 ms et 1 s |
| `GET /api/sensibles` | 10 | 1,27 s | 448 ms | |
| `GET /api/facecrop` | 432 | 846 ms | 47 ms | **431 sous 30 ms** — le cache tient |
| `GET /api/status` | 27 | 509 ms | 29,9 ms | |
| `/map`, `/reglages`, `/people`, `/pets`, `/` | 8 | 75 ms | 12,8 ms | les gabarits ne coûtent rien |

Deux choses à lire ici, et la seconde est la plus importante.

**Les pages HTML ne coûtent rien.** `/map` rend en 12,8 ms. Ce n'est donc ni le
gabarit, ni le CSS, ni la compression : tout le temps est dans les **données**
qu'une route va chercher.

**Le cache de vignettes tient.** 432 découpes de visages servies, 431 sous
30 ms. C'est la correction du 10/09 (cache indépendant du `mtime`, estampille
séparée) observée sous charge réelle, pendant la campagne. Rien à y refaire.

---

## 2. `GET /files` : 31,4 s — trouvé, mesuré, corrigé

### Le banc

`mesure_parcours_dossier.py`, lancé sur `Photos Mike/2022`
(**2 465 photos**, partage SMB), trois tours, méthodes **alternées** pour que le
cache SMB ne favorise pas celle qui passe en second :

```
iterdir + is_file (actuel)   froid   26,05 s    meilleur  25,55 s    x 1,0
os.scandir                   froid  308,5 ms    meilleur 308,5 ms    x 82,8
os.scandir + stat            froid  322,8 ms    meilleur 322,8 ms    x 79,2
```

**Un facteur 84.** Et le coupable n'est pas le réseau : **10,57 ms par
fichier**, alors qu'un aller-retour SMB en coûte 0,3 à 2. C'est le **nombre**
d'appels qui payait.

`Path.is_file()` est un `stat()` — un aller-retour par fichier. Et l'ancienne
écriture faisait **deux tournées** du dossier : une pour les fichiers, une pour
les sous-dossiers. `os.scandir` reçoit le type dans la ligne de répertoire
elle-même : le partage répond **une fois** pour le dossier entier.

Le troisième relevé mérite d'être lu deux fois : `os.scandir + stat` ne coûte
que **14 ms de plus** que `scandir` seul. Sous Windows, la taille et la date
viennent de la même ligne de répertoire. Le repli « le fichier n'est pas dans
l'index, je fais un `stat()` » peut donc devenir gratuit lui aussi.

### La part de l'index

Sur la même requête, `_index_entries_under` balaie les **44 121** clés de
l'index — quel que soit le dossier demandé :

```
_pkey actuel (un objet Path par clé)   264,1 ms
sans construire de Path                 21,6 ms   x 12,2
carte déjà normalisée                    5,7 ms   x 46,2
```

**Mais 264 ms sur 26 300, c'est 1,0 %.** Le noter, ne pas s'y précipiter :
c'est exactement le genre de chiffre qui séduit et qui ne change rien.
Il devient intéressant *après* la correction du parcours — pas avant.

### Ce qui a été fait

`_lister_dossier(dossier, rec)`, posé à côté de `_is_hidden_path`, appelé par
`_serve_gallery`. `os.scandir` en mode simple, `os.walk` en récursif — et en
récursif, l'élagage se fait **dans `dirs[:]`**, donc `@eaDir` (qui contient une
vignette Synology par photo) n'est plus **parcouru** avant d'être jeté.

`test_parcours_dossier.py` — **16 bancs, verts**. Le principe : l'**ancienne
implémentation est gardée dans le fichier de test et sert d'oracle**. Chaque
banc construit un arbre (dossiers cachés `.` `@` `#`, extensions en majuscules,
non-médias, imbrication à trois niveaux, tri insensible à la casse) et vérifie
que les deux écritures rendent **exactement** la même chose, ordre compris.

Deux bancs comptent ce que le changement prétend économiser : ils
**interceptent `os.stat`** et exigent une division par dix au moins. Une
optimisation qui ne se compte pas est une intention.

Deux bancs relisent `server.py` par l'arbre syntaxique : `_serve_gallery`
appelle bien `_lister_dossier`, et il n'y reste **ni `rglob` ni `.iterdir()`**.
C'est la leçon du 10/09 — une correction posée à côté de l'ancien chemin laisse
la session suivante croire aux deux.

Une différence de comportement est assumée et écrite dans la docstring : en
récursif, un lien symbolique **cassé** portant une extension média entrait
autrefois puis ressortait par `is_file()`. Le vérifier coûterait un `stat()`
par fichier — c'est-à-dire tout ce qu'on vient d'économiser.

### Réobservé en réel — et ce que l'observation corrige

Serveur redémarré **23:19:45 sur le code de 23:19:22**, zéro traceback,
campagne reprise. Trois ouvertures de dossier plus tard, l'horloge dit :

| | avant (10/09 22:56) | après (11/09) |
|---|---:|---:|
| `/files` **à froid** | 31,4 s | **10,2 s** |
| `/files` **à chaud** | 1,35 s | ~1,6 s |

**Le banc promettait 84×, la page a rendu 3×. Les deux chiffres sont justes**,
et l'écart enseigne quelque chose qu'aucun banc ne pouvait dire :

- Le banc mesurait **le parcours seul** : 26,05 s → 308 ms. Ce gain-là a bien
  eu lieu — il représente les **21 secondes** qui ont disparu du chemin froid.
- Mais `/files` ne fait pas que parcourir. Les ~10 s restantes sont
  **l'enrichissement des 2 465 photos** (`_faits_pour` sur chacune), le
  balayage de l'index, et la sérialisation du JSON. Je ne les avais pas
  mesurées ; je les avais supposées petites. Elles ne le sont pas.
- Et **à chaud, rien n'a changé** — parce que rien n'avait à changer : Windows
  garde les métadonnées du répertoire en cache, donc les 2 465 `stat()` de
  l'ancienne écriture ne touchaient déjà plus le réseau. L'ancien code n'était
  catastrophique **que sur un dossier pas vu depuis un moment** — c'est-à-dire
  exactement le geste que Mike fait quand il cherche une photo.

> La leçon, et elle vaut pour la suite de ce chantier : **un banc qui isole un
> morceau prouve le gain de ce morceau, pas celui de la page.** Il faut les
> deux mesures, et c'est la seconde qui compte.

Reste donc à savoir où partent les 10 secondes froides. C'est une **horloge de
phases dans `_serve_gallery`** — posée le 11/09 au matin, § 2 bis.

---

## 2 bis. L'horloge de phases — et les 10 secondes qui ne sont pas revenues

Livrée le 11/09 (`feat/horloge-de-phases-galerie`).

- `_Phases` : `top(nom)` range le temps écoulé depuis le top précédent, donc
  **la somme des phases est le temps de la fonction** ; un oubli se voit comme
  une phase trop grosse, pas comme un temps disparu. Une sous-phase porte un
  point (`enrichir.faits`) et fait PARTIE de sa parente.
- `/api/perf` et `_perf_routes.json` gagnent `phases` (agrégat par route) et
  `derniers` (les 20 dernières exécutions en détail — c'est là qu'on lit UNE
  ouverture froide, que l'agrégat noierait). **Aucun nom de dossier** n'y
  entre : la route se lit sans garde admin (règle 10).
- **La page rendue est inchangée, et c'est prouvé** : l'arbre syntaxique de
  `_serve_gallery` instrumentée, une fois l'instrumentation retirée et les cinq
  valeurs sorties du littéral réinsérées, est **identique** à celui d'avant.
  Les bancs durables (`test_horloge_phases.py`, 15) tiennent les arguments des
  appels chronométrés, l'ordre des phases et l'absence de nom de dossier —
  trois mutations écrites exprès, trois rouges.

### Le relevé — 11/09, 08:15 → 08:18, serveur redémarré à 08:14:41, campagne en cours

| ouverture | photos | total | `index` | `carte_cles` | `parcours` | `enrichir` | reste |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019 — 1ʳᵉ requête après démarrage | 81 | 1 488 ms | 511 | **784** | 31 | 16 | 146 |
| 2023 | 2 098 | 1 711 ms | 481 | — | 533 | 379 | 318 |
| 2022 | 2 465 | 1 935 ms | **772** | — | 357 | 437 | 369 |
| 2021 | 1 602 | 1 231 ms | 477 | — | 210 | 295 | 249 |
| 2022, rouverte | 2 465 | 1 652 ms | 450 | — | 373 | 472 | 357 |
| 2018, récursif | 1 789 | 1 627 ms | 393 | — | 430 | 547 | 257 |
| **2020 — vraiment froide, cache de clés expiré** | 1 084 | **4 091 ms** | 500 | **618** | **2 638** | 166 | 169 |
| 2017 | 23 | 585 ms | 378 | — | 122 | — | 85 |

`—` : moins de 20 ms. `stats_nas` (le repli `stat()` par photo absente de
l'index) vaut **0 partout**.

**Ce que ce relevé dit, dans l'ordre où il le dit :**

1. **Les 10,2 s d'hier ne sont pas revenues.** Huit ouvertures, dont une
   première requête après démarrage et un dossier jamais ouvert de la
   matinée : de 0,6 à 4,1 s. Je n'ai **pas** d'explication mesurée du chiffre
   d'hier. L'horloge reste en place, et si une ouverture à 10 s se reproduit
   chez Mike, `derniers` dira laquelle des phases l'a faite — c'est la seule
   manière honnête de clore ce point.
2. **Deux balayages de TOUTE la photothèque à chaque ouverture, quelle que
   soit la taille du dossier.** `index` (`_index_entries_under`, un `_pkey` —
   donc un objet `Path` — par clé, sur 44 604) coûte **378 à 772 ms même pour
   23 photos**. `carte_cles` (`_key_index`) le rejoint **dès que son TTL de
   60 s a expiré** : 618 à 784 ms. Quelqu'un qui ouvre un dossier toutes les
   deux minutes paie donc **~1 à 1,5 s de balayage par clic** avant qu'une
   seule photo du dossier soit regardée. Le banc d'hier avait isolé `_pkey` à
   264 ms ; sous la vraie charge c'est 1,5 à 3 fois plus.
3. **Le parcours froid n'est pas gratuit.** `scandir` a tenu sa promesse sur
   un dossier tiède (210–533 ms pour 1 600–2 465 photos), mais 2020 vraiment
   froid prend **2,6 s pour 1 084 photos, 2,4 ms par fichier**. C'est dix fois
   mieux que l'ancien code (10,57 ms), et c'est désormais le réseau qui paie,
   pas le nombre d'appels. Le balayage du NAS que la maintenance lance après
   chaque démarrage réchauffe de toute façon les répertoires en quelques
   minutes.
4. **L'enrichissement est sain** : ~0,18 ms par photo, réparti à parts égales
   entre clé, dossier, dates et faits. Pas une cible — sauf en récursif, où
   `faits` monte à 304 ms sur 1 789 photos.
5. **La planche entière en JSON (§ 3.7) coûte peu côté serveur** : 1,4 à
   1,7 million de caractères pour ~2 000 photos, mais `json.dumps` 25–30 ms,
   gabarit ~50, envoi (gzip + socket) 55–81 ms. Ce que le NAVIGATEUR paie pour
   analyser ce JSON n'est pas mesuré.

---

## 2 ter. Les deux balayages par clic — `_pkey` mémoïsé

Livré le 11/09 (`fix/deux-balayages-par-clic`), une heure après le relevé qui
l'a désigné.

**Ce qui a changé** : rien de la règle. `_pkey(p)` rend toujours
`Path(p).as_posix().lower()` ; pour une **chaîne**, le résultat est gardé
(`lru_cache`, borne 131 072). La carte `_key_index` se rebâtit à l'identique de
`fichiers.build_key_index` — même ordre, même gagnant quand deux clés se
normalisent pareil, même clé écartée si elle lève — mais la normalisation de
chaque clé (`fichiers.norm(_resolve_key(k))`) est gardée elle aussi.
`UPLOAD_DIR` est fixé au chargement : rien ne peut périmer.

**Preuves avant livraison** (`test_pkey_memoire.py`, 10 bancs) : l'ancienne
expression sert d'oracle **avec `PureWindowsPath`** — les règles de Windows,
pas celles de la sandbox — sur quinze chemins tordus (UNC, casse, double
séparateur, `.`, séparateur final, accents, `ß`, clés d'Uploads relatives) ;
la carte est comparée au VRAI `build_key_index` de `fichiers.py` ; et la
seconde reconstruction de la carte est **comptée : zéro `Path` construit**.
Trois mutations (règle réécrite en `replace`, clé d'Uploads mal résolue,
premier gagnant au lieu du dernier) : trois rouges.

**Réobservé** — serveur redémarré 08:30:47, campagne en cours, énumération du
NAS lancée à 08:31:55 :

| | avant (08:15–08:18) | après (08:33–08:35) |
|---|---:|---:|
| `index`, 1ʳᵉ ouverture après démarrage | 511 ms | 710 ms (la mémoire se remplit) |
| `index`, ouvertures suivantes | 393 · 450 · 477 · 481 · 500 · 772 | **137 · 139 · 156** · 430 |
| `carte_cles`, TTL expiré | 618 · 784 ms | **44 ms** |
| 2022 (2 465 photos), total | 1 935 · 1 652 ms | 1 696 ms |
| 2021 (1 602 photos), total | 1 231 ms | 1 124 ms |

Le gain est là où il était attendu : **~340 ms de moins sur `index`** à chaque
clic, **~650 ms de moins** une fois par minute sur la carte — **et ce second
gain se fait verrou tenu** : pendant la reconstruction, toute vignette qui
vérifie sa visibilité par `_key_index` attendait.

**Ce qu'il ne dit pas encore** :
- Une ouverture (2017, 23 photos) a encore payé **430 ms** d'`index`. Deux
  suspects, **aucun mesuré** : `_pkey(Path(UPLOAD_DIR).resolve())`, qui fait un
  aller-retour SMB à chaque appel pour tout dossier hors Uploads, et la
  contention du GIL avec les fils CPU (visages, DINOv2, encodage sémantique)
  qui démarraient à ce moment-là. Les ~140 ms qui restent sont la VUE
  (`STORE.data.items()` filtre 44 604 clés par le prédicat de visibilité).
- Les totaux bougent peu sur 2022/2021, parce que `parcours` était ce
  matin-là plus lent qu'au premier relevé (429–642 ms contre 210–373) :
  l'énumération du NAS tournait. **Comparer phase par phase, pas les totaux**
  — c'est exactement ce que l'horloge de phases permet.

---

## 3. Ce qui est trouvé et pas encore fait

Par ordre de gain mesuré, pas par ordre de facilité.

### 3.-1 `list(vue)` et `sorted(vue)` paient DEUX passes du filtre (18/09)

Trouvé en écrivant le banc de la brique 4 du chantier 19, par un compteur qui
attendait une question et en a vu deux. **`list(vue)` et `sorted(vue)`
appellent le prédicat de visibilité deux fois par clé** : `list()` demande
d'abord une taille pour dimensionner son tableau, `operator.length_hint`
tombe sur `VueFiltree.__len__` — qui filtre tout — puis `__iter__` refiltre
tout. `for k in vue`, `vue.keys()` et `len(vue)` n'en paient qu'une.

| | appels du prédicat |
|---|---:|
| `list(vue)` / `sorted(vue)` | **2 × n** |
| `for`, `.keys()`, `len()` | n |

Sur le fonds : **88 890 appels au lieu de 44 445**, soit ~8 ms par
`list(STORE.data)` aujourd'hui (le prédicat est à ~0,17 µs quand personne ne
restreint). `server.py` compte **47** appels de cette forme.

**Deux fausses pistes, écartées par la mesure, pas par le raisonnement :**
`__length_hint__` ne sert à rien (`length_hint` essaie `__len__` d'ABORD et
ne se rabat sur le hint que s'il lève — posé puis retiré le 18/09, le
compteur n'avait pas bougé) ; et mettre les clés filtrées en cache dans la
vue rendrait `len()` FAUX dès qu'une écriture passe derrière — le point 17b
se paierait 8 ms. **Donc : connu, mesuré, épinglé par un banc
(`test_visibilite.CeQueListeEtSortedCoutentVraiment`), pas corrigé.** Le jour
où ces 8 ms comptent, le geste sûr est de remplacer les `list(...data)` des
chemins chauds par `.keys()`, un appel à la fois.

### 3.0 `GET /api/thumb` — 1,80 s de moyenne, et c'est le nouveau premier

Il n'apparaissait pas dans le relevé du 10/09 : cette fenêtre-là n'a servi que
des découpes de visages, toutes en cache. Sur la fenêtre du 11/09 (5 h 40),
il prend la tête :

```
GET /api/thumb    n = 35    total 62,9 s    pire 4,33 s
seaux : 7 entre 300 ms et 1 s | 24 entre 1 et 3 s | 4 au-dessus de 3 s
```

**28 vignettes sur 35 ont mis plus d'une seconde.** Une vignette absente du
cache se fabrique en lisant la photo pleine taille depuis le NAS, puis en la
redimensionnant — pendant que la campagne tient le disque.

La piste évidente : **le tagueur ouvre déjà chaque photo**. Il pourrait écrire
la vignette au passage, pour le prix d'un `resize` qu'il paie de toute façon en
mémoire. 40 600 photos retaguées = 40 600 vignettes qui n'auraient plus jamais
à être fabriquées à la demande.

À vérifier d'abord, parce que ça change le raisonnement : **combien de photos
n'ont pas encore de vignette ?**

#### Mesuré le 11/09 au matin — deux bancs, et une décision qui revient à Mike

**`mesure_couverture_vignettes.py`** (sur `copie.db`, 2,5 jours) recalcule le
nom exact de chaque vignette et regarde si le fichier existe :

```
photos (images, hors échecs)   39 999
vignette 512 PRÉSENTE             818    2,0 %
vignette 512 ABSENTE           39 181   98,0 %
vignette 1600 présente              0
cache : 3 577 fichiers .jpg dans photo_thumbs
Photos Mike 2,7 % · Photos Flo 1,5 % · Photos Papa 0,3 %
```

**Le fonds n'est pas couvert : il est vide.** Le changement de formule du 10/09
(nom sans mtime) a rendu orphelin tout l'ancien cache, et seules les photos
regardées depuis ont une vignette. Ce n'est donc pas un cas de bord : **presque
chaque case de galerie** lit l'original sur le NAS.

**`mesure_fabrication_vignette.py`** (`Photos Mike/2023`, 12 JPEG, campagne en
cours) sépare les deux coûts d'une fabrication :

```
lecture NAS        376 ms en moyenne pour 2,3 Mo   (163 à 606 ms)
décodage actuel    108 ms
décodage « draft » 93 ms   → ×1,2 seulement ; 9 photos sur 12 IDENTIQUES
fabrication        ~480 ms par vignette, ~5,3 h pour les 39 181 absentes
```

- **C'est le NAS qui coûte, pas Pillow** : 78 % du temps est la lecture du
  fichier (~6 Mo/s pendant la campagne). Le serveur, lui, met 1 à 4 s parce que
  la grille en demande six à la fois, qui se disputent le même disque.
- **`draft` est REJETÉ** : l'hypothèse que `exif_transpose` forçait un décodage
  pleine taille coûteux ne tient pas sur les vraies photos (×1,2, et le plus
  souvent une sortie identique). Pas de changement d'écriture pour ça.
- **Donc la seule vraie économie est de ne pas relire le fichier.** Le tagueur
  le lit déjà : `image_to_b64` l'ouvre, le tourne, le réduit à 896 px. En tirer
  la vignette 512 coûte quelques millisecondes, **zéro octet NAS de plus**.
  Mais la campagne ne repasse que sur ce qu'il lui reste ; pour le reste du
  fonds, il faut un fil de fond (~5 h de lectures NAS, ~2 Go sur C:, qui cède
  la main à l'interface comme les autres).

**Tranché par Mike le 11/09 : « les deux ».** (a) le tagueur maintenant,
(b) un fil de fond pour le reste, après la campagne.

#### (a) Livré le 11/09 au soir — `feat/vignette-du-tagueur`

`image_to_b64(path, vignette=…)` : après la réduction à 896 px, une COPIE de
l'image en mémoire donne la vignette 512 (`_deposer_vignette`, JPEG q82 comme
`_serve_thumb`), écrite atomiquement, **jamais par-dessus une vignette
existante, jamais depuis une image réduite sous 512 px, et sans tampon** — c'est
`_retamponner_vignettes`, déjà appelé après `write_metadata`, qui la date. Si
la passe échoue avant, la vignette garde sa date de création, que
`_vignette_a_jour` refuse : elle sera refaite, jamais servie périmée.

**Bancs** (`test_vignette_du_tagueur.py`, 12) : l'image envoyée à l'IA est
**identique octet pour octet** avec ou sans vignette — la campagne n'est pas
touchée ; orientation et taille égales à `_serve_thumb`, PSNR > 38 dB contre
son écriture ; ordre image → XMP → tampon lu dans `tagger_worker` ; cache
inécrivable sans exception. Quatre mutations, quatre rouges.

**Réobservé** (serveur redémarré 18:38:31) :
- les **6 premières photos retaguées ont leur vignette**, et chacune porte
  **exactement le mtime de la photo sur le NAS** (lu dans `N:\Photos`) — donc
  « à jour » pour le serveur ; orientation vérifiée à l'œil sur la portrait ;
- `/api/thumb` sur ces clés : **5 à 7 ms**, et les octets servis sont ceux du
  fichier écrit par le tagueur (même taille exacte) ;
- temps de tagging : **15,3 s** en moyenne sur les 22 premières, contre 14,4 s
  sur les 60 d'avant le redémarrage — dans la dispersion (13 à 19 s), et sur
  des photos différentes ; la vignette elle-même coûte quelques ms. À relire
  sur un plus grand nombre avant d'en conclure quoi que ce soit.

#### (b) Livré le 11/09 au soir — `feat/vignettes-de-fond`

`vignettes_loop`, lancé par `fil_surveille`. Il fabrique les vignettes 512
manquantes ou périmées, **les plus récentes d'abord**, par lots de 20, et
seulement quand il ne dispute rien : **file de tagging vide** (la campagne en
tient 500 en permanence : il attend), **`ui_recent`** consulté entre DEUX photos
d'un même lot, un **créneau de fond** (`creneau('vignettes')`), et un plancher de
**20 Go libres** sur le disque, sous lequel il s'arrête et le dit. Photo
illisible : notée, sautée. La fabrication est **une seule fonction**,
`_fabriquer_vignette`, que `_serve_thumb` utilise désormais aussi — prouvée
identique octet pour octet à l'ancienne écriture de la route.

**Un lot TÉMOIN** de 3 photos part au démarrage, campagne ou pas : le chemin est
prouvé dans le journal aujourd'hui, pas découvert le jour où la campagne finit.
L'état complet se lit dans **`/api/serveur` → `vignettes`**.

**Bancs** (`test_vignettes_de_fond.py`, 15) : la liste (écarts, ordre, index qui
bouge pendant le compte), le tampon, la photo illisible, et le fil lui-même —
campagne en cours, UI au milieu d'un lot, disque plein, créneau refusé, fil
désactivé qui dort au lieu de mourir. Mutations : campagne ignorée, coupure UI
retirée, tampon retiré, disque ignoré, témoin retiré — cinq rouges. (Rendre un
lot interrompu à la file n'est pas tenu par un banc : sans lui, la liste se
recalcule au passage suivant et retrouve les mêmes photos.)

**Réobservé** (serveur redémarré 18:58:17) :
- `🖼 Vignettes de fond — lot témoin : 3/3 en 2.2 s`, zéro traceback ;
- `/api/serveur` : `"etat": "attend la fin du tagging"`, `"temoin": {"faites": 3}` ;
- les trois photos les plus récentes (`Photos Mike\2026\20260824_19…`) ont leur
  vignette, **au mtime exact** du fichier sur le NAS ; servie en 8 ms ;
- la route refactorisée : une photo jamais vue, **1 304 ms** (fabriquée), puis
  **18 ms** (servie du cache), mêmes octets.

**À vérifier quand la campagne finit** : `vignettes.etat` passe à `fabrique`,
`a_faire` descend (~39 000 au départ), `echecs` reste petit.

---

### 3.1 `GET /api/corbeille` — 4,88 s, verrou tenu — **FAIT le 11/09**

> **Mesuré** (`mesure_corbeille.py`, 252 effacements, NAS, méthodes alternées) :
> l'écriture de `FileOps.corbeille` faisait `exists` + `is_dir` + `stat` —
> **trois allers-retours SMB par panier**. À froid 3 374 ms ; à chaud 230 ms.
> Un seul `os.stat` : **67 ms à chaud, ×3,4**, mêmes (existe, octets) sur les
> 252 entrées. (Le « premier » passage des deux autres méthodes profitait du
> cache chauffé par la première : seul le « meilleur » se compare.)
>
> **Pourquoi le verrou était là, lu avant d'y toucher** : `FILE_OPS_LOCK`
> protège les séquences *lire le journal → modifier → réécrire* et la re-clé de
> l'index. La liste, elle, ne fait que LIRE le journal — réécrit atomiquement
> (`.tmp` puis `replace`) — puis interroger le disque. Seul l'instantané du
> journal reste sous verrou (`journal_instantane`) ; les 252 `stat` passent
> dehors. Au pire, un panier restauré à l'instant apparaît « absent » jusqu'au
> rechargement.
>
> **Livré** (`fix/corbeille-hors-verrou`) : `fichiers._present_et_taille`, un
> `stat` (+ un `scandir` par dossier). **Oracle** : l'ancienne écriture
> recopiée dans `test_corbeille_une_lecture.py` (absent, vide, dossier
> imbriqué, dossier vide) ; les appels à `os.stat` sont comptés ; l'arbre de la
> route dit que le verrou ne couvre que l'instantané. Deux mutations, deux rouges.
>
> **Réobservé** (redémarré 19:09:00) : **4 234 · 4 200 ms → 930 à 2 065 ms**
> (cinq appels), et la réponse est **identique** (252 entrées, 603 305 825
> octets, même empreinte). Le serveur reste bien plus lent que le banc (67 ms) :
> **hypothèse, non mesurée** — chaque `stat` rend le GIL, et le reprendre attend
> l'intervalle de bascule (5 ms) tant que des fils CPU tournent (visages,
> DINOv2, encodage) : 252 × ~5 ms ≈ 1,3 s, l'ordre de grandeur observé. Si
> c'est cela, **toute boucle d'entrées-sorties du serveur paie ce péage**, et
> c'est un sujet en soi.

Ancien constat :

```python
with FILE_OPS_LOCK:
    entrees = file_ops().corbeille()
```

Le parcours de `.corbeille-effacements\` sur le NAS se fait **sous le verrou
global des opérations de fichiers**. Pendant ces 4,9 secondes, aucun
déplacement, aucune mise en privé, aucune restauration ne peut partir — pour
une route qui ne fait que **lire**.

Deux choses, dans cet ordre :
1. le parcours souffre très probablement du **même mal** que `/files`
   (un `stat()` par entrée) — à mesurer avec le même banc ;
2. la lecture n'a pas à tenir le verrou d'écriture. Un instantané pris sous
   verrou, formaté dehors, suffit.

> Le point 2 ne se fait pas à l'aveugle : `FILE_OPS_LOCK` protège aussi la
> re-clé de l'index. Il faut **lire pourquoi il a été posé là** avant de le
> relâcher — c'est le genre de garde-fou qu'on retire une fois et qu'on
> regrette six mois.

### 3.2 `GET /api/pets/list` — 2,87 s, une boucle dans une boucle — **FAIT le 11/09**

> **Livré** (`fix/sujets-en-une-passe`). Une passe unique,
> `_premieres_vignettes(tags, entrees, index, vignette)`, sert tous les chats à
> la fois et s'arrête quand chacun a sa vignette ; le repli de `people_list`
> (fiches sans avatar) passe par la même fonction. **Oracle** : les deux
> fonctions d'avant, recopiées verbatim dans `test_sujets_une_passe.py`,
> comparées sur 300 magasins tirés au hasard (graine fixe), avec un banc qui
> exige que les tirages aient bien produit les cas durs ; le nombre de
> balayages est COMPTÉ (6 → 1 pour six chats). Quatre mutations, quatre rouges.
>
> **Réobservé** (serveur redémarré 08:44:40) : `/api/pets/list`
> **2 271 · 2 545 ms → 282 · 299 ms**, et la réponse est **identique au
> caractère près** (même longueur, même empreinte FNV-1a avant et après).
> `/api/people/list` : 137–139 → 143 ms, réponse identique — rien à gagner
> aujourd'hui, les 354 fiches ont toutes un avatar et le repli ne sert pas ;
> la correction y protège le jour où le curateur n'a pas tourné.

```python
for pk, pe in PETS_STORE.data.items():        # ~17 chats
    for k, e in ANIMAL_STORE.data.items():    # ~40 584 entrées
        if not _kw_has(STORE.data.get(k), f"animal:{nm}"):
```

**17 × 40 584 ≈ 690 000 tours**, plus un balayage complet de `STORE.data`
avant, pour compter les tags. Tout ça pour trouver **une vignette par chat**.

La correction est d'école : **une seule passe** sur `ANIMAL_STORE` qui bâtit
`{nom → première découpe}`, puis les 17 chats se servent dedans. O(N) au lieu
de O(N × P).

C'est le meilleur rapport gain/risque de la liste : fonction isolée, sans
verrou, sans NAS, et son résultat se compare octet pour octet avec l'ancien.

**L'espèce de bug mérite un nom** : *un balayage de toute la photothèque
imbriqué dans une boucle sur les sujets.* `/api/people/list` (318 ms) est de la
même famille — à vérifier au même moment.

### 3.3 `GET /api/geo` — 993 ms à chaque ouverture de la carte — **allégé le 11/09**

> **Mesuré avant** (11/09 19:34, après `_pkey` mémoïsé et le péage du GIL) :
> **812 · 814 · 1 029 ms**. Le code demandait `_pkey(root)` pour chaque racine
> et chaque photo géolocalisée — un `Path` Windows à chaque fois, puisque la
> mémoire de `_pkey` ne gardait que les chaînes.
>
> **Livré** (`fix/pkey-des-path-et-carte`) : un `Path` passe par sa chaîne
> (`Path(str(p))` est le même chemin, donc la même clé) — bénéfice pour TOUS
> les appelants qui passent des `Path`, pas seulement la carte. Et l'horloge de
> phases est posée sur `_serve_geo` (prouvée sans effet par l'arbre syntaxique).
> Oracle sous `PureWindowsPath` sur les quinze cas tordus ; un `DirEntry`, dont
> `str()` n'est pas le chemin, passe par le calcul direct (banc).
>
> **Réobservé** (redémarré 19:36:40) : **540 · 578 · 674 ms**, 5 649 points.
> Les phases disent où est le reste : `boucle` 260–343 ms (`_best_time`, un
> `Path(k).name` et deux `quote` par point), `envoi` ~80 ms (**3,25 Mo** de
> JSON compressés à chaque ouverture), `vue` 61–92, `json` ~50. L'instantané en
> cache reste possible s'il devient utile ; à ~0,5 s pour une page qu'on ouvre
> rarement, il ne passe pas devant.

Ancien constat :

Balayage complet des 44 121 entrées, avec `_pkey(k)` (donc un `Path` par clé),
`_url_for_key`, `Path(k).name` et `_best_time` sur chaque photo géolocalisée.
Rien de faux — mais c'est un **agrégat de toute la photothèque reconstruit à
chaque clic**, alors qu'il ne change qu'au rythme du tagging.

Même patron que `_key_index` : un instantané en cache, invalidé par le nombre
d'entrées et un TTL. Le mécanisme existe déjà, il suffit de s'en servir.

### 3.4 `GET /api/maint/status` — **mesuré et allégé le 11/09 au soir**, et ce n'était pas `nvidia-smi`

La page /reglages la rappelle **toutes les 6 s**. Horloge de phases posée
d'abord (`test_horloge_maint_status.py` : corps identique à l'ancienne écriture,
recopiée en oracle), puis relevé sous campagne :

| phase | ms (10 appels) | ce que c'est |
|---|---:|---|
| `tagged_count` + `_tagging_pipe_counts` + boucle de `_retag_etat` | **70–135 chacun, ~250 à trois** | trois balayages des 44 603 entrées |
| `comptes` (trois `len()`) | **51–107** | voir § 3.11 — la vue |
| `hw` | 0 ou 54–134 | `nvidia-smi`, un appel sur deux (cache 8 s, page à 6 s) |
| `docs`, `arbitres`, `vecteurs` | 6–20, 0 ou ~85, 0–13 | secondaires |

**Livré** (`_passe_index`) : les trois comptes en UNE passe, mêmes filtres,
même ordre ; `_retag_etat(passe)` ne rebalaie que si la cible a changé entre
deux lectures. `test_passe_index.py` : 400 index tirés au hasard contre les
trois écritures d'avant recopiées, et le compte des parcours (3 → 1).
**Observé** : 280–560 ms → **200–460 ms**, la passe à 140–220 ms. Le reste du
temps n'est pas dans la route : § 3.10 et § 3.11.

### 3.5 Le serveur parlait **HTTP/1.0** — **livré le 12/09**

`Handler` ne posait pas `protocol_version` : la connexion se fermait après
CHAQUE réponse. Les 432 découpes de visages d'un relevé, c'étaient 432
poignées de main TCP et 432 fils — et, très probablement, la panne notée dans
`MARCHE_A_SUIVRE.md` (« une planche pouvait prendre les six connexions que
Chrome ouvre par site »).

**L'instrument D'ABORD, le drapeau ensuite.** En HTTP/1.1, une réponse sans
`Content-Length` ne se termine plus par la fermeture de la socket : le client
attend des octets qui ne viennent pas et **la page reste suspendue** — une
panne pire que la lenteur qu'on corrige. `verifier_content_length.py` suit,
par l'arbre syntaxique, chaque `end_headers()` jusqu'à son `send_response()` :
**12 réponses écrites à la main, 8 conformes, 4 sans longueur** — trois `302`
(la porte, `/faces`, le repli de vignette) et le `416` des plages hors bornes.
Toutes corrigées (`Content-Length: 0` : sans corps, et le dire).
`test_verifier_content_length.py` (12 bancs) montre à l'instrument des cas
conformes et fautifs écrits exprès — un outil qui juge ne témoigne pas de
lui-même.

**Puis le drapeau**, avec `timeout = 30` : une connexion gardée ouverte retient
un fil de `ThreadingHTTPServer`, et trente secondes sans un octet le rendent.

**Observé en réel** (même dossier, mêmes 120 vignettes déjà en cache, 6 en
parallèle, campagne en cours) :

| | connexions TCP | médiane par vignette | total |
|---|---:|---:|---:|
| HTTP/1.0 | **120** puis 120 | 14–20 ms | 463–538 ms |
| HTTP/1.1 | **4** puis **0** | 11–13 ms | 598–606 ms |

Le total ne bouge pas — il est tenu par le serveur, pas par les connexions —
et c'est la SEULE façon honnête de le dire : ce qui change, c'est que la
planche ne consomme plus les six connexions du navigateur, et qu'une requête
coûte une poignée de main en moins. Vérifié aussi sous le nouveau protocole :
`/media` entier (200), une plage (206, `Content-Range`), une plage hors bornes
(**416 en 26 ms, plus de suspension**), un 404, la galerie compressée, et la
redirection de `/faces`.

### 3.6 Les médias ne disaient pas de quand ils datent — **livré le 12/09**

`_send_file` servait les octets et gérait `Range` (audit O2), mais ne disait
pas au navigateur ce qu'il avait déjà : **revenir en arrière sur une photo de
5 Mo la retéléchargeait entièrement depuis le NAS.**

`Last-Modified` vient du `mtime` — la source de vérité du reste du projet — et
du MÊME `stat` que la taille servie (deux `stat` diraient deux vérités). Un
`If-Modified-Since` à jour rend **304**. Le cache est en **`no-cache`, pas en
`max-age`** : nos propres écritures XMP changent les fichiers par dizaines de
milliers pendant une campagne, et un cache muet servirait une version périmée
pendant des heures ; là, le navigateur revalide, et paie un `stat`.

**Observé en réel** sur une photo de 1,6 Mo :

| requête | réponse | octets | temps |
|---|---|---:|---:|
| première | 200 | 1 599 130 | 334 ms |
| avec `If-Modified-Since` à jour | **304** | **0** | 41 ms |
| avec une date plus ancienne | 200 | 1 599 130 | 34 ms |
| une PLAGE + `If-Modified-Since` | **206** (jamais 304) | 1 024 | 33 ms |

Ce dernier cas est le piège que le banc tient : répondre « rien à renvoyer » à
qui demande les octets 0-1023 d'une vidéo casserait le seek.
`test_last_modified.py` : 9 bancs, dont la comparaison à la seconde et les
en-têtes tordus qu'un client peut envoyer.

### 3.7 La planche entière dans une seule page — **MESURÉE côté navigateur le 12/09, et ce n'est pas là**

`_serve_gallery` sérialise TOUT `file_data` dans `__FILE_JSON__`. Pour le
dossier 2022 en récursif : **2 519 photos, 1 708 829 caractères**, 1,86 Mo une
fois décodés, **265 Ko sur le fil** (gzip). La question ouverte depuis le
10/09 était : que coûte tout ça au NAVIGATEUR, avant la première vignette ?

Trois chargements de la même page (campagne en cours) :

| | serveur (requête → 1ᵉʳ octet) | après la réponse → DOM prêt | `JSON.parse` de la planche | total |
|---|---:|---:|---:|---:|
| 1 | 1 496 ms | 226 ms | 6,3 ms | 1 905 ms |
| 2 | 1 869 ms | 254 ms | 8,0 ms | 2 207 ms |
| 3 | 1 625 ms | 209 ms | 12,8 ms | 1 924 ms |

**Le navigateur analyse 1,7 million de caractères en une dizaine de
millisecondes**, et construit ses 2 521 `<img>` en ~230 ms : un huitième du
temps. Les sept huitièmes sont dans le serveur. **Paginer la planche — le plus
gros chantier de la liste, et le seul qui touche l'interface — ne rendrait
donc presque rien** tant que la page coûte 1,5 s à fabriquer. Le point est
CLOS jusqu'à ce que le serveur descende sous la demi-seconde ; alors il se
rouvrira, et cette mesure sera à refaire.

### 3.8 `_pkey` construit un `Path` par appel — **CLOS le 12/09, et le plan
était faux** (voir § 3.17)

264 ms par balayage complet, ×12 pour rien. Le plan écrit ici le 11/09 disait :
« `_index_entries_under` peut se servir de `_key_index()` ». **Non** — cette
carte porte une AUTRE normalisation (`fichiers.norm(_resolve_key(k))`), et
surtout le coût n'était plus là : `_pkey` est mémoïsé depuis le 11/09 au soir,
et ce qui restait était la VUE par utilisateur. Mesuré avant de corriger.

**Attention** : ne pas changer `_pkey` lui-même. `Path(p).as_posix()` et
`str(p).replace('\\','/')` ne sont **pas** équivalents sur les cas tordus
(double séparateur, `.` intermédiaire, séparateur final), et `_pkey` est la
normalisation de clé de tout l'index. C'est l'appelant qu'on corrige, pas la
règle.

---

### 3.9 Le péage du GIL — **MESURÉ et RÉGLÉ le 11/09 au soir**

L'hypothèse du § 3.1 (un `stat` qui attend le GIL) mesurée sur la machine,
`mesure_peage_gil.py`, 100 `stat`, fils CPU purs Python à côté, conditions
alternées :

```
un stat LOCAL                  seul      +1 fil CPU   +3 fils CPU   débit CPU, 3 fils
défaut (bascule 5 ms)          0,04 ms   6–15 ms      31–37 ms       100 %
bascule 1 ms seule             0,06      14,65        37,28          118 %
minuteur 1 ms + bascule 1 ms   0,04      1,41         4,13           125 %
bascule 0,5 ms                 0,06      0,06         0,13            16 %
```

- **Pire que prévu** : sous Windows, la reprise du GIL attend le PAS DU
  MINUTEUR (15,6 ms), pas l'intervalle de bascule — baisser l'intervalle seul
  ne change rien.
- **Minuteur à 1 ms + bascule à 1 ms** : ×10 sur le `stat` local, sans perte de
  débit pour les fils de calcul.
- **Sous 1 ms, piège** : les fils de calcul se disputent le GIL et tombent à
  16 % de débit. C'est un PLANCHER, tenu dans le code et par un banc.

**Livré** (`fix/peage-du-gil`) : `regler_peage_gil()` au tout début de
`__main__`, avant le premier fil — `sys.setswitchinterval(1 ms)` et
`timeBeginPeriod(1)` pour ce processus (Windows le rend à sa sortie). Ne lève
jamais ; l'état se lit dans `/api/serveur` → `gil`. `test_peage_gil.py`,
10 bancs (plancher, Windows sans `ctypes`, `winmm` absent, refus, ordre).

**Réobservé** (redémarré 19:25:35, journal : `⏱ GIL : bascule 1.0 ms, minuteur
Windows 1 ms`) :

| | avant (19:15) | après (19:29–19:31) |
|---|---:|---:|
| `/api/corbeille` (252 `stat` NAS) | 2 303 · 2 355 · 2 502 ms | 983 · 1 013 · 1 227 · 1 333 · 1 401 · 1 717 ms |
| `/files` 2022 à chaud | 1 416 ms | 1 231 ms |
| vignette en cache | 5–11 ms | 4–7 ms |
| tagging d'une photo | 15,4 s (63 photos) | 15,1 s (21 photos) |

Le gain est **×1,5 à ×2 sur la corbeille**, pas ×10 : les fils de calcul du
serveur passent l'essentiel de leur temps dans du code natif (ONNX, torch,
numpy), qui relâche déjà le GIL ; et le NAS lui-même répondait à ~6 ms par
`stat` ce soir-là (banc, colonne « seul »), soit ~1,5 s pour 252 — **la
corbeille est maintenant au prix du réseau**. Aucune régression visible : le
tagging est au même temps, zéro traceback.

---

### 3.10 La machine PAGINE — `llama-server` tenait 13,7 Go (11/09 au soir)

> **PÉRIMÉ DEPUIS LE 13/09, et c'est la fin de la campagne qui l'a périmé.**
> Relevé le 13/09 à 15 h, campagne terminée : **plus aucune trace d'Ollama**
> dans les quinze plus gros processus, **RAM disponible 5,2 Go (33 %)** contre
> 0,4–0,8 pendant, **défauts durs ≈ 0**. Le moteur rend la mémoire quand il
> n'a plus rien à faire. Tout ce qui suit décrit donc l'état PENDANT une
> campagne — c'est-à-dire l'état qui reviendra à la prochaine, et la raison
> pour laquelle le choix du modèle (`ROADMAP.md` § B2) se pose avant elle et
> pas après. **Ne pas citer ces chiffres comme l'état du jour.**


Écartés d'abord, instruments posés pour ça (`sondes.py`, lues dans
`/api/serveur` → `sondes`) : le **ramasse-miettes** (0–1 ms pendant les
requêtes ; mais une collecte complète de **230–430 ms toutes les ~40 s**,
qui gèle tous les fils) et le **GIL** (un fil qui dort 20 ms se réveille avec
0,4–0,9 ms de retard moyen).

`mesure_memoire.py` et `diagnostic_ollama_memoire.py` (agent de banc) :

| | avant `ollama stop` (21:14) | après (21:21) |
|---|---:|---:|
| RAM disponible | **0,4–0,8 Go** / 15,7 | 3,0 Go |
| fichier d'échange utilisé | 5,08 Go | 2,45 Go |
| pages relues du disque /s | 30 – **1 363** | 0 – 95 (pics 1 016) |
| `llama-server.exe` privé | **13,68 Go** (en RAM 6,13), lancé il y a **60 h** | 5,90 → 6,20 Go en 2 min |
| serveur privé / hors RAM | 2,44 Go / 44 % | 2,46 Go / 65 % |

Ollama déclare le modèle à **3,47 Go** (contexte 4 096, 1 requête) : ~10 Go
d'écart. **Ce n'est PAS une fuite lente — vérifié le 12/09 à 00 h 10.** Après
le redémarrage du PC et une mise à jour d'Ollama (0.33.3 → 0.34.0), le
processus était **déjà à 13,53 Go de privé après 20 minutes** de campagne,
contre 5,90 Go juste après un chargement. Le moteur RÉSERVE donc ~13,5 Go
d'engagement mémoire en quelques dizaines de minutes, une fois pour toutes :
`ollama stop` rend la place, et elle est reprise dans l'heure. La machine
engage 27 Go pour 15,7 Go de RAM — **elle paginera tant que ce chiffre
tiendra** (RAM libre : 0,5 Go, serveur à 31 % hors RAM). **La mémoire hôte épinglée par CUDA est ÉCARTÉE** : Mike a relancé Ollama
avec `GGML_CUDA_NO_PINNED=1` (vu dans l'environnement du runner par
`diagnostic_ollama_memoire.py`), et le privé remonte à **13,33 Go en
17 minutes** — 13,53 sans la variable. Le tagging ne bouge pas non plus
(médiane 12 s sur 40 photos contre 13 s sur 120). Ce qui PÈSE vraiment sur la
RAM n'est d'ailleurs pas l'engagement de 13,3 Go, dont la moitié n'est jamais
touchée, mais ses **7,8 Go résidents** pour un modèle de 3,47 Go. La cause
reste inconnue ; la question, réduite, vit dans `QUESTIONS_MIKE.md`. Au passage : le modèle n'a que **1,74 Go en
VRAM** avant, **1,21 Go** après rechargement (`--no-mmproj-offload` : la VRAM
libre au chargement décide), le reste calcule sur le CPU (2,7 cœurs).
`vmmem` (la VM de Claude sur ce PC) tient 4 Go de plus.

### 3.11 La VUE par utilisateur coûte ~3 µs par clé, sur chaque lecture agrégée

Le vrai coupable des « trois `len()` » : le CPU du fil (`_Phases`, depuis le
11/09 : `cpu_ms` et `defauts` par phase) **égale** le temps écoulé — 47 ms de
calcul, 2 défauts de page. Depuis les comptes (29/08), `STORE.data`,
`FACE_STORE.data`… rendent sous un utilisateur connecté une `VueFiltree` dont
`len`, `values`, `items`, l'itération appellent le prédicat de visibilité
**clé par clé** (`visible` → `est_prive` + `sensible_en_attente`) : ~0,7 µs en
sandbox, ~3 µs sur la machine chargée. 40 583 visages → 47 ms ; l'index → le
gros de la passe. **Toutes les routes qui agrègent le paient.**

**Livré** (`fix/vue-rapide`) : réécriture EXACTE du prédicat (`est_prive`
d'abord — 10 clés sur 44 604 sont dans un PRIVE —, `visible` seulement pour
elles, `peut_juger` seulement pour les sensibles), `en_attente` sans détour,
`filter()` natif dans `VueFiltree`. **Mesuré sur la machine de Mike, sur les
44 604 vraies clés** (`mesure_vue.py`, conditions alternées, meilleur de 5) :

| geste | avant | après | |
|---|---:|---:|---:|
| `len(vue)` | 44,8 ms | 27,0 ms | ×1,66 |
| `list(vue)` | 97,9 | 71,2 | ×1,37 |
| `vue.values()` | 53,3 | 31,9 | ×1,67 |
| `vue.items()` | 63,6 | 44,1 | ×1,44 |
| le prédicat seul | 0,99 µs/clé | 0,81 µs/clé | |

Comptes identiques des deux côtés. En REQUÊTE le gain se lit mal — `comptes`
passe de 51–74 à 37–83 ms, `passe` de 149–241 à 118–260 : la machine varie
plus que le gain, et c'est pour ça que le banc alterne les conditions.
`test_vue_rapide.py` : les écritures d'avant en oracle sur 6 000 clés (PRIVE
à toutes les profondeurs et casses, deux séparateurs, entrées abîmées), pour
chaque utilisateur — zéro écart ; trois mutations, trois rouges. Au-delà, il
faut un cache invalidé par une génération du magasin — à décider, la règle
17b ne tolère pas un cache approximatif.

**En la lisant, trois défauts de CORRECTION** (reproduits sur le vrai
`SubjectStore`, `test_ecriture_sous_la_vue.py`) : une écriture de fiche sous un
utilisateur effaçait ses citations invisibles (règle 2) ; `rename`/`delete`
plantaient (`VueFiches` sans `pop`) ; `values`/`items` rendaient les fiches
brutes (17b). Corrigés au goulot : `visibilite.restaurer_fiche`.
**Exposition mesurée** (`mesure_citations_cachees.py`, copie du 11/09 21:41) :
0 fiche ne cite une photo invisible à Mike ou à Flo — le défaut était latent.

### 3.12 Le ramasse-miettes : gelé et espacé — **livré le 12/09**

La sonde du 11/09 l'a chiffré : une **collecte complète toutes les ~100 s,
348 ms en moyenne, 509 ms au pire**, tous fils arrêtés. Ce processus porte
l'index (44 604), les visages (40 584), les animaux et les fiches — chargés au
démarrage, vivants jusqu'à l'arrêt, et parcourus à chaque collecte complète
pour n'y rien trouver.

`gc.freeze()` au début de `__main__` (après les sondes, avant le premier fil,
donc APRÈS le chargement des magasins) sort **505 000 objets** de ce parcours.
Et c'est là que la mesure a corrigé le geste :

| | collectes complètes | moyenne | pire | temps de gel par seconde de service |
|---|---|---:|---:|---:|
| sans rien | 21 en 2 133 s (1/102 s) | 348 ms | 509 ms | 3,43 ms/s |
| **gel seul** | 20 en 560 s (**1/28 s**) | 96 ms | 201 ms | **3,42 ms/s** |
| gel + `threshold2 = 100` | 4 en 666 s (1/167 s) | 151 ms | 210 ms | **0,91 ms/s** |

**Le gel seul ne gagne rien en temps total** : CPython déclenche une collecte
complète quand les objets promus dépassent le quart de ce qu'il SUIT, et le
gel vient de retirer 505 000 objets de ce dénominateur — les pauses sont 3,6 ×
plus courtes et 3,7 × plus fréquentes. Il fallait les deux : le gel pour la
durée, le seuil pour la fréquence. **Ensemble : ×3,8 sur le temps total, et la
pire pause passe de 509 à 210 ms.** `test_gel_gc.py` (8 bancs) tient l'ordre
d'appel, le fait que ce qui naît APRÈS reste ramassé, et qu'un interpréteur
qui refuse ne fait pas tomber le serveur.

### 3.13 `_serve_gallery` : trois redites dans la page — **livré le 12/09**

Une fois le parcours corrigé le 10/09 (`os.scandir`), l'horloge de phases
laissait 1,5 à 1,9 s pour 2 519 photos. Trois redites y tenaient la moitié du
temps, et **aucune ne calculait quoi que ce soit de neuf**.

**Le dossier de tête était énuméré DEUX fois** en mode récursif : `os.walk`
le balayait, puis un second `os.scandir` redemandait ses sous-dossiers — que
le premier tuple d'`os.walk` portait déjà. `mesure_enumeration_dossier.py`,
4 tours alternés sur `Photos Mike/2022` :

| | médiane | min | max | CPU |
|---|---:|---:|---:|---:|
| A, deux passes (l'écriture d'avant) | 692,0 ms | 666,8 | 791,6 | 15,6 ms |
| B, une seule passe | **351,7 ms** | 337,6 | 393,0 | 15,6 ms |
| C, la 2ᵉ passe seule | 368,4 ms | 350,1 | 398,6 | 7,8 ms |

15,6 ms de CPU des deux côtés : c'est de l'**attente du partage**, pas du
calcul. Identité prouvée chemin par chemin, 4 tours.

**Le lien de dossier était calculé par PHOTO** alors que tout, dans
`_folder_link_for_key`, passe par le dossier du chemin : 2 519 appels pour
deux réponses. Mémoïsé par dossier, le temps d'une page
(`_lien_dossier_memo`).

**La date précise était demandée DEUX fois par photo** : `_best_time` puis
`_jour_de`, chacun appelant `_epoch_precis` sur le même couple. Les deux
gardent leur nom et délèguent à `_best_time_depuis` / `_jour_depuis`, qui
prennent la date déjà calculée : la règle n'est recopiée nulle part.

Les QUATRE branches qui remplissent `file_data` (navigation, tags, recherche /
semblables, même jour) passent par les mêmes portes — corriger la première et
s'arrêter là aurait laissé les trois autres payer deux fois (règle n° 8).

**Réobservé en réel** après redémarrage, même page, 5 chargements, campagne en
cours — phases médianes, en millisecondes :

| phase | avant (11-12/09) | après (12/09) |
|---|---:|---:|
| `parcours` | 715 | **378** |
| `enrichir.dossier` | 69 | **46** |
| `enrichir.dates` | 108 | **90** |
| total de la page | 1 493 à 1 870 | 1 071 à 1 576 |

Le `parcours` tombe de 337 ms, exactement ce que le banc annonçait (340). Le
reste d'`enrichir.dossier` est le `Path(...)` de `_resolve_key`, un par photo :
c'est le prochain caillou, pas celui-ci. **Le total de la page dépend de la
charge de la machine** (le tagging tourne) : ce sont les phases qui font foi,
pas lui.

Bancs : `test_parcours_dossier.py` (20, dont 4 neufs : le dossier de tête
n'est lu qu'une fois, un dossier illisible lève toujours) et
`test_galerie_enrichissement.py` (12 : les quatre branches, la clé de mémo qui
ne peut pas confondre deux dossiers, l'écriture d'avant en oracle).

### 3.14 La page bâtissait 2 519 fiches pour en montrer 336 — **livré le 12/09**

Quatre modes font de la grille un **résultat** (tags, recherche, semblables,
même jour) : chacun REMPLACE `file_data` par ce qu'il tire de l'index. Tout ce
que le parcours du NAS et la boucle d'enrichissement fabriquaient avant était
donc **jeté**. Mesuré sur `Photos Mike/2022` filtré par `personne:Florine` :

| | avant | après |
|---|---:|---:|
| fiches bâties / affichées | 2 519 / 336 | **0 / 336** |
| `enrichir` | 347 à 455 ms | **0,0 ms** |
| `carte_cles` (reconstruction possible) | ~40 ms | jamais demandée |
| page entière (client, à chaud) | 1 087 à 1 249 ms | **719 à 860 ms** |

Trois gestes : un drapeau `remplace_la_grille` posé dès que les quatre modes
sont connus ; le parcours qui **ne descend plus** dans l'arbre quand seuls les
sous-dossiers du premier niveau serviront (la barre de navigation) ; la boucle
sautée. Et `fichiers` dans les phases dit **0** au lieu de 2 519 — un compteur
qui annonce un parcours qui n'a pas eu lieu est un compteur qui ment.

`parcours` reste à 390–590 ms ici : ce dossier n'a qu'un sous-dossier, la passe
non récursive coûte donc autant que la marche. Le gain du non-récursif se
verra sur un arbre profond (`Photos Papa`).

Le banc tient la **prémisse** autant que le geste : il vérifie sur l'ARBRE que
chacun des quatre modes remplace bien `file_data` — un garde-fou posé sur une
prémisse qu'on ne vérifie pas tombe le jour où la prémisse change.

### 3.15 La fraîcheur d'un listage se VÉRIFIE, elle ne se PARIE pas

Question ouverte : cacher le listage d'un dossier pour ne plus payer les
~350 ms d'énumération SMB à chaque page. Posée à Mike comme un compromis sur
la fraîcheur, elle n'en est probablement pas un — **un dossier change de date
de modification dès qu'une entrée y est ajoutée, retirée ou renommée**.

Le coût du détecteur, mesuré (`mesure_enumeration_dossier.py`, variante S,
4 tours alternés, `Photos Mike/2022`, 2 dossiers à surveiller) :

| | médiane |
|---|---:|
| une énumération à une passe | 343 ms |
| **le détecteur (2 `stat`)** | **6,8 ms** |

**2 %.** Et le comportement, observé le 12/09 :

- **NTFS** (`C:\Temp`, banc direct) : création OUI, renommage OUI, `mkdir` OUI,
  **écriture dans un fichier NON**, fichier dans un SOUS-dossier **NON** (d'où
  la nécessité de surveiller chaque dossier de l'arbre, pas seulement la tête).
- **SMB, le vrai NAS** : observation PASSIVE pendant la campagne — la date de
  `Photos Papa\1986` a bougé trois fois en 24 s (exiftool écrit un
  `_exiftool_tmp` puis renomme : deux mouvements d'entrée), puis s'est figée
  dès que le tagueur est descendu dans un sous-dossier, pendant que
  `Photos Mike\2022`, inactif, gardait la sienne, vieille de deux jours. Le
  partage rapporte donc bien ces dates. **Aucun fichier écrit pour le
  prouver.**

Conséquences pour le jour où le cache se fera : il sera **exact**, pas
« probablement à jour » ; l'écriture des XMP par le tagueur ne l'invalide pas
en soi, mais le temporaire d'exiftool SI — le cache sera donc inutile dans le
dossier en cours de campagne, et bon partout ailleurs ; et le coût du
détecteur croît avec le NOMBRE de dossiers de l'arbre, ce qui demande une
règle de repli sur un arbre large. **Mike, 12/09** : rien d'autre que lui
n'écrit dans `\\NAS-Bremblens\home\Photos`, et il passera désormais
uniquement par MediaLibrary — le serveur peut donc aussi invalider son propre
cache sur ses propres écritures.

### 3.16 Le cache de listage — **livré le 12/09**

Le § 3.15 disait que la fraîcheur se vérifie pour 2 à 9 % du prix d'une
énumération. C'est fait. `_lister_dossier` ne bouge pas — elle garde son
oracle et ses 20 bancs — et note seulement, dans un paramètre additif, les
dossiers qu'elle a LUS. `_lister_dossier_frais` décide, elle, si le listage
précédent est encore vrai : un `stat` par dossier surveillé, et la même
réponse tant qu'aucune date n'a bougé.

**Réobservé en réel**, `Photos Mike/2022` (2 519 photos), 5 chargements, les
cinq rendant **exactement 1 855 350 octets** :

| phase | 12/09 matin | après |
|---|---:|---:|
| `parcours` | 378 ms | **5,6 · 22,2 · 7,4 · 8,3 ms** |
| la page entière | 1 071 à 1 576 ms | **732 à 1 092 ms** |

Le premier chargement après un redémarrage reste cher (`parcours` 5 891 ms ce
jour-là, le partage et la machine étant froids) : le cache ne fabrique rien,
il évite de refaire.

**Contre-épreuve en production**, celle qui compte : `Photos Papa/1986`,
pendant que le tagueur y travaille. Quatre chargements — 239 ms de parcours
(construction), **12 ms** (cache servi), **522 ms** (le cache est TOMBÉ : le
temporaire d'exiftool a changé la date du dossier), 70 ms. Le détecteur se déclenche
donc bien à travers SMB, sur le vrai NAS, sans qu'on ait écrit un octet pour
le prouver.

**Les garde-fous**, tous tenus par un banc sur un VRAI arbre de fichiers
(`test_listage_frais.py`, 14 bancs) : huit dossiers gardés au plus (chaque
entrée porte ses `Path`) ; un arbre dont la vérification dépasse 40 % du
parcours cesse d'être caché — **la règle se mesure au lieu de deviner un
nombre maximum de dossiers** ; un filet de 300 s pour le seul trou du
mécanisme (une écriture tombée PENDANT le parcours, ou dans la même seconde
là où les dates n'ont qu'une seconde de résolution) ; et les dossiers
surveillés sont EXACTEMENT ceux qu'`os.walk` a lus, élagués exclus — un
fichier ajouté dans un sous-dossier fait bien tomber le cache, ce que
surveiller la seule tête aurait manqué.

**Aucune invalidation explicite n'est câblée**, et c'est délibéré : une
écriture du serveur change la date du dossier comme n'importe quelle autre.
Un crochet de plus serait une seconde vérité à tenir à jour.

### 3.17 La phase `index` : la vue consultée 44 605 fois pour 2 519 réponses
— **livré le 12/09**

Le § 3.8 désignait un coupable depuis le 11/09. **Avant de le croire, deux
sous-phases** (`index.balayage`, `index.tags`), posées et lues sur la vraie
page :

| | avant | après |
|---|---:|---:|
| `index.balayage` (44 605 clés) | 101 à 118 ms | **30 à 49 ms** |
| `index.tags` (2 519 entrées) | 11 à 18 ms | 10 à 18 ms |
| `index` | 112 à 136 ms | **41 à 67 ms** |
| la page entière | 783 à 1 113 ms | **697 à 834 ms** |

Le balayage portait 88 % de la phase — et **pas pour la raison écrite**.
`_pkey` est mémoïsé depuis le 11/09 ; ce qui coûtait, c'est
`STORE.data.items()` : `STORE.data` est la **vue par utilisateur**, ~3 µs par
clé (§ 3.11), soit 44 605 × 3 = 134 ms — exactement ce que l'horloge lisait.

La correction : **balayer l'index BRUT, et ne demander à la vue que les clés
retenues**. Elle reste l'autorité — `VueFiltree.get` applique le MÊME
prédicat que `items()`, une entrée qu'elle cache n'entre pas — mais on la
consulte 2 519 fois au lieu de 44 605.

`test_index_sous_dossier.py` (8 bancs) tient les deux moitiés : l'ancienne
écriture sert d'ORACLE avec la vraie `VueFiltree` de `visibilite.py` (dossier
du NAS, dossier dont le nom préfixe un autre, racine Uploads, dossier vide,
entrée cachée dedans et dehors), **et le nombre d'appels au prédicat est
COMPTÉ** : 1 020 avant, 40 après, sur un index d'essai de 1 020 clés. Un banc
de performance qui ne mesurerait que le temps laisserait passer une fuite ;
celui-ci mesure l'identité des réponses ET le nombre d'appels.

### 3.18 La date précise, TROISIÈME calcul : la passe des marques
— **livré le 12/09**

Le § 3.13 en avait retiré un sur deux. Il en restait un **troisième**, et il
ne se voyait pas : la passe des marques appelle `_sans_date_sure`, qui appelle
`annee_fiable_depuis`, qui **recalcule `epoch_precis`** sur une photo dont la
branche d'enrichissement venait d'établir la date quelques lignes plus haut.

Le geste : les QUATRE branches rangent la date déjà calculée dans la fiche
sous `'_ep'` ; la passe des marques la **retire** (`pop`) en tête, pour CHAQUE
entrée, et la passe à `_sans_date_sure`. `pop` et pas `get` : une clé de
travail qui resterait dans la fiche partirait dans le JSON de la page.

**Une sentinelle est obligatoire ici**, et c'est le seul piège du chantier :
`None` est une réponse LÉGITIME d'`epoch_precis` — « cette photo n'a pas de
date sûre ». Un paramètre `ep=None` aurait donc voulu dire « pas de date »
pour toutes les photos, et la page aurait changé d'avis en silence. D'où
`recherche.A_CALCULER`, un objet dont la seule propriété est d'être lui-même.

**Réobservé en réel**, `Photos Mike/2022` (2 519 photos), 5 chargements :

| phase | avant | après |
|---|---:|---:|
| `marques` | 76 à 114 ms | **27 à 37 ms** |

Le total de la page (633 à 820 ms ici) dépend de la charge de la machine —
la campagne tourne — : ce sont les phases qui font foi, pas lui.

**Contre-épreuve** (règle 11), trois questions posées à la mesure elle-même :

- *la page a-t-elle changé ?* Les cinq chargements rendent **exactement
  1 858 649 octets**, avant comme après.
- *la clé de travail fuit-elle ?* Le texte de la page est cherché pour `_ep`
  aux cinq chargements : **jamais**.
- *la mesure est-elle FRAÎCHE ?* Reprise sur le serveur en cours
  (`GET /api/serveur` : `code_a_jour` vrai), pas relue d'un relevé plus
  ancien : `marques` **28,6 ms** de moyenne sur 5, delta d'horloge pris entre
  deux lectures de `/api/perf`.

Bancs : `test_galerie_enrichissement.py` passe à **24** (6 neufs : les quatre
branches transportent la date, la clé est retirée pour chaque entrée, la même
réponse avec ou sans date fournie, et le calcul a bien lieu quand rien n'est
fourni).

**Et le trou qui a permis tout ça.** `test_galerie_enrichissement.py` est
resté **ROUGE à travers une livraison entière** sans que personne ne le lance :
`git_agent.tests_pour` appariait les bancs par NOM (`x.py` → `test_x.py`), or
ce banc lit `server.py` par l'arbre syntaxique, jamais par un `import` — aucun
homonyme, aucune arête dans le graphe des modules. Une seconde règle est
posée : **tout `test_*.py` dont le TEXTE cite un module touché**. Compté, pas
estimé : **63 bancs du dépôt** étaient invisibles à la règle 1, dont 59 citent
`server.py`. La règle 2 est donc large par construction — c'est un filet, pas
un filtre, et sur-lancer est le bon côté de l'erreur.

**Ce que le filet a ramené le jour même** — cinq bancs ROUGES depuis des
livraisons entières, tous pour la même raison : ils lisaient le source par le
TEXTE, et une écriture avait changé sans que le sens change.

| banc | ce qu'il cherchait | rouge depuis |
|---|---|---|
| `test_faits_affichage` | `"'jour': _jour_de("` | § 3.13 |
| `test_horloge_phases` | `_best_time(fkey or str(f), entry)` | § 3.13 |
| `test_parcours_dossier` | `_lister_dossier` appelé par la page | § 3.16 |
| `test_pkey_memoire` | `_pkey(k).startswith(pref)` | § 3.17 |
| `test_ui_composants` | une doublure sans `_repondre` | (plus ancien) |

Les cinq sont réécrits **sur l'ARBRE, pas sur le texte** — et deux disaient en
plus le mauvais nombre : `test_faits_affichage` annonçait TROIS constructeurs
d'objet-photo pour quatre modes, parce qu'il comptait un appel là où l'arbre
compte un objet. Un banc qui s'accroche à une orthographe mesure
l'orthographe.

**Et un trou NOMMÉ dans le filet** : `test_tagging.py` n'est pas un banc, c'est
une campagne de tagging miniature — GPU pris, XMP écrits dans cinq photos
d'Uploads, et sa propre en-tête exige le serveur ARRÊTÉ. La règle 2 l'a tiré
dès sa naissance et il a tourné une fois : rien de cassé (le journal du
serveur est propre, l'index à 44 605), mais ~110 s de GPU volés à la campagne.
`git_agent.BANCS_A_LA_MAIN` le tient dehors, **avec sa raison écrite** — une
liste d'exclusions sans motif redevient un « au cas où » — et un banc vérifie
que chaque nom exclu existe encore dans le dépôt : une exclusion qui ne
désigne plus rien rouvre le filet en silence.

Neuf bancs neufs dans `test_git_agent.py` (**54**).

### 3.19 `enrichir.faits` : le LIEU demandé 2 519 fois pour deux réponses
— **livré le 12/09**

Le § 5 désignait `enrichir` comme le dernier gros poste, et `enrichir.faits`
comme son plus lourd morceau (84 ms sur 325). **Rien ne disait LEQUEL des
gestes coûtait** — et j'allais parier sur la date, parce que les § 3.13 et
3.18 y avaient déjà trouvé deux redites. C'eût été le mauvais chantier.

Deux instruments avant toute correction. D'abord deux sous-phases dans
`_faits_pour` (l'autorité des noms / la règle partagée), puis, la règle
désignée, un `chrono` optionnel dans `faits_vue.assertions` qui sépare ses
trois gestes. Sans `chrono`, pas un appel d'horloge : l'instrument est une
option, pas un comportement.

| | avant | après |
|---|---:|---:|
| `enrichir.faits.regle.lieu` | **31,3 ms** | **5,8 ms** |
| `enrichir.faits.regle.date` | 28,6 ms | 31,8 ms |
| `enrichir.faits.regle.noms` | 6,9 ms | 8,0 ms |
| `enrichir.faits` | 95 ms | **78 ms** |

**Le lieu par le chemin ne dépend que du DOSSIER** — `lieux_du_chemin` écarte
le dernier segment, explicitement (`parts[:-1]`). Une page de 2 519 photos
tirées de deux dossiers demandait donc 2 519 fois la même réponse. C'est
exactement la faute que le § 3.13 avait corrigée pour le LIEN de dossier, à
un autre étage — et le geste est le même : un mémo par requête, jeté avec
elle, jamais un cache global (`lieux_connus()` change quand Mike ajoute un
lieu).

Le mémo est dans `lieu_pour`, pas autour : la règle garde un seul
propriétaire. **Le GPS reste dehors** — il est par PHOTO (6 595 photos ont un
`gps_place` que leur dossier ignore), et un mémo par dossier lui donnerait le
lieu d'une voisine. Un banc le tient pour lui-même.

**La contre-épreuve** (règle 11) :

- *la page a-t-elle changé ?* Les quatre chargements rendent **1 858 649
  octets**, exactement comme avant la correction — et les `faits` sont DANS
  la page : l'oracle est la réponse elle-même, pas un proxy.
- *le gain est-il réel ou du bruit ?* La machine tague pendant la mesure, donc
  le total de la page ne juge rien (758 → 790 ms, dans les deux sens selon le
  tour). Ce sont les sous-phases qui font foi, et une seule a bougé.
- *y avait-il bien un AVANT ?* Un banc compte les appels à
  `lieu_par_segments` : **3 sans mémo, 1 avec**, sur trois photos du même
  dossier. Un banc qui ne mesure que l'après ne prouve pas qu'il y avait un
  avant.

`test_faits_vue.py` passe à **60** (8 neufs : l'oracle sur huit clés, le
compte d'appels dans les deux sens, deux dossiers qui ne se confondent pas,
un dossier dont le nom préfixe un autre, le GPS hors du mémo, les deux barres
qui coupent, la clé nue d'Uploads).

**Ce qui reste, et sa prémisse à vérifier** : les dates pèsent maintenant
`enrichir.dates` 86,5 + `regle.date` 31,8 = **118 ms**, le plus gros thème de
la page. Les deux calculent les mêmes deux lectures brutes — le `taken`
crédible et la date lue dans le NOM — puis en tirent des réponses
DIFFÉRENTES : `epoch_precis` rend le **minimum** des deux, `date_et_source`
rend le `taken` **en priorité**. Elles ne sont donc pas substituables, et
passer `_ep` à la seconde serait un défaut muet. Ce qui est partageable, ce
sont les deux lectures. Mais elles passent par deux portes déclarées
miroirs — `server._fname_time` et `renommage_facts.fname_datetime` — et
**« miroir déclaré » n'est pas « miroir mesuré »** : le chantier commence par
un banc qui les compare sur un corpus, pas par une fusion.

### 3.20 Deux lecteurs pour une seule règle de date — **livré le 12/09**

Le § 3.19 laissait les dates en tête : `enrichir.dates` 86,5 ms +
`enrichir.faits.regle.date` 31,8 = **118 ms**, le plus gros thème de la page.
Les deux lisent les MÊMES deux sources — le `taken` crédible et la date écrite
dans le NOM — et en tirent des réponses volontairement différentes :
`epoch_precis` rend le **minimum** des deux, `date_et_source` rend le `taken`
**en priorité**. Passer l'une à l'autre serait un défaut muet ; ce qui se
partage, ce sont les LECTURES.

Or la lecture du nom passait par **deux portes** : `server._fname_time` et
`faits_vue.epoch_du_nom` (via `renommage_facts.fname_datetime`). Chacune avec
sa propre expression régulière, et chacune déclarée « miroir » de l'autre dans
sa docstring. **« Miroir déclaré » n'est pas « miroir mesuré »** : avant de
fusionner quoi que ce soit, un banc.

**`mesure_miroir_dates.py`**, deux moitiés. Les CAS LIMITES d'abord — tirés de
la lecture du source, pas d'une intuition, et chacun avec la prédiction qu'il
vérifie. Le corpus RÉEL ensuite, `\\NAS-Bremblens\home\Photos` en entier :

| | |
|---|---:|
| fichiers média comparés | **44 966** |
| désaccords | **0** |
| dont jour différent | **0** |

Mais la divergence EXISTE, et le banc la montre : une heure **impossible** dans
le nom (« 20180101_**250000** »). `_fname_time` la passait à `mktime`, qui
NORMALISE — la photo basculait au **jour suivant** ; `fname_datetime` la
rejetait et retombait à midi. Aucun fichier du fonds ne porte le cas, mais
c'est **la** raison de ne pas fusionner à l'aveugle : la question n'est pas
« sont-elles égales ? », c'est « laquelle survit ? ».

**La stricte survit.** Normaliser en silence une heure impossible en un AUTRE
JOUR est un défaut muet — et le jour décide du bouton « Même jour ».
Retomber à midi est une dégradation qui se voit. `_fname_time` **délègue**
désormais, et la lecture est mémoïsée par NOM NU (`lru_cache`, 65 536 — le
fonds entier tient dedans) : deux copies d'une photo dans deux dossiers, c'est
la même date de nom, et la page la demandait deux fois par photo.

| | avant | après |
|---|---:|---:|
| `enrichir.dates` | 86,5 ms | **58,2 ms** |
| `enrichir.faits.regle.date` | 31,8 ms | **26,5 ms** |
| **le thème « date »** | **118,3 ms** | **84,7 ms** |
| `enrichir` | 349,3 ms | **279,5 ms** |

**La contre-épreuve** : les quatre chargements rendent **1 858 649 octets**,
inchangés depuis le 12/09 au matin — et les dates sont DANS la page. Le banc
de corpus est rejouable et retombera en désaccord le jour où quelqu'un
rouvrira un second lecteur ; `test_miroir_dates.py` (11 bancs) tient la
délégation **sur les APPELS de l'arbre** — sa première écriture cherchait
`mktime` dans le texte et tombait rouge sur la DOCSTRING, qui raconte
justement l'ancienne règle. La faute du § 3.18, refaite le jour même, et
attrapée par la règle 11.

**Ce qui reste du thème « date »** : `date_et_source` relit encore le `taken`
crédible que `epoch_precis` vient de lire. C'est le même geste qu'ici, un
étage plus haut, et il n'a plus de prémisse à vérifier — la règle est
désormais unique.

### 3.21 Les années du dossier, relues quatre fois par photo
— **livré le 12/09**

Le § 3.20 avait laissé un reste nommé. En le mesurant, un cinquième
lecteur : `server._path_years` **recopiait** `renommage_facts.path_years` —
même expression régulière, mêmes bornes, mêmes barres normalisées dans
l'autre sens. Deux écritures, aucune comparaison.

`mesure_miroir_dates.py` porte donc **deux couples** depuis le même balayage,
sur les 44 966 fichiers du fonds :

| couple | lecteurs | désaccords |
|---|---|---:|
| 1 | `_fname_time` / `faits_vue.epoch_du_nom` | **0** |
| 2 | `_path_years` / `renommage_facts.path_years` | **0** |

Le couple 2 n'a pas de cas limite à trancher, contrairement au couple 1 : les
deux écritures sont équivalentes ligne à ligne. Ce qui restait, c'était le
risque **qu'une borne bouge d'un seul côté** — `ANNEE_CHEMIN_MIN` existe en
double, et l'histoire du projet dit ce que ça coûte (la descente de 1990 à
1900, le 14/08, a dû être faite à deux endroits).

**Et la lecture ne dépend que du DOSSIER.** `date_credible` la demande pour
CHAQUE date précise candidate — le `taken`, puis la date du nom — et elle est
appelée des deux côtés de la règle : jusqu'à **quatre fois par photo**, pour
2 519 photos qui ne portent que deux ou trois dossiers. Mémoïsée par dossier
(`lru_cache`, 32 768), et `path_year` (singulier) lit le même cache : un banc
le vérifie, sinon la sixième écriture renaît là.

| | § 3.19 | § 3.20 | après |
|---|---:|---:|---:|
| `enrichir.dates` | 86,5 ms | 58,2 ms | **35,6 ms** |
| `enrichir.faits.regle.date` | 31,8 ms | 26,5 ms | **16,0 ms** |
| **le thème « date »** | **118,3** | **84,7** | **51,6 ms** |
| `enrichir` | 349,3 ms | 279,5 ms | **214,6 ms** |
| la page entière | 672–905 ms | 687–795 ms | **560–636 ms** |

**La contre-épreuve** : page toujours **1 858 649 octets**, identique depuis
le matin ; le cache rend un `set` NEUF à chaque appel (l'ensemble mémoïsé est
un `frozenset`) — **un banc ajoute une année au résultat et vérifie que le
dossier ne l'a pas gardée**, parce qu'un cache qui prête son objet donne la
faute d'un appelant à toutes les photos du dossier ; et le nom de fichier
reste exclu de la lecture (« 119-1908_IMG.JPG » dans un dossier 2002 rend
{2002} — sans quoi la photo recule de 94 ans, mesure du 14/08).

`test_miroir_dates.py` passe à **19**.

**Et le filet s'est troué une fois de plus.** `renommage_facts.py` a été livré
avec **un seul** des onze bancs qui l'atteignent : la règle 2 cherche `x.py`,
donc elle ne voit que les bancs qui lisent le SOURCE — celui qui fait
`import x` ne cite jamais l'extension. **Règle 3** : le GRAPHE des imports, lu
depuis le banc par `graphe_du_serveur`, qui existait déjà pour une autre
question. L'import DIRECT n'aurait pas suffi — `test_faits_vue` n'atteint
`renommage_facts` que par `faits_vue`.

Mesuré sur le vrai dépôt : `renommage_facts.py` **1 → 11** bancs,
`store_sqlite.py` **3 → 24**, `faits_vue.py` **2 → 7**, `server.py` 69 → 70.
Et la règle reste SERRÉE : `test_renommage` importe `renommage`, qui
n'importe pas `renommage_facts` — il reste dehors, un banc le vérifie. J'avais
d'abord écrit l'inverse dans la docstring (« trois bancs non lancés », dont
celui-là) : c'était faux, et c'est la lecture du graphe qui l'a montré.
`test_git_agent.py` passe à **63**.

### 3.22 `motifs` : la classification faite deux fois, et jamais mise de côté
— **livré le 12/09**

Le § 5 annonçait `motifs` comme « la dernière post-passe qui relit
`STORE.data` par photo ». **C'était faux, et je l'avais écrit deux fois.**
Elle ne touche pas à la vue : elle appelle `interet.classer_regle(clé)`, une
fonction pure du chemin. La phrase venait d'un rapprochement avec `marques`,
pas d'une lecture. Corrigée ici.

Ce qu'elle faisait vraiment, une fois lue :

1. **Deux classifications par photo** dès qu'un filtre par motif est posé —
   une pour COMPTER les motifs du bandeau, une pour FILTRER la grille. Le prix
   n'est pas le pire : deux lectures de la même règle peuvent **diverger**, et
   alors le bandeau annonce un compte que la grille ne montre pas. Le compte
   et le filtre lisent désormais la même liste, bâtie une fois.
2. **La moitié DOSSIER de la règle recalculée 2 519 fois** pour deux ou trois
   réponses (un `PureWindowsPath`, puis une expression régulière par segment)
   — même forme que les § 3.19 et 3.21. Mémoïsée par dossier.
3. **La moitié NOM recalculée pour chaque photo à chaque page** : pure
   fonction du nom nu, mémoïsée (65 536, le fonds tient dedans).

| | avant | après |
|---|---:|---:|
| `motifs`, page de navigation | 52,7 ms | **19,3 ms** |
| `motifs`, page filtrée par motif | 59,3 ms | **20,6 ms** |

**Ce que la mesure NE dit pas** : ces chiffres sont à chaud. Un tout premier
chargement, cache de noms vide, paie encore le plein tarif — le mémo ne
fabrique rien, il évite de refaire (§ 3.16, même honnêteté).

**La preuve du doublon n'est pas au chronomètre**, elle est dans la structure :
la page filtrée coûte maintenant **la même chose** que la page de navigation,
alors qu'elle faisait le double du travail. Et un banc compte les appels sur
l'ARBRE — un seul site d'appel à `classer_regle` dans `_serve_gallery`.

**Un défaut trouvé en chemin.** `indice_nom` découpait le nom avec `Path`, là
où `classer_regle` disait explicitement, deux fonctions plus bas, qu'il faut
`PureWindowsPath` « pour rester correct même exécuté sous Linux ». Sous
Windows les deux sont identiques ; sous Linux, `Path(r'A\Screenshots\x.jpg').name`
rend la chaîne ENTIÈRE — le motif se cherchait alors dans le chemin, et un
dossier `Screenshots` faisait passer toutes ses photos pour des captures **par
leur nom**. Invisible en production, faux dans les bancs : donc invisible tout
court. Corrigé, avec le banc qui le nomme.

`test_motifs_galerie.py` (15 bancs) est neuf.

### 3.23 Le `Path` de `_resolve_key`, un par photo — **livré le 12/09**

Le dernier caillou nommé du § 3.13 (« le prochain caillou, pas celui-ci »).
`_resolve_key` construit un `Path` pour décider si la clé est absolue ; la
galerie l'appelle une fois par photo, et c'était l'essentiel de
`enrichir.dossier`.

| | avant | après |
|---|---:|---:|
| `enrichir.dossier` | 38,3 ms | **13,8 ms** |

La moitié mémoïsée est celle qui ne dépend QUE de la clé — `(Path, absolu ?)`.
**`UPLOAD_DIR` reste dehors, délibérément** : il se règle au démarrage
(`argv`), des bancs le déplacent, et s'il entrait dans le cache un
déplacement du dossier serait ignoré jusqu'au redémarrage. Ce serait le pire
mode de panne du projet : muet, et faisant viser un AUTRE fichier. Un banc
déplace `UPLOAD_DIR` entre deux appels et vérifie que le second suit.

`test_pkey_memoire.py` a rougi au premier `livrer` : son espace d'exécution
chargeait `_resolve_key` mais pas `_cle_en_chemin`, et rendait donc une carte
VIDE. **Le filet a fait son travail** — c'est la deuxième fois de la journée
qu'un banc qui exécute une fonction extraite du source tombe parce que la
fonction a gagné une dépendance (`time` dans `test_faits_affichage`, § 3.20).
C'est le prix de ces bancs-là, et il est petit devant ce qu'ils tiennent.

`test_resolve_key_memo.py` (7 bancs) est neuf, avec l'écriture d'avant en
ORACLE sur sept formes de clé. **À lancer sous Windows** :
`Path(r'\\NAS\x.jpg').is_absolute()` est FAUX sous Linux, et le banc y
mesurerait la plateforme au lieu de la règle — même cas que
`test_galerie_enrichissement.py`. La première écriture y est d'ailleurs
tombée : `r'\\\\NAS\\Photos'` dans le source du banc, quatre barres, une UNC
qui n'en est pas une. Le banc a eu raison contre moi.

### 3.24 Le pire cas : la MARCHE, et 94 % d'attente — mesuré le 13/09

Tout le § 3 mesure la page d'un DOSSIER (2 519 photos). Le pire cas réel est
la grille du fonds entier, `dir=1&rec=1` : ~46 000 photos, 33,7 Mo de page.
Mesurée deux fois, une fois pendant qu'un recensement tenait le NAS (18 h 56)
et une fois dix minutes après sa fin (19 h 22) :

| phase | NAS occupé | **NAS libre** | CPU |
|---|---:|---:|---:|
| total | 25,2 s | **23,4 s** | 7,7 s |
| `parcours` | 18,2 s | **16,8 s — 72 %** | **1,1 s** |
| `enrichir` | 3,5 s | 3,4 s — 15 % | 3,4 s |
| `gabarit` + `json` + `envoi` | 2,3 s | 2,2 s — 9 % | 2,2 s |
| `index` | 0,48 s | **0,31 s** | 0,31 s |

**Deux faits, et ils commandent la suite.**

1. **La contention n'expliquait que 1,4 s sur 18.** La marche est donc le coût,
   pas un artefact de la mesure.
2. **`parcours` consomme 16,8 s d'horloge pour 1,1 s de CPU** — 94 % d'attente
   SMB. C'est la signature d'un poste qu'aucune mémoïsation n'atteint : il n'y
   a rien à ne pas refaire, il y a à ne pas attendre.

**Ce que ça corrige dans ce document.** Le § 5 conclut « le prochain gain, c'est
d'envoyer moins ». C'est vrai pour un dossier — `envoi` y est le premier poste
hors calcul — et **faux pour le pire cas**, où l'envoi pèse 4 %. La conclusion
ne se généralise pas d'une page à l'autre : elle était mesurée sur 2 519
photos et elle ne vaut que là.

**Et le repère qui ouvrait le chantier** : l'index portait 44 665 clés, la
marche 44 666 fichiers — « un écart d'UN fichier », payé 16,8 s à chaque page
quand l'index répond en 0,31 s (**54 fois moins cher**). Cet écart **n'était
pas un fichier** : voir § 3.25, où le contrôle l'a fait tomber avant qu'une
ligne soit écrite.

### 3.25 La marche coupée : 23,4 s → 6,5 s — livré le 14/09

**Le contrôle d'abord, la conclusion ensuite.** Avant de toucher au code,
`mesure_ecart_index_marche.py` (famille `mesure_`, lançable au banc) a posé
les deux ensembles côte à côte : un snapshot cohérent de la base (API
`backup`, source en `mode=ro`) d'un côté, la MÊME marche que
`_lister_dossier(rec=True)` — `os.walk`, élagage `.` `@` `#`, `MEDIA_EXT` —
de l'autre. Deux fois, à dix heures d'intervalle :

| | index | disque | marche seule | index seul |
|---|---:|---:|---:|---:|
| 13/09 22 h 32 | 44 483 | 44 483 | **0** | **0** |
| 14/09 08 h 49 | 44 477 | 44 477 | **0** | **0** |

**L'écart d'« un fichier » était un écart de COMPTEURS, pas de fichiers** :
`index_cles` note `len(STORE.data)`, c'est-à-dire la **vue** — et la seule
photo d'un `PRIVE` qui n'appartient pas à celui qui regarde n'y est pas. La
marche, elle, compte le disque. Six clés de moins entre les deux mesures : la
maintenance de 3 h 23 a déplacé six vidéos en double vers
`.corbeille-rangement` (`rekey` +6/−6) et le scan de 3 h 50 les a retirées
(`scan:disparus`). Tout se recoupe à l'unité.

**Ce que la marche apportait vraiment** : voir un fichier AVANT que le scan de
fond ne l'indexe (un tour sur six, ~30 min) et son `stat()` pour les dates
(43 ms sur 23 s). La grille récursive échange ce délai contre 16 s ; le
dossier COURANT garde sa marche — non récursive, cachée, et c'est là qu'on
regarde après avoir déposé une photo. Le bandeau le dit AVANT (règle n° 9).

**Mesuré en réel, page du fonds entier `dir=1&rec=1`, serveur redémarré :**

| phase | avant (13/09, NAS libre) | avant (14/09, 22 h 31) | **après** |
|---|---:|---:|---:|
| total | 23,4 s | 20,5 s | **6,5 s** (8,0 s à froid) |
| `parcours` | 16,8 s | 11,7 s | **48 ms** |
| `enrichir` | 3,4 s | 4,4 s | **0** (remplacé) |
| `mode_index` | — | — | 3,2 s |
| `gabarit` + `json` + `envoi` | 2,2 s | 2,3 s | 2,3 s |
| `stats_nas` (allers-retours SMB) | — | 1 | **0** |

**La page est devenue bornée par le CPU** : 6,25 s de CPU pour 6,52 s
d'horloge. Il n'y a plus d'attente à retirer — le reste est du travail, et
c'est le chargement à la demande qui l'attaquera (`ROADMAP.md` § C3).

**Et le compte est le MÊME** : 44 468 fiches rendues, 8 écartées, et le
compteur dit désormais laquelle des deux causes — `ecartees_abimees=8`,
`ecartees_sans_url=0`. Ce sont les huit images abîmées (`failed`) que le
chemin du NAS écartait déjà, une par une, depuis toujours. Le premier jet du
compteur n'en donnait qu'UN, nommé `index_sans_url` : il aurait fait chercher
huit racines manquantes qui n'existent pas.

---

### 3.26 Une VUE par lecture au lieu d'une par requête : **7,3 s → 3,5 s**
— mesuré et livré le 22/09

**Ce que la mesure a montré avant qu'on touche à quoi que ce soit.** Page du
fonds entier (`/files?dir=1&rec=1`, 44 436 photos), serveur debout depuis
trois jours, deux chargements :

| phase | 22/09 AVANT | 15/09 (fiches légères) | 22/09 APRÈS |
|---|---:|---:|---:|
| `marques` | **4 028 / 4 730 ms** | 406 ms | **417 ms** |
| `mode_index` | 844 / 1 192 | 915 | 835 |
| `motifs` | 251 / 735 | 405 | 252 |
| `index` | 513 | 400 | 389 |
| `envoi` | 796 / 821 | 800 | 796 |
| **total** | **7 277 / 8 872 ms** | 3 700 | **3 550 ms (chaud)** |
| CPU | 7 156 / 8 281 ms | — | **3 469 ms** |

`marques` avait été mesurée à 406 ms le 15/09 : **le chantier 19 l'a
multipliée par dix sans que personne ne le voie**, parce que rien ne mesurait
ce qu'elle faisait vraiment.

**La cause.** `STORE.data` est une PROPRIÉTÉ : chaque accès relit le compte
courant, recharge `comptes.json` s'il a bougé, rebâtit le prédicat de
visibilité — six règles depuis le chantier 19 — et enveloppe le dictionnaire.
La passe des marques l'écrivait **dans le corps de sa boucle** : 44 436 vues
posées pour une page. Le projet fait pareil à **128 endroits**, comptés à
l'arbre syntaxique.

**Ce qui a été fait, dans cet ordre.**

1. **Hisser la vue** dans les trois boucles de `_serve_gallery` (marques,
   mode jour, mode masque) : `marques` 4 028 → **417 ms**.
2. **Mémoriser la vue par FIL et par GÉNÉRATION** (`visibilite`), ce qui
   couvre les 125 autres endroits et ceux qu'on écrira demain. Le serveur
   ouvre une génération dans `_ouvrir` — donc une par requête — et **tout ce
   qui change une règle en ouvre une** : régler son partage, remplacer le
   dictionnaire d'un magasin, poser un masque.
3. **Un compteur d'ÉTENDUE** (règle n° 8) : `visibilite.VUES_POSEES`, rendu
   par `/files` dans `/api/perf` sous `vues_posees`. La page du fonds en pose
   **3**. Le jour où ce chiffre repasse à 44 000, il se voit.

**Ce que la liberté coûte, écrit noir sur blanc.** Une vue mémorisée ne relit
plus la liste de partage à CHAQUE lecture ; elle la relit à chaque génération.
Le banc qui exigeait « à chaque lecture » a été réécrit pour exiger les deux
bouts : la vue ne se refait pas pour rien, **et** un changement de règle la
referme (`test_visibilite.UneVueParRequete`,
`test_partage.UneGenerationParRequETE`). Trois mutants tués : mémo sans
génération, mémo sans le nom du compte, `_ouvrir` sans génération.

**Ce que ça ne règle pas** : `/api/sujets/list` reste à **2,2 s** (trois
listes qui balaient le fonds), et la page envoie toujours **19,3 Mo** — la
vraie pagination (§ C3 étape 2) garde tout son sens, avec des chiffres frais.

### 3.27 `/api/sujets/list` : **2,2 s → 0,6 s** — livré le 04/10

**Mesuré d'abord** (horloge de phases posée sur la route, Chrome, 5 appels) :
à chaud 900 ms dont **lieux.chemins 236 ms**, animaux 420, personnes 205 ;
au PREMIER appel après démarrage, **lieux.chemins 2 180 ms** (total 3,5 s).
Chronométré sur une copie de la base : `faits_vue.lieux_du_chemin` pour les
44 459 clés coûte ~1,5 s, et ne dépend que de la clé, de l'index des lieux et
des racines.

**Livré** : (1) `_lieux_des_cles` mémorise la règle par clé, invalidée par le
CONTENU de l'index et des racines — sert aussi `_cles_du_lieu` (la recherche
par lieu payait le même 1,5 s) ; (2) `_prechauffer_lieux` la remplit au
démarrage sur l'index brut ; (3) `_compter_sujets` : UNE passe pour les
comptages personnes + animaux + les clés des lieux, au lieu de trois.

| | avant | après |
|---|---:|---:|
| route, à chaud | 2 200 ms (22/09) · 900 ms (mémoire seule) | **570–640 ms** |
| route, 1er appel après démarrage | ~3 500 ms | **631 ms** |
| lieux.chemins | 2 180 froid · 236 chaud | **35 ms** |

Oracle : identique à la règle sur les 44 459 clés de la copie ; les boucles
de comptage d'avant recopiées verbatim dans `test_lieux_memo.py` (300 index
tirés) ; `test_sujets_une_passe` compare toujours `people_list`/`pets_list`
à leur écriture d'avant. Quatre mutants tués (pas de mémoire, invalidation
par identité, élagage à chaque appel, élagage mesuré au petit compte).

**Reste** : `comptage` ~220 ms (une passe sur la vue) et `animaux` ~250 ms
(la passe des vignettes sur `ANIMAL_STORE`). À ne rouvrir qu'avec un besoin.

### 3.28 La planche du fonds : **7,5 s → 4,1–4,4 s** (rendu par tranches) — livré le 04/10

**Le poste qu'aucune horloge serveur ne voyait.** Navigation Timing sur
`/files?dir=1&rec=1` (44 430 photos) : réponse finie à **4,7 s**, page
utilisable à **7,5 s** — **2,8 s dans le navigateur**, à bâtir 44 430 cases
d'un coup. Le serveur, lui, annonçait 3,9–5,4 s et on le croyait complet.

**Écartée par la mesure avant d'écrire une ligne** : la fiche « compacte »
(sans clé, sans champs vides, en tableaux). Sur un corps équivalent bâti
depuis la base : 19,8 → 13,1 Mo bruts, mais **3,20 → 2,79 Mo gzippés** et
~150 ms de `json` gagnés. gzip faisait déjà le travail. (J'avais annoncé ~2×
moins de Mo et ~1,5 s à Mike ; la contre-vérification l'a démenti.)

**Livré** : `renderGrid` pose des tranches de 600 cases ; une borne de fin
observée (`rootMargin` 2 000 px) pose la suivante. Tri, filtres, compteur et
visionneuse lisent `visible`, jamais le DOM — rien n'est caché ni tronqué.
`?vers=` bâtit jusqu'à sa case avant de la chercher (vu : 17 704 cases bâties,
la photo visée encadrée et focalisée).

| | avant | après |
|---|---:|---:|
| page utilisable | 7 514 ms | **4 130 · 4 387 ms** |
| dont navigateur | 2 796 ms | **172 · 555 ms** |
| cases bâties au chargement | 44 430 | **600** |

**Piège de mesure** : un onglet Chrome en ARRIÈRE-PLAN ne déclenche aucun
`IntersectionObserver` — ni vignette, ni tranche. Il faut une capture d'écran
(ou l'onglet au premier plan) pour voir la suite se poser.

**Reste, côté serveur** (~3,9 s) : `mode_index` ~1 s, `envoi` ~1 s (dont
gzip niveau 6 ≈ 0,5 s — le niveau 1 rendrait ~270 ms contre +0,9 Mo, à
juger pour les comptes distants), `gabarit`, `marques`, `index`, `motifs`.
Tout croît avec le nombre de fiches : c'est la vraie pagination qui reste.

### 3.29 Le 6ᵉ axe : **0,05 à 0,2 ms** par mot écrit — livré le 12/12

Trois formes ont été mesurées sur les 44 430 entrées avant d'en câbler une :

| forme | mémoire | par requête | juste ? |
|---|---|---|---|
| A — clé → jetons | 104 Mo | 21 ms | **non** : le trait d'union coupe « chauve-souris » en deux |
| B — clé → texte, regex | 12 Mo | 193 ms | oui, mais lent à chaque requête |
| C — index inversé | 61 Mo | **0,2 ms** | oui **après** vérification de la suite |

Câblé : **C pour réduire, B pour vérifier**. L'index inversé rend les
candidats en une fraction de milliseconde ; la suite exacte n'est contrôlée
que sur le texte des candidats — quelques dizaines d'entrées. Bâtie : 3,3 s,
une seule fois, puis tenue à jour par l'ÉCHO du magasin (`STORE._echo`), qui
ne retouche que les clés écrites depuis le dernier passage.

Et un raccourci qui ne coûte rien : quand la tête suffit à remplir la page,
**aucun encodage n'a lieu** — pas de GPU du tout pour « chauve-souris ».

## 4. Ce qui a été vérifié et qui va bien

À ne pas rouvrir sans raison neuve :

- **La compression** (audit O11) : gzip au-delà de 4 Ko, seulement sur du
  texte, gardée seulement si elle gagne, `Vary: Accept-Encoding` posé même
  quand elle n'a pas servi. Un seul endroit compresse.
- **Le streaming des médias** (audit O2) : blocs d'1 Mo, `Range` géré, `416`
  hors bornes. Un `.mp4` de 500 Mo ne passe plus par la RAM.
- **Le cache des vignettes** : 431 découpes sur 432 sous 30 ms, mesuré pendant
  la campagne.
- **Les gabarits HTML** : 10 à 13 ms. Le rendu des pages n'est pas un sujet.
- **`flush()` au lieu de `save()`** (audit O14) : 627,2 ms de re-hachage sous
  verrou par dossier, ramenés à 0,1 ms.

---

## 5. L'ordre — reclassé le 12/09 à 01 h

**Fait le 11/09** : horloge de phases (§ 2 bis), deux balayages par clic
(§ 2 ter), `/api/pets/list` (§ 3.2), vignettes (§ 3.0), corbeille (§ 3.1),
péage du GIL (§ 3.9), `/api/maint/status` en une passe (§ 3.4), sondes GC/GIL
et CPU/défauts par phase (§ 3.10, § 3.11).

**Fait le 12/09** : la vue accélérée (§ 3.11), le ramasse-miettes gelé et
espacé (§ 3.12), HTTP/1.1 et son instrument (§ 3.5), `Last-Modified` (§ 3.6),
les trois redites de la galerie (§ 3.13), la page qui bâtissait 2 519 fiches
pour en montrer 336 (§ 3.14), le **cache de listage** (§ 3.15 pour la
preuve, § 3.16 pour le geste), la vue consultée 2 519 fois au lieu de 44 605
(§ 3.17), le TROISIÈME calcul de la date précise (§ 3.18) et le lieu demandé
2 519 fois pour deux réponses (§ 3.19) et les DEUX lecteurs de date réduits à
un (§ 3.20), et les années du dossier relues quatre fois par photo
(§ 3.21), `motifs` classée deux fois par photo (§ 3.22) et le `Path` de
`_resolve_key` (§ 3.23). Et **§ 3.7
mesurée côté navigateur, puis écartée**.

> **Un chiffre périmé corrigé le 12/09** : la reconstruction de `_key_index`
> coûte **~40 ms**, pas 618 à 784. Ce dernier chiffre était celui d'AVANT la
> mémoïsation du 11/09 — le § 2 ter le disait déjà (44 ms), pendant que le
> commentaire du code et deux autres sections gardaient l'ancien. Les 620 à
> 870 ms qu'on observe encore sont le PREMIER build après un démarrage.

0. **Quand la campagne finit** : `/api/serveur` → `vignettes` passe à
   `fabrique` ; relancer `mesure_couverture_vignettes.py`.
1. **Les 13,5 Go d'Ollama** (§ 3.10) : la piste CUDA est écartée par la
   mesure. Ce qui reste se joue APRÈS la campagne — un modèle qui tient dans
   les 4 Go de VRAM ne garderait pas 7,8 Go en RAM ; d'ici là, la machine
   pagine et les routes paient.
2. **La vue (§ 3.11)** : réécriture exacte livrée (×1,4–1,6) — la réobserver
   dans `comptes` de `/api/maint/status` ; puis la décision sur un cache à
   génération.
3. **Ce qui reste dans `_serve_gallery`**, phases relevées le 12/09 à 14 h 45
   sur la page de 2 519 photos, après les § 3.13 à 3.23 — **544 à 763 ms** au
   total (6 chargements, serveur fraîchement redémarré), contre 1 493 à 1 870
   hier. Le PREMIER chargement, lui, coûte encore **2,5 s** : partage et caches
   froids — aucun mémo ne fabrique, ils évitent de refaire (§ 3.16). La machine TAGUE pendant la mesure : le
   total varie de ±20 % d'un tour à l'autre et ne juge rien, **ce sont les
   sous-phases qui font foi**. Moyennes sur 4 chargements, delta d'horloge :
   - `enrichir` **220 ms**, toujours le premier poste : `enrichir.faits`
     **55** (dont `regle.date` 18 · `noms` 13 · `regle.noms` 6 ·
     `regle.lieu` 5), `enrichir.dates` **42**, `enrichir.cle` **21**,
     `enrichir.dossier` **12** depuis le § 3.23 — et ~90 ms pour la
     fabrication des 2 519 dictionnaires eux-mêmes, que rien ne réduira sans
     changer ce que la page transporte. **C'est désormais le plancher** : le
     reste d'`enrichir` n'est plus du travail refait, c'est du travail.
   - Le tout dernier partage possible : `date_et_source` relit le `taken`
     crédible que `epoch_precis` vient de lire (~15 ms au plus). Petit, et
     il porte le piège du § 3.20 — minimum contre priorité : ce qui se
     partage, ce sont les lectures, jamais la réponse.
   - **Le dernier reste du thème « date »** (51,6 ms en tout) :
     `date_et_source` relit le `taken` crédible que `epoch_precis` vient de
     lire. Même geste que les § 3.20 et 3.21 un étage plus haut, et **sans
     prémisse à vérifier** — la règle est désormais unique.
   - `motifs` **13 à 17 ms** depuis le § 3.22 — et elle ne relit PAS `STORE.data`,
     contrairement à ce que ce paragraphe a dit deux fois : c'est une règle
     pure sur le chemin. `marques`, elle, lit bien la vue (§ 3.18, 23 ms).
   - `envoi` **93 ms**, `parcours` **51 ms**, `index` **51 ms** (§ 3.17),
     `gabarit` **44 ms**, `prélude` **36 ms**, `json` **31 ms**,
     `tagged_count` **27 ms**, `marques` **27 ms**, `carte_cles` **19 ms**,
     `motifs` **15 ms**.
   Aucun poste ne dépasse plus 95 ms hors `enrichir`, et le plus gros hors
   calcul est `envoi` — 1,86 Mo sur le réseau local. **La page a changé de
   nature** : ce n'était plus un problème de redites depuis le § 3.23, c'est
   maintenant un problème de TAILLE. Le prochain gain sérieux n'est pas une
   mémoïsation de plus, c'est envoyer moins (pagination, ou une planche qui
   ne transporte pas les 2 519 fiches d'un coup) — et ça, c'est une décision
   de produit, pas d'optimisation.
   La planche entière (§ 3.7) reste mesurée et écartée : le navigateur n'y est
   pour rien — mais le seuil qu'elle s'était fixé (le serveur sous la
   demi-seconde) se rapproche.
4. **La planche entière (3.7)** : seulement avec une mesure côté navigateur.

---

## 6. Les instruments de ce chantier

| Fichier | Ce qu'il fait |
|---|---|
| `mesure_routes.py` | classe `_perf_routes.json` par temps total, une vue « latence ressentie » par seuils, et depuis le 11/09 **où part le temps** (phases) et les dernières exécutions en détail |
| `mesure_parcours_dossier.py` | compare `iterdir`/`scandir`/`scandir+stat` sur un vrai dossier du NAS, méthodes alternées ; et `_pkey` sur les vraies clés, depuis **`copie.db`** — jamais `photos.db` |
| `test_horloge_routes.py` | 16 bancs : l'horloge compte juste, et ne fait jamais tomber une requête |
| `test_parcours_dossier.py` | 16 bancs : l'ancienne écriture sert d'oracle ; deux bancs comptent les `stat()` |
| `mesure_couverture_vignettes.py` | combien de photos ont leur vignette 512 (sur `copie.db`, noms recalculés) |
| `mesure_fabrication_vignette.py` | ce que coûte une vignette : lecture NAS contre décodage, et la variante `draft` |
| `mesure_enumeration_dossier.py` | ce que coûte la SECONDE énumération du dossier de tête en mode récursif : trois variantes, tours alternés, l'identité des réponses vérifiée chemin par chemin — et (variante S) le prix d'un détecteur de fraîcheur par `stat` de dossier |
| `mesure_peage_gil.py` | ce que coûte un `stat` quand des fils CPU tournent, selon la bascule du GIL et le minuteur de Windows ; et le débit CPU en face |
| `mesure_corbeille.py` | la liste de la corbeille : `exists+is_dir+stat` contre un `stat`, sur le vrai journal |
| `test_vignette_du_tagueur.py`, `test_vignettes_de_fond.py`, `test_corbeille_une_lecture.py` | 12, 15 et 4 bancs, chacun avec l'ancienne écriture en oracle |
| `test_sujets_une_passe.py` | 7 bancs : `pets_list`/`people_list` d'avant, recopiées verbatim, servent d'oracle sur 300 tirages ; le nombre de balayages est compté |
| `test_pkey_memoire.py` | 10 bancs : `_pkey` mémoïsé rend l'ancienne expression sous `PureWindowsPath` ; la carte égale le vrai `build_key_index` ; la 2ᵉ reconstruction ne construit aucun `Path` |
| `sondes.py`, `test_sondes.py` | collectes du GC par génération et retard d'un fil à reprendre le GIL, lues dans `/api/serveur` ; 14 bancs |
| `mesure_memoire.py` | RAM du système, processus regroupés par nom, serveur (plage de travail / privé), défauts de page, compteurs Windows |
| `mesure_cpu.py` | occupation par cœur, processus par cœurs consommés, CPU de chaque fil du serveur |
| `diagnostic_ollama_memoire.py` | ce qu'Ollama déclare (`/api/ps`) contre ce que `llama-server` tient ; drapeaux de mémoire, jamais un chemin |
| `test_horloge_maint_status.py`, `test_passe_index.py` | 8 et 5 bancs, anciennes écritures en oracle |
| `test_last_modified.py` | 9 bancs : la règle à la seconde, les en-têtes tordus, le 304 qui ne vole pas une plage |
| `verifier_content_length.py`, `test_verifier_content_length.py` | toute réponse dit-elle sa longueur ? (le feu vert d'HTTP/1.1) ; 12 bancs sur des cas écrits exprès |
| `test_gel_gc.py` | 8 bancs : le gel, le seuil, ce qui naît après, un interpréteur qui refuse |
| `mesure_vue.py`, `test_vue_rapide.py` | ce que coûte la vue sur les vraies clés, deux écritures alternées ; 5 bancs d'équivalence sur 6 000 clés tirées |
| `test_horloge_phases.py` | 15 bancs + 4 (CPU et défauts par phase) : les phases se succèdent, le détail est borné, rien ne lève ; `_serve_gallery` garde ses arguments et ne livre aucun nom de dossier |

Les deux bancs `mesure_` tournent sur l'agent de banc. L'espace dans un
argument passe par le jeton `b64:` :
`--dossier b64:UGhvdG9zIE1pa2UvMjAyMg` = `Photos Mike/2022`.
