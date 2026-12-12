#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du jeton de BANC -- la porte entrouverte, et de combien exactement.

Pourquoi ce fichier
-------------------
Le 12/12, les deux canaux d'observation se sont fermes le meme jour : Chrome
a cesse d'atteindre la page, et la porte (chantier 17) rend 401 a tout banc.
La sandbox pouvait encore MESURER et LIVRER, mais plus VERIFIER ce que le
serveur FAIT -- et une regle prouvee sur les donnees n'est pas une courroie
prouvee. Mike a tranche : un jeton de LECTURE locale.

Un jeton qui ouvre trop est pire que pas de jeton du tout. Ce fichier tient
les quatre barrieres, une par une, et le fait qu'elles sont TOUTES
necessaires :

1. **GET seulement** -- il ne peut rien ecrire ni supprimer.
2. **Depuis la machine seulement** -- un jeton qui fuirait sur le LAN ne
   servirait a rien.
3. **Une liste de routes NOMMEES** -- ce qui n'y est pas n'est pas lisible,
   et un prefixe voisin (`/filesystem`) n'est pas `/files`.
4. **Le secret lui-meme**, compare a temps constant -- et jamais satisfait
   par du vide des deux cotes, le defaut classique de ce genre de porte.

Rien n'est imprime (l'agent git capture la sortie, sa console est en cp1252).
"""

import unittest

import comptes


BON = 'a' * 64
LOCAL = '127.0.0.1'


def porte(chemin='/api/search', methode='GET', adresse=LOCAL,
          entete=BON, attendu=BON):
    return comptes.porte_du_banc(chemin, methode, adresse, entete, attendu)


class LesQuatreBarrieres(unittest.TestCase):

    def test_le_cas_nominal_passe(self):
        self.assertTrue(porte())

    def test_GET_seulement(self):
        for m in ('POST', 'DELETE', 'PUT', 'PATCH', 'post'):
            self.assertFalse(porte(methode=m), m)
        self.assertTrue(porte(methode='get'))      # la casse ne decide pas

    def test_depuis_la_machine_seulement(self):
        self.assertFalse(porte(adresse='192.168.0.42'))
        self.assertFalse(porte(adresse=''))
        for a in ('127.0.0.1', '::1', 'localhost'):
            self.assertTrue(porte(adresse=a), a)

    def test_les_routes_sont_NOMMEES(self):
        for bon in comptes.ROUTES_BANC:
            self.assertTrue(porte(chemin=bon), bon)
        self.assertTrue(porte(chemin='/api/sujets/list') is False)
        for mauvais in ('/api/connexion', '/api/supprimer', '/reglages', '/'):
            self.assertFalse(porte(chemin=mauvais), mauvais)

    def test_un_prefixe_VOISIN_ne_passe_pas(self):
        """`/filesystem` commence par `/files` : un `startswith` nu ouvrirait
        une route qui n'a jamais ete nommee."""
        self.assertFalse(porte(chemin='/filesystem'))
        self.assertFalse(porte(chemin='/api/searchers'))
        # Une SOUS-route d'une route nommee, elle, est bien couverte.
        self.assertTrue(porte(chemin='/files/sous'))

    def test_le_secret_doit_correspondre(self):
        self.assertFalse(porte(entete='b' * 64))
        self.assertFalse(porte(entete=BON[:-1]))

    def test_le_VIDE_n_ouvre_jamais(self):
        """Le defaut classique : serveur sans jeton + client sans en-tete, et
        la porte s'ouvre parce que '' == ''."""
        self.assertFalse(porte(entete='', attendu=''))
        self.assertFalse(porte(entete=None, attendu=None))
        self.assertFalse(porte(attendu=''))
        self.assertFalse(porte(entete=''))

    def test_toutes_necessaires(self):
        """Chaque barriere, retiree SEULE, suffit a fermer."""
        self.assertFalse(porte(methode='POST'))
        self.assertFalse(porte(adresse='10.0.0.2'))
        self.assertFalse(porte(chemin='/api/comptes'))
        self.assertFalse(porte(entete='c' * 64))


class LaForme(unittest.TestCase):

    def test_un_jeton_neuf_est_long_et_different(self):
        a, b = comptes.nouveau_jeton_banc(), comptes.nouveau_jeton_banc()
        self.assertNotEqual(a, b)
        self.assertGreaterEqual(len(a), 32)

    def test_le_nom_du_banc_n_est_pas_None(self):
        """`None` est le fil de fond, et celui-la VOIT TOUT
        (`visibilite.visible`). Le banc doit etre quelqu'un de pauvre, pas
        personne."""
        self.assertTrue(comptes.NOM_BANC)
        self.assertIsNotNone(comptes.NOM_BANC)

    def test_le_fichier_du_jeton_est_hors_git(self):
        from pathlib import Path
        ignore = (Path(__file__).resolve().parent / '.gitignore')
        self.assertIn(comptes.JETON_BANC_FICHIER,
                      ignore.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
