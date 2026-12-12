#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du 6e axe -- l'index des MOTS ECRITS, SUR LE CODE DE PROD.

Pourquoi ce fichier
-------------------
Le 12/12, Mike cherche <<chauve-souris>> et n'obtient rien, alors que 15
photos portent le mot -- dont celle des Seychelles dont la description dit
<<Une chauve-souris suspendue dans une cage>>. Les cinq axes deterministes
lisent un nom, un lieu, une espece, une periode ; tout le reste partait a
SigLIP, qui compare aux PIXELS. Mesure du jour : le tagueur a ecrit 16 479
mots distincts, dont 15 869 (96,3 %) hors de tout axe, sur 40 332 photos.

Ce qui est protege ici
----------------------
1. **Le MOT ENTIER, et la SUITE exacte.** <<chateau>> ne contient pas
   <<chat>> ; <<chauve-souris>> n'est pas satisfait par un homme chauve a
   cote d'une souris. L'index inverse reduit sur les jetons simples -- c'est
   justement la ou un ET naif se trompe -- donc la verification de la suite
   est la seule chose qui tient.
2. **`kw_en` compte autant que `kw_fr`.** Le tagueur ecrit <<bat>> la ou le
   francais dit <<chauve-souris>> : oublier l'anglais RETIRERAIT des photos
   trouvables, et un retrait doit venir d'un humain.
3. **L'ECHO tient l'index a jour.** Le batir coute 4,5 s : le refaire a
   chaque photo taguee serait absurde, et un simple delai le rendrait MENTEUR
   (<<15 photos portent le mot>> alors qu'une seizieme vient d'etre taguee).
   Une photo taguee, re-taguee ou retiree doit se voir au coup d'apres.
4. **Une cle sortie de l'index ne survit pas** dans un resultat.

Comme les autres tests de greffe, ce module lit `server.py` sans l'importer :
le serveur tire torch et insightface, un test n'a pas a payer ca.
"""

import ast
import threading
import time
import unittest
from pathlib import Path

import recherche

SERVER = Path(__file__).resolve().parent / "server.py"
ARBRE = ast.parse(SERVER.read_text(encoding="utf-8"))

GREFFE = ('_texte_ecrit', '_mots_retirer', '_mots_ajouter',
          '_index_des_mots', '_cles_portant_les_mots')


def _noeuds(noms):
    trouves = {}
    for n in ARBRE.body:
        if isinstance(n, ast.FunctionDef) and n.name in noms:
            trouves[n.name] = n
    manquent = set(noms) - set(trouves)
    if manquent:
        raise AssertionError(
            "introuvables dans server.py : %s -- la greffe du 6e axe a bouge, "
            "ce test doit etre relu." % sorted(manquent))
    return [trouves[n] for n in noms]


class FauxStore:
    """Juste ce que l'index touche : `data` et l'ECHO des cles touchees."""

    def __init__(self, data):
        self.data = dict(data)
        self._echo = None          # pose par la batie, comme en prod

    def ecrire(self, cle, entree):
        self.data[cle] = entree
        if self._echo is not None:
            self._echo.add(cle)

    def retirer(self, cle):
        self.data.pop(cle, None)
        if self._echo is not None:
            self._echo.add(cle)


def espace(data):
    ns = {'recherche': recherche, 'threading': threading, 'time': time,
          'STORE': FauxStore(data),
          '_MOTS_INDEX': {'inv': None, 'txt': None, 'bati_a': 0.0,
                          'bati_s': 0.0},
          '_MOTS_LOCK': threading.Lock()}
    exec(compile(ast.Module(list(_noeuds(GREFFE)), []), str(SERVER), 'exec'), ns)
    return ns


CHAUVE = r"\\NAS\Photos\2025 Seychelles\20250420_bat-suspendu.jpg"
CHATEAU = r"\\NAS\Photos\2011 Loire\chateau.jpg"
PIEGE = r"\\NAS\Photos\2012\piege.jpg"
CHAT = r"\\NAS\Photos\2019\chat-canape.jpg"
MORTE = r"\\NAS\Photos\2001\illisible.jpg"

FONDS = {
    CHAUVE: {'kw_fr': ['chauve-souris', 'palmier'], 'kw_en': ['bat'],
             'desc': "Une chauve-souris suspendue dans une cage."},
    CHATEAU: {'kw_fr': ['chateau', 'pierre'], 'kw_en': [],
              'desc': "Un chateau de la Loire au soleil."},
    PIEGE: {'kw_fr': ['homme chauve', 'souris'], 'kw_en': [],
            'desc': "Un homme chauve tient une souris d'ordinateur."},
    CHAT: {'kw_fr': ['chat', 'canape'], 'kw_en': ['cat'],
           'desc': "Un chat endormi sur le canape."},
    MORTE: {'failed': True, 'kw_fr': ['chauve-souris'], 'desc': 'illisible'},
}


class LeMotEntier(unittest.TestCase):

    def setUp(self):
        self.ns = espace(FONDS)

    def cherche(self, *mots):
        return self.ns['_cles_portant_les_mots'](list(mots))

    def test_le_mot_ecrit_est_TROUVE(self):
        self.assertEqual(self.cherche('chauve-souris'), {CHAUVE})

    def test_chateau_n_est_pas_un_chat(self):
        self.assertEqual(self.cherche('chat'), {CHAT})

    def test_la_SUITE_exacte_ecarte_le_piege(self):
        """L'index reduit sur <<chauve>> ET <<souris>> : les deux photos
        sortent. Seule la verification de la suite ecarte l'homme chauve."""
        self.assertNotIn(PIEGE, self.cherche('chauve-souris'))

    def test_kw_en_compte(self):
        self.assertEqual(self.cherche('bat'), {CHAUVE})

    def test_ET_sur_plusieurs_mots(self):
        self.assertEqual(self.cherche('chat', 'canape'), {CHAT})
        self.assertEqual(self.cherche('chat', 'palmier'), set())

    def test_une_photo_illisible_ne_sort_jamais(self):
        self.assertNotIn(MORTE, self.cherche('chauve-souris'))

    def test_mot_absent_rend_vide_sans_exploser(self):
        self.assertEqual(self.cherche('licorne'), set())

    def test_aucun_mot_rend_vide(self):
        self.assertEqual(self.ns['_cles_portant_les_mots']([]), set())


class LEcho(unittest.TestCase):
    """L'index coute 4,5 s a batir : il se MET A JOUR, il ne se refait pas."""

    def setUp(self):
        self.ns = espace(FONDS)
        self.store = self.ns['STORE']
        self.ns['_cles_portant_les_mots'](['chat'])      # batit l'index

    def cherche(self, *mots):
        return self.ns['_cles_portant_les_mots'](list(mots))

    def test_une_photo_taguee_a_l_instant_est_trouvable(self):
        neuve = r"\\NAS\Photos\2026\neuve.jpg"
        self.store.ecrire(neuve, {'kw_fr': ['chauve-souris'], 'desc': ''})
        self.assertIn(neuve, self.cherche('chauve-souris'))

    def test_une_photo_RE_taguee_perd_ses_anciens_mots(self):
        self.store.ecrire(CHAT, {'kw_fr': ['chien'], 'kw_en': [],
                                 'desc': "Un chien sur le canape."})
        self.assertEqual(self.cherche('chat'), set())
        self.assertEqual(self.cherche('chien'), {CHAT})

    def test_une_photo_retiree_ne_sort_plus(self):
        self.store.retirer(CHAUVE)
        self.assertEqual(self.cherche('chauve-souris'), set())

    def test_l_echo_est_ECHANGE_pas_vide(self):
        """Un worker qui ecrit PENDANT le drainage depose sa cle dans l'echo
        NEUF ; la vider apres lecture perdrait exactement ces cles-la."""
        avant = self.store._echo
        self.store.ecrire(PIEGE, {'kw_fr': ['souris'], 'desc': ''})
        self.cherche('souris')
        self.assertIsNot(self.store._echo, avant)
        self.assertEqual(self.store._echo, set())

    def test_restreindre_coupe_le_resultat(self):
        self.assertEqual(
            self.ns['_cles_portant_les_mots'](['chauve-souris'], {CHAT}),
            set())


class LeTexteLu(unittest.TestCase):

    def setUp(self):
        self.ns = espace(FONDS)

    def test_une_entree_illisible_n_a_pas_de_texte(self):
        self.assertIsNone(self.ns['_texte_ecrit']({'failed': True}))
        self.assertIsNone(self.ns['_texte_ecrit']('pas un dict'))

    def test_le_texte_porte_les_trois_sources(self):
        t = self.ns['_texte_ecrit'](FONDS[CHAUVE])
        for attendu in ('chauve-souris', 'bat', 'cage'):
            self.assertIn(attendu, t)

    def test_le_texte_est_normalise(self):
        t = self.ns['_texte_ecrit']({'kw_fr': ['ÉTÉ'], 'desc': 'Forêt'})
        self.assertIn('ete', t)
        self.assertIn('foret', t)


if __name__ == '__main__':
    unittest.main(verbosity=2)
