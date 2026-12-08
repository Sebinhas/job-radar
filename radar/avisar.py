"""Envía un aviso a Telegram desde los .bat: python -m radar.avisar detenido"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .telegram import Telegram

MENSAJES = {
    "detenido": "\U0001F534 Radar detenido manualmente. No recibirás vacantes hasta que lo vuelvas a iniciar.",
}

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
clave = sys.argv[1] if len(sys.argv) > 1 else ""
if token and chat:
    try:
        Telegram(token, chat).texto(MENSAJES.get(clave, " ".join(sys.argv[1:]) or "(sin mensaje)"))
    except Exception as e:  # noqa: BLE001
        print("No se pudo avisar por Telegram:", e)
