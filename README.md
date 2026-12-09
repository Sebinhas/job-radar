# 📡 JobRadar

**Radar de vacantes y prácticas en Colombia con IA.** Monitor de ofertas de empleo y prácticas para Colombia que revisa **Computrabajo** y **Magneto** cada ~10 minutos, evalúa cada vacante contra tu perfil con un LLM y te avisa por **Telegram** solo de las que valen la pena.

Lo construí mientras buscaba mi práctica profesional: en vez de refrescar portales todo el día, dejé que un programa lo hiciera por mí y me avisara en minutos cuando aparece algo que encaja.

```
🟢 Match 85% · 🎓 PRÁCTICA
🟩 Magneto
Practicante Desarrollo / Automatización 2027-1
🏢 Empresa S.A. · 📍 Medellín · 💰 $1.900.000
📝 Desarrollo de interfaces SPA y automatización de procesos
✅ Coincide con su stack React/TypeScript y experiencia en automatización
[ 👀 Ver y postular ]
```

## ✨ Qué hace

- **Multi-plataforma**: Computrabajo 🟦 y Magneto 🟩 en una misma base de datos, sin duplicados.
- **Filtro con IA**: descarga la descripción completa y un LLM devuelve un puntaje 0–100, si es práctica, nivel, resumen del cargo, por qué encaja contigo y qué requisitos te faltan. Solo avisa si supera el umbral.
- **Prácticas primero**: detecta prácticas y pasantías y las prioriza con un umbral propio.
- **Filtros rápidos sin gastar IA**: palabras excluidas en el título (ventas, senior, call center…) y descarte de ofertas viejas.
- **Avisos en Telegram** con botones para ver la oferta y postularse.
- **Pensado para correr 24/7**, en tu PC o en la nube con Docker (guía gratis con Oracle Cloud):
  - Una sola instancia a la vez (lock por socket).
  - Ritmo humano: intervalos aleatorios, pausas entre búsquedas y rondas más espaciadas de noche.
  - **Latido y detección de suspensión**: si el equipo se suspende o se apaga, al volver te avisa cuánto tiempo estuvo sin vigilar.
  - Te avisa si el programa se cae, si se detiene a mano o si los portales dejan de responder.
  - La primera ejecución registra las ofertas existentes sin avisar, para no inundar el chat.

## 🧱 Arquitectura

```
radar/
├── monitor.py        # Bucle principal: rondas, filtros, latido, avisos de estado
├── computrabajo.py   # Scraper de Computrabajo (listado + detalle)
├── magneto.py        # Scraper de Magneto (páginas públicas + JSON-LD JobPosting)
├── filtro.py         # Prompt de evaluación y modelo de resultado (Analisis)
├── llm.py            # Cliente LLM multi-proveedor: Gemini | Anthropic | Claude CLI
├── telegram.py       # Formato de los avisos y envío (Bot API, sin librerías extra)
├── db.py             # SQLite: ofertas vistas, puntaje y análisis
├── avisar.py         # Avisos puntuales desde scripts (.bat)
└── setup_telegram.py # Asistente para conectar tu bot
deploy/               # Despliegue en la nube: guía Oracle Cloud, setup de la VM, subida de secretos
scripts/windows/      # Iniciar / detener / ver log en Windows
Dockerfile · docker-compose.yml
```

Flujo de cada ronda:

```
búsquedas (config.yaml) ──► scraping ──► ¿ya vista? ──► filtro por título ──► detalle
        ──► ¿muy vieja? ──► puntaje IA vs. perfil.yaml ──► ¿supera umbral? ──► Telegram + SQLite
```

## 🚀 Instalación

Requiere Python 3.10+.

```bash
git clone <este-repo>
cd <este-repo>
pip install -r requirements.txt
```

### 1. Bot de Telegram
1. En Telegram, habla con **@BotFather** → `/newbot` → copia el token.
2. Ejecuta el asistente, que guarda el token y tu chat id en `.env`:
   ```bash
   python -m radar.setup_telegram
   ```

### 2. IA
Copia `.env.example` a `.env` y configura un proveedor:

| Proveedor | Variables |
|---|---|
| Gemini (por defecto, tiene capa gratuita) | `GEMINI_API_KEY` |
| Anthropic | `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY` |
| Claude Code CLI | `LLM_PROVIDER=claude-cli` |

Opcional: `LLM_MODEL` para cambiar el modelo.

### 3. Tu perfil y tus búsquedas
- Copia `perfil.example.yaml` a `perfil.yaml` y escribe tu perfil real. Es lo que la IA usa para puntuar cada vacante.
- Ajusta `config.yaml`: búsquedas de cada portal, palabras excluidas, umbrales e intervalos.

### 4. Ejecutar
```bash
python -m radar.monitor            # bucle continuo
python -m radar.monitor --once     # una sola ronda
python -m radar.monitor --demo 3   # envía 3 ofertas actuales a Telegram para ver el formato
```

En Windows, `scripts/windows/iniciar_radar.bat`, `detener_radar.bat` y `ver_log.bat` hacen lo obvio. Para que arranque oculto al iniciar sesión, adapta `scripts/windows/radar_oculto.example.vbs` y ponle un acceso directo en `shell:startup`.

## ☁️ Desplegar 24/7 (sin dejar el PC encendido)

```bash
docker compose up -d --build    # necesita .env y perfil.yaml junto al compose
```

- Los datos (`radar.db`, `radar.log`, `latido.txt`) quedan en `./data/` y sobreviven a reinicios y actualizaciones.
- La imagen usa la hora de Colombia (`TZ=America/Bogota`), necesaria para el intervalo nocturno.
- `docker compose down` avisa por Telegram que el radar se detuvo. Si el proceso se cuelga, el healthcheck lo marca como `unhealthy`.
- Variables opcionales: `RADAR_DATA_DIR` (carpeta de datos) y `PERFIL_PATH` (ruta del perfil).

**Guía paso a paso, gratis, en Oracle Cloud Always Free:** [`deploy/ORACLE.md`](deploy/ORACLE.md).

## ⚙️ Configuración (`config.yaml`)

| Clave | Para qué |
|---|---|
| `busquedas` | Slugs de Computrabajo: `co.computrabajo.com/trabajo-de-<slug>` |
| `magneto.busquedas` / `magneto.ubicacion` | Búsquedas de Magneto: `/co/trabajos/buscar/<ubicacion>/<slug>` |
| `magneto.max_dias` | Ignora ofertas de Magneto más antiguas (ordena por relevancia, no por fecha) |
| `palabras_practica` | Palabras que marcan una oferta como práctica 🎓 |
| `excluir_titulo` | Palabras que descartan una oferta sin gastar IA |
| `umbral_score` / `umbral_practica` | Puntaje mínimo para avisar |
| `intervalo_*` | Minutos entre rondas (día y noche) |

## 🤝 Uso responsable

- Solo lee **páginas públicas**, a ritmo humano (rondas cada ~10 min con pausas aleatorias).
- En Magneto respeta su `robots.txt` y no usa URLs con parámetros.
- No automatiza postulaciones ni inicia sesión en ningún portal: te avisa, y tú decides y te postulas.
- Los portales pueden cambiar su HTML en cualquier momento. Si el radar deja de encontrar ofertas, te avisa por Telegram después de 3 rondas fallidas.

## 🛠️ Stack

Python · requests · BeautifulSoup · SQLite · Telegram Bot API · Gemini / Claude
