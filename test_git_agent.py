#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de `git_agent` — le canal, les lectures, et surtout LA PORTE.

Ce qui compte ici n'est pas que l'agent sache commiter : c'est qu'il sache
REFUSER, et qu'un `force=` ne puisse pas ouvrir les portes qui protègent le
dépôt lui-même (verrou, branche, fichiers énormes ou binaires). Un garde-fou
contournable par la seule chose qui a le droit de le contourner n'est pas un
garde-fou.

Les contrôles non contournables sont donc testés SUR UN VRAI DÉPÔT git, créé
dans un dossier temporaire — jamais celui du projet. Les contrôles négociables
(serveur à jour, tests, bats, lint) ne le sont pas : ils lancent des processus
et supposent le projet complet ; ils sont couverts par le refus qu'ils
produisent en usage réel, visible dans `_etat_git.json`.
"""
import io
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import git_agent as ga

PROJET = Path(__file__).resolve().parent

# Le nom du bat porte un accent : il est ecrit ici en \u ASCII pour que ce
# fichier reste lisible partout, comme les .bat eux-memes.
BAT0 = '0 - D\u00e9marrer le serveur.bat'


def _git_dispo():
    try:
        subprocess.run(['git', '--version'], capture_output=True, timeout=20)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


# ──────────────────────────── le canal ────────────────────────────

class TestCanal(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.f = self.d / ga.FICHIER_COMMANDE

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_absent_vide_ou_inconnu_ne_fait_rien(self):
        """Le doute penche du côté qui NE TOUCHE PAS au dépôt."""
        self.assertEqual(ga.lire_commande(self.f), ga.RIEN)
        self.f.write_bytes(b'')
        self.assertEqual(ga.lire_commande(self.f), ga.RIEN)
        self.f.write_bytes(b'pousse tout sur main !!\r\n')
        self.assertEqual(ga.lire_commande(self.f), ga.RIEN)

    def test_bom_lf_crlf_espaces_majuscules(self):
        for octets in (b'\xef\xbb\xbflivrer\r\n', b'livrer\n', b'  LIVRER \r\n',
                       b'livrer'):
            self.f.write_bytes(octets)
            self.assertEqual(ga.lire_commande(self.f), ga.LIVRER, repr(octets))

    def test_ecriture_crlf_et_atomique(self):
        """L'autre lecteur est `cmd.exe` (`set /p`) : mêmes octets partout,
        quel que soit le monde d'où l'on écrit."""
        ga.ecrire_commande(self.f, 'livrer')
        self.assertEqual(self.f.read_bytes(), b'livrer\r\n')
        self.assertFalse((self.d / (ga.FICHIER_COMMANDE + '.tmp')).exists())

    def test_ping_est_une_commande_inerte(self):
        """Un signe de vie qui ne touche à rien : demander une livraison pour
        savoir si l'agent écoute serait un test qui modifie le dépôt."""
        self.f.write_bytes(b'ping\r\n')
        self.assertEqual(ga.lire_commande(self.f), ga.PING)
        self.assertIn(ga.PING, ga.COMMANDES)

    def test_mot_inconnu_refuse_a_l_ecriture(self):
        with self.assertRaises(ValueError):
            ga.ecrire_commande(self.f, 'push --force')


# ─────────────────────── lectures pures ───────────────────────

class TestLectures(unittest.TestCase):
    def test_session_commit(self):
        sc = ga.lire_session_commit(
            "# commentaire\nbranche=feat/x-y\ntitre=Un titre\nforce=doc seule\n")
        self.assertEqual(sc, {'branche': 'feat/x-y', 'titre': 'Un titre',
                              'force': 'doc seule'})

    def test_session_commit_vide(self):
        self.assertEqual(ga.lire_session_commit(''),
                         {'branche': '', 'titre': '', 'force': ''})

    def test_branches_refusees(self):
        for mauvais in ('', 'main', 'Feat/Majuscules', 'sans-prefixe',
                        'feat/', 'wip/truc'):
            self.assertIsNotNone(ga.motif_branche(mauvais), repr(mauvais))
        for bon in ('feat/faits-affiches', 'fix/a1', 'chore/amorce-28',
                    'docs/roadmap', 'test/banc'):
            self.assertIsNone(ga.motif_branche(bon), repr(bon))

    def test_porcelain_renommage_et_guillemets(self):
        c = ga.porcelain(' M server.py\n?? git_agent.py\n'
                         'R  vieux.py -> neuf.py\n M "0 - D\\303\\251marrer.bat"\n')
        self.assertIn('server.py', c)
        self.assertIn('git_agent.py', c)
        self.assertIn('vieux.py', c)
        self.assertIn('neuf.py', c)
        self.assertTrue(any('marrer.bat' in x for x in c), c)

    def test_fichiers_dangereux(self):
        gros = lambda c: 99 * 1024 * 1024
        petit = lambda c: 10
        self.assertIsNotNone(ga.motif_fichiers(['photos.db'], petit))
        self.assertIsNotNone(ga.motif_fichiers(['yolo11s.pt'], petit))
        self.assertIsNotNone(ga.motif_fichiers(['docs/capture.pdf'], gros))
        self.assertIsNone(ga.motif_fichiers(['server.py', 'ROADMAP.md'], petit))

    def test_supprime_n_a_pas_de_poids(self):
        """Un fichier effacé n'existe plus : sa taille est 0, pas un refus."""
        def absent(c):
            raise OSError('supprimé')
        self.assertIsNone(ga.motif_fichiers(['ROADMAP.md'], absent))

    def test_py_a_observer_ignore_tests_et_bancs(self):
        c = ['server.py', 'faits_vue.py', 'test_faits_vue.py',
             'mesure_faits_vue.py', 'ROADMAP.md']
        self.assertEqual(ga.py_a_observer(c), ['server.py', 'faits_vue.py'])

    def test_py_a_observer_sans_graphe_retombe_sur_le_nom(self):
        """Graphe illisible : le doute penche du côté qui redemande une preuve."""
        c = ['server.py', 'mcp_serveur.py', 'test_x.py', 'mesure_x.py']
        self.assertEqual(ga.py_a_observer(c, None),
                         ['server.py', 'mcp_serveur.py'])

    def test_tests_pour(self):
        presents = {'test_faits_vue.py', 'test_server.py'}
        self.assertEqual(
            ga.tests_pour(['faits_vue.py', 'test_faits_vue.py', 'ROADMAP.md',
                           'sans_test.py'], lambda n: n in presents),
            ['test_faits_vue.py'])

    # ── le trou du 12/09 : un banc sans homonyme reste rouge en silence ──

    def test_un_banc_qui_CITE_le_module_est_lance(self):
        """`test_galerie_enrichissement.py` lit `server.py` par l'arbre
        syntaxique, jamais par un `import` : aucun homonyme, aucune arete dans
        le graphe. Il est reste ROUGE a travers une livraison entiere."""
        # Du Python VALIDE des deux cotes : depuis la regle 3, un banc
        # illisible est LANCE (graphe troue = doute = on lance), et un
        # fragment de prose ferait passer ce banc-ci pour une preuve alors
        # qu'il ne mesurerait que sa propre faute de fixture.
        textes = {
            'test_galerie_enrichissement.py': "SOURCE = (HERE / 'server.py')",
            'test_sans_rapport.py': "x = 1  # rien a voir",
        }
        self.assertEqual(
            ga.tests_pour(['server.py'], lambda n: False,
                          bancs=lambda: sorted(textes),
                          lire=textes.get),
            ['test_galerie_enrichissement.py'])

    def test_sans_lecteur_la_regle_1_SEULE_sapplique(self):
        """Un agent qui ne sait pas lire le disque ne doit pas inventer."""
        self.assertEqual(ga.tests_pour(['server.py'], lambda n: False), [])

    def test_un_banc_deja_retenu_n_est_pas_compte_deux_fois(self):
        textes = {'test_server.py': "import server"}
        self.assertEqual(
            ga.tests_pour(['server.py'], lambda n: n in textes,
                          bancs=lambda: sorted(textes), lire=textes.get),
            ['test_server.py'])

    def test_un_banc_MODIFIE_n_entraine_pas_tous_les_autres(self):
        """Toucher un banc ne touche aucun module : la regle 2 ne doit pas
        s'armer sur son propre nom."""
        textes = {'test_a.py': "SOURCE = 'test_a.py'",
                  'test_b.py': "citation de test_a.py"}
        self.assertEqual(
            ga.tests_pour(['test_a.py'], lambda n: n in textes,
                          bancs=lambda: sorted(textes), lire=textes.get),
            ['test_a.py'])

    def test_un_banc_illisible_ne_fait_pas_tomber_la_livraison(self):
        def lire(n):
            raise OSError('disque')
        self.assertEqual(
            ga.tests_pour(['server.py'], lambda n: False,
                          bancs=lambda: ['test_x.py'], lire=lire),
            [])


class TestRegle3LImport(unittest.TestCase):
    """La regle 2 cherche `x.py` : elle ne voit que les bancs qui lisent le
    SOURCE. Celui qui fait `import x` ne cite jamais l'extension — et il est
    reste dehors une livraison entiere de plus (12/09, `renommage_facts.py`
    touche, trois bancs non lances). La regle 3 lit les IMPORTS sur l'arbre."""

    def test_un_banc_qui_IMPORTE_le_module_est_lance(self):
        textes = {'test_a.py': 'import renommage_facts\n',
                  'test_b.py': 'from renommage_facts import path_years\n',
                  'test_c.py': 'import autre_chose\n',
                  'autre_chose.py': 'x = 1\n',
                  'renommage_facts.py': 'x = 1\n'}
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'], lambda n: False,
                          bancs=lambda: ['test_a.py', 'test_b.py',
                                         'test_c.py'],
                          lire=textes.get),
            ['test_a.py', 'test_b.py'])

    def test_un_banc_qui_l_atteint_par_UN_ETAGE_est_lance_aussi(self):
        """Le cas qui a impose le GRAPHE plutot que l'import direct."""
        textes = {'test_a.py': 'import milieu\n',
                  'milieu.py': 'import renommage_facts\n',
                  'renommage_facts.py': 'x = 1\n'}
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'], lambda n: False,
                          bancs=lambda: ['test_a.py'], lire=textes.get),
            ['test_a.py'])

    def test_un_banc_qui_ne_l_atteint_PAS_reste_dehors(self):
        """Le filet doit rester un filet, pas un drap : `test_renommage`
        importe `renommage`, qui n'importe PAS `renommage_facts` — il n'a
        rien a voir avec le module touche, et le lancer serait du bruit."""
        textes = {'test_a.py': 'import renommage\n',
                  'renommage.py': 'import re\n',
                  'renommage_facts.py': 'x = 1\n'}
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'], lambda n: False,
                          bancs=lambda: ['test_a.py'], lire=textes.get),
            [])

    def test_un_COMMENTAIRE_qui_cite_le_nom_ne_compte_pas(self):
        """Sur l'ARBRE, pas sur le texte : sinon la regle 3 attraperait tout
        banc qui PARLE du module, et le filet deviendrait un drap."""
        textes = {'test_a.py': '# on parle de renommage_facts ici\nx = 1\n'}
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'], lambda n: False,
                          bancs=lambda: sorted(textes), lire=textes.get),
            [])

    def test_un_import_RELATIF_fait_lancer_par_PRUDENCE(self):
        """`from . import x` : le graphe ne sait pas ou il pointe, donc il est
        TROUE — et un graphe troue fait lancer. La meme regle que partout
        ailleurs dans cet agent (`py_a_observer`) : quand la lecture n'est pas
        complete, on retombe sur le large."""
        textes = {'test_a.py': 'from . import renommage_facts\n'}
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'], lambda n: False,
                          bancs=lambda: sorted(textes), lire=textes.get),
            ['test_a.py'])

    def test_un_banc_ILLISIBLE_est_LANCE(self):
        """Le doute fait lancer. Un banc qu'on ne sait pas lire, on ne sait
        pas non plus s'il touche au module : le laisser dehors serait parier,
        le lancer coute une seconde — et il rougira POUR SA RAISON."""
        textes = {'test_a.py': 'def (((\n'}
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'], lambda n: False,
                          bancs=lambda: sorted(textes), lire=textes.get),
            ['test_a.py'])

    def test_les_TROIS_regles_se_cumulent_sans_doublon(self):
        textes = {'test_renommage_facts.py': 'import renommage_facts\n',
                  'test_lit_le_source.py': "SRC = 'renommage_facts.py'\n",
                  'test_importe.py': 'import renommage_facts\n',
                  # Le module TOUCHE doit exister pour le graphe : un nom qui
                  # ne se lit pas est un nom EXTERNE, pas une arete.
                  'renommage_facts.py': 'x = 1\n'}
        bancs = ['test_importe.py', 'test_lit_le_source.py',
                 'test_renommage_facts.py']
        self.assertEqual(
            ga.tests_pour(['renommage_facts.py'],
                          lambda n: n in textes and n.startswith('test_'),
                          bancs=lambda: bancs, lire=textes.get),
            ['test_importe.py', 'test_lit_le_source.py',
             'test_renommage_facts.py'])

    def test_un_banc_a_la_main_reste_dehors_meme_par_la_regle_3(self):
        textes = {'test_tagging.py': 'import server\n'}
        self.assertEqual(
            ga.tests_pour(['server.py'], lambda n: False,
                          bancs=lambda: sorted(textes), lire=textes.get),
            [])

    def test_sur_le_VRAI_depot_le_cas_qui_a_ouvert_la_regle(self):
        """`renommage_facts.py` touche : UN seul banc etait lance le 12/09.

        `test_faits_vue` ne l'atteint que par `faits_vue` — un etage. Et la
        regle doit rester SERREE : `test_renommage` importe `renommage`, qui
        n'importe pas `renommage_facts`, il n'a donc rien a y voir."""
        bancs = sorted(q.name for q in PROJET.glob('test_*.py'))
        pris = ga.tests_pour(
            ['renommage_facts.py'], lambda n: (PROJET / n).exists(),
            bancs=lambda: bancs,
            lire=lambda n: (PROJET / n).read_text(encoding='utf-8',
                                                 errors='replace'))
        for attendu in ('test_faits_vue.py', 'test_plan_renommage.py',
                        'test_miroir_dates.py'):
            self.assertIn(attendu, pris)
        self.assertNotIn('test_renommage.py', pris)
        self.assertGreater(len(pris), 5)


class TestBancsALaMain(unittest.TestCase):
    """Le seul trou du filet, et il est NOMME. `test_tagging.py` tague pour de
    vrai 5 photos d'Uploads : GPU pris, XMP ecrits, et sa propre entete exige
    le serveur ARRETE. La regle 2 l'a tire le 12/09 des qu'elle est nee — le
    lancer a chaque livraison ne serait pas lent, ce serait dangereux."""

    def test_la_regle_2_ne_tire_pas_un_banc_a_la_main(self):
        textes = {'test_tagging.py': "import server  # server.py",
                  'test_normal.py': "SOURCE = 'server.py'"}
        self.assertEqual(
            ga.tests_pour(['server.py'], lambda n: False,
                          bancs=lambda: sorted(textes), lire=textes.get),
            ['test_normal.py'])

    def test_la_regle_1_non_plus_meme_par_homonyme(self):
        """Un `tagging.py` touche ne doit pas lancer `test_tagging.py` : le
        danger ne vient pas de la regle qui l'a trouve."""
        self.assertEqual(
            ga.tests_pour(['tagging.py'], lambda n: True), [])

    def test_chaque_exclusion_porte_sa_RAISON(self):
        """Une liste d'exclusions sans motif redevient un « au cas ou » : le
        prochain qui la lit ne saura pas s'il peut en retirer une ligne."""
        self.assertTrue(ga.BANCS_A_LA_MAIN)
        for nom, raison in ga.BANCS_A_LA_MAIN.items():
            self.assertTrue(nom.startswith('test_') and nom.endswith('.py'))
            self.assertGreater(len(raison), 20, nom)

    def test_le_banc_exclu_existe_VRAIMENT_dans_le_depot(self):
        """Une exclusion qui ne designe plus rien est un mensonge qui dort :
        le fichier a pu etre renomme, et le filet se rouvre sans le dire."""
        for nom in ga.BANCS_A_LA_MAIN:
            self.assertTrue((PROJET / nom).exists(), nom)


# ─────────── le contrôle 5 : QUI le serveur fait-il tourner ? ───────────

class TestGrapheDuServeur(unittest.TestCase):
    """La règle 5 jugeait sur le NOM et mentait sur 50 fichiers. Elle lit
    maintenant le graphe des imports — et quand elle ne sait pas le lire, elle
    le DIT et redevient large."""

    def _monde(self, fichiers):
        """Un projet en mémoire : `lire(chemin)` rend le source, ou None."""
        return lambda f: fichiers.get(f)

    def test_suit_la_chaine_transitive(self):
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'import recherche\n',
            'recherche.py': 'import vectors\n',
            'vectors.py': 'import json\n',
        }))
        self.assertIsNone(trou)
        self.assertEqual(g, {'server.py', 'recherche.py', 'vectors.py'})

    def test_un_import_paresseux_dans_une_fonction_compte(self):
        """Règle 3 du projet : les imports lourds vivent DANS les fonctions.
        Un graphe qui ne lit que le premier étage les manquerait tous."""
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'def charge():\n    import semantic\n    return semantic\n',
            'semantic.py': '',
        }))
        self.assertIsNone(trou)
        self.assertIn('semantic.py', g)

    def test_from_module_import_nom(self):
        g, _ = ga.graphe_du_serveur(self._monde({
            'server.py': 'from faits_vue import dit_l_espece\n',
            'faits_vue.py': '',
        }))
        self.assertEqual(g, {'server.py', 'faits_vue.py'})

    def test_un_nom_externe_n_entre_pas(self):
        """`torch` n'est pas un fichier du projet : rien n'est importé pour de
        vrai, l'absence du fichier suffit à le classer dehors."""
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'import torch, json\nimport numpy as np\n'}))
        self.assertIsNone(trou)
        self.assertEqual(g, {'server.py'})

    def test_import_dynamique_ecrit_en_clair_est_suivi(self):
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'm = __import__("interet")\n',
            'interet.py': '',
        }))
        self.assertIsNone(trou)
        self.assertIn('interet.py', g)

    def test_import_dynamique_opaque_troue_le_graphe(self):
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'import x\n',
            'x.py': 'def d(nom):\n    return __import__(nom)\n',
        }))
        self.assertIsNotNone(trou)
        self.assertIn('x.py', trou)

    def test_un_trou_admis_ne_troue_pas(self):
        """`semantic.py` fait `__import__(nom)` sur open_clip/transformers :
        deux bibliothèques EXTERNES. L'exception est écrite, datée, justifiée
        — pas une heuristique qui devine."""
        self.assertIn('semantic.py', ga.TROUS_ADMIS)
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'import semantic\n',
            'semantic.py': 'def d(nom):\n    return __import__(nom)\n',
        }))
        self.assertIsNone(trou)
        self.assertIn('semantic.py', g)

    def test_point_d_entree_absent_est_un_trou_pas_un_graphe_vide(self):
        """Un graphe vide rendu en silence ferait passer TOUT le dépôt pour
        hors serveur : la porte s'ouvrirait grande sur une lecture ratée."""
        g, trou = ga.graphe_du_serveur(self._monde({}))
        self.assertIsNotNone(trou)
        self.assertEqual(g, set())

    def test_source_non_parsable_est_un_trou(self):
        g, trou = ga.graphe_du_serveur(self._monde({
            'server.py': 'import x\n', 'x.py': 'def (:\n'}))
        self.assertIsNotNone(trou)

    def test_py_a_observer_sur_un_graphe_epargne_ce_que_le_serveur_ignore(self):
        """LE défaut réparé : `mcp_serveur.py`, `verifier_…`, `git_agent.py`
        exigeaient la preuve qu'un serveur les fait tourner. Elle n'existe
        pas — ils ne sont jamais importés."""
        graphe = {'server.py', 'faits_vue.py', 'semantic.py'}
        c = ['server.py', 'faits_vue.py', 'mcp_serveur.py', 'git_agent.py',
             'verifier_xmp_personnes.py', 'appliquer_xmp_personnes.py',
             'banc_agent.py', 'ROADMAP.md']
        self.assertEqual(ga.py_a_observer(c, graphe),
                         ['server.py', 'faits_vue.py'])

    def test_un_py_supprime_ou_hors_racine_n_est_pas_dans_le_graphe(self):
        self.assertEqual(ga.py_a_observer(['eval/eval_int8_vectors.py'],
                                          {'server.py'}), [])

    def test_le_separateur_windows_ne_fait_pas_rater_le_graphe(self):
        self.assertEqual(ga.py_a_observer(['ui\\p.py'], {'ui/p.py'}),
                         ['ui\\p.py'])


@unittest.skipUnless(Path('server.py').exists(), "hors du dossier du projet")
class TestGrapheDuVraiDepot(unittest.TestCase):
    """Le graphe rendu sur le VRAI dépôt. Un banc qui ne tourne que sur un
    projet inventé ne mesure que l'imagination de celui qui l'a écrit."""

    def setUp(self):
        def lire(f):
            try:
                return Path(f).read_text(encoding='utf-8', errors='replace')
            except OSError:
                return None
        self.g, self.trou = ga.graphe_du_serveur(lire)

    def test_le_graphe_du_depot_est_lisible_en_entier(self):
        self.assertIsNone(self.trou)

    def test_le_serveur_et_ses_modules_sont_dedans(self):
        for f in ('server.py', 'recherche.py', 'faits_vue.py', 'store_sqlite.py',
                  'semantic.py', 'vectors.py', 'canal.py'):
            self.assertIn(f, self.g, f)

    def test_l_outillage_est_dehors(self):
        for f in ('git_agent.py', 'banc_agent.py', 'mcp_serveur.py',
                  'verifier_xmp_personnes.py', 'appliquer_xmp_personnes.py',
                  'nettoyer_session.py', 'bundle.py', 'ui_gabarits.py'):
            self.assertNotIn(f, self.g, f)

    def test_le_graphe_est_une_MINORITE_du_depot(self):
        """Le chiffre du 23/08 : 29 dedans, 134 dehors. S'il se met à tout
        avaler, c'est que la lecture a dérapé — pas que le serveur a grossi."""
        total = len(list(Path('.').glob('*.py')))
        self.assertLess(len(self.g), total // 2, (len(self.g), total))


# ─────────── la porte : ce qu'un `force=` ne doit PAS ouvrir ───────────

@unittest.skipUnless(_git_dispo(), "git indisponible")
class TestPorteNonContournable(unittest.TestCase):
    """`force=` lève les contrôles négociables. Il ne lève RIEN de ce qui
    protège le dépôt : un verrou, la branche `main`, un binaire de 290 Mo."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        for a in (('init', '-q'), ('config', 'user.email', 'x@y.z'),
                  ('config', 'user.name', 'banc')):
            subprocess.run(('git',) + a, cwd=str(self.d), capture_output=True)
        (self.d / 'ROADMAP.md').write_text('x', encoding='utf-8')
        self.sc = {'branche': 'feat/essai', 'titre': 'T', 'force': 'raison'}

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_force_ouvre_la_porte_quand_tout_va_bien(self):
        refus, notes = ga.controler(self.d, self.sc, ['ROADMAP.md'])
        self.assertIsNone(refus, refus)
        self.assertTrue(any('FORCE' in n for n in notes), notes)

    def test_force_n_ouvre_pas_sur_un_verrou(self):
        (self.d / '.git' / 'index.lock').write_text('', encoding='utf-8')
        refus, _ = ga.controler(self.d, self.sc, ['ROADMAP.md'])
        self.assertIn('verrou', (refus or '').lower())

    def test_force_n_ouvre_pas_main(self):
        sc = dict(self.sc, branche='main')
        refus, _ = ga.controler(self.d, sc, ['ROADMAP.md'])
        self.assertIsNotNone(refus)

    def test_force_n_ouvre_pas_un_binaire(self):
        (self.d / 'photos.db').write_bytes(b'0' * 32)
        refus, _ = ga.controler(self.d, self.sc, ['ROADMAP.md', 'photos.db'])
        self.assertIn('photos.db', refus or '')

    def test_force_n_ouvre_pas_un_arbre_propre(self):
        refus, _ = ga.controler(self.d, self.sc, [])
        self.assertIn('rien à commiter', refus or '')

    def test_pas_de_checkout_vers_une_branche_existante(self):
        """Y basculer réécrirait server.py sous le serveur qui tourne."""
        subprocess.run(('git', 'add', '-A'), cwd=str(self.d), capture_output=True)
        subprocess.run(('git', 'commit', '-qm', 'base'), cwd=str(self.d),
                       capture_output=True)
        subprocess.run(('git', 'branch', 'feat/essai'), cwd=str(self.d),
                       capture_output=True)
        (self.d / 'ROADMAP.md').write_text('y', encoding='utf-8')
        refus, _ = ga.controler(self.d, self.sc, ['ROADMAP.md'])
        self.assertIn('existe', (refus or '').lower())


@unittest.skipUnless(_git_dispo(), "git indisponible")
class TestCommit(unittest.TestCase):
    """La livraison de bout en bout, contre un distant BARE local.

    Le distant n'est pas un décor : depuis le 20/08, `commit` POUSSE. Le banc
    tournait sans distant et validait donc un mode qui, en prod, laissait le
    travail d'une traite autonome sur un seul disque."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.distant = Path(tempfile.mkdtemp()) / 'origin.git'
        subprocess.run(('git', 'init', '--bare', '-q', str(self.distant)),
                       capture_output=True)
        for a in (('init', '-q'), ('config', 'user.email', 'x@y.z'),
                  ('config', 'user.name', 'banc'),
                  ('remote', 'add', 'origin', str(self.distant))):
            subprocess.run(('git',) + a, cwd=str(self.d), capture_output=True)
        (self.d / 'ROADMAP.md').write_text('x', encoding='utf-8')
        (self.d / ga.SESSION_COMMIT).write_text(
            "branche=feat/essai\ntitre=Un titre de banc\nforce=banc\n",
            encoding='utf-8')

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
        shutil.rmtree(self.distant.parent, ignore_errors=True)

    def _refs_distantes(self):
        r = subprocess.run(('git', 'for-each-ref', '--format=%(refname)'),
                           cwd=str(self.distant), capture_output=True, text=True)
        return set(r.stdout.split())

    def test_commit_cree_la_branche_et_consomme_la_proposition(self):
        rap = ga.livrer(self.d, ga.COMMIT)
        self.assertTrue(rap['ok'], rap)
        self.assertTrue(rap['commit'])
        self.assertFalse((self.d / ga.SESSION_COMMIT).exists(),
                         "la proposition doit être consommée")
        r = subprocess.run(('git', 'rev-parse', '--abbrev-ref', 'HEAD'),
                           cwd=str(self.d), capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), 'feat/essai')

    def test_commit_POUSSE_la_branche(self):
        """La promesse de `CLAUDE.md`, tenue : une traite autonome laisse une
        copie ailleurs que sur le disque de Mike."""
        rap = ga.livrer(self.d, ga.COMMIT)
        self.assertTrue(rap['ok'], rap)
        self.assertIn('refs/heads/feat/essai', self._refs_distantes())

    def test_commit_ne_touche_PAS_a_main(self):
        """Ce que `commit` protège, c'est `main` — pas l'absence de copie."""
        rap = ga.livrer(self.d, ga.COMMIT)
        self.assertTrue(rap['ok'], rap)
        self.assertNotIn('refs/heads/main', self._refs_distantes())

    def test_sans_distant_le_commit_est_fait_et_le_refus_le_DIT(self):
        """Un push impossible ne doit pas se lire « rien n'a marché » : le
        commit est en local, et le rapport doit le dire pour qu'on le pousse
        à la main plutôt que de refaire le travail."""
        subprocess.run(('git', 'remote', 'remove', 'origin'), cwd=str(self.d),
                       capture_output=True)
        rap = ga.livrer(self.d, ga.COMMIT)
        self.assertFalse(rap['ok'])
        self.assertIn('push', (rap['refus'] or '').lower())
        self.assertIn('local', (rap['refus'] or '').lower())
        self.assertTrue(rap['commit'], "le commit local doit être rapporté")

    def test_sans_titre_rien_n_est_commite(self):
        (self.d / ga.SESSION_COMMIT).write_text("branche=feat/essai\n",
                                                encoding='utf-8')
        rap = ga.livrer(self.d, ga.COMMIT)
        self.assertFalse(rap['ok'])
        self.assertIn('titre', rap['refus'])

    def test_etat_garde_l_historique(self):
        f = self.d / ga.FICHIER_ETAT
        ga.ecrire_etat(f, {'quand': 1, 'ok': True})
        d = ga.ecrire_etat(f, {'quand': 2, 'ok': False, 'refus': 'x'})
        self.assertEqual(d['dernier']['quand'], 2)
        self.assertEqual(d['historique'][0]['quand'], 1)


# ─────────── les superviseurs se retirent d'eux-mêmes ───────────

class TestGeneration(unittest.TestCase):
    """Deux fenêtres « MediaLibrary - Serveur » ont survécu le 20/08 : le
    `taskkill` par TITRE ne retrouve pas fiablement les fenêtres console, donc
    l'ancien superviseur a relancé un serveur après qu'on a tué le sien.

    Le remplaçant est un jeton de GÉNÉRATION dans un fichier — un titre se
    devine, un fichier se lit. C'est du batch, donc non exécutable ici : on
    vérifie au moins que les trois pièces existent et se répondent, pour qu'un
    nettoyage distrait ne les dissocie pas en silence."""

    def _lire(self, nom):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), nom)
        with io.open(p, encoding='ascii') as f:
            return f.read()

    def test_le_bat0_ecrit_un_jeton_neuf(self):
        src = self._lire(BAT0)
        self.assertIn('_generation.txt', src)
        self.assertIn('%RANDOM%', src)

    def test_les_deux_superviseurs_relisent_et_se_retirent(self):
        for nom in ('superviseur.bat', 'superviseur_git.bat'):
            src = self._lire(nom)
            self.assertIn('GENFILE=_generation.txt', src, nom)
            self.assertIn('GENNOW', src, nom)
            self.assertIn('exit /b 0', src, nom)

    def test_le_taskkill_par_titre_n_est_plus_le_seul_moyen(self):
        """Il reste en best effort — jamais comme unique mécanisme."""
        src = self._lire(BAT0)
        i_gen = src.index('_generation.txt')
        i_kill = src.index('taskkill /F /T /FI')
        self.assertLess(i_gen, i_kill,
                        "la generation doit etre ecrite AVANT tout kill")



class LAgentDitQuIlTravaille(unittest.TestCase):
    """Les ~7 minutes muettes (12/12).

    L'agent consomme l'ordre AVANT d'agir et n'ecrivait son rapport qu'a la
    FIN : pendant tout ce temps `_etat_git.json` portait le rapport
    PRECEDENT, parfois vieux de deux mois. << il travaille >>, << il est
    mort >> et << la machine dort >> etaient indiscernables -- et les trois
    sont arrives le meme soir. Ce qui est protege ici : le rapport d'attente
    existe, il se DISTINGUE d'un verdict, et il ne pollue pas l'historique.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.etat = self.tmp / ga.FICHIER_ETAT

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def lire(self):
        import json
        return json.loads(self.etat.read_text(encoding='utf-8'))

    def test_un_en_cours_n_est_NI_un_succes_NI_un_refus(self):
        r = ga.rapport_en_cours('livrer')
        self.assertEqual(r['etat'], ga.EN_COURS)
        self.assertIsNone(r['ok'], "`False` se lirait comme un REFUS")
        self.assertIsNone(r['refus'])
        self.assertEqual(r['commande'], 'livrer')
        self.assertLessEqual(abs(r['quand'] - time.time()), 5)

    def test_il_dit_CE_QU_il_livre_quand_il_peut_le_lire(self):
        (self.tmp / ga.SESSION_COMMIT).write_text(
            "branche=feat/x\ntitre=Un titre\n", encoding='utf-8')
        r = ga.rapport_en_cours('commit', self.tmp)
        self.assertEqual(r['branche'], 'feat/x')
        self.assertEqual(r['titre'], 'Un titre')

    def test_sans_SESSION_COMMIT_il_n_invente_rien(self):
        r = ga.rapport_en_cours('commit', self.tmp)
        self.assertEqual((r['branche'], r['titre']), ('', ''))

    def test_le_rapport_final_REMPLACE_son_en_cours(self):
        """Sinon l'historique se remplit de brouillons et le dernier verdict
        VRAI en sort deux fois plus vite."""
        ga.ecrire_etat(self.etat, {'quand': 1, 'commande': 'commit',
                                   'ok': True, 'etat': ga.FINI})
        ga.ecrire_etat(self.etat, ga.rapport_en_cours('livrer'))
        ga.ecrire_etat(self.etat, {'quand': 3, 'commande': 'livrer',
                                   'ok': True, 'etat': ga.FINI},
                       archiver=False)
        d = self.lire()
        self.assertEqual(d['dernier']['quand'], 3)
        self.assertEqual(len(d['historique']), 1)
        self.assertEqual(d['historique'][0]['quand'], 1)
        for vieux in d['historique']:
            self.assertNotEqual(vieux.get('etat'), ga.EN_COURS)

    def test_un_agent_MORT_laisse_son_en_cours_en_place(self):
        """C'est le but : le rapport d'attente SURVIT a la mort de l'agent,
        et c'est lui qui dit qu'il y a eu mort."""
        ga.ecrire_etat(self.etat, {'quand': 1, 'commande': 'commit',
                                   'ok': True, 'etat': ga.FINI})
        ga.ecrire_etat(self.etat, ga.rapport_en_cours('livrer'))
        # ... l'agent meurt ici, rien d'autre n'est ecrit ...
        d = self.lire()
        self.assertEqual(d['dernier']['etat'], ga.EN_COURS)
        self.assertEqual(d['historique'][0]['quand'], 1,
                         "le dernier verdict VRAI ne doit pas etre perdu")

    def test_le_resume_distingue_les_trois_etats(self):
        attente = ga._resume(ga.rapport_en_cours('livrer'))
        self.assertIn('EN COURS', attente)
        self.assertNotIn('REFUS', attente)
        vieux = ga.rapport_en_cours('livrer', quand=time.time() - 1200)
        self.assertIn('mort', ga._resume(vieux).lower())
        self.assertIn('REFUS', ga._resume(
            {'quand': 0, 'commande': 'livrer', 'ok': False,
             'refus': 'lint', 'etat': ga.FINI}))

    def test_la_boucle_ECRIT_avant_de_livrer(self):
        """La greffe elle-meme : dans `main`, l'ecriture de l'attente vient
        AVANT l'appel a `livrer`. Un banc qui ne verifie que la fonction
        laisserait passer un appel oublie."""
        src = Path(ga.__file__).read_text(encoding='utf-8')
        i_att = src.index('ecrire_etat(fetat, rapport_en_cours(commande, projet))')
        i_liv = src.index('rap = livrer(projet, commande)')
        self.assertLess(i_att, i_liv)


if __name__ == '__main__':
    unittest.main(verbosity=2)
