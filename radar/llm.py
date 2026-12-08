"""Cliente LLM multi-proveedor. Se elige con LLM_PROVIDER en .env (gemini | anthropic | claude-cli)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time

import requests


class LLMError(RuntimeError):
    pass


def _extraer_json(texto: str) -> dict:
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", texto, re.S)
        if m:
            return json.loads(m.group(0))
        raise LLMError(f"Respuesta no es JSON: {texto[:200]}")


class LLM:
    def __init__(self, provider: str | None = None, model: str | None = None, timeout: int = 60):
        self.provider = (provider or os.getenv("LLM_PROVIDER") or "gemini").lower()
        self.model = model or os.getenv("LLM_MODEL") or {
            "gemini": "gemini-flash-lite-latest",
            "anthropic": "claude-haiku-5-5",
            "claude-cli": "haiku",
        }[self.provider]
        self.timeout = timeout

    def json(self, system: str, prompt: str) -> dict:
        ultimo = None
        for intento in range(3):
            try:
                return _extraer_json(getattr(self, "_" + self.provider.replace("-", "_"))(system, prompt))
            except (LLMError, requests.RequestException, json.JSONDecodeError, subprocess.SubprocessError) as e:
                ultimo = e
                time.sleep(3 * (intento + 1))
        raise LLMError(f"{self.provider} falló: {ultimo}")

    # --- Proveedores ---
    def _gemini(self, system: str, prompt: str) -> str:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise LLMError("Falta GEMINI_API_KEY")
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
            },
            timeout=self.timeout,
        )
        if r.status_code == 429:
            time.sleep(20)
            raise LLMError("Gemini rate limit (429)")
        if r.status_code >= 400:
            raise LLMError(f"Gemini {r.status_code}: {r.text[:300]}")
        d = r.json()
        try:
            return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError):
            raise LLMError(f"Gemini sin contenido: {str(d)[:300]}")

    def _anthropic(self, system: str, prompt: str) -> str:
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("Falta ANTHROPIC_API_KEY")
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            json={"model": self.model, "max_tokens": 2000, "system": system + "\nResponde SOLO con JSON válido.",
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=self.timeout,
        )
        if r.status_code >= 400:
            raise LLMError(f"Anthropic {r.status_code}: {r.text[:300]}")
        return "".join(b.get("text", "") for b in r.json()["content"])

    def _claude_cli(self, system: str, prompt: str) -> str:
        out = subprocess.run(
            ["claude", "-p", "--model", self.model, "--append-system-prompt", system + "\nResponde SOLO con JSON válido."],
            input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=self.timeout * 3, shell=os.name == "nt",
        )
        if out.returncode != 0:
            raise LLMError(f"claude -p: {out.stderr[:300]}")
        return out.stdout
