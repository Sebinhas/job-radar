"""Fase 2: puntaje de match entre una oferta y el perfil, usando un LLM."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from .computrabajo import Oferta
from .llm import LLM

SYSTEM = """Eres un reclutador técnico experto en Colombia. Evalúas qué tan buena es una vacante de un portal de empleo
(Computrabajo, Magneto) para este candidato, y respondes SOLO en JSON.

PERFIL DEL CANDIDATO:
{perfil}

CRITERIOS DE PUNTAJE (0-100):
- Prioridad máxima: PRÁCTICAS universitarias / pasantías en desarrollo de software, datos, IA, sistemas o TI,
  en Medellín/Área Metropolitana o remoto -> 80-100.
- Empleos junior o semi-senior de desarrollo (frontend, backend, full-stack, datos, IA, automatización) cuyo stack
  coincide con el perfil -> 65-95 según coincidencia.
- Soporte técnico, infraestructura o TI general -> 40-65.
- Exige muchos más años de experiencia de los que tiene (ej. 5+ años, senior/lead) -> máximo 45.
- "Aprendiz SENA" exclusivo para técnicos/tecnólogos SENA (él es universitario) -> máximo 40,
  salvo que acepte universitarios.
- Fuera de Antioquia y presencial obligatorio -> máximo 30.
- No relacionado con tecnología (ventas, administración, SST, salud, etc.) -> 0-10.
"""

PROMPT = """VACANTE
Título: {titulo}
Empresa: {empresa}
Ubicación: {ubicacion}
Modalidad: {modalidad}
Salario: {salario}

Descripción:
{descripcion}

Devuelve exactamente este JSON:
{{
  "score": <0-100>,
  "es_tecnologia": <true|false>,
  "es_practica": <true|false>,
  "nivel": "<practica|junior|semi-senior|senior|no-aplica>",
  "resumen": "<qué harías en ese cargo, máx 15 palabras>",
  "por_que": "<por qué encaja con su perfil, máx 25 palabras>",
  "faltantes": "<requisitos importantes que no cumple, o vacío>"
}}"""


@dataclass
class Analisis:
    score: int
    es_tecnologia: bool
    es_practica: bool
    nivel: str
    resumen: str
    por_que: str
    faltantes: str


class Filtro:
    def __init__(self, perfil_path: Path, llm: LLM | None = None):
        perfil = yaml.safe_load(perfil_path.read_text(encoding="utf-8"))
        perfil.pop("reglas_respuesta", None)
        self.system = SYSTEM.format(perfil=yaml.safe_dump(perfil, allow_unicode=True, sort_keys=False))
        self.llm = llm or LLM()

    def evaluar(self, of: Oferta, descripcion: str) -> Analisis:
        d = self.llm.json(self.system, PROMPT.format(
            titulo=of.titulo, empresa=of.empresa or "Confidencial", ubicacion=of.ubicacion,
            modalidad=of.modalidad or "No indica", salario=of.salario or "No indica",
            descripcion=descripcion or "(sin descripción)",
        ))
        return Analisis(
            score=max(0, min(100, int(d.get("score", 0)))),
            es_tecnologia=bool(d.get("es_tecnologia")),
            es_practica=bool(d.get("es_practica")),
            nivel=str(d.get("nivel", "")),
            resumen=str(d.get("resumen", "")).strip(),
            por_que=str(d.get("por_que", "")).strip(),
            faltantes=str(d.get("faltantes", "")).strip(),
        )
