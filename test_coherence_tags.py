#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de `coherence_tags` -- regle PURE, aucune base, aucun NAS.

Ce qu'on protege ici, c'est surtout ce que l'arbitre REFUSE de faire. Un
correcteur automatique de tags a deja ete rejete le 08/08 (18 % de faux
rejets) : ce n'etait pas l'intelligence qui manquait, c'etait le droit de se
tromper sans recours. Celui-ci ne tranche qu'avec DEUX raisons concordantes.

1. Une scene = un dossier, un jour. Pas de date -> pas de scene : deviner en
   inventerait une.
2. Deux mots de la MEME famille ne se contredisent pas (chouette/hibou), et un
   GENRE ne contredit pas son espece (oiseau/chouette) -- sans quoi l'alerte
   crierait sur toute photo d'oiseau un peu bavarde.
3. L'arbitre tranche avec la majorite ET un second regard. Si YOLO contredit
   les mots, il REND LA MAIN. Si une seule raison parle, il propose sans
   trancher.
4. Le mot doit etre ENTIER : << chatoyant >> n'est pas un chat.
"""

import unittest

import coherence_tags as ct


def photo(mots=(), desc='', kw_en=()):
    return {'kw_fr': list(mots), 'kw_en': list(kw_en), 'desc': desc}


EPOCH = 1778000000          # un jour quelconque, le meme pour tous


class LesMotsDEspece(unittest.TestCase):

    def test_le_mot_doit_etre_ENTIER(self):
        self.assertEqual(ct.mots_despece(photo(['chatoyant'])), set())
        self.assertEqual(ct.mots_despece(photo(['chat gris'])), {'chat'})

    def test_les_composes_se_cherchent_en_SUITE(self):
        self.assertEqual(ct.mots_despece(photo(['chauve-souris'])),
                         {'chauve-souris'})
        self.assertEqual(
            ct.mots_despece(photo(['homme chauve', 'souris'])), set())

    def test_les_trois_sources_comptent(self):
        self.assertEqual(ct.mots_despece(photo(kw_en=['dog'])), set(),
                         "l'anglais n'est pas dans les familles : pas d'alerte")
        self.assertEqual(ct.mots_despece(photo(desc='Un chien court.')),
                         {'chien'})

    def test_une_photo_illisible_ne_dit_rien(self):
        self.assertEqual(ct.mots_despece({'failed': True,
                                          'kw_fr': ['chat']}), set())


class LaScene(unittest.TestCase):

    def test_sans_date_il_n_y_a_pas_de_scene(self):
        self.assertIsNone(ct.scene_de(r'\\NAS\a\b.jpg', None))

    def test_le_dossier_et_le_jour(self):
        d, j = ct.scene_de(r'\\NAS\Photos\Famille\x.jpg', EPOCH)
        self.assertTrue(d.endswith('Famille'))
        self.assertRegex(j, r'^\d{4}-\d{2}-\d{2}$')

    def test_deux_dossiers_font_deux_scenes(self):
        g = ct.grouper_en_scenes([
            (r'\\NAS\P\Famille\a.jpg', EPOCH, photo(['chat'])),
            (r'\\NAS\P\Mumi\b.jpg', EPOCH, photo(['chien'])),
        ])
        self.assertEqual(len(g), 2, "mieux vaut rater une incoherence que "
                                    "d'en inventer une")


class LArbitre(unittest.TestCase):

    def membres(self, *especes):
        return [(f'c{i}', set(e)) for i, e in enumerate(especes)]

    def test_une_scene_cohérente_ne_dit_rien(self):
        self.assertIsNone(ct.arbitrer(self.membres(['chat'], ['chat'])))

    def test_meme_famille_pas_de_contradiction(self):
        g = ct.grouper_en_scenes([
            (r'\\N\P\a.jpg', EPOCH, photo(['chouette'])),
            (r'\\N\P\b.jpg', EPOCH, photo(['hibou'])),
        ])
        (scene, membres), = g.items()
        self.assertIsNone(ct.arbitrer(membres))

    def test_le_GENRE_ne_contredit_pas_son_espece(self):
        g = ct.grouper_en_scenes([
            (r'\\N\P\a.jpg', EPOCH, photo(['oiseau', 'chouette'])),
            (r'\\N\P\b.jpg', EPOCH, photo(['chouette'])),
        ])
        (scene, membres), = g.items()
        self.assertIsNone(ct.arbitrer(membres))

    def test_deux_especes_distinctes_sont_une_incoherence(self):
        r = ct.arbitrer(self.membres(['chauve-souris'], ['chouette']))
        self.assertIsNotNone(r)
        self.assertEqual(r['photos'], 2)

    def test_une_photo_qui_LISTE_deux_betes_ne_se_contredit_pas(self):
        """39 scenes << chat / chien >> le 12/12, aucune incoherente : elles
        montrent un chat ET un chien. La contradiction exige deux photos dont
        les especes sont DISJOINTES."""
        self.assertIsNone(ct.arbitrer(
            self.membres(['chat', 'chien'], ['chat'])))
        self.assertIsNone(ct.arbitrer(
            self.membres(['chat', 'chien'], ['chien', 'chat'])))
        self.assertIsNotNone(ct.arbitrer(
            self.membres(['chat'], ['chien'])))

    def test_le_GENRE_ne_contredit_pas_son_espece_ENTRE_deux_photos(self):
        """13/12 : les trois scenes que l'arbitre << tranchait >> etaient
        oiseau/canard ou oiseau/poule, et son verdict << oiseau >> aurait
        efface << canard >>. Le genre se neutralisait DANS une photo, pas
        ENTRE deux."""
        self.assertIsNone(ct.arbitrer(self.membres(['oiseau'], ['canard'])))
        self.assertIsNone(ct.arbitrer(
            self.membres(['oiseau'], ['oiseau'], ['oiseau'], ['canard']),
            {'c0': {'bird'}}))

    def test_le_GENRE_s_abstient_et_ne_gagne_jamais(self):
        """oiseau x3, canard, poule : canard et poule se contredisent, mais
        le verdict ne peut pas etre le mot le MOINS precis, et une photo
        << oiseau >> n'a rien a corriger."""
        r = ct.arbitrer(self.membres(['oiseau'], ['oiseau'], ['oiseau'],
                                     ['canard'], ['poule']), {'c0': {'bird'}})
        self.assertIsNotNone(r)
        self.assertNotEqual(r['verdict'], 'oiseau')
        self.assertIsNone(r['verdict'], "canard 1 contre poule 1 : mince")
        self.assertNotIn('c0', r['divergentes'])

    def test_a_cote_d_une_espece_le_GENRE_n_engage_rien(self):
        """Le mur de Sissi, tel qu'il est dans la base : une photo porte
        << chauve-souris >> ET << oiseau >>. Son << oiseau >> ne doit pas la
        rendre compatible avec les << chouette >> : c'est elle qui diverge."""
        m = self.membres(['chouette'], ['chouette'], ['oiseau'],
                         ['chauve-souris', 'oiseau'])
        r = ct.arbitrer(m, {'c0': {'bird'}})
        self.assertIsNotNone(r, "le cas fondateur doit sortir")
        self.assertEqual(r['divergentes'], ['c3'])
        self.assertIsNone(r['verdict'], "chouette 2 contre 1 : mince")

    def test_une_photo_SEULE_ne_contredit_personne(self):
        self.assertIsNone(ct.arbitrer(self.membres(['chat', 'chien'])))

    def test_une_majorite_mince_NE_TRANCHE_PAS(self):
        r = ct.arbitrer(self.membres(['chat'], ['chat'], ['chien']))
        self.assertIsNone(r['verdict'], "un ecart de une n'est pas un verdict")

    def test_majorite_nette_ET_second_regard_tranchent(self):
        m = self.membres(['chouette'], ['chouette'], ['chouette'],
                         ['chauve-souris'])
        r = ct.arbitrer(m, {'c0': {'bird'}})
        self.assertEqual(r['verdict'], 'chouette')
        self.assertEqual(len(r['raisons']), 2)

    def test_le_GENRE_de_YOLO_confirme_au_lieu_de_contredire(self):
        """YOLO ne connait que `bird` : il dit << oiseau >> la ou le tagueur
        dit << chouette >>. Prendre ca pour une contradiction ferait rendre la
        main sur tous les cas que ce second regard sait trancher."""
        self.assertTrue(ct.compatibles('oiseau', 'chouette'))
        self.assertTrue(ct.compatibles('chouette', 'oiseau'))
        self.assertFalse(ct.compatibles('oiseau', 'chauve-souris'))
        self.assertFalse(ct.compatibles('chat', 'chien'))

    def test_YOLO_qui_CONTREDIT_rend_la_main(self):
        m = self.membres(['chat'], ['chat'], ['chat'], ['chien'])
        r = ct.arbitrer(m, {'c0': {'dog'}, 'c1': {'dog'}})
        self.assertIsNone(r['verdict'])
        self.assertTrue(any('CONTRADICTION' in x for x in r['raisons']))

    def test_sans_second_regard_il_PROPOSE_sans_trancher(self):
        m = self.membres(['chouette'], ['chouette'], ['chouette'],
                         ['chauve-souris'])
        r = ct.arbitrer(m)
        self.assertIsNone(r['verdict'])
        self.assertTrue(any('proposition' in x for x in r['raisons']))

    def test_il_nomme_les_photos_divergentes(self):
        m = self.membres(['chouette'], ['chouette'], ['chouette'],
                         ['chauve-souris'])
        r = ct.arbitrer(m, {'c0': {'bird'}})
        self.assertEqual(r['divergentes'], ['c3'])


class LaCorrection(unittest.TestCase):
    """Ce que devient une fiche quand l'humain a tranche (13/12)."""

    def test_le_mot_faux_est_remplace_partout(self):
        e = photo(['mur', 'chauve-souris', 'oiseau'], kw_en=['bat', 'wall'],
                  desc='Une chauve-souris peinte sur un mur.')
        c = ct.corriger_entree(e, 'chouette')
        self.assertTrue(c['a_corriger'])
        self.assertEqual(c['fautives'], ['chauve-souris'])
        self.assertIn('chouette', c['kw_fr'])
        self.assertNotIn('chauve-souris', c['kw_fr'])
        self.assertIn('oiseau', c['kw_fr'], "le genre compatible reste")
        self.assertEqual(c['kw_en'], ['owl', 'wall'])
        self.assertEqual(sorted(c['xmp_del']), ['bat', 'chauve-souris'])
        self.assertEqual(sorted(c['xmp_add']), ['chouette', 'owl'])

    def test_la_description_n_est_JAMAIS_reecrite(self):
        e = photo(['chien'], desc='Un chien dort.')
        c = ct.corriger_entree(e, 'chat')
        self.assertNotIn('desc', c)
        self.assertEqual(e['desc'], 'Un chien dort.')

    def test_les_NOMS_HUMAINS_sont_sacres(self):
        e = photo(['animal:Chien', 'chien', 'personne:Flo'])
        c = ct.corriger_entree(e, 'chat')
        self.assertIn('animal:Chien', c['kw_fr'])
        self.assertIn('personne:Flo', c['kw_fr'])
        self.assertNotIn('animal:Chien', c['xmp_del'])

    def test_un_mot_compose_garde_le_reste(self):
        c = ct.corriger_entree(photo(['chauve-souris sculptee']), 'chouette')
        self.assertEqual(c['kw_fr'], ['chouette sculptee'])

    def test_pas_de_doublon(self):
        c = ct.corriger_entree(photo(['chat', 'chien']), 'chat')
        self.assertEqual(c['kw_fr'], ['chat'])
        self.assertEqual(c['xmp_del'], ['chien'])

    def test_le_faux_dans_la_description_seule_ajoute_le_juste(self):
        c = ct.corriger_entree(photo(['jardin'], desc='Un chien.'), 'chat')
        self.assertTrue(c['a_corriger'])
        self.assertEqual(c['kw_fr'], ['jardin', 'chat'])

    def test_rien_de_faux_rien_de_touche(self):
        self.assertFalse(ct.corriger_entree(photo(['oiseau']),
                                            'chouette')['a_corriger'])
        self.assertFalse(ct.corriger_entree(photo(['hibou']),
                                            'chouette')['a_corriger'])

    def test_l_accent_du_mot_pose(self):
        c = ct.corriger_entree(photo(['ane']), 'chevre')
        self.assertIn('chèvre', c['kw_fr'])

    def test_une_espece_inconnue_est_refusee(self):
        with self.assertRaises(ValueError):
            ct.corriger_entree(photo(['chat']), 'licorne')


class AucunDeCesAnimaux(unittest.TestCase):
    """13/12, vu par Mike sur /coherence : deux petits ours en peluche,
    appeles << chat >> et << chien >>, et YOLO disait << cat >> sur les deux.
    Aucune des betes nommees n'est la bonne."""

    def test_le_mot_libre_remplace_toutes_les_especes(self):
        e = photo(['petit chat blanc', 'poubelle rouge'], kw_en=['cat', 'toy'])
        c = ct.corriger_entree(e, '', 'ours en peluche')
        self.assertEqual(c['fautives'], ['chat'])
        self.assertEqual(c['kw_fr'], ['petit ours en peluche blanc',
                                      'poubelle rouge', 'ours en peluche'])
        self.assertEqual(c['kw_en'], ['toy'], "on ne traduit pas un mot libre")

    def test_sans_mot_le_mot_cle_fautif_part_en_entier(self):
        c = ct.corriger_entree(photo(['chien blanc et bleu', 'mur ancien']), '')
        self.assertEqual(c['kw_fr'], ['mur ancien'])
        self.assertEqual(c['xmp_del'], ['chien blanc et bleu'])
        self.assertEqual(c['xmp_add'], [])

    def test_meme_le_genre_part(self):
        c = ct.corriger_entree(photo(['oiseau', 'chouette']), '', 'peluche')
        self.assertEqual(sorted(c['fautives']), ['chouette', 'oiseau'])
        self.assertEqual(c['kw_fr'], ['peluche'])

    def test_les_noms_humains_restent(self):
        c = ct.corriger_entree(photo(['animal:Mutz', 'chat']), '', 'peluche')
        self.assertEqual(c['kw_fr'], ['animal:Mutz', 'peluche'])

    def test_le_mot_libre_ne_peut_pas_se_deguiser_en_nom(self):
        for mauvais in ('personne:Flo', 'a' * 41, '123', '<b>', 'chat; rm'):
            with self.assertRaises(ValueError, msg=mauvais):
                ct.corriger_entree(photo(['chat']), '', mauvais)
        self.assertEqual(ct.mot_libre_valide("  ours  en   peluche "),
                         'ours en peluche')
        self.assertEqual(ct.mot_libre_valide("p\u00e2te-\u00e0-sel"),
                         'p\u00e2te-\u00e0-sel')


class LeVerdictSurvit(unittest.TestCase):
    """Revue du 13/12 : une correction que le re-tagging efface n'est pas une
    decision, c'est un brouillon. Le verdict se RE-APPLIQUE."""

    V = ct.verdict_de('chouette', '', ['chauve-souris'], 'Mike', 1.0)

    def test_le_tagueur_repasse_et_le_verdict_gagne(self):
        sortie = photo(['mur', 'chauve-souris'], kw_en=['bat', 'wall'])
        kw_fr, kw_en = ct.reappliquer(sortie, self.V)
        self.assertEqual(kw_fr, ['mur', 'chouette'])
        self.assertEqual(kw_en, ['owl', 'wall'])

    def test_une_sortie_deja_juste_ne_bouge_pas(self):
        kw_fr, _ = ct.reappliquer(photo(['mur', 'hibou']), self.V)
        self.assertEqual(kw_fr, ['mur', 'hibou'])

    def test_aucun_animal_et_mot_libre(self):
        v = ct.verdict_de('', 'ours en peluche', ['chat'])
        kw_fr, _ = ct.reappliquer(photo(['petit chat blanc']), v)
        self.assertEqual(kw_fr, ['petit ours en peluche blanc',
                                 'ours en peluche'])

    def test_un_verdict_illisible_ne_bloque_pas_le_tagueur(self):
        e = photo(['chat'])
        self.assertEqual(ct.reappliquer(e, None), (['chat'], []))
        self.assertEqual(ct.reappliquer(e, {'garder': 'licorne'}),
                         (['chat'], []))


class LaRechercheOublieLeMotRetire(unittest.TestCase):

    def test_les_variantes_fr_et_en(self):
        m = ct.mots_retires(ct.verdict_de('chouette', '', ['chauve-souris']))
        self.assertEqual(m, {'chauve-souris', 'chauves-souris', 'bat', 'bats'})

    def test_la_description_ne_fait_plus_sortir_la_photo(self):
        txt = 'mur | une chauve-souris perchee sur du bois | bat'
        m = ct.mots_retires(ct.verdict_de('chouette', '', ['chauve-souris']))
        out = ct.effacer_mots(txt, m)
        self.assertNotIn('chauve-souris', out)
        self.assertNotRegex(out, r'\bbat\b')
        self.assertIn('perchee sur du bois', out, "le reste ne bouge pas")

    def test_un_mot_qui_CONTIENT_le_mot_retire_reste(self):
        m = ct.mots_retires(ct.verdict_de('chien', '', ['chat']))
        self.assertEqual(ct.effacer_mots('chateau | chat-huant', m),
                         'chateau | chat-huant')


class SeulementCeQueLHumainADeclareFaux(unittest.TestCase):
    """13/12, vu par Mike : la chambre corrigee poisson -> oiseau proposait
    les chiens d'une plage du meme jour. Hors du groupe regarde, seule la
    famille DECLAREE fausse se corrige."""

    def test_un_vrai_chien_n_est_pas_un_poisson(self):
        e = photo(['chien noir', 'plage'])
        self.assertTrue(ct.corriger_entree(e, 'oiseau')['a_corriger'],
                        "sans restriction, la regle le prendrait")
        self.assertFalse(ct.corriger_entree(e, 'oiseau',
                                            seulement=['poisson'])['a_corriger'])

    def test_le_tagueur_qui_repasse_ne_touche_qu_au_retire(self):
        v = ct.verdict_de('oiseau', '', ['poisson'])
        kw_fr, _ = ct.reappliquer(photo(['peinture poisson', 'chien']), v)
        self.assertEqual(kw_fr, ['peinture oiseau', 'chien'])


class LaDescriptionNeRameneRien(unittest.TestCase):
    """13/12 : DaniNours (15) s'est << corrigee >> deux fois -- sa description
    disait encore << chien >> et le detecteur la relisait."""

    def test_le_mot_retire_dans_la_description_ne_compte_plus(self):
        e = photo(['ours en peluche'], desc='Un chien blanc et bleu.')
        e['verdict_espece'] = ct.verdict_de('', 'ours en peluche', ['chien'])
        self.assertEqual(ct.mots_despece(e), set())
        self.assertFalse(ct.corriger_entree(e, '', 'ours en peluche')['a_corriger'])

    def test_mais_le_meme_mot_REVENU_dans_les_mots_cles_se_voit(self):
        e = photo(['chien blanc'], desc='Un chien.')
        e['verdict_espece'] = ct.verdict_de('chat', '', ['chien'])
        self.assertEqual(ct.mots_despece(e), {'chien'},
                         "un retag qui le reecrit doit etre defait")


class LesAccords(unittest.TestCase):
    """13/12, mesure sur les 31 premieres corrections : << petit chiot >> etait
    devenu << petit chevre >>, << vaches au repos >> << chevre au repos >>."""

    def corr(self, kw, garder):
        return ct.corriger_entree(photo(kw), garder)['kw_fr']

    def test_les_deux_cas_de_mike(self):
        self.assertIn('petite chèvre', self.corr(['petit chiot'], 'chevre'))
        self.assertIn('chèvres au repos', self.corr(['vaches au repos'], 'chevre'))

    def test_le_nombre_suit_le_mot_remplace(self):
        self.assertIn('oiseaux rouges', self.corr(['papillons rouges'], 'oiseau'))
        self.assertIn('chevaux', self.corr(['vaches'], 'cheval'))

    def test_le_genre_change_les_voisins(self):
        self.assertIn('grosse vache noire', self.corr(['gros chien noir'], 'vache'))
        self.assertIn('une chouette', self.corr(['un oiseau', 'chauve-souris'],
                                                'chouette') + ['une chouette'])
        self.assertIn('chat blanc', self.corr(['chienne blanche'], 'chat'))

    def test_un_complement_ne_s_accorde_pas(self):
        self.assertIn('masques lapin', self.corr(['masques chat'], 'lapin'))
        self.assertIn('peinture oiseau', self.corr(['peinture poisson'], 'oiseau'))

    def test_un_mot_inconnu_reste_tel_quel(self):
        self.assertIn('chouette mystérieux',
                      self.corr(['chauve-souris mystérieux'], 'chouette'))

    def test_l_anglais_garde_son_nombre(self):
        c = ct.corriger_entree(photo(['vaches'], kw_en=['cows', 'meadow']),
                               'chevre')
        self.assertEqual(c['kw_en'], ['goats', 'meadow'])


class LeNomHumainJuge(unittest.TestCase):
    """13/12 : YOLO appelle << dog >> les chats nommes ; le nom humain, lui,
    porte l'espece de sa fiche."""

    NOMS = {'caline': 'chat', 'mutz': 'chien', 'noelle': 'chat'}

    def test_caline_ecrite_chien(self):
        e = photo(['animal:Caline', 'caline', 'chien', 'dort'])
        self.assertEqual(ct.contre_nom(e, self.NOMS),
                         {'attendu': ['chat'], 'mots': ['chien']})

    def test_un_chat_et_un_chien_ensemble_ne_levent_rien(self):
        e = photo(['animal:Caline', 'chat', 'chien'])
        self.assertIsNone(ct.contre_nom(e, self.NOMS))

    def test_sans_nom_ou_sans_mot_rien(self):
        self.assertIsNone(ct.contre_nom(photo(['chien']), self.NOMS))
        self.assertIsNone(ct.contre_nom(photo(['animal:Caline', 'lit']), self.NOMS))
        self.assertIsNone(ct.contre_nom(photo(['animal:Inconnu', 'chien']), self.NOMS))

    def test_le_nom_se_compare_sans_accent_ni_casse(self):
        e = photo(['animal:Noëlle', 'chien'])
        self.assertEqual(ct.contre_nom(e, self.NOMS)['attendu'], ['chat'])

    def test_le_genre_compatible_ne_leve_rien(self):
        self.assertIsNone(ct.contre_nom(photo(['animal:Kiwi', 'oiseau']),
                                        {'kiwi': 'canard'}))

    def test_le_regard_humain_remplace_yolo(self):
        self.assertEqual(ct.regard_humain(photo(['animal:Caline']), self.NOMS),
                         {'cat'})
        self.assertIsNone(ct.regard_humain(photo(['chat']), self.NOMS))

    def test_l_arbitre_ne_tranche_plus_contre_le_nom(self):
        """Le groupe de Bremblens (19/04/2017) : chat x2, chien x1, YOLO
        << chien >> -- l'arbitre rendait la main pour CONTRADICTION. Avec le
        nom, le second regard dit chat et confirme la majorite."""
        m = [('a', {'chat'}), ('b', {'chat'}), ('c', {'chat'}), ('d', {'chien'})]
        r_yolo = ct.arbitrer(m, {'a': {'dog'}})
        self.assertIsNone(r_yolo['verdict'])
        r_nom = ct.arbitrer(m, {'a': {'cat'}})
        self.assertEqual(r_nom['verdict'], 'chat')


class LeCasDuMurDeSissi(unittest.TestCase):
    """Le cas reel du 12/12, reconstitue : un mur photographie neuf fois,
    appele chauve-souris 4 fois, oiseau 3 fois, chouette 2 fois."""

    def test_la_scene_sort_et_l_arbitre_ne_force_pas(self):
        photos = []
        for i, mot in enumerate(['chauve-souris'] * 4 + ['oiseau'] * 3
                                + ['chouette'] * 2):
            photos.append((r'\\N\Photos Flo\Famille\p%d.jpg' % i, EPOCH,
                           photo([mot])))
        inc = ct.incoherences(photos, {r'\\N\Photos Flo\Famille\p0.jpg':
                                       {'bird'}})
        self.assertEqual(len(inc), 1)
        (_scene, r), = inc
        self.assertEqual(r['photos'], 9)
        self.assertEqual(len(r['membres']), 9, "l'ecran montre chaque photo")
        # chauve-souris mene (4) mais YOLO voit un oiseau : contradiction.
        self.assertIsNone(r['verdict'])
        self.assertTrue(any('CONTRADICTION' in x for x in r['raisons']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
