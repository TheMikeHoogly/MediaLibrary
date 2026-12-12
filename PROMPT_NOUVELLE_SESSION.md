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

Touchés : `server.py`, `recherche.py`, `store_sqlite.py`,
`ui/pages/gallery.html`, plus `mesure_mots_ecrits.py` et `test_mots_ecrits.py`
(neufs). Tests verts, y compris les 10 neufs sur l'écho et les pièges.

## 1. Par où commencer — DEUX choses, dans cet ordre

1. **Vérifier l'état réel** : `.git/HEAD`, `.git/logs/HEAD`,
   `.git/logs/refs/heads/main`, puis `_etat_git.json`.
   **Au 12/12 au soir : `main` est encore à `e0ab318` (04/10).** Le 6ᵉ axe
   attend sur `SESSION_COMMIT.txt` (`feat/6e-axe-les-mots-ecrits`). L'agent a
   REFUSÉ une première fois — lint des docs, amorce périmée — ce que ce
   fichier vient de corriger. **Relancer `commit`, puis `livrer` quand Mike a
   vu la page.**
2. **L'œil manque, et c'est LE sujet (§ 2).** La seule chose qui n'a pas pu
   être faite le 12/12, c'est regarder `/files?q=chauve-souris` en vrai.
   Attendu : « 15 photo(s) — 15 portent « chauve-souris » » ; `tortue` → 72.

## 2. LE SUJET DE LA PROCHAINE SESSION — je ne peux plus VOIR

Deux canaux d'observation se sont fermés le même jour, et c'est le vrai
problème d'outillage :

- **Chrome refuse la page.** Six tentatives, deux redémarrages du serveur,
  page d'erreur même sur `http://192.168.0.13:8080/`. Et ce n'est **ni le
  serveur ni le réseau** : `mesure_etat_serveur.py --hote 192.168.0.13` répond
  parfaitement depuis la machine. C'est l'extension — permission de site
  perdue, selon toute vraisemblance.
- **La porte rend 401 à tout banc** (chantier 17). `/api/search`,
  `/api/maint/status` : un banc n'a pas de session. Le MCP passe par la même
  porte.

Donc : je peux **mesurer** (les bancs lisent la base) et **livrer** (l'agent
git), mais je ne peux plus **vérifier ce que le serveur FAIT**. Un banc qui
greffe les fonctions de `server.py` sur les vraies données (ce que fait
`mesure_mots_ecrits.py`) prouve la RÈGLE, jamais la COURROIE.

**Question posée à Mike** (`QUESTIONS_MIKE.md`) : ouvrir un jeton de lecture
local pour les bancs, ou réparer Chrome et s'en contenter. Ne pas trancher
seul : cela touche le chantier de la vie privée.

**Et un défaut d'instrument vu ce soir** : l'agent git **consomme l'ordre
avant de travailler** et n'écrit son rapport qu'à la FIN. Entre les deux,
`_etat_git.json` porte encore le rapport PRÉCÉDENT — ici celui du 04/10.
Pendant ces ~7 minutes, « il travaille », « il est mort » et « la machine
s'est endormie » sont indiscernables de l'extérieur. C'est exactement arrivé :
une première tentative a disparu avec la mise en veille de la machine.
**À corriger : écrire un rapport « en cours » dès la prise de l'ordre.**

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
