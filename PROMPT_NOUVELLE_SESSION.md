# Reprise — MediaLibrary, après le 13 décembre 2026 (soir)

> **Ce fichier est ÉPHÉMÈRE.** Il décrit un état, pas des règles. Les règles
> vivent dans `CLAUDE.md`, le plan dans `ROADMAP.md`, les verdicts dans
> `eval/DECISIONS.md`, `eval/DECISIONS_UI.md`, `eval/DECISIONS_TAGGING.md` et
> `docs/DECISIONS_OUTILLAGE.md`, les chiffres dans `PERFORMANCE.md`, les choix
> de Mike dans `QUESTIONS_MIKE.md`.

---

## 0. Ce qui vient de se passer — 13/12 (Mike présent)

Le 12/12 a livré le DÉTECTEUR d'incohérences de tags (`coherence_tags.py`,
banc `mesure_incoherence_tagueur.py`) après six livraisons parties de « je
cherche *chauve-souris* et je n'ai rien » — le récit est dans
`eval/DECISIONS_TAGGING.md` et `git log`.

Le 13/12, **avant** de câbler la correction, la contre-vérification de
l'arbitre l'a fait tomber : **les 3 groupes qu'il « tranchait » étaient des
faux** (oiseau/canard, oiseau/poule) et son verdict « oiseau » aurait effacé
le mot précis. Corrigé en trois règles : contradiction par COMPATIBILITÉ ; un
genre S'ABSTIENT au vote quand une de ses espèces est là ; à côté d'une espèce
précise un genre N'ENGAGE RIEN (sans quoi le mur de Sissi disparaissait — sa
photo « chauve-souris + oiseau » devenait compatible avec les « chouette »).
23 tests verts, banc relancé sur `copie.db`.

## 1. L'état du fonds, mesuré (13/12, `copie.db` du 12/12 17:02)

| | |
|---|---|
| photos | 44 430 lues |
| photos datées nommant une espèce | **4 285**, formant **1 878 scènes** |
| **groupes du même sujet qui se contredisent** | **19** — 50 photos, dont **20 divergentes** |
| tranchés par l'arbitre seul | **0** ; **19** rendus à l'humain |
| confusion dominante | chat / chien, 9 groupes |

## 2. LE SUJET DE LA PROCHAINE SESSION — les corrections sont des décisions

Fin du 13/12 (nuit), après une revue demandée par Mike, livré :

- **A — le verdict survit** : `verdict_espece` dans la fiche, ré-appliqué par
  le tagueur après Ollama (`coherence_tags.reappliquer`), carnet
  `verdicts_especes.jsonl`. Les 7 corrections d'avant reprises au démarrage.
- **B — la recherche ignore les mots retirés**, description comprise (`_texte_ecrit`).
  Vu : la chambre poisson → oiseau ne sort plus sur « poisson » (63ᵉ avant).
- **C — le même sujet** : `POST /api/coherence/voisins` ; même jour, tous
  dossiers, cosinus ≥ 0,60 montré, ≥ 0,78 coché. Vu : les 8 photos du mur.
- **D — « C'est juste »** : `coherence_laisses.json`, réversible.
- `a_redecrire` abandonné (re-taguer redit la même erreur).

**Vu en réel depuis** : Mike a corrigé 31 photos dont les 8 du mur par
« Corriger aussi » ; XMP 31/31 (contre-épreuve 30/31). Corrigé sur son
retour : hors du groupe regardé, seul le mot DÉCLARÉ faux se corrige
(`seulement=`), et la description ne ramène plus une famille retirée au
détecteur. Il reste **2 groupes**. ***Annuler* VU le 13/12 au matin**
(chien → mouton rendu, index ET XMP, verifier 32/32) — après avoir corrigé
un 501 : la route ne lisait pas le corps `{}` d'*Annuler*, qui se collait à
la requête suivante (« {}GET »). Le soir du 13/12, **Mike a traité les 19
groupes** : la page est vide (« Aucun groupe ne se contredit »).
« C'est juste » : la MÉCANIQUE est vue (laisser / reprendre sur un
identifiant fictif, identifiant malformé refusé en 400), mais **aucun groupe
juste ne s'est présenté** — tous étaient de vraies erreurs. À la première
fausse alerte (nouvelles photos taguées), vérifier qu'un groupe laissé
disparaît et ne revient pas après *Recalculer*.

**Les ACCORDS** (13/12 soir) : `coherence_tags.accorder` — nombre du mot
remplacé, genre de la bête propagé aux adjectifs/déterminants (table
courte). Bandeau « Accords » sur /coherence pour les 2 photos d'avant
(21/04/2017 : « petit chèvre » ×2, « chèvre au repos ») — **attend le clic de
Mike** ; ensuite `verifier_xmp_coherence.py`. Toute écriture de /coherence
passe par `_ecrire_coherence`.

**Le soir du 13/12** : `ROADMAP.md` ménagée (72 → 15 Ko) en REVÉRIFIANT
chaque point sur la machine (`mesure_windows_maj.py`, `verifier_plan_annee`,
`/api/tri` : 2 dépôts de Mike en attente depuis le 01/11). Puis la
prévention MESURÉE (`mesure_sources_erreurs_especes.py`) : ni les mots de
représentation, ni YOLO (il appelle « dog » les chats nommés) ; le signal sûr
est l'animal NOMMÉ contre les mots — 10 photos. **15/12 : livré en FILE DE
REVUE** (choix de Mike) — 8 photos « Le nom dit autre chose » sur
`/coherence` (`coherence_tags.contre_nom`), et le nom remplace YOLO comme
second regard (`regard_humain`). Mike les a passées le 15/12 au matin
(accords + 6 photos) : XMP **39/39** conformes. `verifier_xmp_coherence.py`
juge désormais le DERNIER geste par photo (il accusait à tort une correction
remplacée par les accords). Les 2 peluches « Pins » ont montré que l'espèce
d'une fiche animal était une SUPPOSITION de YOLO (majorité au premier
nommage) : `espece_humaine` confirmée par Mike prime désormais (table « Les
animaux nommés » sur `/coherence`, `confirmer_espece_fiche`). Pins = « pas
un animal vivant » (dit par Mike). **16 fiches à confirmer par Mike.** La
page n'a plus aucun groupe. « C'est juste » attend son premier vrai cas. À faire : les ACCORDS (« chèvre au repos » pour « vaches au
repos ») — garder au moins le pluriel.

Ensuite : mesurer le seuil 0,78 sur d'autres sujets (Schlounki : une photo
cochée à 0,80 discutable) ; un détecteur qui se méfie d'un animal
« peluche / masque / peinture / silhouette / dessin ».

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
