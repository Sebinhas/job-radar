"""Consulta y parseo de búsquedas de Computrabajo Colombia."""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

import requests
from bs4 import BeautifulSoup

BASE = "https://co.computrabajo.com"
APPLY_URL = "https://candidato.co.computrabajo.com/candidate/apply/?oi={id}&p=280&idb=1&d=32"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
]


@dataclass
class Oferta:
    id: str
    titulo: str
    url: str
    empresa: str = ""
    rating: str = ""
    ubicacion: str = ""
    salario: str = ""
    modalidad: str = ""
    publicada: str = ""
    busqueda: str = ""
    extras: list[str] = field(default_factory=list)
    fuente: str = "computrabajo"

    @property
    def apply_url(self) -> str:
        if self.fuente != "computrabajo":
            return self.url  # en otras plataformas se postula desde la misma página
        return APPLY_URL.format(id=self.id)


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def build_url(slug: str) -> str:
    """slug ej: 'practicante-sistemas-en-antioquia' -> URL de últimas 24h ordenada por fecha."""
    return f"{BASE}/trabajo-de-{slug}?pubdate=1&by=publicationtime"


class Computrabajo:
    def __init__(self, timeout: int = 20):
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-CO,es;q=0.9,en;q=0.7",
        })
        self.timeout = timeout

    def buscar(self, slug: str) -> list[Oferta]:
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)
        r = self.session.get(build_url(slug), timeout=self.timeout)
        r.raise_for_status()
        return parse_listado(r.text, busqueda=slug)

    def detalle(self, of: Oferta) -> str:
        """Texto completo de la descripción de una oferta (tags, descripción, requisitos)."""
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)
        r = self.session.get(of.url, timeout=self.timeout)
        r.raise_for_status()
        return parse_detalle(r.text)


def parse_detalle(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one('div[div-link="oferta"]')
    if not box:
        return ""
    for basura in box.select("div.posSticky_m, script, style, button"):
        basura.decompose()
    texto = box.get_text("\n", strip=True)
    return re.sub(r"\n{2,}", "\n", texto)[:6000]


def parse_listado(html: str, busqueda: str = "") -> list[Oferta]:
    soup = BeautifulSoup(html, "html.parser")
    ofertas: list[Oferta] = []
    for art in soup.select("article.box_offer[data-id]"):
        link = art.select_one("a.js-o-link")
        if not link:
            continue
        href = link.get("href", "").split("#")[0]
        of = Oferta(
            id=art["data-id"].strip(),
            titulo=_clean(link.get_text()),
            url=BASE + href if href.startswith("/") else href,
            busqueda=busqueda,
        )

        empresa_link = art.select_one("a[offer-grid-article-company-url]")
        ps = art.find_all("p", recursive=False)
        if empresa_link:
            of.empresa = _clean(empresa_link.get_text())
        elif ps:
            # Empresa confidencial: texto plano en el primer <p>
            of.empresa = _clean(ps[0].get_text())
        star = art.select_one("span.star")
        if star and star.find_previous_sibling("span"):
            of.rating = _clean(star.find_previous_sibling("span").get_text())

        # Ubicación: <p> con un <span class="mr10"> y sin enlaces
        for p in ps:
            span = p.select_one("span.mr10")
            if span and not p.find("a") and "fc_aux" not in p.get("class", []):
                of.ubicacion = _clean(span.get_text())
                break

        for span in art.select("div.fs13 span.dIB"):
            txt = _clean(span.get_text())
            if span.select_one(".i_salary"):
                of.salario = txt
            elif span.select_one(".i_home_office"):
                of.modalidad = txt
            elif txt:
                of.extras.append(txt)

        fecha = art.select_one("p.fc_aux")
        of.publicada = _clean(fecha.get_text()) if fecha else ""
        ofertas.append(of)
    return ofertas


def minutos_desde(publicada: str) -> int | None:
    """'Hace 5 minutos' -> 5, 'Hace 2 horas' -> 120. None si no se entiende."""
    t = publicada.lower()
    m = re.search(r"(\d+)\s*(minuto|hora|d[ií]a)", t)
    if m:
        n, unidad = int(m.group(1)), m.group(2)
        if unidad == "minuto":
            return n
        if unidad == "hora":
            return n * 60
        return n * 1440
    if "segundo" in t or "ahora" in t:
        return 0
    return None
