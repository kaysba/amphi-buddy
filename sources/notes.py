"""Notes : Passerelle ScoDoc de l'IUT (connexion CAS, puis services/data.php).

Rien n'est écrit sur le disque : ni notes, ni mot de passe. Le mot de passe reste en mémoire
pour reconnecter la passerelle quand sa session expire."""
import json
import threading
import urllib.parse

from .common import (ERREURS_RESEAU, Session, ServiceIndisponible, SourceError, parse_html, raison_reseau,
                     statut_en_panne)
from .sso import CAS, Refus, cas_login
from .settings import opt, refus_connexion

LOGIN_REQUIRED = "NOTES_LOGIN_REQUIRED"
NOT_PUBLISHED = "Le relevé de notes de ce semestre n'est pas publié."
SERVICE = "La passerelle de notes"
# La passerelle répond 200 même quand ScoDoc ne lui répond pas, avec l'un de ces textes ou un relevé vide (voir sa
# source publique, SebL68/Scodoc_Notes). Ces textes disent aussi de vrais refus : voir _get().
SANS_SCODOC = ("Problème de compte", "Relevé non disponible")


class Notes:
    def __init__(self, session=None):
        self.session = session or Session()
        self._password = ""
        self._login = ""
        self._semestres = None      # [{id, nom, actuel}], en mémoire seulement
        self._reussies = set()      # requêtes auxquelles ScoDoc a déjà répondu pendant cette session
        self._message = ""          # message « relevé non publié » de la passerelle
        self._verrou = threading.Lock()   # une seule ouverture de session à la fois
        self._essais = 0            # ouvertures tentées, et l'échec de la dernière
        self._echec = None
        self._epoque = 0            # change à chaque déconnexion

    @property
    def base(self):
        return opt("NOTES_URL").rstrip("/")

    # ── Connexion ───────────────────────────────────────────
    def has_password(self):
        return bool(self._password)

    def _has_cookie(self):
        host = self._host()
        return any(host.endswith(c.domain.lstrip(".")) for c in self.session.jar)

    def _host(self):
        return urllib.parse.urlsplit(self.base).hostname or ""

    def retenir(self, login, password):
        """Garde les identifiants sans rien contacter : la session s'ouvrira à la première demande."""
        self._login, self._password, self._echec = login, password, None

    def login(self, login=None, password=None):
        epoque = self._epoque
        with self._verrou:
            if epoque != self._epoque:     # déconnexion pendant l'attente du verrou
                raise SourceError(LOGIN_REQUIRED)
            self._ouvrir(login, password)

    def _rouvrir(self, vu):
        """Rouvre la session, sauf si une autre demande l'a tenté depuis `vu` : on reprend alors son résultat."""
        with self._verrou:
            if self._essais == vu:
                self._ouvrir()
            elif self._echec:
                raise self._echec

    def _ouvrir(self, login=None, password=None):
        epoque, session = self._epoque, self.session
        self._echec = None
        try:
            self._connecter(epoque, login, password)
        except Exception as e:
            if epoque == self._epoque:     # sa trace retient le mot de passe : rien après une déconnexion
                self._echec = e
            raise
        finally:
            if epoque == self._epoque:
                self._essais += 1
            else:
                session.jar.clear()        # les cookies arrivés après la déconnexion ne restent pas

    def _connecter(self, epoque, login, password):
        """login est retenu en mémoire avec le mot de passe, pour rouvrir la session quand elle expire."""
        login = login or self._login
        self._login = login
        if password:
            self._password = password
        if not (login and self._password):
            raise SourceError(LOGIN_REQUIRED)
        host = self._host()
        start = f"{self.base}/services/doAuth.php?href={urllib.parse.quote(self.base + '/')}"
        try:
            url, _ = cas_login(self.session, start, login, self._password,
                               lambda u: (urllib.parse.urlsplit(u).hostname or "") == host,
                               refused=refus_connexion(), service=SERVICE)
        except Refus:
            if epoque == self._epoque:
                self._password = ""    # refusé : on ne le renvoie pas à chaque actualisation
            raise
        if epoque != self._epoque:
            raise SourceError(LOGIN_REQUIRED)
        if (urllib.parse.urlsplit(url).hostname or "") != host:
            raise ServiceIndisponible(CAS, "page inattendue")       # arrêtés au CAS sans avoir rien envoyé
        # Comme le fait la page officielle : on vérifie que la passerelle nous reconnaît.
        auth = self._fetch(self._query("donnéesAuthentification"))
        if auth is None:
            raise SourceError("La passerelle de notes n'a pas ouvert de session.")
        if "erreur" in auth:
            raise SourceError(str(auth["erreur"]))

    def forget(self):
        self._epoque += 1
        self._echec = None
        self._password = ""
        self._semestres = None
        self._reussies = set()
        self._message = ""
        self.session.jar.clear()

    # ── Requêtes ────────────────────────────────────────────
    @staticmethod
    def _query(q, **params):
        return urllib.parse.urlencode({"q": q, **params}, quote_via=urllib.parse.quote)

    def _vers_connexion(self, adresse):
        """Page de connexion : le CAS, ou la page d'authentification de la passerelle."""
        parts = urllib.parse.urlsplit(adresse)
        au_cas = (parts.hostname or "") != self._host() and "service" in urllib.parse.parse_qs(parts.query)
        return au_cas or parts.path.endswith("/doAuth.php")

    def _appeler(self, chemin):
        """(statut, adresse, corps) d'une requête à la passerelle. Panne : ServiceIndisponible.

        Une redirection vers la page de connexion n'est pas suivie : le CAS pourrait rouvrir la session en chemin et
        rendre une page d'accueil à la place des données."""
        cible = f"{self.base}/{chemin}"
        try:
            status, url, headers, body = self.session.request(cible, follow=False)
            if 300 <= status < 400:
                suite = urllib.parse.urljoin(cible, next((v for k, v in headers.items() if k.lower() == "location"), ""))
                if self._vers_connexion(suite):
                    return status, suite, b""
                status, url, _, body = self.session.request(suite)
        except ERREURS_RESEAU as e:
            raise ServiceIndisponible(SERVICE, raison_reseau(e))
        if statut_en_panne(status):
            raise ServiceIndisponible(SERVICE, f"erreur {status}")
        return status, url, body

    def _session_finie(self, url, body):
        """La passerelle dit « redirect » en JSON, renvoie vers la page de connexion, ou l'affiche."""
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError:
            data = None
        if isinstance(data, dict):
            return "redirect" in data
        return self._vers_connexion(url) or any(
            i["type"] == "password" for f in parse_html(body).forms for i in f["inputs"])

    def _fetch(self, query):
        """Une requête, sans reconnexion. Renvoie le JSON, ou None si la session a expiré."""
        status, url, body = self._appeler(f"services/data.php?{query}")
        if self._session_finie(url, body):
            return None
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError:
            data = None
        if isinstance(data, dict):
            return data
        if status in (401, 403):
            raise SourceError(f"La passerelle de notes refuse l'accès (erreur {status}).")
        raise ServiceIndisponible(SERVICE, "page inattendue")

    def _get(self, query, _retry=True):
        if not (self._password or self._has_cookie()):
            raise SourceError(LOGIN_REQUIRED)         # rien à tenter : on demandera le mot de passe
        vu = self._essais
        data = self._fetch(query)
        if data is None:                              # session expirée (jamais une panne : elle lève avant)
            if not _retry:
                raise SourceError("La session de la passerelle de notes a expiré et la reconnexion a échoué.")
            self._rouvrir(vu)                         # LOGIN_REQUIRED s'il n'y a plus de mot de passe
            return self._get(query, _retry=False)
        if "erreur" in data:
            message = str(data["erreur"])
            if query in self._reussies and message.startswith(SANS_SCODOC):   # il y répondait : c'est une panne
                raise ServiceIndisponible(SERVICE, "ScoDoc ne répond pas")
            raise SourceError(message)
        rel = _releve(data)
        etudiant = rel.get("etudiant")
        if "publie" not in rel and isinstance(etudiant, dict) and etudiant.get("dept_acronym", "") is None:
            raise ServiceIndisponible(SERVICE, "ScoDoc ne répond pas")        # relevé vide : ne remplace rien
        self._reussies.add(query)
        return data

    # ── Données ─────────────────────────────────────────────
    def donnees(self, semestre_id=None):
        if semestre_id is None:
            raw = self._get(self._query("dataPremièreConnexion"))
            self._remember(raw)
        else:
            if self._semestres is None:
                self._remember(self._get(self._query("dataPremièreConnexion")))
            raw = self._get(self._query("relevéEtudiant", semestre=semestre_id))
        return {"semestres": self._semestres, "releve": normaliser_releve(_releve(raw), self._message)}

    def pdf(self, semestre_id):
        """Relevé officiel au format PDF (services/bulletin_PDF.php de la passerelle), en mémoire."""
        if not (self._password or self._has_cookie()):
            raise SourceError(LOGIN_REQUIRED)
        query = urllib.parse.urlencode({"sem_id": semestre_id, "type": opt("NOTES_PDF_TYPE")})
        for attempt in (0, 1):
            vu = self._essais
            status, url, body = self._appeler(f"services/bulletin_PDF.php?{query}")
            if body.startswith(b"%PDF"):
                return body
            head = body[:300].decode("utf-8", "replace").lstrip()
            page = head.startswith(("{", "<"))
            # Page HTML douteuse : data.php dit si la session est vraiment finie.
            if attempt == 0 and (self._session_finie(url, body)
                                 or (page and self._fetch(self._query("donnéesAuthentification")) is None)):
                self._rouvrir(vu)
                continue
            if head and (not page or status in (401, 403)):
                raise SourceError("La passerelle a refusé le PDF : " + head[:200])
            raise ServiceIndisponible(SERVICE, "page inattendue" if head else "PDF vide")

    def _remember(self, raw):
        self._semestres = normaliser_semestres(raw.get("semestres") or [])
        self._message = str((raw.get("config") or {}).get("message_non_publication_releve") or "")


# ── Normalisation ───────────────────────────────────────────
def _releve(raw):
    """Le relevé est sous la clé « relevé » (parfois imbriqué une seconde fois)."""
    rel = raw.get("relevé") or raw.get("releve") or {}
    while isinstance(rel, dict) and isinstance(rel.get("relevé"), dict):
        rel = rel["relevé"]
    return rel if isinstance(rel, dict) else {}


def _num(v):
    """'16.25' -> 16.25 ; '~', '', None, 'ABS'... -> None."""
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    n = _num(v)
    return int(n) if n is not None else None


# evaluation_type de ScoDoc. Une évaluation bonus n'a pas de coefficient : sa note s'ajoute à la moyenne du module.
EVAL_TYPES = {0: "normale", 1: "rattrapage", 2: "session2", 3: "bonus"}


def normaliser_semestres(liste):
    out = []
    for s in liste:
        num = s.get("semestre_id")
        annee = s.get("annee_scolaire") or ""
        out.append({"id": s.get("formsemestre_id"),
                    "nom": f"Semestre {num} ({annee})" if annee else f"Semestre {num}",
                    "actuel": False})
    if out:
        out[-1]["actuel"] = True   # du plus ancien au plus récent : le dernier est en cours
    return out


def _stats(d, promo):
    d = d if isinstance(d, dict) else {}
    return {"min": _num(d.get("min")) if promo else None,
            "moy": _num(d.get("moy")) if promo else None,
            "max": _num(d.get("max")) if promo else None}


def _rang(d, visible, key="rang"):
    """Le rang d'une UE ou d'un module est dans « rang » ; celui du semestre est dans « value »."""
    d = d if isinstance(d, dict) else {}
    r, t = (_int(d.get(key)), _int(d.get("total"))) if visible else (None, None)
    return (r, t) if r is not None and t else (None, None)


def _is_bonus(code, ue):
    return (str(code).upper().startswith("BONS") or ue.get("type") not in (0, None)
            or not isinstance(ue.get("moyenne"), dict))


def normaliser_releve(rel, message=""):
    opts = rel.get("options") or {}
    promo = bool(opts.get("show_minmax") or opts.get("show_moypromo"))
    options = {"rangs": bool(opts.get("show_rangs")), "rangs_ue": bool(opts.get("show_ue_rangs")),
               "rangs_modules": bool(opts.get("show_mod_rangs")), "promo": promo}
    out = {"publie": bool(rel.get("publie", True)), "message": "", "options": options,
           "semestre": None, "ues": [], "modules": []}
    if not out["publie"] or not rel.get("semestre"):
        out["publie"] = False
        out["message"] = str(rel.get("message") or message or NOT_PUBLISHED)
        return out

    sem = rel["semestre"]
    notes = sem.get("notes") or {}
    show_avg = opts.get("show_moyenne_generale_but", True) and not opts.get("block_moyenne_generale")
    rang, total = _rang(sem.get("rang"), options["rangs"], key="value")
    ects = sem.get("ECTS") or {}
    ab = sem.get("absences") or {}
    semestre = {
        "numero": sem.get("numero"),
        "moyenne": _num(notes.get("value")) if show_avg else None,
        "rang": rang, "total": total, **_stats(notes, promo),
        "ects_acquis": _num(ects.get("acquis")) if opts.get("show_ects", True) else None,
        "ects_total": _num(ects.get("total")) if opts.get("show_ects", True) else None,
        "bonus": None,
        "absences": ({"total": _num(ab.get("total")) or 0, "injustifiees": _num(ab.get("injustifie")) or 0,
                      "unite": ab.get("metrique") or "Heure(s)"} if opts.get("show_abs", True) and ab else None),
    }

    ressources, saes = rel.get("ressources") or {}, rel.get("saes") or {}
    titres = {c: (m.get("titre") or c) for c, m in {**ressources, **saes}.items()}
    types = {**{c: "ressource" for c in ressources}, **{c: "sae" for c in saes}}
    moyennes = {}   # moyenne d'un module d'après les UE (le relevé n'en donne pas toujours)

    ues = []
    bonus = 0.0
    for code, ue in (rel.get("ues") or {}).items():
        if _is_bonus(code, ue):
            bonus += _num(ue.get("bonus")) or 0
            continue
        mods = []
        for kind in ("ressources", "saes"):
            for mcode, m in (ue.get(kind) or {}).items():
                coef = _num(m.get("coef"))
                moy = _num(m.get("moyenne"))
                if moy is not None:
                    moyennes.setdefault(mcode, moy)
                if coef:
                    mods.append({"code": mcode, "titre": titres.get(mcode, mcode),
                                 "type": types.get(mcode, "ressource" if kind == "ressources" else "sae"),
                                 "coef": coef, "moyenne": moy})
        m = ue.get("moyenne") or {}
        r, t = _rang(m, options["rangs_ue"])
        e = ue.get("ECTS") or {}
        titre = str(ue.get("titre") or code)
        if titre.startswith(str(code)):
            titre = titre[len(str(code)):].strip(" -–:") or titre
        ues.append({"code": code, "titre": titre, "couleur": ue.get("color") or "#888888",
                    "moyenne": _num(m.get("value")), "rang": r, "total": t, **_stats(m, promo),
                    "bonus": _num(ue.get("bonus")) or 0.0, "malus": _num(ue.get("malus")) or 0.0,
                    "ects_acquis": _num(e.get("acquis")), "ects_total": _num(e.get("total")), "modules": mods})
    semestre["bonus"] = bonus or None
    ues.sort(key=lambda u: u["code"])

    modules = []
    for code, m in {**ressources, **saes}.items():
        mm = m.get("moyenne") if isinstance(m.get("moyenne"), dict) else {}
        r, t = _rang(mm, options["rangs_modules"])
        stats = _stats(mm, promo and opts.get("show_minmax_mod", True))
        evals = []
        for ev in m.get("evaluations") or []:
            n = ev.get("note")
            n = n if isinstance(n, dict) else {"value": n}
            s = _stats(n, promo and opts.get("show_minmax_eval", True))
            brut = n.get("value")
            evals.append({"id": ev.get("id"), "titre": ev.get("description") or "Évaluation",
                          "date": (ev.get("date_debut") or ev.get("date") or "")[:10] or None,
                          "type": EVAL_TYPES.get(ev.get("evaluation_type"), "normale" if ev.get("evaluation_type") is None else "autre"),
                          # note non numérique de ScoDoc (« ABS », « EXC »…) : gardée telle quelle, jamais convertie
                          "etat": str(brut).strip() if _num(brut) is None and str(brut or "").strip() not in ("", "~") else None,
                          "coef": _num(ev.get("coef")), "note": _num(brut), **s,
                          "poids": {k: _num(v) or 0 for k, v in (ev.get("poids") or {}).items()}})
        evals.sort(key=lambda x: (x["date"] or "", x["id"] or 0))
        modules.append({"code": code, "titre": titres.get(code, code), "type": types[code],
                        "moyenne": _num(mm.get("value")) if _num(mm.get("value")) is not None else moyennes.get(code),
                        "rang": r, "total": t, **stats, "evaluations": evals})
    modules.sort(key=lambda m: (m["type"] == "sae", m["code"]))

    out.update(semestre=semestre, ues=ues, modules=modules)
    return out
