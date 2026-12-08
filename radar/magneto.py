"""Consulta y parseo de búsquedas de Magneto (magneto365.com) Colombia.

Las búsquedas son páginas públicas renderizadas en el servidor:
    /co/trabajos/buscar/<ubicacion>/<cargo>     ej. loc-medellin-antioquia/desarrollador
No se usa ?order=... porque el robots.txt de Magneto pide no rastrear URLs con parámetros;
el radar compensa revisando cada ~10 min y descartando ofertas viejas por su fecha de publicación.
"""
from __future__ import annotations

import json
import random
import re
from datetime import date

import requests
from bs4 import BeautifulSoup

from .computrabajo import USER_AGENTS, Oferta

BASE = "https://www.magneto365.com"
PREFIJO_ID = "mg-"  # para no chocar con los IDs de Computrabajo en la misma base de datos


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


class Magneto:
    def __init__(self, ubicacion: str = "loc-medellin-antioquia", timeout: int = 20):
        self.ubicacion = ubicacion.strip("/")
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-CO,es;q=0.9,en;q=0.7",
        })
        self.timeout = timeout

    def build_url(self, slug: str) -> str:
        return f"{BASE}/co/trabajos/buscar/{self.ubicacion}/{slug.strip('/')}"

    def buscar(self, slug: str) -> list[Oferta]:
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)
        r = self.session.get(self.build_url(slug), timeout=self.timeout)
        r.raise_for_status()
        return parse_listado(r.text, busqueda=slug)

    def detalle(self, of: Oferta) -> str:
        """Descripción completa. De paso completa of.publicada con la fecha real de publicación."""
        self.session.headers["User-Agent"] = random.choice(USER_AGENTS)
        r = self.session.get(of.url, timeout=self.timeout)
        r.raise_for_status()
        texto, fecha = parse_detalle(r.text)
        if fecha:
            of.publicada = f"Publicada {fecha.isoformat()}"
        return texto


def parse_listado(html: str, busqueda: str = "") -> list[Oferta]:
    soup = BeautifulSoup(html, "html.parser")
    ofertas: list[Oferta] = []
    for art in soup.find_all("article"):
        link = art.select_one("h2 a[href]")
        if not link:
            continue
        href = link["href"].split("?")[0].split("#")[0]
        m = re.search(r"-(\d+)$", href)
        if not m:
            continue
        of = Oferta(
            id=PREFIJO_ID + m.group(1),
            titulo=_clean(link.get_text()),
            url=BASE + href if href.startswith("/") else href,
            busqueda=busqueda,
            fuente="magneto",
        )
        h3 = art.find("h3")
        if h3:  # "Empresa | Tipo de contrato"
            partes = [p.strip() for p in _clean(h3.get_text()).split("|")]
            of.empresa = partes[0]
            if len(partes) > 1 and partes[1]:
                of.extras.append(partes[1])
        for p in art.find_all("p"):
            txt = _clean(p.get_text()).rstrip(",").strip()
            if not txt:
                continue
            if "$" in txt or "convenir" in txt.lower():
                of.salario = txt
            else:
                of.ubicacion = txt
        ofertas.append(of)
    return ofertas


def parse_detalle(html: str) -> tuple[str, date | None]:
    soup = BeautifulSoup(html, "html.parser")
    fecha = None
    desc_ld = ""
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(sc.string or "")
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("@type") == "JobPosting":
            try:
                fecha = date.fromisoformat(str(d.get("datePosted", ""))[:10])
            except ValueError:
                pass
            desc_ld = BeautifulSoup(d.get("description", ""), "html.parser").get_text("\n", strip=True)
            break
    box = soup.select_one('div[class*="job-detail-by-id"]')
    if box:
        for basura in box.select("script, style, button"):
            basura.decompose()
        texto = box.get_text("\n", strip=True)
    else:
        texto = desc_ld
    return re.sub(r"\n{2,}", "\n", texto)[:6000], fecha
