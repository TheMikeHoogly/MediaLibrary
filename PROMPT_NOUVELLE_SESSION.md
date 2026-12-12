# Reprise — MediaLibrary, après le 12 décembre 2026

> **Ce fichier est ÉPHÉMÈRE.** Il décrit un état, pas des règles. Les règles
> vivent dans `CLAUDE.md`, le plan dans `ROADMAP.md`, les verdicts dans
> `eval/DECISIONS.md`, `eval/DECISIONS_UI.md`, `eval/DECISIONS_TAGGING.md` et
> `docs/DECISIONS_OUTILLAGE.md`, les chiffres dans `PERFORMANCE.md`, les choix
> de Mike dans `QUESTIONS_MIKE.md`.

---

## 0. Ce qui vient de se passer — 12/12 (Mike présent)

**Mike cherche « chauve-souris » : rien.** Ce n'était pas le tagging. La photo
des Seychelles `20250420_seychelles_bat-suspendu-dans-une-cage.jpg` porte
« Une chauve-souris suspendue dans une cage » en description et `bat` +
`chauve-souris` en mots-clés. **15 photos** portent le mot.

**Les cinq axes ne lisaient pas ce que la médiathèque ÉCRIT.** Nom, lieu,
espèce, période — et tout le reste partait à SigLIP, qui compare aux PIXELS.
Chiffré par `mesure_mots_ecrits.py` : **16 479 mots** distincts écrits par le
tagueur, dont **15 869 (96,3 %)** hors de tout axe, sur **40 332 photos**.

**Livré (pas encore fusionné)** : le **6ᵉ axe, les MOTS ÉCRITS**.
- tête CERTAINE (les photos qui portent les mots) puis le sens en remplissage —
  une UNION, pas un filtre, pour que « chat endormi sur le canapé » marche
  encore quand aucune photo ne porte les trois mots ;
- MOT ENTIER et SUITE exacte : « château » n'est pas un chat, un homme chauve
  à côté d'une souris n'est pas une chauve-souris ;
- deux étages mesurés sur 44 430 entrées (`PERFORMANCE.md` § 3.29) : index
  inversé pour réduire (61 Mo, 0,2 ms), texte pour trancher — la forme
  « clé → jetons » (104 Mo, 21 ms) est **FAUSSE** sur les composés ;
- l'index se tient à jour par un **ÉCHO** du magasin (`STORE._echo`, posé dans
  `store_sqlite`) : 3,3 s pour le bâtir, donc on ne le rebâtit pas — et un
  simple délai l'aurait rendu MENTEUR ;
- quand la tête remplit la page, **aucun encodage** : pas de GPU du tout.

Touchés : `server.py`, `recherche.py`, `store_sqlite.py`, `comptes.py`,
`ui/pages/gallery.html`, `.gitignore`, plus `mesure_mots_ecrits.py`,
`test_mots_ecrits.py` et `test_jeton_banc.py` (neufs). Tests verts, y compris les 10 neufs sur l'écho et les pièges.

**Et l'œil est revenu dans la foulée** : un **jeton de banc** (choix de
Mike). Le serveur écrit `_jeton_banc.txt` à chaque démarrage (hors git) ; un
banc l'envoie en `X-Jeton-Banc`. **GET seulement, 127.0.0.1 seulement, routes
NOMMÉES, identité `banc`** — pas `None`, qui est le fil de fond et voit tout.
Observé : `/api/search?q=chauve-souris` rend **15** photos, **100 %** de
rappel sur quatre mots, depuis un banc. Verdict et barrières dans
`docs/DECISIONS_OUTILLAGE.md`, règle dans `comptes.porte_du_banc`,
onze bancs dans `test_jeton_banc.py`.

## 1. Par où commencer

1. **Vérifier l'état réel** : `.git/HEAD`, `.git/logs/HEAD`,
   `.git/logs/refs/heads/main`, puis `_etat_git.json`.
2. **Ce qui reste du 12/12** :
   - **Chrome : rien n'était cassé, je pilotais le MAUVAIS navigateur.**
     Six échecs, deux redémarrages, une page d'erreur même sur la racine — et
     la cause était écrite dans l'amorce précédente : **deux navigateurs sont
     enregistrés sur le compte, il faut choisir celui de `MSI-Mike`**.
     `list_connected_browsers` d'abord, TOUJOURS ; `isLocal` ne suffit pas,
     les deux le sont. Une fois le bon choisi, la page s'est affichée du
     premier coup. *Un piège écrit mais pas appliqué coûte autant qu'un piège
     inconnu.*
     **Et la barrière « localhost » du jeton s'est prouvée toute seule** : le
     même banc lancé sur `--hote 192.168.0.13` recevait la page de connexion,
     sur `--hote 127.0.0.1` la vraie galerie.
   - **L'agent git est MUET pendant qu'il travaille** (§ 2).

## 2. LE SUJET DE LA PROCHAINE SESSION — la planche, puis le tagueur

Les deux instruments cassés le 12/12 sont réparés : Chrome (c'était le
mauvais navigateur) et l'agent git (il dit maintenant `etat: en cours` dès
qu'il prend l'ordre). **Deux cibles, dans cet ordre :**

1. **La vraie pagination de la planche (§ C3 de `PERFORMANCE.md`)** — il reste
   **~3,9 s SERVEUR** sur le fonds : `mode_index` ~1 s, `envoi` ~1 s (gzip
   niveau 6 ≈ 0,5 s ; le niveau 1 rendrait ~270 ms contre +0,9 Mo — à juger
   pour les comptes distants), puis `gabarit`, `marques`, `index`, `motifs`.
   Plusieurs sessions : tri et filtres côté serveur, visionneuse, diaporama.
2. **Le tagueur n'est pas CONSTANT, et c'est mesurable sans œil humain.**
   Les 15 photos de `q=chauve-souris`, dépouillées : 1 vraie chauve-souris,
   4 symboles justes, 1 porte-clés — et **9 fois le même mur** du 10 mai 2026,
   appelé « chauve-souris » 4 fois, « oiseau » 3 fois, « chouette » 2 fois,
   dont **3 photos qui portent deux de ces mots à la fois** (YOLO dit `bird`
   sur deux). Le défaut n'est pas « il se trompe » mais « il se contredit sur
   un même sujet » — et une incohérence se détecte par le calcul.
   **Le banc à écrire** : grouper les photos par scène (même dossier, même
   jour) et compter celles dont les mots d'animal divergent. Les photos à
   re-décrire en premier sont celles-là. `eval/DECISIONS_TAGGING.md`, 12/12.

Reste de Mike : la vue d'un NON-admin prouvée à l'écran
(`verifier_non_fuite.py`, deux comptes et leurs mots de passe), la copie hors
site (§ D1), les e-mails d'invitation.

## 3. Les pièges (inchangés, sauf mention)

- **L'agent de banc rend l'ordre à la FIN.** Écrire trois ordres à la suite
  n'en fait tourner qu'un ; le canal revenu à `rien` ne veut pas dire « fini ».
  Un ordre, puis attendre que `_etat_banc.json` porte CET ordre.
- **Les bancs ne tournent pas tous dans la VM** : `test_exiftool_preserve`
  (pas d'exiftool), `test_cache_vignettes` (86 s, index réel),
  `test_galerie_enrichissement` (chemins Windows) sont rouges ici et VERTS
  sous Windows. La VM sert à ÉCRIRE et à faire tourner les bancs PURS ; le
  juge est l'agent.
- **Git : jamais depuis la VM**, même en lecture apparente — un `git status`
  y laisse un `.git/index.lock` vide. Lire `.git/HEAD` et `.git/logs/*` en
  texte, rien d'autre. Préfixes : `feat|fix|chore|docs|test`.
- **L'agent git met ~7 min quand `server.py` est touché** (il fait tourner
  ~80 bancs). Ne pas le croire bloqué à 5 minutes.
- **Le lint des docs est un CONTRÔLE de livraison** : une amorce qui date de
  plus de deux mois fait refuser le commit. Réécrire ce fichier fait partie de
  la livraison, pas de la politesse.
- **`exiftool` et les chemins accentués** : passés en ligne de commande, ils
  arrivent mutilés, sans erreur. **8,4 %** du fonds. Tout appel passe par
  `exiftool_json` et son fichier d'arguments.
- **Un banc qui découpe le source sur le TEXTE mesure ses VOISINS.** Découper
  sur l'ARBRE, docstring retirée (c'est ce que font `test_mots_ecrits` et
  `test_recherche_route`).
- **La dernière bannière du journal** : `tail -n +$(awk '/===== DEMARRAGE/
  {n=NR} END{print n}' fichier)`.
- **Le recensement dure 1 h 09** et **chaque redémarrage le tue**.
- **Deux balayages SMB simultanés** : l'énumération passe de 305 s à 2 100 s.
- **La grille récursive vient de l'INDEX** : une photo déposée à l'instant
  dans un SOUS-dossier n'y paraît qu'au prochain scan (~30 min).
- **Le rangement par année ne s'applique JAMAIS tout seul** — bat 26, précédé
  de `verifier_plan_annee.py`. Une collision n'est pas une permission
  d'effacer.
- **Un onglet Chrome en arrière-plan ne déclenche AUCUN
  `IntersectionObserver`.** Une capture force le rendu.
- **Ne JAMAIS écrire de fichier d'essai à la racine du dépôt** : `$HOME` de la
  VM, hors `mnt/`.
- **Windows : KB5124008 casse Plan9**, donc `device_bash`. La pause Windows
  Update courait jusqu'au 17.10 — **cette date est passée : à revérifier**.
  `Get-HotFix` MENT ; la vérité est `(Get-ItemProperty 'HKLM:\SOFTWARE\
  Microsoft\Windows NT\CurrentVersion').UBR`.
- **La machine se met en VEILLE** : une tâche longue de l'agent git peut
  disparaître avec elle, et la passerelle `device_bash` tombe en même temps.
  Vu le 12/12.

## 4. Protocole (inchangé)

Éditer → redémarrer (`uptime_s` > 60 d'abord) → **observer en réel** →
`SESSION_COMMIT.txt` → `livrer` (ou `commit` si Mike est absent) →
**vérifier dans `.git/logs/refs/heads/main`**.

Et, après toute analyse : **la contre-vérifier** — la falsifier, pas la
confirmer. Le 12/12 elle a servi deux fois : la forme « clé → jetons » de
l'index, séduisante et rapide, RATE « chauve-souris » (le trait d'union coupe
le mot) ; et « Chrome ne répond pas » aurait pu passer pour « le serveur est
tombé » si `mesure_etat_serveur.py --hote 192.168.0.13` n'avait pas répondu.
