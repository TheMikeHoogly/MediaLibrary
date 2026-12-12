#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La correction de coherence dans server.py -- lue sur l'ARBRE, pas sur le
texte (un banc qui lit le texte mesure une orthographe).

Ce qu'on protege (choix de Mike, 13/12) :
1. la route d'ecriture est reservee a l'admin ;
2. la DESCRIPTION n'est jamais reecrite -- seuls kw_fr, kw_en, a_redecrire ;
3. le fichier suit l'index par la file XMP durable, dans les deux sens ;
4. le geste est journalise et l'annulation refuse d'ecraser une fiche
   modifiee depuis.
"""

import ast
import unittest
from pathlib import Path

SRC = (Path(__file__).resolve().parent / 'server.py').read_text(encoding='utf-8')
ARBRE = ast.parse(SRC)


def fonction(nom):
    for n in ast.walk(ARBRE):
        if isinstance(n, ast.FunctionDef) and n.name == nom:
            corps = n.body
            if (corps and isinstance(corps[0], ast.Expr)
                    and isinstance(getattr(corps[0], 'value', None), ast.Constant)):
                corps = corps[1:]          # la docstring a le droit de tout dire
            return n, corps
    raise AssertionError(f"{nom} introuvable dans server.py")


def appels(corps):
    out = set()
    for st in corps:
        for n in ast.walk(st):
            if isinstance(n, ast.Call):
                f = n.func
                out.add(f.attr if isinstance(f, ast.Attribute)
                        else getattr(f, 'id', ''))
    return out


def cles_ecrites(corps, var='e'):
    """Les cles affectees ou supprimees sur `var[...]`."""
    out = set()
    for st in corps:
        for n in ast.walk(st):
            cibles = []
            if isinstance(n, ast.Assign):
                cibles = n.targets
            elif isinstance(n, ast.Delete):
                cibles = n.targets
            for t in cibles:
                if (isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name)
                        and t.value.id == var):
                    s = t.slice
                    out.add(s.value if isinstance(s, ast.Constant) else '<var>')
    return out


class LaRoute(unittest.TestCase):

    def test_ecrire_est_reserve_a_l_admin(self):
        _n, corps = fonction('_do_coherence_post')
        self.assertIn('_exige_admin', appels(corps))
        premier = corps[0]
        self.assertIsInstance(premier, ast.If,
                              "le controle d'admin vient AVANT tout geste")
        self.assertIn('_exige_admin', appels([premier]))

    def test_les_routes_sont_branchees(self):
        self.assertIn("'/api/coherence/'", SRC)
        self.assertIn("ui_page('coherence')", SRC)
        self.assertTrue((Path(__file__).resolve().parent / 'ui' / 'pages'
                         / 'coherence.html').is_file())


class LaCorrection(unittest.TestCase):

    def test_la_description_n_est_jamais_reecrite(self):
        _n, corps = fonction('appliquer_coherence')
        self.assertEqual(cles_ecrites(corps), {'kw_fr', 'kw_en', 'a_redecrire'})

    def test_le_fichier_suit_l_index(self):
        _n, corps = fonction('appliquer_coherence')
        a = appels(corps)
        self.assertIn('_enqueue_person_write', a)
        self.assertIn('flush', a)
        self.assertIn('write_text', a, "le geste est journalise")

    def test_l_annulation_rend_aussi_le_fichier(self):
        _n, corps = fonction('annuler_coherence')
        self.assertIn('_enqueue_person_write', appels(corps))
        self.assertNotIn('desc', cles_ecrites(corps))


if __name__ == '__main__':
    unittest.main(verbosity=2)
