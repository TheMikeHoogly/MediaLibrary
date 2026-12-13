#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mesure — D'OÙ viennent les erreurs d'espèce du tagueur ? (13/12, lecture seule)
──────────────────────────────────────────────────────────────────────────────

Lit la COPIE `copie.db` (jamais `photos.db`) et les journaux de
`_corbeille_coherence/` — les erreurs CONFIRMÉES par Mike. Compare trois
signaux de prévention :

  1. un mot de REPRÉSENTATION (peluche, masque, peinture…) dans le même
     mot-clé que la bête, ou n'importe où ;
  2. YOLO contre les mots, photo par photo ;
  3. l'animal NOMMÉ par un humain (`animal:Nom`, espèce de sa fiche) contre
     les mots.

Résultat du 13/12 (32 erreurs confirmées, 4 574 photos nommant une bête) :
(1) ×3,9 mais sur 4 erreurs, ×1,3 « n'importe où » ; (2) 368 désaccords
dont 63 sur des chats que Mike a NOMMÉS et que YOLO dit « dog » — YOLO se
trompe, 2 erreurs attrapées ; (3) 10 photos, 7 chats écrits « chien »,
3 représentations : le signal le plus sûr. Verdict : `eval/DECISIONS_TAGGING.md`.
"""
import sqlite3, json, glob, re, sys
sys.path.insert(0, '.')
import coherence_tags as ct
MARQ = {'peluche','peluches','doudou','jouet','jouets','figurine','figurines','statue','statuette',
 'sculpture','sculpte','sculptee','peinture','peint','peinte','tableau','dessin','dessine','dessinee',
 'illustration','affiche','poster','motif','motifs','imprime','logo','silhouette','silhouettes','masque',
 'masques','puzzle','porte-cles','autocollant','sticker','deguisement','costume','decoration','decoratif',
 'decorative','mural','murale','fresque','graffiti','coussin','broderie','tatouage','ceramique','origami',
 'gonflable','bougie','gateau','mosaique','vitrail','dessin anime','cartoon','emoji','ombre','reflet',
 'jeu','carte','livre','ecran','toy','plush','painting','drawing','statue','sculpture','mask','figurine','stuffed','teddy','cartoon','illustration','poster','silhouette'}
sep = re.compile(r'[^a-z0-9-]+')
def marques(e):
    """(meme_mot_cle, nulle_part_ailleurs) : un marqueur DANS un mot-cle qui nomme
    une bete ; un marqueur n'importe ou (kw + desc)."""
    meme = False
    for kw in (e.get('kw_fr') or []) + (e.get('kw_en') or []):
        n = ct._norm(kw); toks = set(sep.split(n))
        if ct.mots_despece({'kw_fr':[kw]}) or toks & {w for v in ct.EN_PAR_FAMILLE.values() for w in v}:
            if toks & MARQ: meme = True
    tout = ct._norm(' '.join([str(x) for x in (e.get('kw_fr') or [])+(e.get('kw_en') or [])]+[e.get('desc') or '']))
    return meme, bool(set(sep.split(tout)) & MARQ)
cx = sqlite3.connect('file:copie.db?mode=ro', uri=True)
base = {}
for k, v in cx.execute('SELECT k, v FROM tags'):
    try: e = json.loads(v)
    except: continue
    if isinstance(e, dict) and not e.get('failed') and ct.mots_despece(e):
        base[k] = e
# les erreurs CONFIRMEES par Mike : cles des journaux vivants
err = set()
for jp in glob.glob('_corbeille_coherence/coherence_*.jsonl'):
    L = open(jp, encoding='utf-8').read().splitlines()
    if 'accords' in L[0]: continue
    for l in L[1:]:
        o = json.loads(l)
        if o.get('xmp_del') or o.get('xmp_add'): err.add(o['k'])
err &= set(base)
def compte(cles):
    m = [marques(base[k]) for k in cles]
    return len(cles), sum(a for a, b in m), sum(b for a, b in m)
nb, mb, ab = compte(list(base)); ne, me, ae = compte(list(err))
print(f"photos nommant une bete : {nb}  | marqueur MEME mot-cle {mb} ({100*mb/nb:.1f} %) | partout {ab} ({100*ab/nb:.1f} %)")
print(f"erreurs confirmees      : {ne}  | marqueur MEME mot-cle {me} ({100*me/ne:.1f} %) | partout {ae} ({100*ae/ne:.1f} %)")
print(f"facteur (meme mot-cle)  : x{(me/ne)/(mb/nb):.1f}   | (partout) x{(ae/ne)/(ab/nb):.1f}")
for k in sorted(err):
    a, b = marques(base[k]); print(('M' if a else '-') + ('P' if b else '-'), k[-50:], base[k].get('kw_fr')[:6])

print("\n===== YOLO contre les mots, PHOTO PAR PHOTO =====")
yolo = {}
for k, v in cx.execute('SELECT k, v FROM animals'):
    try: d = json.loads(v)
    except: continue
    an = [a for a in (d.get('animals') or []) if isinstance(a, dict) and a.get('species')]
    if an: yolo[k] = an
CONNUS = set(ct.LABEL_YOLO.values())
def desaccord(k, seuil=0.0):
    e = base[k]
    mots = ct._precis(ct.mots_despece(e))
    mots_connus = {m for m in mots if any(ct.compatibles(m, c) for c in CONNUS)}
    vus = {ct.LABEL_YOLO.get(a['species']) for a in yolo.get(k, ())
           if a.get('conf', a.get('score', 1)) >= seuil} - {None}
    if not mots_connus or not vus: return None
    # aucun mot du tagueur compatible avec ce que YOLO voit
    if any(ct.compatibles(m, v) for m in mots for v in vus): return None
    return (sorted(mots), sorted(vus))
ex = yolo[next(iter(yolo))][0]; print("champs YOLO :", sorted(ex))
for seuil in (0.0, 0.5, 0.7, 0.8):
    tous = [k for k in base if desaccord(k, seuil)]
    pris = [k for k in err if k in base and desaccord(k, seuil)]
    print(f"conf >= {seuil}: photos en desaccord {len(tous):4d} | erreurs de Mike attrapees {len(pris)}/{len(err)}")
from collections import Counter
c = Counter(tuple(desaccord(k, 0.5)[0]) + ('->',) + tuple(desaccord(k, 0.5)[1]) for k in base if desaccord(k, 0.5))
print(c.most_common(12))
print("erreurs attrapees :", [k[-40:] for k in err if desaccord(k, 0.5)])

print("\n===== les 368, regard par regard =====")
def lab(a, champ): return ct.LABEL_YOLO.get(a.get(champ)) if a.get(champ) else None
stats = Counter(); exemples = {}
for k in base:
    d = desaccord(k)
    if not d: continue
    an = yolo[k]
    mots = ct._precis(ct.mots_despece(base[k]))
    humain = [a for a in an if a.get('par_humain')]
    sp = {lab(a, 'sp_ia') for a in an} - {None}
    det = max(a.get('det_score', 0) for a in an)
    sp_avec_mots = any(ct.compatibles(m, s) for m in mots for s in sp)
    nom = [w for w in (base[k].get('kw_fr') or []) if str(w).startswith('animal:')]
    cle = ('HUMAIN' if humain else 'machine') + ' | sp_ia ' + ('=mots' if sp_avec_mots else ('=yolo' if sp else 'absent')) + ' | det' + ('>=0.7' if det >= 0.7 else '<0.7')
    stats[cle] += 1
    exemples.setdefault(cle, []).append((k[-45:], d, nom[:2]))
for c, n in stats.most_common(): print(f"{n:4d}  {c}   ex: {exemples[c][:2]}")

print("\n===== le NOM humain contre les mots du tagueur =====")
pets = {}
for k, v in cx.execute('SELECT k, v FROM pets'):
    d = json.loads(v); lab_ = ct.LABEL_YOLO.get(d.get('species'))
    if lab_: pets[ct._norm(d.get('name') or k)] = lab_
def contre_nom(e):
    noms = [ct._norm(str(w)[7:]) for w in (e.get('kw_fr') or []) if str(w).lower().startswith('animal:')]
    esp_noms = {pets[n] for n in noms if n in pets}
    if not esp_noms: return None
    mots = ct._precis(ct.mots_despece(e))
    if not mots: return None
    if any(ct.compatibles(m, s) for m in mots for s in esp_noms): return None
    return (sorted(esp_noms), sorted(mots))
tous = {k: contre_nom(e) for k, e in base.items()}
tous = {k: v for k, v in tous.items() if v}
pris = [k for k in err if k in tous]
print(f"photos ou le nom humain contredit les mots : {len(tous)} | erreurs de Mike attrapees {len(pris)}/{len(err)}")
print(Counter((tuple(a), tuple(b)) for a, b in tous.values()).most_common(10))
for k, v in list(tous.items())[:40]: print('  ', v, k[-55:], [w for w in base[k]['kw_fr'] if not str(w).startswith(('animal:','personne:'))][:5])
nommees = sum(1 for e in base.values() if any(str(w).lower().startswith('animal:') for w in e.get('kw_fr') or []))
print('photos nommant une bete ET portant un animal: nomme :', nommees)
print('erreurs de Mike avec un animal: nomme :', sum(1 for k in err if any(str(w).lower().startswith('animal:') for w in base[k].get('kw_fr') or [])))
