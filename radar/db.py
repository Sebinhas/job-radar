"""Persistencia local (SQLite) de ofertas vistas."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .computrabajo import Oferta

SCHEMA = """
CREATE TABLE IF NOT EXISTS ofertas (
    id TEXT PRIMARY KEY,
    titulo TEXT,
    empresa TEXT,
    ubicacion TEXT,
    url TEXT,
    busqueda TEXT,
    publicada_txt TEXT,
    visto_en TEXT,
    notificada INTEGER DEFAULT 0,
    descartada TEXT,
    estado TEXT DEFAULT 'nueva',
    data TEXT
);
"""


class DB:
    def __init__(self, path: str | Path):
        self.conn = sqlite3.connect(str(path))
        self.conn.executescript(SCHEMA)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(ofertas)")}
        for col, tipo in (("score", "INTEGER"), ("analisis", "TEXT")):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE ofertas ADD COLUMN {col} {tipo}")
        self.conn.commit()

    def existe(self, oferta_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM ofertas WHERE id=?", (oferta_id,)).fetchone() is not None

    def guardar(self, of: Oferta, notificada: bool, descartada: str | None = None,
                score: int | None = None, analisis: dict | None = None) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO ofertas (id,titulo,empresa,ubicacion,url,busqueda,publicada_txt,visto_en,notificada,descartada,data,score,analisis)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (of.id, of.titulo, of.empresa, of.ubicacion, of.url, of.busqueda, of.publicada,
             datetime.now().isoformat(timespec="seconds"), int(notificada), descartada,
             json.dumps(asdict(of), ensure_ascii=False), score,
             json.dumps(analisis, ensure_ascii=False) if analisis else None),
        )
        self.conn.commit()

    def total(self, prefijo_id: str | None = None) -> int:
        if prefijo_id:
            return self.conn.execute("SELECT COUNT(*) FROM ofertas WHERE id LIKE ?",
                                     (prefijo_id + "%",)).fetchone()[0]
        return self.conn.execute("SELECT COUNT(*) FROM ofertas").fetchone()[0]
