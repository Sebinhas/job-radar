"""Radar Computrabajo — Fase 1: monitor + avisos Telegram.

Uso:
    python -m radar.monitor              # corre en bucle
    python -m radar.monitor --once       # una sola ronda (pruebas)
    python -m radar.monitor --demo 3     # envía 3 ofertas actuales a Telegram para probar
"""
from __future__ import annotations

import argparse
import html
import logging
import logging.handlers
import os
import random
import signal
import socket
import sys
import time
import unicodedata
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

import requests
import yaml
from dotenv import load_dotenv

from .computrabajo import Computrabajo, Oferta
from .magneto import PREFIJO_ID as MG_PREFIJO, Magneto
from .db import DB
from .filtro import Analisis, Filtro
from .telegram import Telegram

ROOT = Path(__file__).resolve().parent.parent
# Datos que cambian (DB, log, latido). En local: la raíz del proyecto; en Docker: /app/data
DATA = Path(os.getenv("RADAR_DATA_DIR") or ROOT)
PERFIL = Path(os.getenv("PERFIL_PATH") or ROOT / "perfil.yaml")
log = logging.getLogger("radar")
_LOCK: socket.socket | None = None
LATIDO = DATA / "latido.txt"  # última vez que el radar estuvo vivo (epoch)


def latir() -> None:
    try:
        LATIDO.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def ultimo_latido() -> float | None:
    try:
        return float(LATIDO.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def hhmm(ts: float) -> str:
    d = datetime.fromtimestamp(ts)
    return d.strftime("%H:%M") if d.date() == datetime.now().date() else d.strftime("%d/%m %H:%M")


def duracion(seg: float) -> str:
    m = int(seg // 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def avisar_seguro(tg: "Telegram | None", msg: str, intentos: int = 30) -> None:
    """Envía a Telegram reintentando (al despertar el equipo la red tarda en volver)."""
    if not tg:
        return
    for _ in range(intentos):
        try:
            tg.texto(msg)
            return
        except Exception:  # noqa: BLE001
            time.sleep(10)
    log.warning("No se pudo enviar aviso: %s", msg)


def dormir(seg: float, tg: "Telegram | None") -> None:
    """Espera `seg` segundos en tramos cortos. Si el reloj salta (equipo suspendido), avisa."""
    fin = time.monotonic() + seg
    while True:
        restante = fin - time.monotonic()
        if restante <= 0:
            return
        antes = time.time()
        time.sleep(min(30, restante))
        ahora = time.time()
        hueco = ahora - antes - min(30, restante)
        if hueco > 120:  # el sleep de 30 s duró minutos/horas: el equipo estuvo dormido
            log.info("Equipo suspendido de %s a %s", hhmm(antes), hhmm(ahora))
            avisar_seguro(tg, f"😴 <b>Radar pausado</b>: el equipo estuvo suspendido de {hhmm(antes)} a "
                              f"{hhmm(ahora)} ({duracion(ahora - antes)}).\n🟢 Ya sigo vigilando.")
            latir()
            return  # ronda inmediata para ponerse al día
        latir()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


class Radar:
    def __init__(self, cfg: dict, tg: Telegram | None):
        self.cfg = cfg
        self.tg = tg
        self.ct = Computrabajo()
        self.fuentes: dict = {"computrabajo": self.ct}
        mg = cfg.get("magneto") or {}
        if mg.get("busquedas"):
            self.fuentes["magneto"] = Magneto(mg.get("ubicacion", "loc-medellin-antioquia"))
        self.max_dias = int(mg.get("max_dias", 3))
        self.db = DB(DATA / cfg.get("db", "radar.db"))
        self.kw_practica = [norm(k) for k in cfg.get("palabras_practica", [])]
        self.kw_excluir = [norm(k) for k in cfg.get("excluir_titulo", [])]
        self.filtro = Filtro(PERFIL) if cfg.get("usar_ia") else None
        self.fallos_seguidos = 0
        self.alerta_fallo_enviada = False

    def es_practica(self, of: Oferta) -> bool:
        t = norm(of.titulo)
        return any(k in t for k in self.kw_practica)

    def motivo_descarte(self, of: Oferta) -> str | None:
        t = norm(of.titulo)
        for k in self.kw_excluir:
            if k in t:
                return f"excluir:{k}"
        return None

    def busquedas(self, solo: str | None = None) -> list[tuple[str, str]]:
        """Pares (fuente, slug) de todas las plataformas configuradas."""
        pares = [("computrabajo", s) for s in self.cfg.get("busquedas", [])]
        if "magneto" in self.fuentes:
            pares += [("magneto", s) for s in self.cfg["magneto"]["busquedas"]]
        return [p for p in pares if solo is None or p[0] == solo]

    def ronda(self, notificar: bool = True, solo: str | None = None) -> tuple[int, int]:
        """Recorre todas las búsquedas (o solo las de una fuente). Devuelve (nuevas, notificadas)."""
        nuevas: dict[str, Oferta] = {}
        errores = 0
        busquedas = self.busquedas(solo)
        random.shuffle(busquedas)
        pmin, pmax = self.cfg.get("pausa_entre_busquedas", [2, 6])

        for i, (fuente, slug) in enumerate(busquedas):
            try:
                for of in self.fuentes[fuente].buscar(slug):
                    if of.id not in nuevas and not self.db.existe(of.id):
                        nuevas[of.id] = of
            except Exception as e:  # noqa: BLE001
                errores += 1
                log.warning("Error en búsqueda %s/%s: %s", fuente, slug, e)
            if i < len(busquedas) - 1:
                time.sleep(random.uniform(pmin, pmax))

        self._vigilar_salud(errores, len(busquedas))

        # Prácticas primero
        ordenadas = sorted(nuevas.values(), key=lambda o: not self.es_practica(o))
        notificadas = 0
        for of in ordenadas:
            descarte = self.motivo_descarte(of)
            analisis = None
            es_practica = self.es_practica(of)

            desc = None
            if notificar and descarte is None and (self.filtro or of.fuente == "magneto"):
                desc = self._detalle(of)
                if of.fuente == "magneto" and self._es_vieja(of):
                    descarte = "antigua"

            if notificar and descarte is None and self.filtro:
                analisis = self._analizar(of, desc or "")
                if analisis:
                    es_practica = es_practica or analisis.es_practica
                    umbral = self.cfg.get("umbral_practica", 50) if es_practica else self.cfg.get("umbral_score", 55)
                    if analisis.score < umbral:
                        descarte = f"score:{analisis.score}"

            enviar = notificar and descarte is None and self.tg is not None
            if enviar:
                try:
                    self.tg.oferta(of, es_practica, analisis)
                    notificadas += 1
                    time.sleep(0.5)
                except Exception as e:  # noqa: BLE001
                    log.error("No se pudo notificar %s: %s", of.id, e)
                    continue  # no se guarda: se reintenta en la próxima ronda
            self.db.guardar(of, notificada=enviar, descartada=descarte,
                            score=analisis.score if analisis else None,
                            analisis=asdict(analisis) if analisis else None)
            log.info("%s [%s] %s %s | %s | %s", "📨" if enviar else ("🚫" if descarte else "·"),
                     analisis.score if analisis else "--", "🟩" if of.fuente == "magneto" else "🟦",
                     of.titulo, of.empresa, of.publicada)
        return len(nuevas), notificadas

    def _detalle(self, of: Oferta) -> str:
        try:
            return self.fuentes[of.fuente].detalle(of)
        except Exception as e:  # noqa: BLE001
            log.warning("No se pudo leer detalle de %s: %s", of.id, e)
            return ""

    def _es_vieja(self, of: Oferta) -> bool:
        """Magneto ordena por relevancia: a veces 'aparecen' ofertas de hace semanas."""
        try:
            fecha = date.fromisoformat(of.publicada.split()[-1])
        except (ValueError, IndexError):
            return False  # sin fecha: mejor avisar que perderla
        return (date.today() - fecha).days > self.max_dias

    def _analizar(self, of: Oferta, desc: str) -> Analisis | None:
        """Pide el puntaje a la IA. Si falla, None (se avisa igual, sin puntaje)."""
        try:
            return self.filtro.evaluar(of, desc)
        except Exception as e:  # noqa: BLE001
            log.warning("IA no disponible para %s: %s", of.id, e)
            return None

    def _vigilar_salud(self, errores: int, total: int) -> None:
        if errores == total:
            self.fallos_seguidos += 1
        else:
            self.fallos_seguidos = 0
            if self.alerta_fallo_enviada and self.tg:
                self.tg.texto("✅ Radar recuperado, Computrabajo responde de nuevo.")
            self.alerta_fallo_enviada = False
        if self.fallos_seguidos >= 3 and not self.alerta_fallo_enviada and self.tg:
            self.tg.texto("⚠️ El radar lleva 3 rondas sin poder consultar Computrabajo "
                          "(¿sin internet, bloqueo o cambió la página?).")
            self.alerta_fallo_enviada = True

    def espera(self) -> float:
        h = datetime.now().hour
        if 0 <= h < 6:
            a, b = self.cfg.get("intervalo_noche_min", 20), self.cfg.get("intervalo_noche_max", 35)
        else:
            a, b = self.cfg.get("intervalo_min", 3), self.cfg.get("intervalo_max", 6)
        return random.uniform(a, b) * 60


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="una sola ronda")
    ap.add_argument("--demo", type=int, default=0, help="enviar N ofertas actuales a Telegram y salir")
    args = ap.parse_args()

    DATA.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.handlers.RotatingFileHandler(
        DATA / "radar.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")]
    if sys.stdout is not None:  # con pythonw (modo oculto) no hay consola
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%d/%m %H:%M:%S",
                        handlers=handlers)

    # Una sola instancia a la vez (inicio automático + .bat no deben chocar)
    if not args.demo:
        global _LOCK
        _LOCK = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            _LOCK.bind(("127.0.0.1", 47613))
        except OSError:
            log.info("El radar ya está corriendo en otra ventana/proceso. Saliendo.")
            print("⚠️ El radar ya está corriendo (posiblemente oculto, desde el inicio de Windows).")
            return

    # docker stop / systemd envían SIGTERM: tratarlo como Ctrl+C para avisar por Telegram
    def _sigterm(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _sigterm)

    load_dotenv(ROOT / ".env")
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    tg = Telegram(token, chat) if token and chat else None
    if not tg:
        log.warning("Sin TELEGRAM_TOKEN/TELEGRAM_CHAT_ID en .env: solo se mostrará en consola.")

    radar = Radar(cfg, tg)

    if args.demo:
        if not tg:
            sys.exit("Configura Telegram primero (python -m radar.setup_telegram).")
        ofs = radar.ct.buscar(cfg["busquedas"][0])[: args.demo]
        tg.texto("🧪 <b>Prueba del radar</b>: así te llegarán las vacantes 👇")
        for of in ofs:
            a = radar._analizar(of, radar._detalle(of)) if radar.filtro else None
            tg.oferta(of, radar.es_practica(of) or bool(a and a.es_practica), a)
        print(f"Enviadas {len(ofs)} ofertas de prueba.")
        return

    # Al arrancar el equipo puede no haber internet todavía: esperar hasta 10 min
    for _ in range(60):
        try:
            requests.head("https://co.computrabajo.com", timeout=10)
            break
        except requests.RequestException:
            time.sleep(10)

    if tg and radar.db.total() > 0:
        msg = f"🟢 Radar encendido · revisando {len(radar.busquedas())} búsquedas cada ~10 min"
        prev = ultimo_latido()
        if prev and time.time() - prev > 15 * 60:
            msg += (f"\n🔴 Estuvo apagado desde las {hhmm(prev)} "
                    f"({duracion(time.time() - prev)} sin vigilar).")
        avisar_seguro(tg, msg)
    latir()

    # Primera vez: registrar lo existente sin avisar (para no inundar el chat)
    if radar.db.total() == 0:
        log.info("Primera ejecución: registrando ofertas actuales sin notificar...")
        n, _ = radar.ronda(notificar=False)
        msg = (f"📡 <b>Radar activo</b>\nRegistré {n} ofertas de las últimas 24h como ya vistas.\n"
               f"Desde ahora te aviso de cada vacante nueva en {len(radar.busquedas())} búsquedas.")
        log.info(msg.replace("<b>", "").replace("</b>", ""))
        if tg:
            tg.texto(msg)
        if args.once:
            return
        dormir(radar.espera(), tg)

    # Plataforma recién agregada: registrar lo actual sin avisar
    if "magneto" in radar.fuentes and radar.db.total(MG_PREFIJO) == 0:
        log.info("Magneto nuevo: registrando ofertas actuales sin notificar...")
        n, _ = radar.ronda(notificar=False, solo="magneto")
        msg = (f"🟩 <b>Magneto agregado al radar</b>\nRegistré {n} ofertas actuales como ya vistas.\n"
               f"Desde ahora también te aviso de lo nuevo en {len(radar.busquedas('magneto'))} búsquedas de Magneto.")
        log.info(msg.replace("<b>", "").replace("</b>", ""))
        avisar_seguro(tg, msg)

    try:
        while True:
            try:
                n, k = radar.ronda()
                log.info("Ronda lista: %d nuevas, %d notificadas.", n, k)
            except Exception as e:  # noqa: BLE001
                log.exception("Error en ronda: %s", e)
            latir()
            if args.once:
                break
            s = radar.espera()
            log.info("Próxima ronda en %.1f min", s / 60)
            dormir(s, tg)
    except KeyboardInterrupt:
        avisar_seguro(tg, "🔴 Radar detenido (Ctrl+C o cierre manual).", intentos=2)
    except Exception as e:  # noqa: BLE001
        log.exception("El radar se cayó: %s", e)
        avisar_seguro(tg, f"🔴 <b>El radar se cayó</b> por un error: {html.escape(str(e))[:200]}\n"
                          "Revisa radar.log.", intentos=3)
        raise


if __name__ == "__main__":
    main()
