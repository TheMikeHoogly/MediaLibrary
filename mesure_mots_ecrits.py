#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mesure — la médiathèque trouve-t-elle les mots qu'elle a elle-même ÉCRITS ?
──────────────────────────────────────────────────────────────────────────────

CE QUI A DÉCLENCHÉ CE BANC

Mike cherche « chauve-souris » et n'obtient rien. Or l'index PORTE le mot : la
photo `…\\2025 Seychelles\\20250420_seychelles_bat-suspendu-dans-une-cage.jpg`
a pour description « Une chauve-souris suspendue dans une cage… » et pour
mots-clés `['bat', 'chauve-souris', 'oiseau', 'palmier', …]`. Le tagueur a
écrit le mot ; la recherche ne le rend pas.

L'EXPLICATION À FALSIFIER

Les axes DÉTERMINISTES de la recherche sont la personne, l'animal, le lieu,
l'espèce et la période. Tout le reste de la phrase part à **SigLIP**, qui
compare le texte aux PIXELS. Les mots que la médiathèque a écrits elle-même —
`kw_fr`, `kw_en`, `desc` — ne sont consultés par AUCUN axe. Si c'est vrai, le
défaut ne touche pas que les chauves-souris : il touche tout mot rare que le
modèle d'image ne sait pas rapprocher de son texte.

CE QUE CE BANC MESURE

Pour chaque mot :
  * **ÉCRIT**  — les photos où le mot figure en MOT ENTIER dans `kw_fr`,
    `kw_en` ou `desc` (ce que la médiathèque a écrit) ;
  * **RENDU**  — ce que `GET /api/search?q=<mot>` rend vraiment, sur le serveur
    VIVANT (c'est lui qui détient SigLIP ; l'interroger est plus honnête que
    de recopier son pipeline) ;
  * **RAPPEL** — la part des ÉCRITES que la recherche retrouve, et le RANG de
    la première. Un rappel bas sur un mot écrit est un trou, pas un goût.

Et pour ne pas conclure d'un seul cas : un **échantillon aléatoire** de mots
pris dans le vocabulaire réel de l'index, pour dire si le trou est général.

CE QU'IL NE FAIT PAS

Aucune écriture, aucun NAS, aucun modèle chargé ici. Lecture seule sur une
COPIE (`mesure_copie_base.py` la fabrique). Les seuls appels réseau sont des
GET sur le serveur LOCAL.

USAGE
    python mesure_mots_ecrits.py --base copie.db
    python mesure_mots_ecrits.py --base copie.db --mots chauve-souris roussette
    python mesure_mots_ecrits.py --base copie.db --echantillon 20 --json r.json
"""

import argparse
import json
import random
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

API = 'http://127.0.0.1:8080/api/search'
PLAFOND_PAGE = 1500

# Les mots du cas qui a déclenché le banc, plus ceux qu'un humain essaierait.
MOTS_DEFAUT = ['chauve-souris', 'bat', 'palmier', 'cage', 'tortue',
               'cascade', 'plongée', 'hamac', 'cerf-volant', 'parapente']

# Mots vides : ils ne portent aucune intention et fausseraient l'échantillon.
VIDES = {'un', 'une', 'le', 'la', 'les', 'des', 'du', 'de', 'd', 'et', 'ou',
         'en', 'au', 'aux', 'a', 'dans', 'sur', 'sous', 'avec', 'sans', 'par',
         'pour', 'qui', 'que', 'se', 'son', 'sa', 'ses', 'leur', 'leurs',
         'ce', 'cet', 'cette', 'il', 'elle', 'ils', 'elles', 'est', 'sont',
         'the', 'of', 'in', 'on', 'at', 'with', 'and', 'to', 'is', 'are'}

_SPLIT = re.compile(r'[^a-z0-9]+')


def norm(s):
    s = unicodedata.normalize('NFD', str(s).lower())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')


def ouvrir(base):
    p = Path(base)
    if p.name.lower() == 'photos.db':
        raise SystemExit("REFUS : ne jamais mesurer sur photos.db. "
                         "Fabriquer une copie (mesure_copie_base.py).")
    if not p.exists():
        raise SystemExit(f"Base introuvable : {p}")
    import sqlite3
    return sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True)


def _ecrit_par_cle(cx):
    """{clé: (texte normalisé, jetons)} — TOUT ce que la médiathèque a écrit
    sur une photo : mots-clés français, anglais, et la description.

    Le texte ENTIER sert aux mots composés (« chauve-souris » contient un
    trait d'union, que le découpage en jetons ferait disparaître) ; les jetons
    servent au vocabulaire et aux mots simples."""
    out = {}
    voc = Counter()
    entrees = {}
    for k, v in cx.execute('SELECT k, v FROM tags'):
        try:
            e = json.loads(v)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get('failed'):
            continue
        texte = norm(' | '.join(
            [str(x) for x in (e.get('kw_fr') or [])] +
            [str(x) for x in (e.get('kw_en') or [])] +
            [e.get('desc') or '']))
        jetons = set(_SPLIT.split(texte)) - {''}
        out[k] = (texte, jetons)
        entrees[k] = e
        for j in jetons:
            if j not in VIDES and len(j) > 2 and not j.isdigit():
                voc[j] += 1
    return out, voc, entrees


def porte_le_mot(texte, jetons, mot):
    """Le mot est-il ÉCRIT là, en MOT ENTIER ?

    « château » ne contient pas « chat » : la leçon du 19/08 (« Ins » trouvé
    dans « Cousins&Cousines ») vaut ici aussi."""
    m = norm(mot)
    if _SPLIT.search(m):                   # mot composé : on cherche la suite
        return re.search(r'(?<![a-z0-9])' + re.escape(m) + r'(?![a-z0-9])',
                         texte) is not None
    return m in jetons


def mots_du_6e(requete):
    """Ce que la règle PURE retient d'une requête — même découpage que le
    serveur, puisque c'est le même module."""
    import recherche as _r
    return _r.mots_cherchables(requete) or [requete]


def interroger(mot, api=API, n=PLAFOND_PAGE):
    """Ce que le serveur VIVANT rend, ou `None` si la PORTE le refuse.

    Depuis le chantier 17, `/api/search` exige une session : un banc n'a pas
    de cookie et reçoit 401. Ce n'est pas une panne, c'est la porte — le banc
    le DIT et mesure ce qu'il peut (le côté ÉCRIT, qui suffit à chiffrer le
    trou). La comparaison vivante passe alors par Chrome."""
    url = f"{api}?q={urllib.parse.quote(mot)}&n={n}"
    # Le JETON DE BANC (12/12) : la porte rend 401 à qui n'a pas de session,
    # et un banc n'en a pas. Le serveur écrit un jeton de LECTURE locale au
    # démarrage ; on le lui montre. Absent → on repart sur 401, et le rapport
    # le dit au lieu de passer pour une panne.
    import comptes as _c
    requete = urllib.request.Request(url)
    jeton = _c.jeton_banc_du_disque(Path(__file__).resolve().parent)
    if jeton:
        requete.add_header(_c.ENTETE_BANC, jeton)
    try:
        with urllib.request.urlopen(requete, timeout=180) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return None
        raise SystemExit(f"/api/search a répondu {e.code} sur « {mot} ».")
    except Exception as e:                                    # noqa: BLE001
        raise SystemExit(
            f"Le serveur ne répond pas ({e}). Il détient SigLIP : sans lui "
            "la moitié vivante de ce banc ne mesure rien.")


def greffe_du_serveur(ecrit):
    """Les fonctions du 6ᵉ axe, PRISES DANS `server.py`, branchées sur un faux
    magasin rempli des entrées RÉELLES de la copie.

    Lire le source plutôt qu'importer : le serveur tire torch et insightface,
    un banc n'a pas à payer ça. Et c'est bien le code de PROD qu'on mesure —
    une copie de la règle mesurerait un cousin de l'axe, jamais l'axe."""
    import ast
    import threading
    import time as _time
    src = Path('server.py')
    arbre = ast.parse(src.read_text(encoding='utf-8'))
    noms = ('_texte_ecrit', '_mots_retirer', '_mots_ajouter',
            '_index_des_mots', '_cles_portant_les_mots')
    trouves = {n.name: n for n in arbre.body
               if isinstance(n, ast.FunctionDef) and n.name in noms}
    manquent = set(noms) - set(trouves)
    if manquent:
        raise SystemExit("Greffe introuvable dans server.py : %s — le 6ᵉ axe "
                         "a bougé, ce banc doit être relu." % sorted(manquent))

    class FauxStore:
        def __init__(self, data):
            self.data = data
            self._echo = None

    import recherche as _r
    ns = {'recherche': _r, 'threading': threading, 'time': _time,
          'STORE': FauxStore(ecrit),
          '_MOTS_INDEX': {'inv': None, 'txt': None, 'bati_a': 0.0,
                          'bati_s': 0.0},
          '_MOTS_LOCK': threading.Lock()}
    exec(compile(ast.Module([trouves[n] for n in noms], []), str(src), 'exec'),
         ns)
    return ns


def mesurer(base, mots, echantillon, graine, api=API, projet='.'):
    cx = ouvrir(base)
    ecrit, voc, entrees = _ecrit_par_cle(cx)
    cx.close()
    rnd = random.Random(graine)
    import time as _time
    t0 = _time.perf_counter()
    ns = greffe_du_serveur(entrees)
    axe = ns['_cles_portant_les_mots']
    axe(['chat'])                          # bâtit l'index une fois
    t_index = round(_time.perf_counter() - t0, 2)

    liste = list(mots or [])
    if echantillon:
        # Des mots RÉELS du fonds, ni trop rares (bruit) ni universels.
        candidats = [m for m, n in voc.items() if 3 <= n <= 400]
        liste += rnd.sample(sorted(candidats), min(echantillon, len(candidats)))

    rap = {'base': str(base), 'photos': len(ecrit),
           'vocabulaire': len(voc), 'mots': [], 'porte_fermee': False,
           'index_s': t_index}

    # Combien de ces mots un axe DÉTERMINISTE sait-il déjà atteindre ? Les
    # noms et les lieux viennent des mêmes autorités que le moteur ; les six
    # espèces viennent de `faits_vue`. Tout le reste part à SigLIP — c'est la
    # part du vocabulaire que la médiathèque écrit sans savoir la retrouver.
    connus = set()
    try:
        import faits_vue
        for mot in faits_vue.ESPECES_FORMES:
            connus |= {norm(f) for f in faits_vue.formes_de_l_espece(mot)} \
                if hasattr(faits_vue, 'formes_de_l_espece') \
                else {norm(x) for x in faits_vue.ESPECES_FORMES[mot]}
    except Exception:                                         # noqa: BLE001
        pass
    for src, nom_src in ((Path(projet) / 'lieux.txt', 'lieux'),):
        try:
            for l in src.read_text(encoding='utf-8').splitlines():
                l = l.split('#')[0].strip()
                for j in _SPLIT.split(norm(l)):
                    if j:
                        connus.add(j)
        except OSError:
            pass
    try:
        cx2 = ouvrir(base)
        for table in ('people', 'pets'):
            try:
                for _k, v in cx2.execute(f'SELECT k, v FROM "{table}"'):
                    e = json.loads(v)
                    for j in _SPLIT.split(norm(e.get('name') or '')):
                        if j:
                            connus.add(j)
            except Exception:                                 # noqa: BLE001
                pass
        cx2.close()
    except SystemExit:
        pass
    hors = {m: n for m, n in voc.items() if m not in connus}
    rap['hors_de_tout_axe'] = {
        'mots': len(hors),
        'part': len(hors) / max(1, len(voc)),
        'photos': len({k for k, (t, j) in ecrit.items() if j & set(hors)}),
        'les_plus_portes': Counter(hors).most_common(12),
    }
    for mot in liste:
        ecrites = {k for k, (t, j) in ecrit.items() if porte_le_mot(t, j, mot)}
        t1 = _time.perf_counter()
        par_l_axe = axe(mots_du_6e(mot))
        ms = round(1000 * (_time.perf_counter() - t1), 2)
        d = interroger(mot, api)
        if d is None:                      # porte fermée : côté ÉCRIT seul
            rap['porte_fermee'] = True
            rap['mots'].append({'mot': mot, 'ecrites': len(ecrites),
                                'par_l_axe': len(par_l_axe), 'axe_ms': ms,
                                'accord': len(par_l_axe & ecrites),
                                'rendus': None, 'trouvees': None,
                                'rappel': None, 'premiers_rangs': [],
                                'compris': {}, 'manquees': sorted(ecrites)[:3]})
            continue
        rendus = [x['key'] for x in (d.get('results') or [])]
        rang = {k: i + 1 for i, k in enumerate(rendus)}
        trouvees = ecrites & set(rang)
        premiers = sorted(rang[k] for k in trouvees)[:3]
        rap['mots'].append({
            'mot': mot,
            'ecrites': len(ecrites),
            'par_l_axe': len(par_l_axe), 'axe_ms': ms,
            'accord': len(par_l_axe & ecrites),
            'rendus': len(rendus),
            'trouvees': len(trouvees),
            'rappel': (len(trouvees) / len(ecrites)) if ecrites else None,
            'premiers_rangs': premiers,
            'compris': {'noms': d.get('noms') or [], 'lieux': d.get('lieux') or [],
                        'especes': d.get('especes') or [],
                        'reste': d.get('reste') or ''},
            'manquees': sorted(ecrites - set(rang))[:3],
        })
    return rap


def afficher(rap):
    L = []
    A = L.append
    A("=" * 78)
    A("  LA MÉDIATHÈQUE TROUVE-T-ELLE LES MOTS QU'ELLE A ÉCRITS ?")
    A("=" * 78)
    A(f"Base {rap['base']} — {rap['photos']} photos, "
      f"{rap['vocabulaire']} mots distincts écrits par le tagueur.")
    A("")
    A(f"Index du 6ᵉ axe bâti en {rap.get('index_s')} s sur ces photos.")
    A("")
    A("%-18s %8s %9s %8s %9s %8s" %
      ('mot', 'ÉCRIT', '6e AXE', 'ms', 'SigLIP', 'rappel'))
    A("-" * 78)
    avec, somme = 0, 0.0
    for m in rap['mots']:
        r = m['rappel']
        if m['ecrites'] and r is not None:
            avec += 1
            somme += r
        A("%-18s %8d %9d %8s %9s %8s" %
          (m['mot'][:18], m['ecrites'], m.get('par_l_axe', -1),
           m.get('axe_ms', '-'),
           '(porte)' if m['trouvees'] is None else m['trouvees'],
           ('%.0f %%' % (100 * r)) if r is not None else '-'))
        if m.get('accord') is not None and m['accord'] != m['ecrites']:
            A("    ÉCART : l'axe et le banc ne voient pas les mêmes photos "
              "(%d en commun sur %d écrites) — l'un des deux a tort."
              % (m['accord'], m['ecrites']))
        c = m.get('compris') or {}
        if c.get('noms') or c.get('lieux') or c.get('especes'):
            A("    (le mot a été pris par un AUTRE axe : %s — ce rappel n'est "
              "pas celui de SigLIP)" % ({k: v for k, v in c.items()
                                        if v and k != 'reste'},))
    A("-" * 78)
    if avec:
        A("Rappel MOYEN sur les %d mots réellement écrits : **%.1f %%**"
          % (avec, 100 * somme / avec))
    h = rap.get('hors_de_tout_axe') or {}
    if h:
        A("")
        A("-- LE VOCABULAIRE QU'AUCUN AXE DÉTERMINISTE N'ATTEINT -------------")
        A(f"  {h['mots']} mots sur {rap['vocabulaire']} ({100*h['part']:.1f} %) "
          "ne sont ni un nom, ni un lieu, ni une des six espèces.")
        A(f"  Ils sont écrits sur **{h['photos']}** photos — tout cela part à "
          "SigLIP, qui compare aux PIXELS, jamais au texte écrit.")
        A("  les plus portés : " +
          ", ".join(f"{m} ({n})" for m, n in h['les_plus_portes'][:10]))
    if rap.get('porte_fermee'):
        A("")
        A("-- LA PORTE ------------------------------------------------------")
        A("  `/api/search` a répondu 401 : un banc n'a pas de session (chantier")
        A("  17). Le côté ÉCRIT est mesuré ; la comparaison VIVANTE passe par")
        A("  Chrome. Ce n'est pas une panne du serveur.")
    A("")
    A("-- CE QUE LA RECHERCHE NE REND PAS, ALORS QUE C'EST ÉCRIT ----------")
    for m in rap['mots']:
        if m['manquees']:
            A(f"  {m['mot']} :")
            for k in m['manquees']:
                A("      %s" % k[-70:])
    A("=" * 78)
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('--base', required=True, help="COPIE de photos.db")
    ap.add_argument('--mots', nargs='+', default=None)
    ap.add_argument('--echantillon', type=int, default=0,
                    help="mots TIRÉS du vocabulaire réel, en plus")
    ap.add_argument('--graine', type=int, default=20261212)
    ap.add_argument('--api', default=API)
    ap.add_argument('--projet', default='.')
    ap.add_argument('--json', dest='sortie_json')
    a = ap.parse_args(argv)
    rap = mesurer(a.base, a.mots or MOTS_DEFAUT, a.echantillon, a.graine,
                  a.api, a.projet)
    print(afficher(rap))
    if a.sortie_json:
        Path(a.sortie_json).write_text(
            json.dumps(rap, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"\nJSON : {a.sortie_json}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
