#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mesure — où en est Windows Update sur la machine du serveur (lecture seule)
──────────────────────────────────────────────────────────────────────────────

La ROADMAP (A5) disait le 12/09 : KB5124008 casse Plan9 donc `device_bash` ;
machine en UBR 9278, mises à jour EN PAUSE jusqu'au 17.10. Trois mois plus
tard, personne n'avait regardé. `Get-HotFix` ment sur ce sujet ; la vérité est
le registre. Ce banc le lit et n'écrit rien.
"""
import sys


def lire(cle, nom):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cle) as k:
            return winreg.QueryValueEx(k, nom)[0]
    except OSError:
        return None


def main():
    if sys.platform != 'win32':
        print("Ce banc ne tourne que sous Windows : AUCUN verdict.")
        return 2
    cv = r'SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    ux = r'SOFTWARE\Microsoft\WindowsUpdate\UX\Settings'
    for nom in ('ProductName', 'DisplayVersion', 'CurrentBuild', 'UBR'):
        print(f"{nom:28s}: {lire(cv, nom)}")
    for nom in ('PauseUpdatesExpiryTime', 'PauseFeatureUpdatesEndTime',
                'PauseQualityUpdatesEndTime'):
        print(f"{nom:28s}: {lire(ux, nom)}")
    # Le KB est-il installé ? Les paquets CBS le nomment.
    import winreg
    trouve = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'SOFTWARE\Microsoft\Windows\CurrentVersion'
                            r'\Component Based Servicing\Packages') as k:
            i = 0
            while True:
                try:
                    n = winreg.EnumKey(k, i)
                except OSError:
                    break
                if 'KB5124008' in n:
                    trouve.append(n)
                i += 1
    except OSError as ex:
        print(f"paquets CBS illisibles : {ex}")
    print(f"KB5124008 dans les paquets  : {len(trouve)} entree(s)")
    for n in trouve[:5]:
        print("   ", n)
    return 0


if __name__ == '__main__':
    sys.exit(main())
