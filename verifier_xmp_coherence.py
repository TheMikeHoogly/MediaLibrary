#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vérification — les corrections de COHÉRENCE ont-elles atteint les fichiers ?
──────────────────────────────────────────────────────────────────────────────

`/coherence` (13/12) corrige les mots-clés d'une photo dans l'index, puis
confie le FICHIER à la file d'écriture XMP. L'index se relit en HTTP ; le
fichier, lui, ne se croit pas sur parole. Ce banc relit chaque journal de
`_corbeille_coherence/` (les annulés compris, pour vérifier aussi le retour)
et demande au fichier ce qu'il porte :

  * correction vivante : chaque mot de `xmp_add` présent, chaque mot de
    `xmp_del` absent ;
  * correction annulée (`.jsonl.annule`) : l'inverse.

Lecture seule (famille `verifier_`). Un fichier absent ou illisible est
compté à part, jamais rangé avec les écarts. Réutilise la lecture ExifTool de
`verifier_xmp_personnes` (même gestion des chemins accentués).
"""

import argparse
import json
import sys
from pathlib import Path

import verifier_xmp_personnes as vxp

RACINE = Path(__file__).resolve().parent


def journaux(dossier):
    """Le DERNIER geste par photo. 15/12 : la reprise des accords réécrit des
    photos déjà corrigées le 13/12 — juger chaque journal isolément accusait
    l'ancien geste de ne plus être dans le fichier, alors qu'il avait été
    remplacé par le suivant. L'ordre des journaux est celui de leur nom
    (horodaté) ; les annulés comptent, à leur place."""
    d = Path(dossier)
    par_cle = {}
    for jp in sorted(d.glob('coherence_*.jsonl*'),
                     key=lambda p: p.name.split('.')[0]):
        annule = jp.name.endswith('.annule')
        for ligne in jp.read_text(encoding='utf-8').splitlines():
            try:
                op = json.loads(ligne)
            except ValueError:
                continue
            if 'k' in op:
                par_cle[op['k']] = (jp.name, annule, op)
    return list(par_cle.values())


def juger(ops, tags_par_chemin, uploads):
    res = {'conformes': [], 'ecarts': [], 'illisibles': []}
    for nom_j, annule, op in ops:
        ch = vxp.chemin_de_cle(op['k'], uploads)
        tags = tags_par_chemin.get(vxp._normalise(ch))
        if tags is None:
            res['illisibles'].append((nom_j, op['k']))
            continue
        bas = {t.lower() for t in tags}
        doit = op['xmp_del'] if annule else op['xmp_add']
        nedoitpas = op['xmp_add'] if annule else op['xmp_del']
        manque = [t for t in doit if t.lower() not in bas]
        reste = [t for t in nedoitpas if t.lower() in bas]
        (res['ecarts'] if (manque or reste) else res['conformes']).append(
            (nom_j, op['k'], manque, reste, annule))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('--dossier', default=str(RACINE / '_corbeille_coherence'))
    ap.add_argument('--inverse', action='store_true',
                    help="CONTRE-EPREUVE : juge comme si chaque correction "
                         "avait ete annulee. Un banc sain trouve alors un "
                         "ecart par photo ; s'il n'en trouve pas, il ne voit "
                         "rien.")
    a = ap.parse_args(argv)
    ops = journaux(a.dossier)
    if a.inverse:
        ops = [(j, not an, op) for j, an, op in ops]
        print("CONTRE-EPREUVE : attentes inversees.")
    print(f"{len(ops)} photo(s) dans {a.dossier}")
    if not ops:
        print("Rien a verifier : aucune correction journalisee.")
        return 0
    uploads = vxp.dossier_uploads()
    exe = vxp.exiftool_exe()
    if not exe:
        print("ExifTool introuvable : rien n'a ete lu, AUCUN verdict.")
        return 2
    chemins = sorted({vxp.chemin_de_cle(op['k'], uploads) for _j, _a, op in ops})
    tags = vxp.lire_tags(chemins, exe)
    r = juger(ops, tags, uploads)
    print(f"conformes : {len(r['conformes'])}   ecarts : {len(r['ecarts'])}   "
          f"illisibles : {len(r['illisibles'])}")
    for j, k, manque, reste, annule in r['conformes']:
        print(f"  OK  {'(annulee) ' if annule else ''}{k[-70:]}")
    for j, k, manque, reste, annule in r['ecarts']:
        print(f"  ECART {'(annulee) ' if annule else ''}{k[-60:]}  "
              f"manque={manque} reste={reste}  [{j}]")
    for j, k in r['illisibles']:
        print(f"  ILLISIBLE {k[-70:]}  [{j}]")
    return 1 if r['ecarts'] else 0


if __name__ == '__main__':
    sys.exit(main())
