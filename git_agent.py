#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
git_agent — livrer dans git par un FICHIER, et seulement si c'est prouvé
──────────────────────────────────────────────────────────────────────────────

POURQUOI

`pilotage.py` a ouvert à la sandbox le seul geste qu'elle ne pouvait pas faire :
redémarrer le serveur, donc OBSERVER ce qu'elle venait d'écrire. Restait le
dernier geste manuel de chaque livraison — commit, push, fusion — répété cinq
fois par session, toujours identique, et pourtant impossible depuis la VM :
`git` lancé sur le dossier MONTÉ laisse un `.git/index.lock` que la VM ne sait
pas supprimer (elle n'écrit, elle n'efface pas). Ce n'était donc pas un
principe, mais une impossibilité technique. Un agent qui tourne sous WINDOWS
lance le vrai `git`, et le verrou n'existe plus.

CE QUI CHANGE VRAIMENT — L'ORDRE

Jusqu'ici : commit → redémarrage → observation → fusion. Le commit précédait
la preuve, et c'est l'ordre que le bat 27 devait RAPPELER à chaque écran.
Ici l'agent inverse : **rien n'entre dans git avant d'avoir tourné**.

    éditer → écrire sur le disque → redémarrer → OBSERVER en réel
           → écrire « livrer » → l'agent contrôle, puis commit + push + fusion

L'agent n'est donc pas un bouton déporté : c'est la PORTE. Un commit refusé
parce que le serveur ne fait pas tourner le code qu'on veut graver vaut mieux
qu'un commit propre sur une observation fausse — « une observation fausse est
pire qu'une observation absente ».

LES CONTRÔLES, ET LEQUEL EST NÉGOCIABLE

  Jamais contournables — ils protègent le dépôt lui-même :
   1. aucun verrou `.git\\*.lock` (on ne le SUPPRIME pas : c'est peut-être un
      client git ouvert, et le bat 27 pose la question à un humain) ;
   2. `SESSION_COMMIT.txt` présent, lisible, branche de la forme
      `feat|fix|chore|docs|test/nom`, jamais `main` ;
   3. la branche visée est la courante, ou n'existe pas encore — on ne fait
      JAMAIS de `checkout` vers une branche existante : cela réécrirait le
      répertoire de travail sous le serveur qui tourne ;
   4. rien d'énorme ni de binaire dans ce qui serait commité — ceinture
      par-dessus les bretelles de `.gitignore` : `photos.db` fait 290 Mo.

  Contournables par `force=raison` dans `SESSION_COMMIT.txt` (tracé) :
   5. tout `.py` modifié QUE LE SERVEUR IMPORTE est plus ancien que son
      démarrage — donc le serveur fait tourner ce qu'on grave ;
   6. les `test_*.py` des modules touchés passent ;
   7. `verifier_bat.py` passe si un `.bat` a changé (règle absolue du projet) ;
   8. le lint des docs de suivi est propre.

La règle 5 a d'abord jugé sur le NOM — tout `.py` sauf `test_` et `mesure_` —
et elle mentait sur 50 fichiers : `mcp_serveur.py`, `banc_agent.py`, les
familles `appliquer_` et `verifier_`, `git_agent.py` lui-même. Aucun n'est
importé par le serveur ; leur exiger un redémarrage réclamait une preuve qui
n'existe pas, et c'est ce qui obligeait à écrire `force=`. Un contrôle qu'on
contourne par habitude ne contrôle plus rien.

Elle lit donc désormais le GRAPHE : `server.py` et tout ce qu'il importe,
directement ou non, imports paresseux compris (règle 3 du projet : les imports
lourds vivent dans les fonctions, donc on parcourt l'arbre entier). Mesuré le
23/08 : **29 modules dedans, 134 dehors**. Rien n'est importé pour de vrai —
`ast` lit le source, et un nom sans fichier dans le projet est un nom externe.
Un import DYNAMIQUE dont le nom n'est pas écrit en clair est un TROU : le
contrôle le NOMME et retombe sur la vieille règle de nom, plus large. Un seul
est admis, daté et justifié (`TROUS_ADMIS`).

CE QUE L'AGENT NE SAIT PAS FAIRE

Ni `reset`, ni `rebase`, ni `--force`, ni `checkout` d'une branche existante,
ni supprimer une branche, ni toucher à `main` autrement qu'en fast-forward
(technique du bat 27 : `push origin HEAD:main`, sans jamais `checkout main`).
Il n'a aucun mot pour défaire : ce qui défait reste un geste de Mike.

LA VÉRIFICATION N'EST PAS SON RAPPORT

`_etat_git.json` dit ce que l'agent a TENTÉ. Ce qui s'est PASSÉ se lit dans
`.git/logs/HEAD` et `.git/logs/refs/heads/main`, que la sandbox lit déjà en
début de session. Un agent qui serait à la fois l'acteur et le juge ne
prouverait rien.

LE SIGNE DE VIE

`superviseur_git.bat` touche `_agent_git_vu.txt` à chaque tour de boucle, et la
commande `ping` fait répondre l'agent sans rien toucher. Les deux existent parce
que le 19/08 une fenêtre morte-née s'est révélée indiscernable d'une fenêtre en
écoute : rien ne se livrait, et rien ne le disait.

USAGE
    python git_agent.py --executer     (boucle du superviseur : agit si demandé)
    python git_agent.py --etat         (affiche le dernier rapport)
    python git_agent.py --controle     (contrôles seuls, ne touche pas au dépôt)
"""

import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import canal

__all__ = ['FICHIER_COMMANDE', 'FICHIER_ETAT', 'COMMANDES', 'DEFAUT',
           'PERIODE_S', 'lire_commande', 'ecrire_commande',
           'lire_session_commit', 'motif_branche', 'motif_fichiers',
           'graphe_du_serveur', 'py_a_observer', 'tests_pour',
           'porcelain', 'rapport_en_cours', 'EN_COURS', 'FINI']

# ─── Les deux ÉTATS d'un rapport (12/12/2026) ───────────────────────────────
#
# POURQUOI. L'agent consomme l'ordre AVANT de travailler, et met ~7 minutes
# quand `server.py` est touché (il fait tourner ~80 bancs). Pendant tout ce
# temps, `_etat_git.json` portait encore le rapport PRÉCÉDENT — celui d'une
# autre session, parfois d'un autre mois. Vu du dehors, « il travaille »,
# « il est mort » et « la machine s'est endormie » étaient INDISCERNABLES.
#
# Le 12/12 les trois se sont produits dans la même soirée : une livraison a
# disparu avec la mise en veille de la machine, et il a fallu relire
# `.git/logs` pour comprendre qu'elle n'avait jamais eu lieu.
#
# C'est le même défaut que la fenêtre d'agent minimisée du 19/08 : morte-née
# et en écoute se ressemblaient. La réponse est la même — **dire ce qu'on
# fait pendant qu'on le fait**, pas seulement à la fin.
EN_COURS, FINI = 'en cours', 'fini'

FICHIER_COMMANDE = '_commande_git.txt'
FICHIER_ETAT = '_etat_git.json'
FICHIER_VU = '_agent_git_vu.txt'      # touché à chaque tour de boucle
SESSION_COMMIT = 'SESSION_COMMIT.txt'

# `commit` = branche + push, `main` INTACTE (traite autonome : la fusion
# attend le retour de Mike). `livrer` ajoute le fast-forward de `main`. Les
# deux POUSSENT : un commit qui ne vit que sur un disque n'est pas livré.
RIEN, PING, COMMIT, LIVRER = 'rien', 'ping', 'commit', 'livrer'
# `ping` ne touche à RIEN : il consomme la commande et écrit un rapport.
# Sans lui, la seule façon de savoir si l'agent écoute était de lui
# demander une livraison — un test qui modifie le dépôt n'est pas un test.
COMMANDES = (RIEN, PING, COMMIT, LIVRER)
DEFAUT = RIEN

# Le superviseur relit le fichier toutes les PERIODE_S secondes. Trois : un
# `stat` local, jamais le NAS — et personne n'attend un commit à la seconde.
PERIODE_S = 3.0

# Préfixes de branche autorisés. La liste est courte à dessein : une branche
# hors convention est plus probablement une faute de frappe qu'un chantier.
BRANCHE_OK = re.compile(r'^(feat|fix|chore|docs|test)/[a-z0-9][a-z0-9._-]*$')

# Ce qui ne doit JAMAIS entrer dans un dépôt de 12 000 lignes de Python : bases,
# poids de modèles, archives, exécutables, vidéos. `.gitignore` les écarte déjà
# — ceci est la ceinture, pas les bretelles, et une ceinture ne coûte rien.
EXT_INTERDITES = {
    '.db', '.db-wal', '.db-shm', '.sqlite', '.sqlite3', '.wal', '.shm',
    '.pt', '.pth', '.onnx', '.safetensors', '.bin', '.ckpt',
    '.zip', '.7z', '.rar', '.tar', '.gz', '.exe', '.dll', '.msi',
    '.mp4', '.mov', '.avi', '.mkv', '.pyc',
}
TAILLE_MAX = 5 * 1024 * 1024        # 5 Mo : au-delà, on veut une phrase humaine

# Le REPLI du contrôle 5, quand le graphe des imports n'est pas lisible : la
# vieille règle de nom, large et grossière. Elle ne sert plus au cas courant —
# le graphe, lui, sait qui le serveur importe vraiment.
HORS_SERVEUR = re.compile(r'^(test_|mesure_)')

# Le point d'entrée du graphe : ce que le serveur fait tourner, c'est ce
# fichier et tout ce qu'il importe, directement ou non.
RACINE_SERVEUR = 'server.py'

# Un import DYNAMIQUE dont le nom n'est pas écrit en clair est un TROU dans le
# graphe : on ne peut pas savoir ce qu'il atteint. Le seul admis est daté et
# justifié — `semantic.cmd_diagnostic` fait `__import__(nom)` sur les deux
# littéraux ("open_clip", "transformers"), des bibliothèques EXTERNES, jamais
# un module du projet (23/08). Tout autre trou fait retomber le contrôle sur
# HORS_SERVEUR, et le DIT : un contrôle qui ment est pire qu'un contrôle absent.
TROUS_ADMIS = {'semantic.py'}

API_SERVEUR = 'http://127.0.0.1:8080/api/serveur'


# ─────────────────────── le canal (miroir de pilotage) ───────────────────────

def lire_commande(chemin):
    """Commande courante, normalisée — toujours l'une de `COMMANDES`.

    Les octets sont l'affaire de `canal`, partagé avec `pilotage` et
    `banc_agent` : absent, vide, illisible ou inconnu → `rien`, l'état qui
    n'agit pas. Le doute penche du côté qui NE TOUCHE PAS au dépôt."""
    mot = canal.lire_ligne(chemin, DEFAUT).lower()
    return mot if mot in COMMANDES else DEFAUT


def ecrire_commande(chemin, commande):
    """Écrit la commande, atomiquement, en CRLF explicite.

    Atomique parce que l'agent relit ce fichier toutes les trois secondes : un
    fichier à moitié écrit se lirait `rien`, donc une livraison silencieusement
    perdue. Le détail des octets vit dans `canal`."""
    commande = str(commande).strip().lower()
    if commande not in COMMANDES:
        raise ValueError(f"commande inconnue : {commande!r} "
                         f"(attendu : {', '.join(COMMANDES)})")
    return canal.ecrire_ligne(chemin, commande)


# ────────────────────────── lectures pures (testables) ──────────────────────

def lire_session_commit(texte):
    """`SESSION_COMMIT.txt` → {'branche', 'titre', 'force'}.

    Format déjà en service (lu par `27 - Git.bat`, choix 1) : `cle=valeur`, une
    par ligne, `#` en commentaire. `force=raison` est la seule nouveauté — elle
    lève les contrôles NÉGOCIABLES et sa raison part dans le journal. Une
    livraison forcée doit rester lisible six mois plus tard."""
    out = {'branche': '', 'titre': '', 'force': ''}
    for ligne in (texte or '').splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith('#') or '=' not in ligne:
            continue
        cle, _, val = ligne.partition('=')
        cle = cle.strip().lower()
        if cle in out:
            out[cle] = val.strip()
    return out


def motif_branche(nom):
    """Motif de refus d'un nom de branche, ou None s'il est acceptable."""
    if not nom:
        return "SESSION_COMMIT.txt ne donne pas de branche"
    if nom == 'main':
        return "livrer directement sur main n'est pas un geste de l'agent"
    if not BRANCHE_OK.match(nom):
        return (f"nom de branche hors convention : {nom!r} "
                "(attendu feat|fix|chore|docs|test/nom-en-minuscules)")
    return None


def porcelain(sortie):
    """`git status --porcelain` → liste de chemins concernés.

    Gère les renommages (`R  ancien -> nouveau` : les DEUX comptent) et les
    chemins entre guillemets que git produit dès qu'un nom sort de l'ASCII —
    et ce dépôt en a (`0 - Démarrer le serveur.bat`)."""
    chemins = []
    for ligne in (sortie or '').splitlines():
        if len(ligne) < 4:
            continue
        reste = ligne[3:]
        for part in (reste.split(' -> ') if ' -> ' in reste else [reste]):
            part = part.strip()
            if part.startswith('"') and part.endswith('"'):
                try:
                    part = part[1:-1].encode().decode('unicode_escape')
                    part = part.encode('latin-1').decode('utf-8', 'replace')
                except (UnicodeDecodeError, ValueError):
                    part = part.strip('"')
            if part:
                chemins.append(part)
    return chemins


def motif_fichiers(chemins, taille_de):
    """Motif de refus portant sur CE QUI SERAIT COMMITÉ, ou None.

    `taille_de(chemin)` rend une taille en octets (0 si le fichier a été
    supprimé — un effacement n'a pas de poids et ne doit pas être refusé)."""
    for c in chemins:
        ext = Path(c).suffix.lower()
        if ext in EXT_INTERDITES:
            return (f"{c} : extension {ext} interdite dans le dépôt "
                    "(base, poids de modèle, archive ou binaire)")
        try:
            taille = taille_de(c)
        except OSError:
            taille = 0
        if taille > TAILLE_MAX:
            return (f"{c} : {taille // 1024} Ko > {TAILLE_MAX // 1024} Ko — "
                    "un gros fichier se commite à la main, avec une phrase")
    return None


def _fichiers_possibles(nom_pointe):
    """Les fichiers qu'un nom de module PEUT désigner, du plus précis au moins.

    `a.b.c` peut vivre dans `a/b/c.py`, et importer `a.b.c` exécute aussi
    `a/b.py` et `a.py` : les trois comptent. Le projet est plat aujourd'hui,
    mais la règle ne doit pas mentir le jour où il ne le sera plus."""
    parts = [x for x in nom_pointe.split('.') if x]
    for i in range(len(parts), 0, -1):
        yield '/'.join(parts[:i]) + '.py'


def _est_import_dynamique(noeud):
    """`__import__(...)` ou `importlib.import_module(...)`, sinon None."""
    f = noeud.func
    if isinstance(f, ast.Name) and f.id == '__import__':
        return True
    if isinstance(f, ast.Attribute) and f.attr in ('import_module', '__import__'):
        return True
    return False


def imports_ecrits(source):
    """(noms de modules importés, trou) pour UN source.

    `trou` est None quand tout ce qui est importé est écrit en clair ; sinon
    c'est la phrase qui dit ce qu'on n'a pas su lire. Les imports PARESSEUX,
    posés dans des fonctions (règle 3 du projet), comptent comme les autres :
    on parcourt l'arbre entier, pas seulement son premier étage."""
    try:
        arbre = ast.parse(source)
    except SyntaxError as e:
        return set(), 'source illisible (%s)' % e
    noms, trou = set(), None
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            for a in n.names:
                noms.add(a.name)
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                trou = trou or 'import relatif (from %s.)' % ('.' * n.level)
                continue
            base = n.module or ''
            noms.add(base)
            for a in n.names:
                noms.add(base + '.' + a.name)
        elif isinstance(n, ast.Call) and _est_import_dynamique(n):
            arg = n.args[0] if n.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                noms.add(arg.value)
            else:
                trou = trou or 'import dynamique dont le nom n\'est pas écrit'
    return {x for x in noms if x}, trou


def graphe_du_serveur(lire, racine=RACINE_SERVEUR):
    """Les fichiers `.py` du projet que le SERVEUR fait tourner : `server.py`
    et tout ce qu'il importe, directement ou non.

    `lire(chemin)` rend le source, ou None si le fichier n'est pas là — c'est
    ainsi qu'un nom externe (`json`, `torch`) se distingue d'un module du
    projet, sans jamais rien importer pour de vrai.

    Rend `(fichiers, trou)`. `trou` est None quand la lecture est COMPLÈTE ;
    sinon c'est la phrase qui dit pourquoi elle ne l'est pas, et l'appelant
    doit retomber sur la règle large plutôt que d'ouvrir une porte sur un
    graphe qu'il sait faux."""
    src = lire(racine)
    if src is None:
        return set(), 'le point d\'entrée %s est introuvable' % racine
    graphe, pile, trou = {racine}, [(racine, src)], None
    while pile:
        fichier, source = pile.pop()
        noms, t = imports_ecrits(source)
        if t and fichier not in TROUS_ADMIS:
            trou = trou or '%s : %s' % (fichier, t)
        for nom in noms:
            for cible in _fichiers_possibles(nom):
                if cible in graphe:
                    continue
                s = lire(cible)
                if s is None:                 # nom externe, ou étage absent
                    continue
                graphe.add(cible)
                pile.append((cible, s))
    return graphe, trou


def py_a_observer(chemins, graphe=None):
    """Les `.py` modifiés que le SERVEUR fait tourner — ceux dont il faut
    prouver qu'il tourne sur leur version d'aujourd'hui.

    `graphe` est ce que rend `graphe_du_serveur`. À None — graphe illisible,
    ou troué — on retombe sur la règle de NOM : tout sauf `test_` et `mesure_`.
    Elle est large, elle réclame des redémarrages pour rien ; c'est le bon
    sens du doute, pas la règle courante."""
    out = []
    for c in chemins:
        p = Path(c)
        if p.suffix.lower() != '.py':
            continue
        if graphe is None:
            if not HORS_SERVEUR.match(p.name):
                out.append(c)
        elif str(c).replace('\\', '/') in graphe:
            out.append(c)
    return out


# Des « test_*.py » qui ne sont PAS des bancs : ils font tourner la vraie
# machine. Les lancer automatiquement à chaque livraison ne serait pas lent,
# ce serait DANGEREUX. Trouvé le 12/09, quand la règle 2 les a tirés d'un
# coup — le filet doit avoir ce trou-là, nommé et justifié, pas un « au cas
# où ».
BANCS_A_LA_MAIN = {
    'test_tagging.py': "tague pour de vrai 5 photos d'Uploads (GPU, ecriture "
                       "XMP, index) et demande le serveur ARRETE",
}


def tests_pour(chemins, existe, bancs=None, lire=None):
    """Fichiers de test à lancer pour les modules touchés.

    DEUX règles, et la seconde est née d'un trou observé le 12/09.
    1. **L'homonyme** : `x.py` → `test_x.py`, plus tout `test_*.py` modifié.
    2. **Le banc qui CITE le module** (par son nom de FICHIER) : `test_galerie_enrichissement.py` lit
       `server.py` par l'arbre syntaxique, jamais par un `import` — aucun
       homonyme, aucune arête dans le graphe. Il est resté **rouge à travers
       une livraison entière** : `server.py` était touché, lui non, donc
       personne ne l'a lancé. **63 bancs du dépôt sont dans ce cas** (compté
       le 12/09, pas estimé) — dont 59 citent `server.py`, qu'une livraison
       sur deux touche. La règle 2 est donc large par construction : elle
       n'est pas un filtre fin, c'est un filet.

    `bancs()` rend les `test_*.py` du projet, `lire(nom)` leur texte. Les deux
    à None : la règle 1 seule, comme avant — un agent qui ne sait pas lire le
    disque ne doit pas se taire, mais il ne doit pas non plus inventer.

    3. **Le banc qui ATTEINT le module, directement ou non.** La règle 2
       cherche `x.py` : elle ne voit que les bancs qui lisent le SOURCE, celui
       qui fait `import x` ne cite jamais l'extension. Trou constaté le 12/09,
       une livraison après la règle 2 : `renommage_facts.py` touché, **UN
       seul banc lancé sur les onze qui l'atteignent**. C'est le GRAPHE, lu
       par `graphe_du_serveur` depuis le banc — l'import direct seul laisserait
       le trou ouvert d'un étage (`test_faits_vue` importe `faits_vue`, qui
       importe `renommage_facts`). Sur l'arbre : un commentaire qui cite le
       nom ne compte pas ; un graphe troué fait lancer.

       Mesuré le 12/09 sur le vrai dépôt : `renommage_facts.py` 1 banc -> 11,
       `store_sqlite.py` 3 -> 24, `faits_vue.py` 2 -> 7, `server.py` 69 -> 70.

    `BANCS_A_LA_MAIN` est le seul trou du filet, et il est NOMMÉ : des
    `test_*.py` qui font tourner la vraie machine (GPU, écriture dans les
    photos, serveur arrêté exigé). Les lancer tout seuls ne serait pas lent,
    ce serait dangereux.

    Un module sans test n'est pas un refus — la moitié du dépôt est ancienne.
    C'est un fait à journaliser, pas une porte à fermer. Et sur-lancer est le
    bon côté de l'erreur : un banc de trop coûte une seconde, un banc de moins
    coûte une livraison rouge."""
    out = []
    modules = []
    for c in chemins:
        q = Path(c)
        if q.suffix.lower() != '.py':
            continue
        if q.name.startswith('test_'):
            cible = q.name
        else:
            cible = 'test_' + q.name
            modules.append(q.name)
        if (existe(cible) and cible not in out
                and cible not in BANCS_A_LA_MAIN):
            out.append(cible)
    stems = {m[:-3] for m in modules}
    if modules and bancs is not None and lire is not None:
        for nom in bancs():
            if nom in out or nom in BANCS_A_LA_MAIN:
                continue
            try:
                texte = lire(nom)
            except Exception:                                # noqa: BLE001
                continue
            if any(m in texte for m in modules):
                out.append(nom)                              # règle 2
            elif _atteint_un_de(nom, modules, _lire_ou_none(lire)):
                out.append(nom)                              # règle 3
    return sorted(out)


def _lire_ou_none(lire):
    """`lire` qui lève -> `lire` qui rend None. C'est le contrat qu'attend
    `graphe_du_serveur` : un nom qui ne se lit pas est un nom EXTERNE
    (`json`, `torch`), pas une erreur."""
    def _l(chemin):
        try:
            return lire(chemin)
        except Exception:                                    # noqa: BLE001
            return None
    return _l


def _atteint_un_de(banc, modules, lire0):
    """Ce banc atteint-il l'un de ces modules, directement ou NON ?

    Le graphe, pas l'import direct : `test_renommage` importe `renommage`,
    qui importe `renommage_facts`. Le 12/09, `renommage_facts.py` a été livré
    sans que ce banc tourne — il était vert (vérifié à la main), mais rien ne
    le garantissait. Un import direct seul aurait laissé le trou ouvert d'un
    étage.

    `graphe_du_serveur` fait déjà exactement ce parcours, depuis n'importe
    quel point d'entrée : ici c'est le banc. Un graphe TROUÉ (import
    dynamique, import relatif) rend True — sur-lancer est le bon côté de
    l'erreur."""
    graphe, trou = graphe_du_serveur(lire0, racine=banc)
    if trou:
        return True
    return any(m in graphe for m in modules)


# ───────────────────────────── le monde extérieur ────────────────────────────

def _git(projet, *args, **kw):
    """Un appel git, sortie capturée. Aucun shell : les arguments passent tels
    quels, donc un nom de branche exotique ne peut pas devenir une commande."""
    r = subprocess.run(('git',) + args, cwd=str(projet), capture_output=True,
                       text=True, encoding='utf-8', errors='replace',
                       timeout=kw.get('timeout', 180))
    return r.returncode, (r.stdout or '').strip(), (r.stderr or '').strip()


def _python():
    """L'interpréteur du venv s'il existe, sinon celui qui nous exécute."""
    venv = Path(sys.argv[0]).resolve().parent / '.venv' / 'Scripts' / 'python.exe'
    return str(venv) if venv.exists() else sys.executable


def _serveur_demarre_a(url=API_SERVEUR):
    """`demarre_a` du serveur, ou None s'il ne répond pas. Localhost, stdlib,
    aucune dépendance — comme tout le reste du projet."""
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=3) as r:
            return float(json.loads(r.read().decode('utf-8'))['demarre_a'])
    except Exception:                                   # noqa: BLE001
        return None


def _verrous(projet):
    g = Path(projet) / '.git'
    return [str(p.name) for p in (g / 'index.lock', g / 'HEAD.lock') if p.exists()]


# ─────────────────────────────── les contrôles ───────────────────────────────

def controler(projet, sc, chemins):
    """Rend (refus, notes). `refus` est None si la porte s'ouvre.

    L'ordre compte : les contrôles NON contournables d'abord, pour qu'un
    `force=` ne puisse jamais faire passer un verrou ou un `photos.db`."""
    projet = Path(projet)
    notes = []

    verrous = _verrous(projet)
    if verrous:
        return ("verrou git présent (%s) — un client git est peut-être ouvert. "
                "L'agent ne le supprime pas : c'est la question que « 27 - "
                "Git.bat » pose à un humain." % ', '.join(verrous), notes)

    m = motif_branche(sc['branche'])
    if m:
        return m, notes

    if not chemins:
        return "rien à commiter : le répertoire de travail est propre", notes

    m = motif_fichiers(chemins, lambda c: (projet / c).stat().st_size
                       if (projet / c).exists() else 0)
    if m:
        return m, notes

    # La branche visée : courante, ou inexistante. Jamais un `checkout` vers une
    # branche qui existe — il réécrirait server.py sous le serveur qui tourne.
    code, actuelle, _ = _git(projet, 'rev-parse', '--abbrev-ref', 'HEAD')
    actuelle = actuelle if code == 0 else ''
    if actuelle != sc['branche']:
        code, _, _ = _git(projet, 'rev-parse', '--verify', '--quiet',
                          'refs/heads/' + sc['branche'])
        if code == 0:
            return (f"la branche {sc['branche']} existe déjà et n'est pas la "
                    f"courante ({actuelle}) : y basculer réécrirait le "
                    "répertoire de travail sous le serveur. Geste de Mike.",
                    notes)
        notes.append(f"branche {sc['branche']} à créer depuis {actuelle}")

    if sc['force']:
        notes.append("FORCE : " + sc['force'])
        return None, notes

    # ── contrôle 5 : le serveur fait-il tourner ce qu'on grave ? ──
    def _source(f):
        q = projet / f
        try:
            return q.read_text(encoding='utf-8', errors='replace')
        except OSError:
            return None

    graphe, trou = graphe_du_serveur(_source)
    if trou:
        notes.append("graphe du serveur illisible (%s) — règle de nom" % trou)
        graphe = None
    else:
        notes.append("graphe du serveur : %d modules" % len(graphe))
    py = py_a_observer(chemins, graphe)
    if py:
        demarre_a = _serveur_demarre_a()
        if demarre_a is None:
            return ("du code Python change, mais le serveur ne répond pas : "
                    "impossible de prouver qu'il fait tourner ce qu'on grave. "
                    "Démarrer le serveur, ou `force=`.", notes)
        en_retard = [c for c in py
                     if (projet / c).exists()
                     and (projet / c).stat().st_mtime > demarre_a]
        if en_retard:
            return ("le serveur a démarré AVANT " + ', '.join(en_retard) +
                    " : il fait tourner l'ancien code. Redémarrer "
                    "(_commande_serveur.txt), observer, puis relivrer.", notes)
        notes.append("serveur à jour sur %d module(s)" % len(py))

    # ── contrôle 6 : les tests des modules touchés ──
    tests = tests_pour(
        chemins, lambda n: (projet / n).exists(),
        bancs=lambda: sorted(q.name for q in Path(projet).glob('test_*.py')),
        lire=lambda n: (Path(projet) / n).read_text(encoding='utf-8',
                                                    errors='replace'))
    for t in tests:
        r = subprocess.run([_python(), t], cwd=str(projet), capture_output=True,
                           text=True, encoding='utf-8', errors='replace',
                           timeout=600)
        if r.returncode != 0:
            queue = (r.stderr or r.stdout or '').strip().splitlines()[-3:]
            return f"{t} ne passe pas : " + ' / '.join(queue), notes
    notes.append("tests verts : " + (', '.join(tests) if tests else "aucun visé"))

    # ── contrôle 7 : les .bat en ASCII pur (règle absolue du projet) ──
    if any(Path(c).suffix.lower() == '.bat' for c in chemins):
        r = subprocess.run([_python(), 'verifier_bat.py'], cwd=str(projet),
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=120)
        if r.returncode != 0:
            return "verifier_bat.py refuse un .bat : " + (
                r.stdout or r.stderr or '').strip()[-300:], notes
        notes.append("bats ASCII purs")

    # ── contrôle 8 : le lint des docs de suivi ──
    r = subprocess.run([_python(), 'nettoyer_session.py', '--lint-only'],
                       cwd=str(projet), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=120)
    if 'docs de suivi coherents' not in (r.stdout or ''):
        return "lint des docs de suivi : " + (
            r.stdout or '').strip().splitlines()[-1][:300], notes
    notes.append("lint des docs propre")

    return None, notes


# ─────────────────────────────── l'exécution ────────────────────────────────

def livrer(projet, commande):
    """Contrôle puis, si la porte s'ouvre, commit + push — et la fusion de
    `main` en plus pour `livrer`. Rend le dict de rapport écrit dans
    `_etat_git.json`."""
    projet = Path(projet)
    rap = {'quand': time.time(), 'commande': commande, 'ok': False,
           'refus': None, 'notes': [], 'etapes': [], 'branche': '',
           'titre': '', 'commit': ''}

    texte = ''
    p = projet / SESSION_COMMIT
    if p.exists():
        texte = p.read_text(encoding='utf-8-sig', errors='replace')
    sc = lire_session_commit(texte)
    rap['branche'], rap['titre'] = sc['branche'], sc['titre']
    if not sc['titre']:
        rap['refus'] = "SESSION_COMMIT.txt ne donne pas de titre"
        return rap

    code, sortie, _ = _git(projet, 'status', '--porcelain')
    if code != 0:
        rap['refus'] = "git status a échoué — ce dossier est-il un dépôt ?"
        return rap
    chemins = porcelain(sortie)

    refus, notes = controler(projet, sc, chemins)
    rap['notes'] = notes
    if refus:
        rap['refus'] = refus
        return rap

    def etape(libelle, *args):
        c, o, e = _git(projet, *args)
        rap['etapes'].append({'quoi': libelle, 'code': c,
                              'dit': (o or e).strip()[-400:]})
        return c == 0

    code, actuelle, _ = _git(projet, 'rev-parse', '--abbrev-ref', 'HEAD')
    if actuelle != sc['branche'] and not etape(
            'branche', 'checkout', '-b', sc['branche']):
        rap['refus'] = "création de la branche impossible"
        return rap

    if not etape('add', 'add', '-A'):
        rap['refus'] = "git add a échoué"
        return rap
    if not etape('commit', 'commit', '-m', sc['titre']):
        rap['refus'] = "git commit a échoué"
        return rap

    # La proposition est CONSOMMÉE — sinon la prochaine livraison reprendrait
    # un titre périmé, exactement comme le bat 27 la supprime au choix 1.
    try:
        p.unlink()
    except OSError:
        pass

    _, sha, _ = _git(projet, 'rev-parse', '--short', 'HEAD')
    rap['commit'] = sha

    # Le push vaut pour les DEUX modes, et c'est la correction du 20/08 : le
    # mode `commit` s'arrêtait ici, alors que la convention de la traite
    # autonome (`CLAUDE.md`) annonçait « branche + push ». Une nuit de travail
    # ne vivait donc que sur le disque de Mike — exactement le scénario que le
    # chantier 12 (« PC mort lundi, tout revit vendredi ») cherche à couvrir.
    # Ce que `commit` protège, c'est `main` ; ce n'est pas l'absence de copie.
    # Une branche de trop sur GitHub se jette en une commande ; une traite
    # perdue ne se rejoue pas.
    if not etape('push branche', 'push', '-u', 'origin', 'HEAD'):
        rap['refus'] = ("commit fait, push refusé — le commit est en local, "
                        "rien n'est perdu. Réseau ou identifiants GitHub ?")
        return rap

    if commande == COMMIT:
        rap['ok'] = True
        return rap

    # Fusion : la technique éprouvée du bat 27 — on ne fait JAMAIS
    # `checkout main`, donc le répertoire de travail n'est pas réécrit et le
    # verrou de server.py tenu par le serveur ne gêne pas.
    if not etape('fetch', 'fetch', 'origin'):
        rap['refus'] = "commit et push faits, fetch refusé"
        return rap
    code, _, _ = _git(projet, 'merge-base', '--is-ancestor', 'origin/main', 'HEAD')
    if code != 0:
        rap['refus'] = ("commit et push faits, mais main a DIVERGÉ : le "
                        "fast-forward est impossible. Une vraie fusion réécrit "
                        "le répertoire de travail — geste de Mike, serveur "
                        "arrêté (« 27 - Git.bat », choix 2 explique la suite).")
        return rap
    if not etape('fusion main', 'push', 'origin', 'HEAD:main'):
        rap['refus'] = "commit et push faits, fast-forward de main refusé"
        return rap
    etape('ref locale main', 'fetch', 'origin', 'main:main')

    rap['ok'] = True
    return rap


def rapport_en_cours(commande, projet=None, quand=None):
    """Le rapport qu'on écrit AVANT de travailler : même forme que le final,
    `etat` à `en cours` et `ok` à **None**.

    `None` et non `False` : un refus est un verdict, un travail en cours n'en
    est pas un. Un lecteur qui teste `ok` tombe sur le même faux que pour un
    refus — c'est pourquoi `etat` existe et doit être lu EN PREMIER.

    La branche et le titre sont lus dans `SESSION_COMMIT.txt` quand il est
    lisible : savoir CE QUI est en train d'être livré vaut mieux que savoir
    qu'on livre. Illisible, on n'invente rien et on laisse vide — les
    contrôles diront pourquoi, deux minutes plus tard."""
    sc = {'branche': '', 'titre': ''}
    if projet is not None:
        try:
            sc = lire_session_commit(
                (Path(projet) / SESSION_COMMIT).read_text(
                    encoding='utf-8-sig', errors='replace')) or sc
        except (OSError, ValueError, TypeError):
            pass
    return {'quand': quand if quand is not None else time.time(),
            'commande': commande, 'etat': EN_COURS, 'ok': None, 'refus': None,
            'notes': ["ordre pris, controles et bancs en cours "
                      "(~7 min si server.py est touche)"],
            'etapes': [], 'branche': sc.get('branche') or '',
            'titre': sc.get('titre') or '', 'commit': ''}


def ecrire_etat(chemin, rapport, garde=10, archiver=True):
    """Écrit le rapport, en gardant les `garde` derniers. Atomique, comme tout
    ce que ce projet écrit : le fichier est lu par la sandbox et par le bat.

    `archiver=False` REMPLACE le dernier rapport au lieu de le pousser dans
    l'historique : c'est ce qu'on fait quand le rapport final vient remplacer
    son propre « en cours ». Sans cela, l'historique se remplirait de brouillons
    et la dernière livraison VRAIE en sortirait deux fois plus vite."""
    chemin = Path(chemin)
    hist = []
    try:
        vieux = json.loads(chemin.read_text(encoding='utf-8'))
        hist = vieux.get('historique') or []
        if vieux.get('dernier') and archiver:
            hist = [vieux['dernier']] + hist
    except (OSError, ValueError, TypeError):
        hist = []
    data = {'dernier': rapport, 'historique': hist[:garde]}
    tmp = chemin.with_suffix(chemin.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                   encoding='utf-8')
    os.replace(tmp, chemin)
    return data


def _resume(rap):
    q = time.strftime('%H:%M:%S', time.localtime(rap.get('quand') or 0))
    if rap.get('etat') == EN_COURS:
        depuis = int(max(0, time.time() - (rap.get('quand') or 0)))
        return (f"[{q}] EN COURS ({rap.get('commande')}) depuis {depuis} s"
                + (f" — {rap.get('titre')}" if rap.get('titre') else "")
                + ("  ⚠ au-dela de ~10 min, l'agent est probablement mort"
                   if depuis > 600 else ""))
    if rap.get('ok'):
        return f"[{q}] OK {rap.get('commande')} {rap.get('commit')} " \
               f"sur {rap.get('branche')} — {rap.get('titre')}"
    return f"[{q}] REFUS ({rap.get('commande')}) : {rap.get('refus')}"


def main(argv):
    projet = Path(__file__).resolve().parent
    fcmd, fetat = projet / FICHIER_COMMANDE, projet / FICHIER_ETAT

    if '--etat' in argv:
        # Le signe de vie AVANT le rapport : un rapport vieux de trois heures
        # ne dit pas si l'agent écoute encore, et c'est la première question.
        vu = projet / FICHIER_VU
        try:
            age = int(time.time() - vu.stat().st_mtime)
            if age <= 30:
                print("  Agent : EN ECOUTE (vu il y a %d s)." % age)
            else:
                print("  Agent : SILENCIEUX depuis %d s — sa fenetre "
                      "\u00ab MediaLibrary - Git \u00bb est-elle ouverte ?" % age)
        except OSError:
            print("  Agent : AUCUN signe de vie — fenetre jamais lancee, ou "
                  "fermee depuis un redemarrage.")
        print()
        try:
            d = json.loads(fetat.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            print("  Aucun rapport : l'agent n'a encore rien tenté.")
            return 0
        print(" ", _resume(d.get('dernier') or {}))
        for n in (d.get('dernier') or {}).get('notes') or []:
            print("    -", n)
        for vieux in (d.get('historique') or [])[:5]:
            print("  ", _resume(vieux))
        return 0

    if '--controle' in argv:
        texte = ''
        p = projet / SESSION_COMMIT
        if p.exists():
            texte = p.read_text(encoding='utf-8-sig', errors='replace')
        sc = lire_session_commit(texte)
        _, sortie, _ = _git(projet, 'status', '--porcelain')
        refus, notes = controler(projet, sc, porcelain(sortie))
        for n in notes:
            print("  -", n)
        print("  REFUS :", refus) if refus else print("  La porte s'ouvre.")
        return 1 if refus else 0

    commande = lire_commande(fcmd)
    if commande == RIEN:
        return 0
    if commande == PING:
        ecrire_commande(fcmd, RIEN)
        ecrire_etat(fetat, {'quand': time.time(), 'commande': PING, 'ok': True,
                            'etat': FINI,
                            'refus': None, 'notes': ["en écoute, rien tenté"],
                            'etapes': [], 'branche': '', 'titre': '',
                            'commit': ''})
        print("[agent git] ping — en écoute.")
        return 0
    # Consommée AVANT d'agir : si l'agent meurt en route, il ne recommencera
    # pas tout seul au tour suivant. Une livraison ne se rejoue pas à l'aveugle.
    ecrire_commande(fcmd, RIEN)
    # DIRE QU'ON TRAVAILLE, avant de travailler. Sans cette ligne, les ~7
    # minutes qui suivent sont muettes et le fichier d'état ment par omission.
    ecrire_etat(fetat, rapport_en_cours(commande, projet))
    print("[agent git] ordre pris : %s — controles et bancs en cours." % commande)
    rap = livrer(projet, commande)
    rap['etat'] = FINI
    # `archiver=False` : le rapport final remplace SON « en cours », il ne
    # l'empile pas. L'historique ne garde que des verdicts.
    ecrire_etat(fetat, rap, archiver=False)
    print(_resume(rap))
    for n in rap.get('notes') or []:
        print("   -", n)
    return 0 if rap.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
