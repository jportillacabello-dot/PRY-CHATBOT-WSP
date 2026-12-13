# Chatbot RAG en WhatsApp

Bot que responde por WhatsApp las consultas de los clientes de un negocio usando **solo** la información de sus documentos (RAG). Si la respuesta no está en los documentos, lo dice.

[![Tests](https://github.com/jportillacabello-dot/PRY-CHATBOT-WSP/actions/workflows/tests.yml/badge.svg)](https://github.com/jportillacabello-dot/PRY-CHATBOT-WSP/actions/workflows/tests.yml)

**Flujo:** WhatsApp → Twilio o Meta (Cloud API) → FastAPI (`src/api/`) → búsqueda en ChromaDB → gpt-5.4-mini → respuesta (TwiML con Twilio, Graph API con Meta). Diagrama completo con los guardrails: [docs/arquitectura](docs/arquitectura/README.md).

## Instalación

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # y completa las claves
```

`.env` necesita:

| Variable | De dónde sale |
|---|---|
| `OPENAI_API_KEY` | platform.openai.com → API keys |
| `TWILIO_ACCOUNT_SID` | console.twilio.com → Account Info |
| `TWILIO_AUTH_TOKEN` | console.twilio.com → Account Info |

`.env` nunca se sube al repositorio.

## Uso

```bash
python main.py ingestar                         # data/documentos/ → base vectorial
python main.py probar-busqueda                  # ¿la búsqueda trae el fragmento correcto?
python main.py preguntar "¿A qué hora abren?"   # una pregunta (sin texto: conversación)
python main.py preguntar --csv data/preguntas_prueba.csv
python main.py servidor                         # webhook de WhatsApp (= uvicorn src.api.routes:app)
```

Para probar sin datos reales, usa el negocio ficticio de `data/ejemplo/`:

```bash
python main.py ingestar --docs data/ejemplo/documentos
python main.py preguntar --csv data/ejemplo/preguntas_prueba.csv
```

### Conectar WhatsApp en local (ngrok)

1. `python main.py servidor` y, en otra terminal, `ngrok http --url=TU-DOMINIO.ngrok-free.app 8000` (dominio fijo gratis de ngrok).
2. Abre `https://…ngrok…/health`: debe responder `{"status":"ok"}`.
3. Conecta **uno** de los dos canales:

| Canal | Cuándo usarlo | Dónde va la URL |
|---|---|---|
| **Meta directo** (WhatsApp Cloud API) | Número de prueba gratis de Meta, sin verificar el negocio | developers.facebook.com → tu app → WhatsApp → Configuración → Webhook: URL `https://…ngrok…/meta`, token = `META_VERIFY_TOKEN`; suscribir el campo `messages` |
| **Twilio** | Número de Twilio registrado como WhatsApp Sender (requiere negocio verificado en Meta) | Twilio → Phone numbers & senders → WhatsApp → tu número → Configuration details → *Webhook URL* `https://…ngrok…/whatsapp` (POST) |

| Endpoint | Para qué |
|---|---|
| `GET /health` | comprobar que el servidor está vivo (Render y pruebas) |
| `POST /whatsapp` | webhook de Twilio: devuelve la respuesta en TwiML |
| `GET /meta` | verificación del webhook de Meta (`hub.challenge`) |
| `POST /meta` | webhook de Meta: responde 200 al instante y envía la respuesta por la Graph API |

Claves en `.env` (ver `.env.example`): Twilio usa `TWILIO_AUTH_TOKEN`; Meta usa `META_ACCESS_TOKEN`, `META_PHONE_NUMBER_ID`, `META_APP_SECRET` y `META_VERIFY_TOKEN`. Cada canal valida su firma (`X-Twilio-Signature` o `X-Hub-Signature-256`): un `curl` directo recibe 403 (es lo esperado). Para probar en local sin firmas, agrega `VALIDAR_FIRMA_TWILIO=false` en `.env` y quítalo después. Guardrails (en `config.yaml`, sección `api`), iguales en los dos canales: solo texto, máximo 500 caracteres, 10 mensajes por minuto por número, respuesta de respaldo si OpenAI falla o tarda más de 13 s, y respuesta recortada a 1500 caracteres. Cada consulta queda en `logs/log_preguntas.csv` con el teléfono anonimizado.

Tests: `python -m pytest` (no llaman a OpenAI). También corren solos en GitHub en cada push (pestaña *Actions*).

Requiere Python 3.11 (ver `.python-version`). Las versiones de `requirements.txt` están fijas: para actualizar una, cámbiala, corre los tests y sube solo si pasan.

## Estructura

| Carpeta | Contenido |
|---|---|
| `src/` | Código: ingesta, búsqueda, prompts, LLM, pipeline, evaluación, API |
| `tests/` | Pruebas |
| `data/` | Documentos del negocio, preguntas de prueba y negocio de ejemplo |
| `docs/` | Documentación: plan, arquitectura y referencias ([índice](docs/README.md)) |
| `config.yaml` | Modelos, tamaño de fragmentos, umbral, rutas y mensajes |

## Equipo

Jhonatan (ingesta y RAG) · Jenner (WhatsApp, calidad, despliegue y cierre).
