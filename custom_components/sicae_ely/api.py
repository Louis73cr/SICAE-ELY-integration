"""Client for the SICAE-ELY customer portal (Pracdis.SC, ASP.NET WebForms).

Data lives in jqplot() calls embedded in the HTML; navigation is __doPostBack.
Synchronous (requests): HA calls it from the executor.
"""
from __future__ import annotations

import html
import re
import threading
from contextlib import contextmanager
from datetime import date, datetime
from html.parser import HTMLParser

import requests

BASE = "https://espaceclient.sicae-ely.fr/sc/"
P = "ctl00$PHZonePrincipale$"
NAV = P + "ctl01$NavigationPeriode$"


# The portal allows ONE open session per account: a second login is refused
# ("Impossible de se connecter au portail") until the first one logs out or expires.
_LOCKS: dict[str, threading.Lock] = {}


class AuthError(Exception):
    pass


class _Form(HTMLParser):
    """Collects what the browser would post back: hidden/text inputs + selected options."""

    def __init__(self):
        super().__init__()
        self.data, self._sel = {}, None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "input" and a.get("name") and a.get("type", "text") in ("hidden", "text"):
            self.data[a["name"]] = a.get("value") or ""
        elif tag == "select":
            self._sel = a.get("name")
        elif tag == "option" and self._sel and "selected" in a:
            self.data[self._sel] = a.get("value", "")

    def handle_endtag(self, tag):
        if tag == "select":
            self._sel = None


def _form(page: str) -> dict:
    f = _Form()
    f.feed(page)
    return f.data


def _text(page: str) -> str:
    page = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def _series(page: str) -> list[list[list]]:
    """Data arrays of the first $.jqplot() call: [[point, ...], ...] per series."""
    m = re.search(r"\$\.jqplot\('[^']+',\s*(\[\[.*?\]\])\s*,\s*\{", page, re.S)
    if not m:
        return []
    out = []
    for raw in re.findall(r"\[(\[[^\[\]]*\](?:,\s*\[[^\[\]]*\])*)\]", m.group(1)):
        pts = []
        for p in re.findall(r"\[([^\[\]]*)\]", raw):
            pts.append([x.strip().strip("'") for x in re.findall(r"'[^']*'|[^,]+", p)])
        out.append(pts)
    return out


def _d(s: str) -> date:
    return datetime.strptime(s[:10], "%d/%m/%Y").date()


class SicaeEly:
    def __init__(self, username: str, password: str):
        self.username, self.password = username, password
        self.s = requests.Session()
        # Look like the browser the portal expects (it may refuse bare clients).
        self.s.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9",
        })
        self._site = None

    # --- transport -------------------------------------------------------
    def login(self):
        r = self.s.get(BASE + "Login.aspx", timeout=30)
        f = _form(r.text)
        f.update({
            P + "TextBoxIdentifiant": self.username,
            P + "TextBoxMotDePasse": self.password,
            P + "ButtonConnexion": "Connexion",
            P + "HiddenResolution": "1920x1080",  # filled by the page's JS from screen size
        })
        r = self.s.post(r.url, data=f, timeout=180, headers={"Referer": r.url, "Origin": BASE[:-4]})
        if "Login.aspx" in r.url:
            if "Impossible de se connecter au portail" in r.text:
                # another session is open on this account: not a credentials problem
                raise ConnectionError("Une autre session est ouverte sur ce compte (navigateur ?) : déconnecte-la ou attends son expiration")
            raise AuthError("Identifiants refusés")
        self._site = None

    def logout(self):
        try:
            self.s.get(BASE + "Login.aspx", timeout=30)  # the menu's "Déconnexion" link
        except requests.RequestException:
            pass
        self._site = None

    @contextmanager
    def session(self):
        """Login, use, always log out, one session per account at a time."""
        with _LOCKS.setdefault(self.username, threading.Lock()):
            self.login()
            try:
                yield self
            finally:
                self.logout()

    def _get(self, path: str) -> requests.Response:
        r = self.s.get(BASE + path, timeout=60)
        if "Login.aspx" in r.url:  # session expired
            self.login()
            if self._site:
                self.select_site(self._site)
            r = self.s.get(BASE + path, timeout=60)
        r.raise_for_status()
        return r

    def _postback(self, r: requests.Response, fields: dict, target: str = "") -> str:
        f = _form(r.text)
        f.update(fields)
        f["__EVENTTARGET"], f["__EVENTARGUMENT"] = target, ""
        r2 = self.s.post(r.url, data=f, timeout=180)
        r2.raise_for_status()
        return r2.text

    # --- sites (one per contract / PRM) ----------------------------------
    def sites(self) -> list[dict]:
        page = self._get("Site_Selection.aspx").text
        out = []
        for row in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", page):
            m = re.search(r"Site\.aspx\?RefSite=(\w+)", row)
            if not m:
                continue
            # columns: référence (PRM), nom, énergie, code postal, adresse, statut
            cells = [_text(c).strip() for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]
            out.append({"ref": m.group(1), "prm": cells[0], "name": cells[4] or cells[1]})
        return out

    def select_site(self, ref: str):
        self._site = ref
        self._get("Site.aspx?RefSite=" + ref)

    # --- pages -----------------------------------------------------------
    def home(self) -> dict:
        page = self._get("Site.aspx?RefSite=" + self._site).text
        t = _text(page)
        out = {}
        if m := re.search(r"if \(val > ([\d.]+)\)", page):
            out["index"] = float(m.group(1))
        if m := re.search(r"Index .{0,40}? du (\d\d/\d\d/\d{4})", t):
            out["index_date"] = _d(m.group(1))
        return out

    def linky(self) -> dict:
        t = _text(self._get("Site_Linky.aspx?Affichage=ProprietesLinky").text)
        out = {}
        if m := re.search(r"Mon PRM (\d+) - Mon compteur (\d+)", t):
            out["prm"], out["compteur"] = m.groups()
        for key, rx in {
            "mise_en_service": r"en service depuis le ([\d/]+)",
            "puissance_souscrite": r"Puissance souscrite : ([\d,]+) kVA",
            "puissance_coupure": r"Puissance de coupure : ([\d,]+) kVA",
            "mode_tic": r"Mode de la TIC : (\w+)",
            "courbe_enregistrement": r"Enregistrement de la courbe de charge : (.+?) depuis",
            "courbe_telereleve": r"Télérelève de la courbe de charge (\w+)",
            "courbe_depuis": r"Télérelève de la courbe de charge active depuis le ([\d/]+)",
            "calendrier_grd": r"Calendrier GRD : (.+?) depuis",
            "calendrier_fournisseur": r"Calendrier FR : (.+?) depuis",
            "derniere_demande": r"Dernière demande Type : (.+?) Statut",
            "derniere_demande_statut": r"Dernière demande .*?Statut : (\w+)",
        }.items():
            if m := re.search(rx, t):
                v = m.group(1).strip()
                out[key] = float(v.replace(",", ".")) if key.startswith("puissance") else v
        out["courbe_active"] = out.get("courbe_telereleve") == "active"
        return out

    def _months(self, page: str) -> list[date]:
        return [_d(v) for v in re.findall(
            r'<option[^>]*value="(\d\d/\d\d/\d{4})"', page.split("DropDownListSelectionMois", 1)[-1])]

    def _monthly_pages(self, affichage: str, since: date | None):
        """Yield the page of each month (dropdown) from `since`'s month on."""
        r = self._get("Site_Energie.aspx?Affichage=" + affichage)
        months = self._months(r.text)
        current = re.search(r'selected="selected" value="(\d\d/\d\d/\d{4})"', r.text)
        for m in months:
            if since and m < since.replace(day=1):
                continue
            if current and m == _d(current.group(1)):
                yield r.text  # posting back the already-selected month returns no data
                continue
            yield self._postback(r, {NAV + "DropDownListSelectionMois": m.strftime("%d/%m/%Y")},
                                 NAV + "DropDownListSelectionMois")

    def daily(self, since: date | None = None) -> dict[date, float]:
        """Daily consumption kWh, all history (monthly pages) or from `since`."""
        out = {}
        for page in self._monthly_pages("ConsoJour", since):
            for s in _series(page)[:1]:
                for p in s:
                    out[_d(p[2])] = float(p[1])
        return out

    def max_power(self, since: date | None = None) -> dict[date, tuple[float, datetime]]:
        """Daily max apparent power kVA with its timestamp."""
        out = {}
        for page in self._monthly_pages("MesureMax", since):
            for s in _series(page)[:1]:
                for p in s:
                    t = datetime.strptime(p[2], "%d/%m/%Y %H:%M:%S")
                    out[t.date()] = (float(p[1]), t)
        return out

    def monthly(self) -> dict[date, float]:
        page = self._get("Site_Energie.aspx?Affichage=ConsoMois").text
        mois = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
        out = {}
        for p in (_series(page) or [[]])[0]:
            name, year = p[2].rsplit(" ", 1)
            out[date(int(year), mois.index(name) + 1, 1)] = float(p[1])
        return out

    def hourly(self, start: date, end: date) -> dict[datetime, float]:
        """Load curve, hourly step: {hour start: kWh}. Only if the curve is active."""
        r = self._get("Site_Energie.aspx?Affichage=CourbeAn")
        page = self._postback(r, {
            NAV + "TextBoxPeriodeDebut": start.strftime("%d/%m/%Y"),
            NAV + "TextBoxPeriodeFin": end.strftime("%d/%m/%Y"),
            P + "ctl01$ddlPas": "H",
        }, P + "ctl01$ddlPas")
        out = {}
        for s in _series(page)[:1]:
            for p in s:
                if p[1] != "null":
                    out[datetime.strptime(p[0], "%Y-%m-%d %H:%M")] = float(p[1])
        return out


if __name__ == "__main__":  # offline self-check of the jqplot parser
    page = ("$.jqplot('x', [[[1, 56.396, '01/12/2026', '56,396 kWh'],[2, 40.456, '02/12/2026', 'a']],"
            "[['1', 12.0, 'Puissance souscrite', '12']]], { title: 't' });")
    s = _series(page)
    assert s[0][1] == ["2", "40.456", "02/12/2026", "a"] and s[1][0][1] == "12.0", s
    print("ok")
