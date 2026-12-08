"""Asistente para conectar el bot de Telegram.

1. En Telegram habla con @BotFather -> /newbot -> copia el token.
2. Ejecuta:  python -m radar.setup_telegram
3. Pega el token, luego envíale cualquier mensaje a tu bot.
"""
from __future__ import annotations

import time
from pathlib import Path

import requests
from dotenv import dotenv_values

ENV = Path(__file__).resolve().parent.parent / ".env"


def guardar_env(clave: str, valor: str) -> None:
    datos = dict(dotenv_values(ENV)) if ENV.exists() else {}
    datos[clave] = valor
    ENV.write_text("".join(f"{k}={v}\n" for k, v in datos.items()), encoding="utf-8")


def main() -> None:
    actual = dotenv_values(ENV).get("TELEGRAM_TOKEN") if ENV.exists() else None
    token = input(f"Token del bot{' [Enter = usar el guardado]' if actual else ''}: ").strip() or actual
    if not token:
        raise SystemExit("Necesito el token de @BotFather.")

    api = f"https://api.telegram.org/bot{token}"
    me = requests.get(f"{api}/getMe", timeout=15).json()
    if not me.get("ok"):
        raise SystemExit(f"Token inválido: {me}")
    usuario = me["result"]["username"]
    guardar_env("TELEGRAM_TOKEN", token)
    print(f"\n✅ Bot @{usuario} OK. Ahora abre https://t.me/{usuario} y envíale cualquier mensaje (ej. /start)...")

    requests.get(f"{api}/deleteWebhook", timeout=15)
    for _ in range(60):
        upd = requests.get(f"{api}/getUpdates", params={"timeout": 5}, timeout=20).json()
        for u in reversed(upd.get("result", [])):
            msg = u.get("message") or u.get("edited_message")
            if msg:
                chat_id = str(msg["chat"]["id"])
                guardar_env("TELEGRAM_CHAT_ID", chat_id)
                requests.post(f"{api}/sendMessage", json={
                    "chat_id": chat_id,
                    "text": "🤝 ¡Conectado! Aquí te llegarán las vacantes de Computrabajo apenas salgan."})
                print(f"✅ Chat vinculado ({chat_id}). Revisa tu Telegram.")
                return
        time.sleep(1)
    raise SystemExit("No recibí ningún mensaje en 5 minutos. Vuelve a intentarlo.")


if __name__ == "__main__":
    main()
