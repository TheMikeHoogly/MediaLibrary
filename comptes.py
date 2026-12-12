#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Les COMPTES — qui regarde, et comment on le prouve
───────────────────────────────────────────────────

Chantier 17, étape 4 (choix de Mike, 29/08/2026 : un mot de passe par compte).

LE FICHIER

`comptes.json`, à côté du serveur, HORS git (`.gitignore`) :

    { "secret": "<hex, 32 octets — signe les jetons>",
      "comptes": { "Mike": { "sel": "<hex>", "hache": "<hex>", "admin": true,
                             "cree_le": "2026-08-29 15:00:00" }, ... } }

Le NOM d'un compte est le nom de son dossier `Photos <Nom>` : c'est lui que
`auteurs.proprietaire_de` compare, lui que `visibilite.visible` compare. Un
compte « Flo » voit `Photos Flo\\PRIVE` ; un compte « Florine » ne le
verrait pas. L'admin est `auteurs.ADMIN` (Mike) — le drapeau `admin` du
fichier est là pour le jour où il y en a deux.

LE MOT DE PASSE

Jamais en clair, jamais réversible : PBKDF2-HMAC-SHA256, 300 000 tours, sel
de 16 octets par compte (bibliothèque standard, rien à installer). La
comparaison est à temps constant (`hmac.compare_digest`).

Le CHANGER pour soi exige l'ACTUEL (17/09) : une session ouverte ne doit pas
suffire à fermer la porte derrière soi. L'admin, lui, réinitialise sans le
connaître — le compte porte alors `temporaire`, levé quand son propriétaire
choisit le sien.

LE PARTAGE (chantier 19, brique 5 — tranché par Mike les 17 et 18/09)

Qui voit MES photos. Le partage se fait par PROPRIÉTAIRE, donc par dossier
`Photos <Nom>` — une exception photo par photo se fait avec le PRIVE.
**TROIS états, jamais deux**, et c'est le piège que ce champ existe pour
éviter : « liste vide » ne peut pas vouloir dire « tout le monde » pour les
comptes d'aujourd'hui et « personne » pour ceux de demain sans que ce soit
ÉCRIT quelque part.

    champ ABSENT    -> jamais réglé : tout le monde (Mike, Flo, Papa)
    []              -> réglé : personne
    ['Flo', 'Papa'] -> réglé : ceux-là

Un compte créé à partir du 18/09 part FERMÉ (`partage: []`) : à lui de cocher.
L'ADMIN N'EST PAS UN PASSE-PARTOUT ICI (choix de Mike, 18/09) : le partage est
un choix HUMAIN, comme le PRIVE — le passe-partout n'existe que pour les
verdicts de MACHINE, où une erreur rendrait une photo injugeable. Les fils de
fond (scan, tagging, sauvegarde) n'ont pas d'utilisateur et voient tout : rien
ne cesse d'être traité ni sauvegardé.

L'ADRESSE E-MAIL

Facultative, une par compte, posée par la personne elle-même dans « Mon
compte » (l'admin peut la poser aussi — il crée, supprime et réinitialise
déjà). Elle sert à SAVOIR À QUI ÉCRIRE quand quelqu'un est bloqué dehors : le
serveur n'envoie rien, et n'a ni compte SMTP ni secret de plus. Elle est
visible de son propriétaire et de l'admin, de personne d'autre — donc jamais
dans une page qu'un autre compte peut lire. Elle vit dans `comptes.json`,
hors git, hors XMP.

LA SESSION

Un jeton signé, pas une table de sessions : `<nom>|<expire>|<hmac>`, HMAC
du secret du fichier. Il survit au redémarrage du serveur (le secret est sur
disque), expire en 30 jours, et se révoque pour tout le monde en changeant le
secret. Un jeton n'est valable que si le compte existe encore.

LA PORTE

`porte(chemin, nom)` dit ce que fait le serveur pour une requête :
  - 'ouvert' : rien à vérifier (page de connexion, `/api/serveur` pour les
    agents locaux, les fichiers statiques de l'UI) ;
  - 'ok' : un compte est là ;
  - 'connexion' : une PAGE sans compte -> rediriger vers /connexion ;
  - 'refus' : une API sans compte -> 401.
TANT QU'AUCUN COMPTE N'EXISTE, tout est 'ouvert' : le serveur d'aujourd'hui,
Mike seul, sans mot de passe, ne change pas d'un iota — la porte se ferme au
premier compte créé (`creer_compte.py`, à faire par Mike sur le PC) — le
serveur relit le fichier dès qu'il change, sans redémarrage.

LE FREIN

Cinq échecs en cinq minutes sur un même nom -> une minute d'attente, en
mémoire. Pas une forteresse (le LAN et Tailscale sont le périmètre), un
frein contre l'essai bête depuis un téléphone de la maison.
"""

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

from auteurs import ADMIN

TOURS = 300_000
DUREE_SESSION = 30 * 24 * 3600
COOKIE = 'session'
ECHECS_MAX, FENETRE_ECHECS, ATTENTE = 5, 300, 60
EMAIL_MAX = 120

OUVERTS = ('/connexion', '/api/connexion', '/api/serveur', '/favicon.ico')
PREFIXES_OUVERTS = ('/ui/', '/static/')

# ─── Le jeton de BANC (12/12/2026, choix de Mike) ───────────────────────────
#
# POURQUOI. Depuis que la porte est fermée, un banc n'a pas de session : il
# reçoit 401 sur `/api/search` comme sur `/api/maint/status`. Le 12/12, Chrome
# a cessé d'atteindre la page le même jour — les DEUX canaux d'observation
# fermés d'un coup. La sandbox pouvait encore MESURER (les bancs lisent la
# base) et LIVRER (l'agent git), mais plus VÉRIFIER ce que le serveur FAIT.
# Or une règle prouvée sur les données n'est pas une COURROIE prouvée : c'est
# exactement l'écart que ce projet paye le plus cher.
#
# CE QUE CE JETON N'EST PAS. Ce n'est pas un compte, il n'ouvre rien d'autre :
#
#   * **GET seulement** — il ne peut rien écrire, rien supprimer ;
#   * **depuis la machine seulement** (127.0.0.1 / ::1) — un jeton qui
#     fuirait sur le LAN ne servirait à rien ;
#   * **une liste de routes NOMMÉES** — pas un préfixe, pas une famille : ce
#     qu'on n'a pas écrit ici n'est pas lisible ;
#   * **l'identité la plus PAUVRE** : `banc` n'est le propriétaire d'aucun
#     dossier, donc `visibilite.visible` lui ferme tout PRIVE et tout masque.
#     Il voit ce que verrait un invité, jamais ce que voit l'admin. Et surtout
#     il n'est PAS `None` — `None`, dans ce projet, c'est le fil de fond, et
#     celui-là voit tout.
#
# Il est RÉGÉNÉRÉ à chaque démarrage du serveur : un jeton ramassé hier ne
# vaut plus rien, et personne n'a à le révoquer.
JETON_BANC_FICHIER = '_jeton_banc.txt'
NOM_BANC = 'banc'
ENTETE_BANC = 'X-Jeton-Banc'

# Ce que le banc a le droit de LIRE. Ajouter une route ici est une décision,
# pas une commodité : chaque ligne élargit ce qu'un lecteur local peut voir.
ROUTES_BANC = ('/api/search', '/api/serveur', '/api/maint/status', '/files')


def nouveau_jeton_banc():
    """Un jeton neuf. 32 octets : on ne devine pas, et on ne force pas."""
    return secrets.token_hex(32)


def jeton_banc_du_disque(dossier='.'):
    """Le jeton que le serveur a écrit au démarrage, ou `''`.

    À l'usage des BANCS : ils tournent sur la même machine, ils lisent le
    fichier, ils l'envoient en en-tête. Absent ou illisible → chaîne vide, et
    `porte_du_banc` refuse — jamais d'ouverture par défaut."""
    try:
        return (Path(dossier) / JETON_BANC_FICHIER).read_text(
            encoding='utf-8').strip()
    except OSError:
        return ''


def porte_du_banc(chemin, methode, adresse, entete, attendu):
    """Cette requête est-elle celle d'un BANC local, en LECTURE ?

    Quatre conditions, toutes nécessaires. L'ordre est celui du MOINS cher au
    plus cher : la comparaison du secret vient en dernier, et elle est à temps
    constant comme celle des mots de passe."""
    if not attendu or not entete:
        return False
    if (methode or '').upper() != 'GET':
        return False
    if (adresse or '') not in ('127.0.0.1', '::1', 'localhost'):
        return False
    chemin = chemin or '/'
    if chemin not in ROUTES_BANC and not any(
            chemin.startswith(r + '/') for r in ROUTES_BANC):
        return False
    return hmac.compare_digest(str(entete), str(attendu))


def _hacher(mdp, sel_hex):
    return hashlib.pbkdf2_hmac('sha256', mdp.encode('utf-8'), bytes.fromhex(sel_hex), TOURS).hex()


def email_valide(email):
    """Assez pour écrire à quelqu'un, pas assez pour se croire un validateur.

    Une seule arobase, quelque chose des deux côtés, un point dans le domaine,
    aucun espace. On ne cherche pas à décider si l'adresse EXISTE — seule une
    lettre envoyée le dirait, et ce serveur n'en envoie pas. Le champ est
    facultatif : un refus ici n'enferme personne dehors.
    """
    e = (email or '').strip()
    if not e or len(e) > EMAIL_MAX or e.count('@') != 1:
        return False
    if any(c.isspace() for c in e):
        return False
    loc, _, dom = e.partition('@')
    return bool(loc) and '.' in dom and not dom.startswith('.') and not dom.endswith('.')


def nom_valide(nom):
    """Le nom d'un compte = le nom d'un dossier `Photos <Nom>` : pas vide,
    pas de séparateur, pas de deux-points ni de barre (le jeton les emploie)."""
    n = (nom or '').strip()
    return bool(n) and len(n) <= 40 and not any(c in n for c in '\\/|:\n\r\t')


class Comptes:
    def __init__(self, chemin):
        self.chemin = Path(chemin)
        self.lock = threading.Lock()
        self._echecs = {}       # nom -> [instants]
        self._d = {'secret': None, 'comptes': {}}
        self._charger()

    # ─── fichier ────────────────────────────────────────────────────────
    def _mtime(self):
        try:
            return self.chemin.stat().st_mtime
        except OSError:
            return 0.0

    def _charger(self):
        self._vu = self._mtime()
        try:
            d = json.loads(self.chemin.read_text(encoding='utf-8'))
            if isinstance(d, dict) and isinstance(d.get('comptes'), dict):
                self._d = d
        except (OSError, ValueError):
            pass
        if not self._d.get('secret'):
            self._d['secret'] = secrets.token_hex(32)
            if self._d['comptes']:
                self._sauver()

    def _sauver(self):
        tmp = self.chemin.with_name(self.chemin.name + '.tmp')
        tmp.write_text(json.dumps(self._d, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tmp, self.chemin)
        self._vu = self._mtime()

    def recharger_si_change(self):
        """Relit le fichier s'il a bougé (un `stat` local) : un compte créé par
        `creer_compte.py` pendant que le serveur tourne est vu sans redémarrage."""
        if self._mtime() != self._vu:
            with self.lock:
                if self._mtime() != self._vu:
                    self._charger()
                    return True
        return False

    # ─── comptes ────────────────────────────────────────────────────────
    def noms(self):
        return sorted(self._d['comptes'])

    def existe(self, nom):
        return nom in self._d['comptes']

    def actifs(self):
        """La porte est fermée dès qu'un compte existe."""
        return bool(self._d['comptes'])

    def est_admin(self, nom):
        c = self._d['comptes'].get(nom)
        return bool(c and (c.get('admin') or nom == ADMIN))

    def creer(self, nom, mdp, admin=False):
        nom = (nom or '').strip()
        if not nom_valide(nom):
            raise ValueError('nom invalide')
        if len(mdp or '') < 8:
            raise ValueError('mot de passe trop court (8 caractères au moins)')
        with self.lock:
            if nom in self._d['comptes']:
                raise ValueError('ce compte existe déjà')
            sel = secrets.token_hex(16)
            self._d['comptes'][nom] = {
                'sel': sel, 'hache': _hacher(mdp, sel),
                'admin': bool(admin or nom == ADMIN),
                # Un compte NEUF part fermé : liste vide = personne. Les trois
                # comptes d'avant le 18/09 n'ont pas ce champ du tout, et
                # « absent » vaut « tout le monde » — c'est le troisième état,
                # et il est écrit ici plutôt que deviné à l'âge du compte.
                'partage': [],
                'cree_le': time.strftime('%Y-%m-%d %H:%M:%S')}
            self._sauver()
        return nom

    def changer_mdp(self, nom, mdp, actuel=None, par_admin=False, temporaire=None):
        """Change le mot de passe de `nom`.

        POUR SOI, l'ACTUEL est exigé — c'était le trou du 17/09 : sans lui, une
        session ouverte (un téléphone déverrouillé, un écran laissé seul) suffit
        à changer le mot de passe et à fermer la porte derrière soi. Le frein
        des connexions vaut ici aussi : cinq essais et l'on attend, sinon ce
        panneau serait le seul endroit du serveur où deviner coûte zéro.

        `par_admin=True` : l'admin RÉINITIALISE sans connaître l'actuel — c'est
        le sens d'un admin, et l'écran le dit. Le compte est alors marqué
        `temporaire` : sa prochaine connexion lui demande de le changer, et ce
        drapeau tombe dès qu'il l'a fait lui-même. `temporaire=False` lève ce
        marquage — c'est le cas de `creer_compte.py`, où quelqu'un est DEVANT
        la machine et choisit un mot de passe pour de bon.
        """
        if len(mdp or '') < 8:
            raise ValueError('mot de passe trop court (8 caractères au moins)')
        if nom not in self._d['comptes']:
            raise ValueError('compte inconnu')
        if not par_admin:
            attente = self.freine(nom)
            if attente:
                raise ValueError(f'trop d\'essais : réessaie dans {attente} s')
            if self.verifier(nom, actuel) != nom:
                raise ValueError('mot de passe actuel incorrect')
        with self.lock:
            c = self._d['comptes'].get(nom)
            if not c:
                raise ValueError('compte inconnu')
            c['sel'] = secrets.token_hex(16)
            c['hache'] = _hacher(mdp, c['sel'])
            marquer = par_admin if temporaire is None else bool(temporaire)
            if marquer:
                c['temporaire'] = True
            else:
                c.pop('temporaire', None)
            self._sauver()

    def temporaire(self, nom):
        """Vrai si ce mot de passe a été posé par l'admin et n'a pas encore été
        remplacé par son propriétaire."""
        c = self._d['comptes'].get(nom)
        return bool(c and c.get('temporaire'))

    def definir_email(self, nom, email):
        """Pose l'adresse d'un compte — une chaîne vide l'EFFACE.

        Effacer doit rester possible : une donnée personnelle qu'on ne peut
        plus retirer est une donnée qu'on n'aurait pas dû demander.
        """
        e = (email or '').strip()
        if e and not email_valide(e):
            raise ValueError('adresse e-mail invalide')
        with self.lock:
            c = self._d['comptes'].get(nom)
            if not c:
                raise ValueError('compte inconnu')
            if e:
                c['email'] = e
            else:
                c.pop('email', None)
            self._sauver()

    def email_de(self, nom):
        """L'adresse, ou '' — jamais None : ce qui sort d'ici va dans une page."""
        c = self._d['comptes'].get(nom)
        return (c or {}).get('email') or ''

    def partage_de(self, nom):
        """La liste de partage d'un compte : `None` (jamais réglé, donc tout
        le monde) ou une liste de noms (éventuellement vide : personne).

        Rend `None` aussi pour un compte inconnu — un dossier `Photos <X>`
        sans compte `X` n'a personne pour le restreindre, et le fermer à tous
        sur un compte supprimé cacherait le fonds par accident."""
        c = self._d['comptes'].get(nom)
        if not c or 'partage' not in c:
            return None
        v = c.get('partage')
        return list(v) if isinstance(v, (list, tuple)) else None

    def definir_partage(self, nom, liste):
        """Pose la liste (ou `None` pour revenir à « tout le monde »).

        Les noms inconnus sont ÉCARTÉS : une liste qui cite un compte
        supprimé donnerait l'illusion d'un partage qui n'existe pas. Se
        partager à soi-même ne veut rien dire et sort aussi."""
        with self.lock:
            c = self._d['comptes'].get(nom)
            if not c:
                raise ValueError('compte inconnu')
            if liste is None:
                c.pop('partage', None)
            else:
                if not isinstance(liste, (list, tuple)):
                    raise ValueError('liste attendue')
                connus = set(self._d['comptes'])
                c['partage'] = [n for n in dict.fromkeys(str(x).strip() for x in liste)
                                if n in connus and n != nom]
            self._sauver()

    def fermes_pour(self, utilisateur):
        """Les PROPRIÉTAIRES dont les photos sont fermées à `utilisateur`.

        UN ensemble, calculé une fois par requête au lieu d'une question par
        clé : la vue appelle son prédicat 44 445 fois pour un seul `len()`, et
        tant que personne ne restreint rien cet ensemble est VIDE — le
        prédicat retrouve alors, à l'octet, celui d'avant la brique 5. C'est
        ce qui rend la règle gratuite dans le cas courant.

        `None` (fil de fond) ne ferme rien : le scan, le tagueur et la
        sauvegarde voient tout, comme avant."""
        if not utilisateur:
            return frozenset()
        out = set()
        for nom, c in self._d['comptes'].items():
            if nom == utilisateur or 'partage' not in c:
                continue
            v = c.get('partage')
            if not isinstance(v, (list, tuple)) or utilisateur not in v:
                out.add(nom)
        return frozenset(out)

    def supprimer(self, nom):
        with self.lock:
            if nom == ADMIN:
                raise ValueError("l'admin ne se supprime pas")
            if self._d['comptes'].pop(nom, None) is None:
                raise ValueError('compte inconnu')
            # Le nom sort aussi des listes de partage des AUTRES : sinon un
            # compte recree plus tard avec le meme prenom heriterait en
            # silence de ce que l'ancien avait recu.
            for c in self._d['comptes'].values():
                v = c.get('partage')
                if isinstance(v, list) and nom in v:
                    c['partage'] = [x for x in v if x != nom]
            self._sauver()

    # ─── mot de passe ───────────────────────────────────────────────────
    def freine(self, nom, maintenant=None):
        """Secondes d'attente imposées à ce nom, 0 si aucune."""
        t = maintenant if maintenant is not None else time.time()
        L = [x for x in self._echecs.get(nom, []) if t - x < FENETRE_ECHECS]
        self._echecs[nom] = L
        if len(L) >= ECHECS_MAX:
            return max(0, int(ATTENTE - (t - L[-1])))
        return 0

    def verifier(self, nom, mdp, maintenant=None):
        """Le nom si le mot de passe est bon, None sinon (freiné compris).
        Un nom inconnu coûte le même calcul qu'un mauvais mot de passe : on ne
        dit pas par le TEMPS quels comptes existent."""
        nom = (nom or '').strip()
        t = maintenant if maintenant is not None else time.time()
        if self.freine(nom, t):
            return None
        c = self._d['comptes'].get(nom)
        sel = c['sel'] if c else '00' * 16
        attendu = c['hache'] if c else '00' * 32
        ok = hmac.compare_digest(_hacher(mdp or '', sel), attendu)
        if ok and c:
            self._echecs.pop(nom, None)
            return nom
        self._echecs.setdefault(nom, []).append(t)
        return None

    # ─── jeton de session ───────────────────────────────────────────────
    def _signer(self, corps):
        return hmac.new(self._d['secret'].encode(), corps.encode('utf-8'), hashlib.sha256).hexdigest()

    def jeton(self, nom, maintenant=None):
        t = maintenant if maintenant is not None else time.time()
        corps = f"{nom}|{int(t) + DUREE_SESSION}"
        return corps + '|' + self._signer(corps)

    def lire_jeton(self, jeton, maintenant=None):
        """Le nom du compte porté par un jeton valide, sinon None."""
        t = maintenant if maintenant is not None else time.time()
        try:
            nom, expire, sig = (jeton or '').split('|')
            if not hmac.compare_digest(sig, self._signer(f"{nom}|{expire}")):
                return None
            if int(expire) < t:
                return None
        except (ValueError, AttributeError):
            return None
        return nom if nom in self._d['comptes'] else None

    def revoquer_tout(self):
        """Change le secret : tous les jetons meurent."""
        with self.lock:
            self._d['secret'] = secrets.token_hex(32)
            self._sauver()

    # ─── la porte ───────────────────────────────────────────────────────
    def porte(self, chemin, nom):
        chemin = chemin or '/'
        if not self.actifs():
            return 'ouvert'
        if chemin in OUVERTS or chemin.startswith(PREFIXES_OUVERTS):
            return 'ouvert'
        if nom:
            return 'ok'
        return 'refus' if chemin.startswith('/api/') else 'connexion'


def cookie_session(en_tete):
    """La valeur du cookie `session` dans un en-tête Cookie, ou None."""
    for part in (en_tete or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == COOKIE and v:
            return v
    return None
