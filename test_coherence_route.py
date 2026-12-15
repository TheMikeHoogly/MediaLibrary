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
        premier = corps[1]
        self.assertIsInstance(premier, ast.If,
                              "le controle d'admin vient juste apres la lecture du corps, "
                              "AVANT tout geste")
        self.assertIn('_exige_admin', appels([premier]))

    def test_le_corps_est_lu_avant_tout_refus(self):
        """13/12 : un corps non lu reste dans la connexion et corrompt la
        requete suivante (`{}GET` -> 501). Lu en tete, une seule fois."""
        _n, corps = fonction('_do_coherence_post')
        lectures = [n for st in corps for n in ast.walk(st)
                    if isinstance(n, ast.Call)
                    and getattr(n.func, 'attr', '') == '_read_json_body']
        self.assertEqual(len(lectures), 1)
        self.assertIn('_read_json_body', appels([corps[0]]),
                      "lu AVANT le controle d'admin")

    def test_les_routes_sont_branchees(self):
        self.assertIn("'/api/coherence/'", SRC)
        self.assertIn("ui_page('coherence')", SRC)
        self.assertTrue((Path(__file__).resolve().parent / 'ui' / 'pages'
                         / 'coherence.html').is_file())


class LaCorrection(unittest.TestCase):

    def test_la_description_n_est_jamais_reecrite(self):
        _n, corps = fonction('_ecrire_coherence')
        ecrites = cles_ecrites(corps)
        self.assertNotIn('desc', ecrites)
        self.assertEqual(ecrites - {'a_redecrire'},
                         {'kw_fr', 'kw_en', 'verdict_espece'})

    def test_le_fichier_suit_l_index(self):
        _n, corps = fonction('_ecrire_coherence')
        a = appels(corps)
        self.assertIn('_enqueue_person_write', a)
        self.assertIn('flush', a)
        self.assertIn('write_text', a, "le geste est journalise")

    def test_une_seule_ecriture_pour_tous_les_gestes(self):
        """Correction, meme sujet, accords : tous passent par
        `_ecrire_coherence` -- deux ecritures de la meme regle divergent."""
        for f in ('appliquer_coherence', 'accords_a_reprendre'):
            _n, corps = fonction(f)
            self.assertIn('_ecrire_coherence', appels(corps), f)
            self.assertEqual(cles_ecrites(corps), set(), f)
            self.assertNotIn('_enqueue_person_write', appels(corps), f)

    def test_l_annulation_rend_aussi_le_fichier(self):
        _n, corps = fonction('annuler_coherence')
        self.assertIn('_enqueue_person_write', appels(corps))
        self.assertNotIn('desc', cles_ecrites(corps))


class LeVerdictSurvit(unittest.TestCase):
    """Revue du 13/12 : une correction que le re-tagging efface n'est pas
    une decision. Le tagueur RE-APPLIQUE le verdict et le garde ; la
    recherche ignore les mots retires."""

    def fonction_qui_contient(self, morceau):
        """La fonction qui appelle `parse_tags` ET `morceau` -- trouvee par
        l'ARBRE (les appels), pas par le texte."""
        for n in ast.walk(ARBRE):
            if isinstance(n, ast.FunctionDef):
                a = appels(n.body)
                if 'parse_tags' in a and morceau in a:
                    return n
        raise AssertionError("le tagueur n'appelle pas " + morceau)

    def test_le_tagueur_reapplique_avant_d_ecrire_le_fichier(self):
        f = self.fonction_qui_contient('reappliquer')
        lignes = {}
        for n in ast.walk(f):
            if isinstance(n, ast.Call):
                nom = (n.func.attr if isinstance(n.func, ast.Attribute)
                       else getattr(n.func, 'id', ''))
                lignes.setdefault(nom, n.lineno)
        self.assertIn('reappliquer', lignes)
        self.assertLess(lignes['reappliquer'], lignes['write_metadata'],
                        "le fichier doit recevoir la sortie CORRIGEE")

    def test_le_tagueur_garde_le_verdict_dans_la_fiche(self):
        f = self.fonction_qui_contient('reappliquer')
        src = ast.get_source_segment(SRC, f)
        self.assertIn('entry["verdict_espece"] = verdict', src)

    def test_la_recherche_efface_les_mots_retires(self):
        _n, corps = fonction('_texte_ecrit')
        a = appels(corps)
        self.assertIn('effacer_mots', a)
        self.assertIn('mots_retires', a)


class LeSujetEtLeJuste(unittest.TestCase):

    def test_les_routes_du_sujet_et_du_juste(self):
        _n, corps = fonction('_do_coherence_post')
        a = appels(corps)
        self.assertIn('voisins_du_verdict', a)
        self.assertIn('laisser_groupe', a)

    def test_les_voisins_n_ecrivent_rien(self):
        _n, corps = fonction('voisins_du_verdict')
        a = appels(corps)
        for interdit in ('_enqueue_person_write', 'flush', 'save'):
            self.assertNotIn(interdit, a, "proposer n'est pas corriger")
        # `STORE.set(...)` ecrit ; `set(...)` fabrique un ensemble. Seule la
        # premiere forme est interdite -- le banc les confondait (13/12).
        ecrit = [n for st in corps for n in ast.walk(st)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == 'set']
        self.assertEqual(ecrit, [], "proposer n'est pas corriger")
        self.assertEqual(cles_ecrites(corps), set())

    def test_le_nom_humain_juge_avant_yolo(self):
        """13/12 : YOLO appelait << dog >> les chats nommes. Le calcul des
        groupes prend le nom humain pour second regard, et montre les photos
        seules dont le tagueur contredit le nom."""
        _n, corps = fonction('coherence_groupes')
        a = appels(corps)
        self.assertIn('regard_humain', a)
        self.assertIn('contre_nom', a)

    def test_l_espece_confirmee_prime_sur_yolo(self):
        """15/12 : l'espece d'une fiche etait la majorite YOLO au premier
        nommage (Pins, lapin en peluche, << dog >>). Celle que Mike confirme
        prime, et le calcul passe par elle."""
        _n, corps = fonction('coherence_groupes')
        self.assertIn('_espece_de_fiche', appels(corps))
        _n, corps = fonction('_espece_de_fiche')
        src = ast.unparse(corps[0]) if hasattr(ast, 'unparse') else ''
        self.assertIn('espece_humaine', ''.join(ast.unparse(c) for c in corps))

    def test_confirmer_n_ecrit_que_l_espece_humaine(self):
        _n, corps = fonction('confirmer_espece_fiche')
        self.assertEqual(cles_ecrites(corps, 'f'),
                         {'espece_humaine', 'espece_humaine_par',
                          'espece_humaine_quand'},
                         "l'espece supposee par YOLO (`species`) n'est pas touchee")

    def test_les_groupes_laisses_sont_filtres(self):
        _n, corps = fonction('coherence_groupes')
        self.assertIn('_laisses_lire', appels(corps))


if __name__ == '__main__':
    unittest.main(verbosity=2)
