#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mesure — le tagueur se contredit-il, et sur combien de photos ?
──────────────────────────────────────────────────────────────────────────────

LA QUESTION

Le 12/12, le 6ᵉ axe a rendu VISIBLE ce que le tagueur écrit — et du même coup
ce qu'il écrit de travers. Les 15 photos de « chauve-souris » tiennent **9
fois le même mur**, appelé chauve-souris 4 fois, oiseau 3 fois, chouette 2
fois, dans la même journée et le même dossier. Un sujet ne change pas
d'espèce entre deux déclenchements : c'est une INCOHÉRENCE, et une
incohérence se calcule — là où une erreur demanderait un œil humain.

Ce banc applique la règle de `coherence_tags` au fonds entier et répond à
trois questions, dans cet ordre :

  1. **Combien de scènes se contredisent ?** (une scène = un dossier, un jour)
  2. **Sur combien de photos ?** — c'est le coût réel du défaut.
  3. **Combien l'arbitre sait-il trancher SEUL ?** Il n'a le droit de
     conclure qu'avec DEUX raisons concordantes : la majorité de la scène et
     un second regard (YOLO) qui ne la contredit pas. Tout le reste part chez
     l'humain, et c'est voulu — un correcteur automatique de tags a déjà été
     rejeté le 08/08 (18 % de faux rejets).

CE QUE CE CHIFFRE N'EST PAS

Un PLAFOND. La liste des familles d'espèces est courte et sûre ; ce qu'elle
ne couvre pas ne produit aucune alerte. Le nombre rendu est donc un
**plancher** : il y a au moins tant d'incohérences.

CE QU'IL NE FAIT PAS

Aucune écriture, aucun NAS, aucun modèle. Lecture seule sur une COPIE
(`mesure_copie_base.py` la fabrique). Il PROPOSE : le fichier de sortie se lit
à l'œil avant qu'une seule photo ne soit touchée.

USAGE
    python mesure_incoherence_tagueur.py --base copie.db
    python mesure_incoherence_tagueur.py --base copie.db --exemples 10
    python mesure_incoherence_tagueur.py --base copie.db --json propositions.json
"""

import argparse
import json
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

import coherence_tags as ct
import faits_vue


def ouvrir(base):
    p = Path(base)
    if p.name.lower() == 'photos.db':
        raise SystemExit("REFUS : ne jamais mesurer sur photos.db. "
                         "Fabriquer une copie (mesure_copie_base.py).")
    if not p.exists():
        raise SystemExit(f"Base introuvable : {p}")
    return sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True)


def _jour_de(cle, entree):
    """L'epoch qui DATE la photo, dans l'ordre du projet : EXIF crédible, puis
    la date lue dans le NOM.

    **Pourquoi les deux** (12/12). La première version ne lisait que `taken` :
    les 17 photos du mur de Sissi — le cas qui a FAIT naître ce banc — n'ont
    pas d'EXIF, leur date vit dans leur nom (`20260510_…`). Elles ne formaient
    donc aucune scène, et le banc ne pouvait pas trouver ce qu'il avait été
    écrit pour trouver. L'année du DOSSIER, elle, reste exclue : elle ne donne
    pas de JOUR, et une scène sans jour n'est pas une scène."""
    t = faits_vue.taken_credible(cle, entree)
    if t:
        return t
    fn = faits_vue.epoch_du_nom(cle)
    return fn if (fn and faits_vue.date_credible(cle, fn)) else None


def lire_vecteurs(base, cles):
    """`{clé: vecteur}` pour les clés demandées — les vecteurs SigLIP déjà en
    base, décodés tels que `vectors.py` les a écrits (float16 en BLOB).

    Ce sont eux qui disent le SUJET. Sans eux, le banc retombe sur le
    calendrier, qui s'est trompé 47 fois sur « chat / chien ».
    """
    import base64
    import numpy as np
    cx = ouvrir(base)
    out = {}
    try:
        try:
            cur = cx.execute("SELECT k, v FROM vectors WHERE kind='photo'")
        except sqlite3.Error:
            return out
        for k, v in cur:
            if k not in cles:
                continue
            try:
                brut = v if isinstance(v, (bytes, bytearray)) \
                    else base64.b64decode(v)
                out[k] = np.frombuffer(brut, dtype=np.float16).astype(
                    np.float32)
            except Exception:                                 # noqa: BLE001
                continue
    finally:
        cx.close()
    return out


def lire(base):
    """`([(clé, epoch, entrée)], {clé: {labels YOLO}})`.

    La date passe par `faits_vue.taken_credible` — la règle de DATE du projet,
    celle qui écarte la date de SCAN. Un banc qui daterait autrement
    grouperait d'autres scènes que le serveur."""
    cx = ouvrir(base)
    photos, yolo = [], {}
    try:
        for k, v in cx.execute('SELECT k, v FROM animals'):
            try:
                d = json.loads(v)
            except ValueError:
                continue
            sp = {a.get('species') for a in (d.get('animals') or [])
                  if isinstance(a, dict) and a.get('species')}
            if sp:
                yolo[k] = sp
        for k, v in cx.execute('SELECT k, v FROM tags'):
            try:
                e = json.loads(v)
            except ValueError:
                continue
            if not isinstance(e, dict) or e.get('failed'):
                continue
            photos.append((k, _jour_de(k, e), e))
    finally:
        cx.close()
    return photos, yolo


def mesurer(base, exemples=6, seuil=ct.SEUIL_MEME_SUJET):
    t0 = time.perf_counter()
    photos, yolo = lire(base)
    t_lecture = round(time.perf_counter() - t0, 1)
    scenes = ct.grouper_en_scenes(photos)
    cles = {c for m in scenes.values() for c, _e in m}
    t_v = time.perf_counter()
    vecteurs = lire_vecteurs(base, cles) if seuil else {}
    t_vecteurs = round(time.perf_counter() - t_v, 1)
    t1 = time.perf_counter()
    inc = ct.incoherences(photos, yolo, vecteurs or None, seuil)
    # Le calendrier SEUL, pour dire ce que les pixels ont retiré.
    inc_calendrier = ct.incoherences(photos, yolo)

    tranchees = [(s, r) for s, r in inc if r['verdict']]
    rendues = [(s, r) for s, r in inc if not r['verdict']]
    photos_touchees = sum(r['photos'] for _s, r in inc)
    divergentes = sum(len(r['divergentes']) for _s, r in inc)
    paires = Counter()
    for _s, r in inc:
        noms = tuple(sorted(r['especes']))
        paires[noms] += 1

    rap = {
        'base': str(base), 'photos_lues': len(photos),
        'photos_datees_et_nommees': sum(len(m) for m in scenes.values()),
        'scenes': len(scenes),
        'scenes_incoherentes': len(inc),
        'photos_dans_ces_scenes': photos_touchees,
        'photos_divergentes': divergentes,
        'tranchees_par_l_arbitre': len(tranchees),
        'rendues_a_l_humain': len(rendues),
        'familles': len(ct.FAMILLES),
        'lecture_s': t_lecture, 'vecteurs_s': t_vecteurs,
        'vecteurs_lus': len(vecteurs), 'seuil': seuil,
        'scenes_incoherentes_calendrier': len(inc_calendrier),
        'regle_s': round(time.perf_counter() - t1, 1),
        'paires': [[list(k), n] for k, n in paires.most_common(12)],
        'exemples': [],
        'propositions': [],
    }
    for scene, r in inc[:exemples]:
        rap['exemples'].append({
            'dossier': scene[0], 'jour': scene[1], 'photos': r['photos'],
            'especes': r['especes'], 'verdict': r['verdict'],
            'raisons': r['raisons'],
            'divergentes': [c[-60:] for c in r['divergentes'][:4]]})
    for scene, r in tranchees:
        rap['propositions'].append({
            'dossier': scene[0], 'jour': scene[1], 'garder': r['verdict'],
            'photos_a_corriger': r['divergentes'], 'raisons': r['raisons']})
    return rap


def afficher(rap):
    L = []
    A = L.append
    A("=" * 78)
    A("  LE TAGUEUR SE CONTREDIT-IL ? (une scene = un dossier, un jour)")
    A("=" * 78)
    A(f"Base {rap['base']} — {rap['photos_lues']} photos lues en "
      f"{rap['lecture_s']} s ; regle appliquee en {rap['regle_s']} s.")
    A(f"{rap['photos_datees_et_nommees']} photos sont DATEES et nomment une "
      f"espece ; elles forment {rap['scenes']} scenes.")
    A(f"{rap['vecteurs_lus']} vecteurs SigLIP lus en {rap['vecteurs_s']} s — "
      f"ce sont EUX qui disent le sujet (seuil {rap['seuil']}).")
    A("")
    A("-- CE QUE LA REGLE TROUVE -------------------------------------------")
    A(f"  groupes DU MEME SUJET qui se contredisent : "
      f"{rap['scenes_incoherentes']}")
    A(f"  (le calendrier seul en annoncait {rap['scenes_incoherentes_calendrier']}"
      " — les pixels en ont retire "
      f"{rap['scenes_incoherentes_calendrier'] - rap['scenes_incoherentes']})")
    A(f"  photos dans ces scenes          : {rap['photos_dans_ces_scenes']}")
    A(f"  photos qui divergent du reste   : {rap['photos_divergentes']}")
    A(f"  tranchees par l'arbitre (2 raisons) : "
      f"{rap['tranchees_par_l_arbitre']}")
    A(f"  rendues a l'humain              : {rap['rendues_a_l_humain']}")
    A("")
    A(f"  (plancher : {rap['familles']} familles d'especes seulement. Ce qui "
      "n'y est pas ne declenche rien.)")
    A("")
    A("-- LES CONFUSIONS LES PLUS FREQUENTES -------------------------------")
    for noms, n in rap['paires']:
        A("  %-44s %4d scene(s)" % (' / '.join(noms), n))
    A("")
    A("-- A REGARDER, PAS A CROIRE -----------------------------------------")
    for e in rap['exemples']:
        A(f"  {e['jour']}  {e['dossier'][-56:]}")
        A(f"      {e['photos']} photos — {e['especes']}")
        A(f"      verdict : {e['verdict'] or 'AUCUN (rendu a l humain)'}")
        for r in e['raisons']:
            A(f"        - {r}")
    A("=" * 78)
    A("Rien n'a ete ecrit. Les propositions tranchees sont dans le JSON.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('--base', required=True, help="COPIE de photos.db")
    ap.add_argument('--exemples', type=int, default=6)
    ap.add_argument('--seuil', type=float, default=ct.SEUIL_MEME_SUJET,
                    help="cosinus du MEME SUJET ; 0 pour le calendrier seul")
    ap.add_argument('--json', dest='sortie_json')
    a = ap.parse_args(argv)
    rap = mesurer(a.base, a.exemples, a.seuil)
    print(afficher(rap))
    if a.sortie_json:
        Path(a.sortie_json).write_text(
            json.dumps(rap, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"\nJSON : {a.sortie_json}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
