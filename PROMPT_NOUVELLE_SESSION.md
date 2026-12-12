# Reprise — MediaLibrary, après le 12 décembre 2026

> **Ce fichier est ÉPHÉMÈRE.** Il décrit un état, pas des règles. Les règles
> vivent dans `CLAUDE.md`, le plan dans `ROADMAP.md`, les verdicts dans
> `eval/DECISIONS.md`, `eval/DECISIONS_UI.md`, `eval/DECISIONS_TAGGING.md` et
> `docs/DECISIONS_OUTILLAGE.md`, les chiffres dans `PERFORMANCE.md`, les choix
> de Mike dans `QUESTIONS_MIKE.md`.

---

## 0. Ce qui vient de se passer — 12/12 (Mike présent)

Parti d'une plainte : « je cherche *chauve-souris* et je n'ai rien ». **Six
livraisons**, toutes fusionnées dans `main`, chacune vue en réel.

1. **`03f07ed` — le 6ᵉ axe, LES MOTS ÉCRITS.** Les cinq axes (nom, lieu,
   espèce, période) ne lisaient RIEN de ce que la médiathèque écrit : tout
   partait à SigLIP, qui compare aux PIXELS. Or le tagueur a écrit **16 479
   mots**, dont **15 869 (96,3 %) hors de tout axe**, sur **40 332 photos**.
   Les photos qui portent les mots passent maintenant en TÊTE (certitude), le
   sens remplit la suite (ressemblance) — une UNION, pas un filtre. Mot
   ENTIER, suite exacte. **0,05–0,2 ms** par requête, zéro GPU quand la tête
   suffit. `PERFORMANCE.md` § 3.29.
2. **`7c2a749` — le JETON DE BANC.** La porte rendait 401 à tout banc : je ne
   pouvais plus VÉRIFIER ce que le serveur fait. GET seulement, 127.0.0.1
   seulement, routes NOMMÉES, identité `banc` (jamais `None`, qui voit tout).
3. **`ef7d2e1` — vu à l'écran.** « 1500 photo(s) — **15 portent
   « chauve-souris »** » ; la photo des Seychelles sort au 10ᵉ rang.
4. **`19738a2` — l'agent git DIT qu'il travaille.** `etat: "en cours"` dès la
   prise de l'ordre ; son rapport final le remplace ; s'il meurt, l'attente
   survit et c'est elle qui le dit.
5. **`3de1dd0` — ce que l'écran a montré d'autre.** Les 15 « chauve-souris »
   dépouillées : 1 vraie, 4 symboles justes, 1 porte-clés — et **9 fois le
   même mur**, appelé chauve-souris 4 fois, oiseau 3 fois, chouette 2 fois.
6. **`f10abdc` — l'AUTO-CORRECTEUR de tags.** Pas « il se trompe » mais
   **« il n'est pas constant »** : une incohérence se calcule.

**Trois règles successives, chacune RÉFUTÉE par la mesure le jour même** —
c'est le vrai récit du 12/12 : calendrier (236 alertes, dont 47 « chat/chien »
qui sont une maison à chat et à chien) → **pixels** (vecteurs SigLIP, cosinus
≥ 0,90 : −147) → **ensembles disjoints** (une photo qui LISTE deux bêtes ne se
contredit pas). Puis une quatrième correction parce que le banc ne retrouvait
pas son propre cas fondateur : il datait par EXIF seul, or le mur de Sissi n'a
pas d'EXIF — sa date vit dans son NOM.

## 1. L'état du fonds, mesuré

| | |
|---|---|
| photos | 44 430 lues (44 438 entrées, 989 illisibles) |
| vocabulaire écrit par le tagueur | **16 479 mots**, 96,3 % hors des axes nommés |
| photos datées nommant une espèce | **4 285**, formant **1 878 scènes** |
| **groupes du même sujet qui se contredisent** | **29** — 87 photos, dont **33 divergentes** |
| tranchés par l'arbitre seul | **3** ; **26** rendus à l'humain |

L'arbitre refuse neuf fois sur dix, et c'est voulu : il n'a le droit de
conclure qu'avec DEUX raisons concordantes (majorité du groupe **et** second
regard YOLO non contradictoire).

## 2. LE SUJET DE LA PROCHAINE SESSION — câbler la CORRECTION

Le détecteur est livré ; **corriger** ne l'est pas, et ce n'est pas un oubli :
l'index a un ÉCRIVAIN UNIQUE, un banc ne peut pas réécrire `kw_fr`. Trois
pas, dans cet ordre :

1. **Une route qui applique une proposition** — réversible et journalisée, sur
   le modèle de l'attribution des noms (`PERSON_QUEUE`, annulation 10 s). Elle
   reçoit un groupe, l'espèce à garder, les clés à corriger.
2. **Un écran qui montre le groupe** : ses photos côte à côte, les mots de
   chacune, et le choix. Les 26 que l'arbitre refuse sont faits pour cet
   écran-là. `photo-ui` avant d'y toucher.
3. **Un second regard pour ce que YOLO ne connaît pas** (chouette,
   chauve-souris, papillon…). C'est là que le re-tagging incrémental reprend
   sa place — sur **33 photos**, pas sur 43 000.

**Ne pas élargir la liste des 22 familles d'espèces avant d'avoir corrigé
celles-là.** Un plancher qu'on traite vaut mieux qu'un inventaire qu'on
admire.

Ensuite, sans urgence : la vraie pagination de la planche (§ C3 de
`PERFORMANCE.md`, ~3,9 s serveur sur le fonds), et les restes de Mike (vue
d'un NON-admin prouvée à l'écran, copie hors site, e-mails d'invitation).

## 3. Les pièges

- **Chrome : vérifie QUEL navigateur tu pilotes.** Plusieurs peuvent être
  enregistrés sur le compte et `isLocal` est vrai pour tous. Lister d'abord,
  choisir **`MSI-Mike`**. Six échecs et deux redémarrages de serveur payés
  pour un piège déjà écrit — *un piège écrit mais pas appliqué coûte autant
  qu'un piège inconnu.*
- **La machine se met en VEILLE**, et elle emporte le travail de l'agent git
  en cours **et** la passerelle `device_bash`. Si un ordre disparaît sans
  rapport, c'est la première hypothèse.
- **Le lint des docs BLOQUE la livraison** : une amorce qui date de plus de
  deux mois fait refuser le commit. Réécrire ce fichier fait partie de la
  livraison.
- **L'agent de banc n'accepte que `[A-Za-z0-9_.:/=-]`** dans un argument. Un
  `?`, un espace ou un accent passent par `b64:` + base64url du texte UTF-8.
- **L'agent git met ~7 min quand `server.py` est touché** (~80 bancs). Il le
  DIT maintenant (`etat: en cours`) : lire ça, pas deviner.
- **Un banc qui interroge le serveur doit viser `127.0.0.1`**, pas l'adresse
  LAN : le jeton de banc ne vaut que depuis la machine, et sur le LAN on
  reçoit la page de connexion.
- **Ne jamais mesurer sur `photos.db`** — `mesure_copie_base.py` d'abord, puis
  `--base copie.db`. Les bancs IMPORTENT la prod, ils ne la recopient pas.
- **Git : jamais depuis la VM**, même en lecture apparente. Lire `.git/HEAD`
  et `.git/logs/*` en texte, rien d'autre.
- **Les bancs ne tournent pas tous dans la VM** : `test_exiftool_preserve`,
  `test_cache_vignettes`, `test_galerie_enrichissement` sont rouges ici et
  VERTS sous Windows. Le juge est l'agent.
- **Une sortie de mesure n'est pas du source** : `--json` écrit à la racine, et
  un `_inc.json` de 3 000 lignes est parti dans un commit le 12/12. Les motifs
  sont désormais dans `.gitignore`.
- **Les copies de `.claude/skills/` datent de juillet** : ce sont les skills du
  COMPTE qui font foi (`monolith-surgery`, `photo-ui`, `vision-eval`).
- **`exiftool` et les chemins accentués** : mutilés en ligne de commande, sans
  erreur. **8,4 %** du fonds. Tout appel passe par `exiftool_json`.
- **Un banc qui découpe le source sur le TEXTE mesure ses VOISINS.** Découper
  sur l'ARBRE, docstring retirée.
- **Le recensement dure 1 h 09** et chaque redémarrage le tue.

## 4. Protocole (inchangé)

Éditer → redémarrer (`uptime_s` > 60 d'abord) → **observer en réel** →
`SESSION_COMMIT.txt` → `livrer` (ou `commit` si Mike est absent) →
**vérifier dans `.git/logs/refs/heads/main`**.

Et, après toute analyse : **la contre-vérifier** — la falsifier, pas la
confirmer. Le 12/12 elle a servi quatre fois en une soirée, et les quatre fois
elle avait raison contre moi.
