#!/usr/bin/env python3
"""Vérifie un exe Amphi Buddy construit : certificats, démarrage en démo, /api/ping, refus de /api/quit sans Origin, arrêt par /api/quit.

  python outils/verifier_exe.py dist/amphi-buddy/amphi-buddy [--port 8799] [--version 1.0.0]

Affiche le temps de démarrage et la taille ; sort avec un code non nul au moindre écart (CI : .github/workflows/construire.yml).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


def appel(port, chemin, methode="GET", origine=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{chemin}", method=methode, data=b"{}" if methode == "POST" else None)
    if origine:
        req.add_header("Origin", origine)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def taille(chemin):
    """Taille de ce qu'on distribue : l'exe seul (un fichier), ou le dossier / l'.app qui le contient."""
    chemin = os.path.abspath(chemin)
    haut = os.path.dirname(chemin)
    parties = chemin.split(os.sep)
    app = [i for i, p in enumerate(parties) if p.endswith(".app")]
    if app:
        haut = os.sep.join(parties[:app[0] + 1])
    elif not os.path.isdir(os.path.join(haut, "_internal")):
        return os.path.getsize(chemin)
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(haut) for f in fs if os.path.isfile(os.path.join(d, f)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("exe")
    p.add_argument("--port", type=int, default=8799)
    p.add_argument("--version", default="")
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as donnees:
        env = {**os.environ, "AMPHI_BUDDY_DATA": donnees}
        # Comme sur un Mac ordinaire : aucune liste d'autorités sur l'ordinateur, l'exe doit se servir de la sienne.
        absent = os.path.join(donnees, "absent")
        certificats = subprocess.run([a.exe, "--verifier-certificats"], timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     env={**env, "SSL_CERT_FILE": absent, "SSL_CERT_DIR": absent}).returncode
        t0 = time.time()
        proc = subprocess.Popen([a.exe, "--demo", "--no-browser", "--port", str(a.port)], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ok, ping = False, None
        while time.time() - t0 < 90 and proc.poll() is None:
            try:
                st, body = appel(a.port, "/api/ping")
                if st == 200:
                    ok, ping = True, json.loads(body)
                    break
            except (OSError, ValueError):
                time.sleep(0.05)
        demarrage = time.time() - t0
        erreurs = ["aucune autorité de certification : HTTPS et mails seraient refusés"] if certificats else []
        if not ok:
            erreurs.append("le serveur ne répond pas")
            proc.kill()                        # personne n'a demandé /api/quit : ne pas attendre son arrêt ci-dessous
        else:
            if ping != {"app": "Amphi Buddy", "version": ping.get("version"), "empreinte": ping.get("version")}:
                erreurs.append(f"/api/ping inattendu : {ping}")
            if a.version and ping.get("version") != a.version:
                erreurs.append(f"version {ping.get('version')} au lieu de {a.version}")
            if b"/js/main.js" not in appel(a.port, "/")[1]:
                erreurs.append("la page d'accueil n'est pas servie (web/ non embarqué ?)")
            if appel(a.port, "/api/etablissements")[0] != 200:
                erreurs.append("profils d'établissement non embarqués")
            if appel(a.port, "/api/quit", "POST")[0] != 403:
                erreurs.append("/api/quit accepté sans Origin")
            st, _ = appel(a.port, "/api/quit", "POST", f"http://localhost:{a.port}")
            if st != 200:
                erreurs.append(f"/api/quit refusé en local ({st})")
        try:
            code = proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            erreurs.append("l'exe ne s'est pas arrêté après /api/quit")
            code = None
        if ok and code not in (0, None):
            erreurs.append(f"code de sortie {code}")
    print(f"taille : {taille(a.exe) / 1e6:.1f} Mo | démarrage jusqu'à /api/ping : {demarrage:.2f} s | sortie : {code}")
    for e in erreurs:
        print("ÉCHEC :", e)
    print("OK" if not erreurs else "ÉCHEC")
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
