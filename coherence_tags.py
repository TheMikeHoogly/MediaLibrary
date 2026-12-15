#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
La COHÉRENCE des tags — une scène, un sujet, un seul mot
──────────────────────────────────────────────────────────────────────────────

CE QUE LE 12/12 A MONTRÉ

Le 6ᵉ axe (les mots écrits) a rendu cherchable ce que le tagueur écrit — et du
même coup VISIBLE ce qu'il écrit de travers. Les 15 photos de
`q=chauve-souris`, dépouillées une par une : 1 vraie chauve-souris, 4 symboles
justes (lampe, ombre), 1 porte-clés… et **9 fois le même mur**, photographié
le 10 mai 2026 devant lequel posent Sissi, Val et Flo. Sur ces neuf, le
tagueur écrit « chauve-souris » 4 fois, « oiseau » 3 fois, « chouette » 2 fois
— et trois photos portent DEUX de ces mots à la fois.

**Le défaut n'est donc pas « il se trompe », c'est « il n'est pas CONSTANT ».**
Et c'est une très bonne nouvelle : une erreur demande un œil humain, une
INCOHÉRENCE se calcule. Le même sujet, photographié cinq fois de suite, ne
change pas d'espèce entre deux déclenchements.

LA RÈGLE, ET CE QU'ELLE REFUSE DE FAIRE

  * **Une SCÈNE** = un dossier, un jour. C'est la plus petite unité où l'on
    peut affirmer « c'est le même sujet » sans regarder l'image. Deux dossiers
    différents le même jour font deux scènes : mieux vaut rater une
    incohérence que d'en inventer une.
  * **Une INCOHÉRENCE** = dans une scène, au moins deux ESPÈCES nommées qui ne
    sont pas la même bête. « chouette » et « hibou » ne comptent pas (même
    famille) ; « chouette » et « chauve-souris », si.
  * **L'ARBITRE ne tranche que s'il a DEUX raisons** : la majorité des photos
    de la scène, et un second regard INDÉPENDANT (YOLO) qui ne la contredit
    pas. C'est la leçon du 20/08 : la concordance de deux regards vaut mieux
    qu'un score de confiance. Quand les deux se contredisent, ou que la
    majorité est trop mince, **il REFUSE** et laisse la scène à l'humain.
  * **Il ne corrige RIEN lui-même.** Il propose. L'écriture dans l'index passe
    par le serveur, écrivain unique, et reste un geste réversible — le projet
    a déjà rejeté un correcteur automatique le 08/08 (18 % de faux rejets) :
    ce n'est pas l'intelligence qui manquait, c'est le droit de se tromper
    sans recours.

CE QU'IL NE FAIT PAS

Aucune écriture, aucun NAS, aucun modèle. Module PUR : il reçoit les entrées,
il rend des propositions. Le banc `mesure_incoherence_tagueur.py` l'appelle
sur une COPIE de la base ; le serveur l'appellera le jour où l'on câblera la
correction.
"""

import re
import unicodedata
from collections import Counter, defaultdict

__all__ = ['FAMILLES', 'GENRES', 'ESPECE_PAR_MOT', 'LABEL_YOLO',
           'MAJORITE_MIN', 'compatibles',
           'mots_despece', 'scene_de', 'grouper_en_scenes', 'arbitrer',
           'incoherences', 'sous_scenes', 'SEUIL_MEME_SUJET',
           'EN_PAR_FAMILLE', 'mot_affiche', 'corriger_entree',
           'mot_libre_valide', 'verdict_de', 'reappliquer', 'mots_retires',
           'effacer_mots', 'SEUIL_VOISIN_COCHE', 'SEUIL_VOISIN_MONTRE',
           'accorder', 'especes_nommees', 'contre_nom', 'regard_humain']

# Les ESPÈCES que le tagueur nomme, et leurs variantes — une famille = une
# bête. Deux mots d'une même famille ne se contredisent jamais ; deux mots de
# familles différentes, dans une même scène, sont une incohérence.
#
# Cette liste est volontairement COURTE et sûre. Elle ne prétend pas couvrir
# le vocabulaire (16 479 mots) : elle couvre ce qui se confond. Tout ce qui
# n'y est pas ne produit aucune alerte — le chiffre rendu est donc un
# PLANCHER, et le banc le dit.
FAMILLES = {
    'chat': ('chat', 'chats', 'chaton', 'chatons', 'chatte'),
    'chien': ('chien', 'chiens', 'chiot', 'chiots', 'chienne'),
    'chouette': ('chouette', 'chouettes', 'hibou', 'hiboux'),
    'chauve-souris': ('chauve-souris', 'chauves-souris'),
    'oiseau': ('oiseau', 'oiseaux', 'oisillon'),
    'cheval': ('cheval', 'chevaux', 'poney', 'poneys', 'jument'),
    'vache': ('vache', 'vaches', 'taureau', 'veau', 'veaux', 'bovin'),
    'mouton': ('mouton', 'moutons', 'brebis', 'agneau', 'agneaux'),
    'chevre': ('chevre', 'chevres', 'bouc', 'chevreau'),
    'lapin': ('lapin', 'lapins', 'lievre'),
    'ecureuil': ('ecureuil', 'ecureuils'),
    'renard': ('renard', 'renards'),
    'cerf': ('cerf', 'cerfs', 'biche', 'biches', 'chevreuil'),
    'singe': ('singe', 'singes', 'macaque', 'gorille'),
    'tortue': ('tortue', 'tortues'),
    'poisson': ('poisson', 'poissons'),
    'papillon': ('papillon', 'papillons'),
    'canard': ('canard', 'canards', 'cane', 'caneton'),
    'poule': ('poule', 'poules', 'coq', 'poussin', 'poulet'),
    'cygne': ('cygne', 'cygnes'),
    'ane': ('ane', 'anes', 'anon'),
    'cochon': ('cochon', 'cochons', 'porc', 'truie'),
}

# « oiseau » est le GENRE de « chouette » et de « canard » : les opposer
# crierait au loup sur toute photo d'oiseau un peu bavarde. On ne compare
# donc jamais un genre à l'une de ses espèces.
GENRES = {'oiseau': {'chouette', 'canard', 'poule', 'cygne'}}

ESPECE_PAR_MOT = {m: esp for esp, mots in FAMILLES.items() for m in mots}

# Ce que YOLO sait voir, pour celles qu'il sait voir. Son silence ne prouve
# rien : il ne connaît que six bêtes et ne détecte pas un dessin sur un mur.
LABEL_YOLO = {'cat': 'chat', 'dog': 'chien', 'bird': 'oiseau',
              'cow': 'vache', 'horse': 'cheval', 'sheep': 'mouton'}

# En dessous, « la majorité » n'est qu'un écart de une photo : on ne tranche
# pas un sujet sur un écart de une.
MAJORITE_MIN = 2

_SEPARE = re.compile(r'[^a-z0-9]+')


def _norm(txt):
    s = unicodedata.normalize('NFD', str(txt or '').lower())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')


def mots_despece(entree):
    """Les ESPÈCES nommées par le tagueur sur cette photo (famille canonique).

    Lit `kw_fr`, `kw_en` et `desc` — les trois sources du 6ᵉ axe. Le mot doit
    être ENTIER : « chatoyant » n'est pas un chat."""
    if not isinstance(entree, dict) or entree.get('failed'):
        return set()
    desc = _norm(entree.get('desc') or '')
    v = entree.get('verdict_espece')
    if v:
        # 13/12 : la description n'est pas réécrite, et elle disait encore
        # l'animal qu'un humain avait déclaré faux — le détecteur le relisait,
        # le groupe revenait, la photo se « corrigeait » à vide. La
        # description perd donc les familles retirées ; les MOTS-CLÉS, eux,
        # restent lus en entier : c'est là qu'un re-tagging réécrirait l'erreur,
        # et `reappliquer` doit la voir pour la défaire.
        desc = effacer_mots(desc, mots_retires(v))
    texte = _norm(' | '.join(
        [str(x) for x in (entree.get('kw_fr') or [])] +
        [str(x) for x in (entree.get('kw_en') or [])])) + ' | ' + desc
    jetons = set(_SEPARE.split(texte)) - {''}
    out = set()
    for mot, esp in ESPECE_PAR_MOT.items():
        if _SEPARE.search(mot):            # composé : on cherche la suite
            if re.search(r'(?<![a-z0-9])' + re.escape(mot) + r'(?![a-z0-9])',
                         texte):
                out.add(esp)
        elif mot in jetons:
            out.add(esp)
    return out


def compatibles(a, b):
    """Ces deux espèces peuvent-elles désigner la même bête ?

    Identiques, ou l'une est le GENRE de l'autre. YOLO ne connaît que `bird` :
    il dit « oiseau » là où le tagueur dit « chouette », et prendre ça pour
    une contradiction ferait rendre la main sur tous les cas que ce second
    regard sait justement trancher. Attrapé par un banc, le 12/12."""
    if a == b:
        return True
    for genre, filles in GENRES.items():
        if a == genre and b in filles:
            return True
        if b == genre and a in filles:
            return True
    return False


def _sans_genre(especes):
    """Retire un GENRE quand une de ses espèces est présente : « oiseau » et
    « chouette » sur la même photo ne sont pas deux bêtes."""
    out = set(especes)
    for genre, filles in GENRES.items():
        if genre in out and (out & filles):
            out.discard(genre)
    return out


def _precis(especes):
    """Les espèces qu'une photo AFFIRME : sans ses genres, sauf si elle ne
    dit qu'un genre."""
    precises = {x for x in especes if x not in GENRES}
    return precises or set(especes)


def _se_contredisent(a, b):
    """Deux photos se contredisent si AUCUNE espèce de l'une n'est compatible
    avec une espèce de l'autre."""
    return not any(compatibles(x, y) for x in a for y in b)


def _divergentes(membres, tete):
    """Les photos qui ne nomment rien de compatible avec `tete`. Une photo
    « oiseau » n'est pas divergente d'un verdict « canard » : on ne la
    corrigera pas, elle n'a rien de faux."""
    return [c for c, e in membres
            if not any(compatibles(x, tete) for x in e)]


def scene_de(cle, epoch, separateur='\\'):
    """`(dossier, jour)` — l'unité où l'on peut dire « même sujet » sans voir
    l'image. `None` si la photo n'a pas de date crédible : sans jour, une
    scène n'existe pas, et deviner en ferait une fausse."""
    if not epoch:
        return None
    import time
    dossier = cle.replace('/', separateur).rsplit(separateur, 1)[0]
    return (dossier, time.strftime('%Y-%m-%d', time.localtime(epoch)))


def grouper_en_scenes(photos):
    """`{(dossier, jour): [(clé, {espèces})]}` depuis `[(clé, epoch, entrée)]`."""
    scenes = defaultdict(list)
    for cle, epoch, entree in photos:
        s = scene_de(cle, epoch)
        if s is None:
            continue
        esp = _sans_genre(mots_despece(entree))
        if esp:
            scenes[s].append((cle, esp))
    return scenes


def arbitrer(membres, vu_par_yolo=None):
    """Que faut-il dire de cette scène ? Rend un dict, ou `None` si elle est
    cohérente.

    `membres` : `[(clé, {espèces})]`. `vu_par_yolo` : `{clé: {espèces}}` — le
    second regard, qui n'a le droit de parler que de ce qu'il sait voir.

    L'arbitre ne tranche qu'avec DEUX raisons concordantes. Sans quoi il rend
    `verdict=None` et la scène part chez l'humain : un correcteur qui se
    trompe sans recours a déjà été rejeté une fois (08/08, 18 % de faux
    rejets)."""
    # Ce qu'une photo AFFIRME : ses espèces précises. Un genre n'est retenu
    # que s'il est son SEUL mot (imprécision pure). À côté d'une espèce, il
    # n'engage rien — et le laisser parler masquait le cas fondateur : la
    # photo « chauve-souris + oiseau » du mur de Sissi devenait compatible
    # avec les « chouette » par son « oiseau » (13/12, mesuré : le mur avait
    # disparu de la sortie).
    membres = [(c, _precis(e)) for c, e in membres]
    presentes = set()
    for _c, e in membres:
        presentes |= e
    if len(presentes) < 2 or len(membres) < 2:
        return None                        # cohérente : rien à dire

    # Une CONTRADICTION exige deux photos du même sujet dont les espèces sont
    # DISJOINTES. Mesuré le 12/12 : sans cette condition, une photo qui dit
    # « un chat et un chien » suffisait à faire crier la règle — 39 scènes
    # « chat / chien » dont aucune n'était une incohérence. Elles LISTENT deux
    # bêtes, elles n'en nomment pas deux fois la même.
    #
    # Et « disjoint » se juge par COMPATIBILITÉ, pas par égalité des mots :
    # une photo « oiseau » et une photo « canard » ne se contredisent pas,
    # l'une est seulement moins précise. Mesuré le 13/12 : sans ça, les TROIS
    # scènes que l'arbitre « tranchait » étaient oiseau/canard ou
    # oiseau/poule, et son verdict « oiseau » aurait EFFACÉ « canard ».
    if not any(_se_contredisent(a, b)
               for i, (_ca, a) in enumerate(membres)
               for _cb, b in membres[i + 1:]):
        return None

    compte = Counter()
    for _c, e in membres:
        for x in e:
            compte[x] += 1
    # Un GENRE s'ABSTIENT quand une de ses espèces est dans le groupe : il ne
    # vote ni pour ni contre elle. Sans quoi « oiseau ×3 » battrait
    # « canard ×1 » et le verdict serait le mot le MOINS précis.
    jugeant = Counter({x: n for x, n in compte.items()
                       if not (x in GENRES and set(compte) & GENRES[x])})
    classement = jugeant.most_common()
    if len(classement) < 2:
        return None
    tete, n_tete = classement[0]
    second, n_second = classement[1]

    yolo = Counter()
    for cle, _e in membres:
        for lab in (vu_par_yolo or {}).get(cle, ()):
            esp = LABEL_YOLO.get(lab)
            if esp:
                yolo[esp] += 1

    raisons, verdict = [], None
    majorite_nette = (n_tete - n_second) >= MAJORITE_MIN
    if majorite_nette:
        raisons.append(f"majorité de la scène : {tete} ({n_tete}) "
                       f"contre {second} ({n_second})")
    if yolo:
        vu = yolo.most_common(1)[0][0]
        if compatibles(vu, tete):
            raisons.append(f"second regard (YOLO) : {vu} sur "
                           f"{yolo[vu]} photo(s)")
        else:
            # Les deux regards se contredisent : surtout ne pas trancher.
            raisons.append(f"CONTRADICTION — YOLO voit {vu}, les mots disent "
                           f"{tete} : l'humain tranche")
            return {'especes': dict(compte), 'verdict': None,
                    'raisons': raisons, 'photos': len(membres),
                    'divergentes': _divergentes(membres, tete)}
    if len(raisons) >= 2:
        verdict = tete
    elif majorite_nette and not yolo:
        # Une seule raison : on la DIT, on ne l'applique pas.
        raisons.append("un seul regard : proposition, pas correction")
    return {'especes': dict(compte), 'verdict': verdict, 'raisons': raisons,
            'photos': len(membres),
            'divergentes': _divergentes(membres, tete)}


# Le cosinus au-dessus duquel deux photos montrent LE MÊME SUJET. Ce n'est
# pas le seuil des doublons (> 0,98, qui veut dire « la même image ») : on
# cherche neuf prises du même mur, pas deux copies d'un fichier.
SEUIL_MEME_SUJET = 0.90


def sous_scenes(membres, vecteurs, seuil=SEUIL_MEME_SUJET):
    """Découpe une scène en groupes de photos qui montrent LE MÊME SUJET.

    **Pourquoi ce découpage existe** (12/12). La première version groupait par
    dossier et par jour, et trouvait 236 « incohérences » — dont 47 fois
    « chat / chien ». Une maison qui a un chat et un chien n'est pas
    incohérente : le calendrier ne dit pas le sujet. Mesuré, réfuté, corrigé
    le jour même.

    Ce qui dit le sujet, ce sont les PIXELS : deux photos dont les vecteurs
    SigLIP sont proches montrent la même chose. Neuf prises du même mur se
    groupent ; le chat du salon et le chien du jardin, non.

    Une photo sans vecteur reste SEULE — elle ne peut contredire personne.
    `numpy` est importé ICI, pas en tête : ce module doit rester lisible et
    testable sans lui."""
    if not vecteurs:
        return [membres]
    import numpy as np
    avec = [(c, e) for c, e in membres if vecteurs.get(c) is not None]
    sans = [(c, e) for c, e in membres if vecteurs.get(c) is None]
    if len(avec) < 2:
        return [[m] for m in membres]
    V = np.stack([vecteurs[c] for c, _e in avec]).astype(np.float32)
    n = np.linalg.norm(V, axis=1, keepdims=True)
    V = V / np.where(n == 0, 1.0, n)
    S = V @ V.T
    # Union-find : la proximité se propage (A~B, B~C ⇒ même sujet), ce qui
    # est exactement ce qu'on veut d'une rafale prise en tournant autour.
    parent = list(range(len(avec)))

    def racine(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(avec)):
        for j in range(i + 1, len(avec)):
            if S[i, j] >= seuil:
                ri, rj = racine(i), racine(j)
                if ri != rj:
                    parent[rj] = ri
    groupes = {}
    for i, m in enumerate(avec):
        groupes.setdefault(racine(i), []).append(m)
    return list(groupes.values()) + [[m] for m in sans]


def incoherences(photos, vu_par_yolo=None, vecteurs=None,
                 seuil=SEUIL_MEME_SUJET):
    """`[(scène, rapport)]` — les groupes de photos du MÊME SUJET qui se
    contredisent.

    Sans `vecteurs`, la scène entière est jugée d'un bloc — c'est la version
    du calendrier, qui crie au loup sur toute maison à chat et à chien. Avec,
    chaque scène est d'abord découpée par ce que montrent les PIXELS."""
    out = []
    for scene, membres in sorted(grouper_en_scenes(photos).items()):
        for groupe in sous_scenes(membres, vecteurs, seuil):
            r = arbitrer(groupe, vu_par_yolo)
            if r is not None:
                r['membres'] = groupe      # [(clé, {espèces})] : ce que
                out.append((scene, r))     # l'écran montre, photo par photo
    return out


# ─── LA CORRECTION — ce qu'on fait d'une fiche quand l'humain a tranché ─────
#
# Choix de Mike, 13/12 (« fais au mieux ») : on corrige les MOTS-CLÉS
# (`kw_fr`, `kw_en`), on laisse la DESCRIPTION telle quelle — réécrire une
# phrase libre par substitution fabriquerait du charabia — et on MARQUE la
# photo `a_redecrire` pour le re-tagging incrémental. Les noms humains
# (`personne:`, `animal:`) ne sont jamais touchés : ils contiennent « : ».

# L'anglais du tagueur, famille par famille. Sert à la CORRECTION seulement :
# la détection reste française (un « bat » de baseball ne doit pas lever
# d'alerte), mais une photo corrigée de chauve-souris en chouette ne doit pas
# garder « bat » dans `kw_en`, que le 6ᵉ axe lit aussi.
EN_PAR_FAMILLE = {
    'chat': ('cat', 'cats', 'kitten', 'kittens'),
    'chien': ('dog', 'dogs', 'puppy', 'puppies'),
    'chouette': ('owl', 'owls'),
    'chauve-souris': ('bat', 'bats'),
    'oiseau': ('bird', 'birds'),
    'cheval': ('horse', 'horses', 'pony', 'ponies'),
    'vache': ('cow', 'cows', 'cattle', 'bull', 'calf'),
    'mouton': ('sheep', 'lamb', 'lambs'),
    'chevre': ('goat', 'goats'),
    'lapin': ('rabbit', 'rabbits', 'hare', 'bunny'),
    'ecureuil': ('squirrel', 'squirrels'),
    'renard': ('fox', 'foxes'),
    'cerf': ('deer', 'stag', 'doe'),
    'singe': ('monkey', 'monkeys', 'ape', 'gorilla', 'macaque'),
    'tortue': ('turtle', 'turtles', 'tortoise'),
    'poisson': ('fish', 'fishes'),
    'papillon': ('butterfly', 'butterflies', 'moth'),
    'canard': ('duck', 'ducks', 'duckling'),
    'poule': ('chicken', 'chickens', 'hen', 'rooster', 'chick'),
    'cygne': ('swan', 'swans'),
    'ane': ('donkey', 'donkeys'),
    'cochon': ('pig', 'pigs', 'hog'),
}

# Les familles sont écrites SANS accent (comparaison normalisée) ; le mot posé
# dans une fiche, lui, s'écrit comme en français.
_AFFICHAGE = {'chevre': 'chèvre', 'ane': 'âne', 'ecureuil': 'écureuil'}


def mot_affiche(espece):
    return _AFFICHAGE.get(espece, espece)


def _remplacer(liste, fautifs, bon, accord=None):
    """Remplace chaque mot FAUTIF (mot entier, comparaison normalisée) par
    `bon` dans une liste de mots-clés. Un mot-clé qui ne devient que `bon`
    alors que `bon` y est déjà disparaît. `bon=None` : le mot-clé fautif
    part EN ENTIER — « petit chat blanc » sans « chat » ne voudrait plus rien
    dire. Rend `(nouvelle, retirés)`."""
    out, retires = [], []
    for kw in liste:
        s = str(kw)
        if ':' in s:                       # nom humain : sacré
            out.append(kw)
            continue
        morceaux = re.split(r'(\s+)', s)
        change = False
        for i, m in enumerate(morceaux):
            nu = _norm(m).strip('.,;!?()"\'')
            if nu and nu in fautifs:
                morceaux[i] = bon if accord is None else accord(nu, bon)
                change = True
        if change and accord is not None and bon is not None:
            morceaux = _accorder_voisins(morceaux, fautifs)
        if change and bon is None:
            retires.append(s)
            continue
        if change:
            retires.append(s)
            neuf = ''.join(morceaux)
            if _norm(neuf) not in {_norm(x) for x in out}:
                out.append(neuf)
        elif _norm(s) not in {_norm(x) for x in out}:
            out.append(kw)
    return out, retires


# Le mot LIBRE que l'humain tape quand ce n'est AUCUNE des bêtes nommées
# (13/12 : deux « petits ours en peluche », appelés chat et chien, et que
# YOLO voyait « cat »). Court, des lettres, jamais « : » — un mot-clé
# ordinaire ne doit pas pouvoir se faire passer pour un nom humain.
_MOT_LIBRE = re.compile(r"^[^\W\d_](?:[^\W_]|[ '\-])*$")


def mot_libre_valide(mot):
    m = ' '.join(str(mot or '').split())
    if not m:
        return ''
    if len(m) > 40 or not _MOT_LIBRE.match(m):
        raise ValueError(f"mot refusé : {m!r} (lettres, espaces, ' et - ; "
                         "40 caractères au plus)")
    return m


def corriger_entree(entree, garder, mot=None, seulement=None):
    """Ce que devient une fiche quand l'humain dit « c'est un `garder` ».

    Rend `{'a_corriger', 'kw_fr', 'kw_en', 'xmp_del', 'xmp_add',
    'fautives'}`. Une photo qui ne nomme rien d'INCOMPATIBLE avec `garder`
    n'a rien de faux (« oiseau » sur un verdict « chouette ») : elle n'est
    pas touchée. Les espèces fautives sont celles que la photo AFFIRME
    (`_precis`) et qui ne peuvent pas être `garder`.

    `xmp_del` / `xmp_add` : ce que le FICHIER doit perdre et gagner. Le XMP
    porte une seule liste, `kw_fr + kw_en` ; on compare donc les unions."""
    # `garder` vide : AUCUNE des bêtes nommées. Chaque espèce que la photo
    # nomme est fausse, genre compris ; `mot` (facultatif) prend leur place
    # en français, l'anglais perd seulement les siens — on ne traduit pas
    # un mot libre.
    aucun = not garder
    if not aucun and garder not in FAMILLES:
        raise ValueError(f"espèce inconnue : {garder}")
    mot = mot_libre_valide(mot) if aucun else ''
    vide = {'a_corriger': False, 'kw_fr': None, 'kw_en': None,
            'xmp_del': [], 'xmp_add': [], 'fautives': []}
    if not isinstance(entree, dict) or entree.get('failed'):
        return vide
    if aucun:
        fautives = sorted(mots_despece(entree))
    else:
        fautives = sorted(x for x in _precis(mots_despece(entree))
                          if not compatibles(x, garder))
    if seulement is not None:
        # Hors du groupe que l'humain a regardé (le même sujet, le tagueur qui
        # repasse), seules les familles qu'il a DÉCLARÉES fausses se
        # corrigent. 13/12 : la chambre corrigée poisson → oiseau attirait les
        # chiens bien réels d'une plage du même jour, parce que « chien »
        # n'est pas compatible avec « oiseau ».
        fautives = [x for x in fautives if x in set(seulement)]
    if not fautives:
        return vide
    if aucun:
        bon_fr, bon_en = (mot or None), None
    else:
        bon_fr, bon_en = mot_affiche(garder), EN_PAR_FAMILLE[garder][0]
    fr_fautifs = {m for f in fautives for m in FAMILLES[f]}
    en_fautifs = {m for f in fautives for m in EN_PAR_FAMILLE.get(f, ())}
    kw_fr0 = list(entree.get('kw_fr') or [])
    kw_en0 = list(entree.get('kw_en') or [])
    acc_fr = (lambda nu, bon: accorder(nu, garder)) if not aucun else None
    acc_en = (lambda nu, bon: _accorder_en(nu, garder)) if not aucun else None
    kw_fr, _r1 = _remplacer(kw_fr0, fr_fautifs, bon_fr, acc_fr)
    kw_en, _r2 = _remplacer(kw_en0, en_fautifs, bon_en, acc_en)
    # Le mot juste doit être là, même quand le faux ne vivait que dans la
    # description : la recherche doit trouver la bête, pas seulement perdre
    # l'autre.
    if aucun:
        if mot and _norm(mot) not in {_norm(x) for x in kw_fr}:
            kw_fr.append(mot)
    else:
        if garder not in mots_despece({'kw_fr': kw_fr}):
            kw_fr.append(bon_fr)
        if not any(_norm(x) in EN_PAR_FAMILLE[garder] for x in kw_en):
            kw_en.append(bon_en)
    avant = {_norm(x): str(x) for x in kw_fr0 + kw_en0}
    apres = {_norm(x): str(x) for x in kw_fr + kw_en}
    return {'a_corriger': True, 'kw_fr': kw_fr, 'kw_en': kw_en,
            'xmp_del': [v for n, v in avant.items() if n not in apres],
            'xmp_add': [v for n, v in apres.items() if n not in avant],
            'fautives': fautives}


# ─── LE VERDICT — une décision humaine qui survit à la machine (13/12) ─────
#
# Revue du 13/12 : une correction n'était qu'une RÉÉCRITURE des mots-clés. Le
# tagueur, s'il repasse, reconstruit la fiche de zéro (seuls `personne:` et
# `animal:` sont repris) — il aurait effacé la correction, dans l'index ET
# dans le fichier, et le même modèle aurait réécrit « chauve-souris ». Une
# décision humaine doit survivre comme les noms : elle devient donc un FAIT
# de la photo, `verdict_espece`, que le tagueur RÉ-APPLIQUE après chaque
# passage, et que la recherche lit pour ignorer les mots retirés — y compris
# dans la description, qu'on ne réécrit pas.

def verdict_de(garder, mot, retire, par=None, quand=None):
    """Le verdict tel qu'il est rangé dans la fiche. `retire` : les familles
    que l'humain a déclarées fausses sur cette photo."""
    return {'garder': garder or '', 'mot': mot or '',
            'retire': sorted(set(retire or ())), 'par': par,
            'quand': round(quand, 3) if quand else None}


def reappliquer(entree, verdict):
    """`(kw_fr, kw_en)` après ré-application du verdict à une fiche — celle
    qu'un re-tagging vient de produire. Rien à corriger : les listes telles
    quelles. Un verdict illisible ne bloque jamais le tagueur."""
    kw_fr = list((entree or {}).get('kw_fr') or [])
    kw_en = list((entree or {}).get('kw_en') or [])
    if not isinstance(verdict, dict):
        return kw_fr, kw_en
    retire = verdict.get('retire')
    try:
        c = corriger_entree(entree, verdict.get('garder') or '',
                            verdict.get('mot') or '',
                            seulement=retire if retire else None)
    except ValueError:
        return kw_fr, kw_en
    if not c['a_corriger']:
        return kw_fr, kw_en
    return c['kw_fr'], c['kw_en']


def mots_retires(verdict):
    """Les mots NORMALISÉS (minuscules, sans accent) que la recherche doit
    ignorer sur une photo : toutes les variantes, françaises et anglaises,
    des familles que le verdict retire."""
    if not isinstance(verdict, dict):
        return set()
    out = set()
    for f in verdict.get('retire') or ():
        out |= set(FAMILLES.get(f, ()))
        out |= set(EN_PAR_FAMILLE.get(f, ()))
    return out


def effacer_mots(texte, mots):
    """Retire de `texte` (déjà normalisé) chaque mot ENTIER de `mots` — les
    composés comme « chauve-souris » compris. Le reste du texte ne bouge
    pas : seul le mot retiré par l'humain devient introuvable."""
    if not texte or not mots:
        return texte
    for m in sorted(mots, key=len, reverse=True):
        texte = re.sub(r'(?<![a-z0-9-])' + re.escape(m) + r'(?![a-z0-9-])',
                       ' ', texte)
    return texte


# LE MÊME SUJET n'est pas LA MÊME IMAGE (mesuré le 13/12). Les 8 autres
# photos du mur de Sissi, même jour, même mur, ont un cosinus de 0,797 à
# 0,881 avec la photo corrigée : trois femmes devant le mur d'un côté, une
# seule de l'autre. `SEUIL_MEME_SUJET` (0,90) dit « rafale » ; pour étendre
# un verdict il les rejetait toutes. Comme l'humain VOIT avant de valider :
#   ≥ COCHE  — proposée cochée (calé sous le minimum du mur ; PROVISOIRE,
#              un seul sujet mesuré) ;
#   ≥ MONTRE — montrée décochée, « à regarder » (la lampe : 0,614) ;
#   en dessous — pas montrée.
SEUIL_VOISIN_COCHE = 0.78
SEUIL_VOISIN_MONTRE = 0.60


# ─── LES ACCORDS (13/12) ─────────────────────────────────────────────────────
#
# Mesuré sur les 31 premières corrections de Mike : 3 mots-clés mal accordés
# sur 2 photos — « petit chiot » → « petit chèvre », « vaches au repos » →
# « chèvre au repos ». Le NOMBRE suit le mot remplacé ; le GENRE est celui de
# la nouvelle bête et se propage aux adjectifs et déterminants DU MÊME
# mot-clé — par une table courte : un mot qu'elle ne connaît pas reste tel
# quel (mieux vaut un accord manqué qu'un mot inventé).

_FORMES = {   # famille → (singulier, pluriel), comme on l'écrit
    'chat': ('chat', 'chats'), 'chien': ('chien', 'chiens'),
    'chouette': ('chouette', 'chouettes'),
    'chauve-souris': ('chauve-souris', 'chauves-souris'),
    'oiseau': ('oiseau', 'oiseaux'), 'cheval': ('cheval', 'chevaux'),
    'vache': ('vache', 'vaches'), 'mouton': ('mouton', 'moutons'),
    'chevre': ('chèvre', 'chèvres'), 'lapin': ('lapin', 'lapins'),
    'ecureuil': ('écureuil', 'écureuils'), 'renard': ('renard', 'renards'),
    'cerf': ('cerf', 'cerfs'), 'singe': ('singe', 'singes'),
    'tortue': ('tortue', 'tortues'), 'poisson': ('poisson', 'poissons'),
    'papillon': ('papillon', 'papillons'), 'canard': ('canard', 'canards'),
    'poule': ('poule', 'poules'), 'cygne': ('cygne', 'cygnes'),
    'ane': ('âne', 'ânes'), 'cochon': ('cochon', 'cochons'),
}
_FEMININES = {'chouette', 'chauve-souris', 'vache', 'chevre', 'tortue', 'poule'}
# Les variantes AU PLURIEL et AU FÉMININ (formes normalisées, sans accent).
_VAR_PLURIEL = {
    'chats', 'chatons', 'chiens', 'chiots', 'chouettes', 'hiboux',
    'chauves-souris', 'oiseaux', 'chevaux', 'poneys', 'vaches', 'veaux',
    'moutons', 'agneaux', 'chevres', 'lapins', 'ecureuils', 'renards',
    'cerfs', 'biches', 'singes', 'tortues', 'poissons', 'papillons',
    'canards', 'poules', 'cygnes', 'anes', 'cochons'}
_VAR_FEMININ = {
    'chatte', 'chienne', 'chouette', 'chouettes', 'chauve-souris',
    'chauves-souris', 'vache', 'vaches', 'brebis', 'chevre', 'chevres',
    'biche', 'biches', 'tortue', 'tortues', 'cane', 'poule', 'poules',
    'truie', 'jument', 'chevrette'}
_EN_FORMES = {f: (v[0], v[1] if len(v) > 1 else v[0])
              for f, v in EN_PAR_FAMILLE.items()}
_EN_FORMES['mouton'] = ('sheep', 'sheep')
_EN_FORMES['poisson'] = ('fish', 'fish')
_EN_FORMES['cerf'] = ('deer', 'deer')

# Adjectifs et déterminants : (masc. sing., fém. sing., masc. pl., fém. pl.).
_ADJ = [
    ('petit', 'petite', 'petits', 'petites'), ('grand', 'grande', 'grands', 'grandes'),
    ('gros', 'grosse', 'gros', 'grosses'), ('blanc', 'blanche', 'blancs', 'blanches'),
    ('noir', 'noire', 'noirs', 'noires'), ('brun', 'brune', 'bruns', 'brunes'),
    ('gris', 'grise', 'gris', 'grises'), ('roux', 'rousse', 'roux', 'rousses'),
    ('beau', 'belle', 'beaux', 'belles'), ('vieux', 'vieille', 'vieux', 'vieilles'),
    ('mignon', 'mignonne', 'mignons', 'mignonnes'), ('doux', 'douce', 'doux', 'douces'),
    ('bleu', 'bleue', 'bleus', 'bleues'), ('vert', 'verte', 'verts', 'vertes'),
    ('rouge', 'rouge', 'rouges', 'rouges'), ('jaune', 'jaune', 'jaunes', 'jaunes'),
    ('jeune', 'jeune', 'jeunes', 'jeunes'), ('sauvage', 'sauvage', 'sauvages', 'sauvages'),
    ('endormi', 'endormie', 'endormis', 'endormies'),
    ('couché', 'couchée', 'couchés', 'couchées'), ('assis', 'assise', 'assis', 'assises'),
    ('allongé', 'allongée', 'allongés', 'allongées'), ('mort', 'morte', 'morts', 'mortes'),
    ('seul', 'seule', 'seuls', 'seules'), ('sculpté', 'sculptée', 'sculptés', 'sculptées'),
    ('peint', 'peinte', 'peints', 'peintes'), ('dessiné', 'dessinée', 'dessinés', 'dessinées'),
    ('un', 'une', 'des', 'des'), ('le', 'la', 'les', 'les'),
    ('ce', 'cette', 'ces', 'ces'), ('mon', 'ma', 'mes', 'mes'),
    ('son', 'sa', 'ses', 'ses'),
]
_ADJ_PAR_FORME = {}
for _t in _ADJ:
    for _i, _f in enumerate(_t):
        # (genre, nombre) — un ambigu (« gris », « rouge ») garde la PREMIÈRE
        # lecture ; il ne change de forme que si sa cible diffère.
        _ADJ_PAR_FORME.setdefault(_norm(_f), (_t, _i))


def _nombre(variante_nue):
    return 1 if variante_nue in _VAR_PLURIEL else 0


def accorder(variante_nue, garder):
    """La forme de `garder` au NOMBRE du mot remplacé : « vaches » → « chèvres »."""
    return _FORMES[garder][_nombre(variante_nue)]


def _accorder_en(mot_nu, garder):
    pluriel = mot_nu.endswith('s') and mot_nu not in ('bus',)
    return _EN_FORMES[garder][1 if pluriel else 0]


def _accorder_voisins(morceaux, fautifs):
    """Ré-accorde les adjectifs et déterminants du mot-clé au GENRE de la
    nouvelle bête — seulement quand le mot-clé ne nomme qu'UNE bête (« petit
    chien et grande vache » : on ne sait plus qui accorde quoi)."""
    noms = [i for i, m in enumerate(morceaux)
            if _norm(m).strip('.,;!?()"\'') in ESPECE_PAR_MOT
            or _norm(m) in {_norm(v) for f in _FORMES.values() for v in f}]
    if len(noms) != 1:
        return morceaux
    tete = _norm(morceaux[noms[0]])
    fam = next((f for f, v in _FORMES.items()
                if tete in {_norm(v[0]), _norm(v[1])}), None)
    if fam is None:
        return morceaux
    pl = 1 if tete == _norm(_FORMES[fam][1]) and tete != _norm(_FORMES[fam][0]) else 0
    fem = 1 if fam in _FEMININES else 0
    cible = {(0, 0): 0, (1, 0): 1, (0, 1): 2, (1, 1): 3}[(fem, pl)]
    out = list(morceaux)
    for i, m in enumerate(out):
        if i == noms[0] or not m.strip():
            continue
        t = _ADJ_PAR_FORME.get(_norm(m))
        if t is None:
            continue
        forme = t[0][cible]
        if _norm(forme) == _norm(m):
            continue                       # déjà accordé : on n'y touche pas
        if m[:1].isupper():
            forme = forme[:1].upper() + forme[1:]
        out[i] = forme
    return out


# ─── LE NOM HUMAIN, juge de l'espèce (13/12, mesuré) ────────────────────────
#
# `mesure_sources_erreurs_especes.py` : ni les mots de représentation (4
# erreurs), ni YOLO — il appelle « dog » 63 détections de chats que Mike a
# NOMMÉS (Caline, Yuri, Inti). Le signal sûr est l'animal NOMMÉ par un
# humain : sa fiche porte son espèce, décidée par un humain. Une photo
# « animal:Caline » dont le tagueur écrit « chien » sans jamais dire « chat »
# est une erreur à montrer — même seule, là où le détecteur de groupes, qui a
# besoin de deux photos qui se disputent, ne voit rien.

def especes_nommees(entree, especes_des_noms):
    """Les familles des animaux NOMMÉS sur cette photo (`animal:Nom`), selon
    `especes_des_noms` : `{nom normalisé: famille}`, tiré des fiches."""
    out = set()
    for w in (entree or {}).get('kw_fr') or []:
        w = str(w)
        if w.lower().startswith('animal:'):
            f = especes_des_noms.get(_norm(w[7:]))
            if f:
                out.add(f)
    return out


def contre_nom(entree, especes_des_noms):
    """`{'attendu': [...], 'mots': [...]}` si le tagueur nomme une bête et
    qu'AUCUN de ses mots n'est compatible avec un animal nommé ; sinon None.

    « chat, chien » sur une photo de Caline ne lève rien : un chat ET un chien
    peuvent poser ensemble. Seul l'oubli COMPLET de la bête nommée, remplacée
    par une autre, est une contradiction."""
    attendu = especes_nommees(entree, especes_des_noms)
    if not attendu:
        return None
    mots = _precis(mots_despece(entree))
    if not mots:
        return None
    if any(compatibles(m, a) for m in mots for a in attendu):
        return None
    return {'attendu': sorted(attendu), 'mots': sorted(mots)}


_ETIQUETTE_YOLO = {v: k for k, v in LABEL_YOLO.items()}


def regard_humain(entree, especes_des_noms):
    """Le second regard d'une photo, en étiquettes YOLO, quand un humain a
    NOMMÉ ses animaux : leur espèce, certaine. None sinon — on garde YOLO.
    Le 13/12, YOLO voyait « dog » sur les chats nommés : il ne peut pas être
    l'arbitre là où une décision humaine existe."""
    att = especes_nommees(entree, especes_des_noms)
    lab = {_ETIQUETTE_YOLO[f] for f in att if f in _ETIQUETTE_YOLO}
    return lab or None
