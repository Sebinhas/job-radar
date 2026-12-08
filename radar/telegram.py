"""Envío de avisos por Telegram (Bot API, sin librerías extra)."""
from __future__ import annotations

import html
import time

import requests

from .computrabajo import Oferta

FUENTES = {"computrabajo": "🟦 Computrabajo", "magneto": "🟩 Magneto"}


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.api = f"https://api.telegram.org/bot{token}"
        self.chat_id = chat_id

    def _post(self, method: str, payload: dict) -> dict:
        for intento in range(3):
            r = requests.post(f"{self.api}/{method}", json=payload, timeout=20)
            if r.status_code == 429:  # rate limit de Telegram
                time.sleep(r.json().get("parameters", {}).get("retry_after", 5) + 1)
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError("Telegram rate limit persistente")

    def texto(self, msg: str) -> None:
        self._post("sendMessage", {"chat_id": self.chat_id, "text": msg, "parse_mode": "HTML",
                                   "disable_web_page_preview": True})

    def oferta(self, of: Oferta, es_practica: bool, analisis=None) -> None:
        e = html.escape
        cabecera = "🎓 <b>PRÁCTICA</b>" if es_practica else "💼 <b>Vacante</b>"
        if analisis:
            s = analisis.score
            icono = "🟢" if s >= 80 else "🟡" if s >= 65 else "🟠"
            cabecera = f"{icono} <b>Match {s}%</b> · {cabecera}"
        lineas = [cabecera, FUENTES.get(of.fuente, of.fuente), f"<b>{e(of.titulo)}</b>"]
        empresa = e(of.empresa or "Empresa confidencial")
        if of.rating:
            empresa += f" · ⭐{e(of.rating)}"
        lineas.append(f"🏢 {empresa}")
        ubic = e(of.ubicacion)
        if of.modalidad:
            ubic += f" · 🏠 {e(of.modalidad)}"
        if ubic:
            lineas.append(f"📍 {ubic}")
        if of.salario:
            lineas.append(f"💰 {e(of.salario)}")
        if of.extras and of.fuente == "magneto":
            lineas.append(f"📄 {e(of.extras[0])}")
        if of.publicada:
            lineas.append(f"🕐 {e(of.publicada)}")
        if analisis:
            if analisis.resumen:
                lineas.append(f"\n📝 {e(analisis.resumen)}")
            if analisis.por_que:
                lineas.append(f"✅ {e(analisis.por_que)}")
            if analisis.faltantes:
                lineas.append(f"⚠️ {e(analisis.faltantes)}")
        lineas.append(f"<i>🔎 {e(of.busqueda)}</i>")

        self._post("sendMessage", {
            "chat_id": self.chat_id,
            "text": "\n".join(lineas),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "reply_markup": {"inline_keyboard": [
                [{"text": "👀 Ver oferta", "url": of.url}, {"text": "🚀 Postular", "url": of.apply_url}]
                if of.apply_url != of.url else [{"text": "👀 Ver y postular", "url": of.url}]
            ]},
        })
