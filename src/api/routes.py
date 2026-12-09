"""API de WhatsApp: Twilio -> FastAPI -> responder(pregunta) -> TwiML.

Se levanta con:  uvicorn src.api.routes:app --port 8000   (o: python main.py servidor)

Endpoints:
    GET  /health     el servidor está vivo (para Render y para probar)
    POST /whatsapp   webhook que Twilio llama con cada mensaje

Pasos del webhook:
    1. Validar firma     X-Twilio-Signature (descarta llamadas que no son de Twilio)
    2. Guardrails        solo texto, largo máximo, límite de mensajes por número
    3. Responder         responder(pregunta) con tiempo máximo; si falla, respaldo
    4. Registrar         logs/log_preguntas.csv con el teléfono anonimizado
    5. Devolver TwiML    respuesta recortada para que no se parta en varios mensajes
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import Response
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from src.utils.config import CONFIG, ruta
from src.utils.helpers import cargar_env


# =====================================================================
# == CONFIGURACIÓN: límites y mensajes (config.yaml) ==
# =====================================================================

API = CONFIG["api"]
MENSAJES = CONFIG["mensajes"]
MAX_ENTRADA = API["max_caracteres_entrada"]
MAX_RESPUESTA = API["max_caracteres_respuesta"]
POR_MINUTO = API["mensajes_por_minuto"]
TIMEOUT = API["timeout_respuesta"]
LOG_PATH = ruta("logs") / "log_preguntas.csv"
COLUMNAS_LOG = ["fecha", "telefono", "pregunta", "respuesta", "estado", "segundos"]

log = logging.getLogger("chatbot.api")


def _responder_por_defecto(pregunta: str) -> str:
    # Se importa al usarse: así /health arranca aunque falte chroma_db/ o la clave
    from src.pipeline.rag_pipeline import responder

    return responder(pregunta)


def _precargar_pipeline() -> None:
    from src.pipeline.rag_pipeline import precargar

    precargar()


def _firma_activada() -> bool:
    entorno = os.getenv("VALIDAR_FIRMA_TWILIO")
    if entorno is not None:
        return entorno.strip().lower() not in {"0", "false", "no"}
    return bool(API["validar_firma"])


# =====================================================================
# == PASO 1: Validar firma — solo Twilio puede llamar al webhook ==
# =====================================================================

def url_publica(request: Request) -> str:
    """URL tal como la ve Twilio (detrás de ngrok o Render llega como http interno)."""
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", request.url.netloc)
    consulta = f"?{request.url.query}" if request.url.query else ""
    return f"{proto}://{host}{request.url.path}{consulta}"


def firma_valida(request: Request, formulario: dict, token: str | None) -> bool:
    firma = request.headers.get("x-twilio-signature", "")
    if not token or not firma:
        return False
    return RequestValidator(token).validate(url_publica(request), formulario, firma)


# =====================================================================
# == PASO 2: Guardrails — límite de mensajes por número ==
# =====================================================================

class LimitePorNumero:
    """Permite como máximo `maximo` mensajes por número en `ventana` segundos."""

    def __init__(self, maximo: int, ventana: float = 60.0):
        self.maximo = maximo
        self.ventana = ventana
        self._marcas: dict[str, deque[float]] = defaultdict(deque)

    def permitir(self, numero: str, ahora: float | None = None) -> bool:
        ahora = time.monotonic() if ahora is None else ahora
        marcas = self._marcas[numero]
        while marcas and ahora - marcas[0] >= self.ventana:
            marcas.popleft()
        if len(marcas) >= self.maximo:
            return False
        marcas.append(ahora)
        return True


# =====================================================================
# == PASO 3: Responder — con tiempo máximo y mensaje de respaldo ==
# =====================================================================

async def responder_seguro(responder_fn: Callable[[str], str], pregunta: str) -> tuple[str, str]:
    """Devuelve (respuesta, estado). Nunca lanza excepciones."""
    try:
        texto = await asyncio.wait_for(asyncio.to_thread(responder_fn, pregunta), TIMEOUT)
        return (texto or MENSAJES["sin_info"]), "ok"
    except asyncio.TimeoutError:
        log.warning("responder() tardó más de %s s", TIMEOUT)
        return MENSAJES["respaldo"], "timeout"
    except Exception:  # OpenAI caído, sin chroma_db/, sin clave...
        log.exception("responder() falló")
        return MENSAJES["respaldo"], "error"


# =====================================================================
# == PASO 4: Registrar — CSV con el teléfono anonimizado ==
# =====================================================================

def anonimizar(numero: str) -> str:
    """Huella corta del número: permite contar usuarios sin guardar el teléfono."""
    return hashlib.sha256(numero.encode("utf-8")).hexdigest()[:12] if numero else ""


def registrar(ruta_log: Path, numero: str, pregunta: str, respuesta: str, estado: str, segundos: float) -> None:
    try:
        ruta_log.parent.mkdir(parents=True, exist_ok=True)
        nuevo = not ruta_log.exists()
        with open(ruta_log, "a", encoding="utf-8", newline="") as archivo:
            escritor = csv.writer(archivo)
            if nuevo:
                escritor.writerow(COLUMNAS_LOG)
            escritor.writerow([
                datetime.now().isoformat(timespec="seconds"),
                anonimizar(numero), pregunta, respuesta, estado, f"{segundos:.2f}",
            ])
    except OSError:
        log.exception("No se pudo escribir el log")  # el log nunca tumba la respuesta


# =====================================================================
# == PASO 5: Devolver TwiML — una sola respuesta corta ==
# =====================================================================

def recortar(texto: str, maximo: int = MAX_RESPUESTA) -> str:
    texto = texto.strip()
    if len(texto) <= maximo:
        return texto
    corte = texto[: maximo - 1].rsplit(" ", 1)[0]
    return corte.rstrip(" ,;:") + "…"


def twiml(texto: str | None) -> Response:
    """TwiML con el mensaje; sin texto, TwiML vacío (no se envía nada)."""
    respuesta = MessagingResponse()
    if texto:
        respuesta.message(recortar(texto))
    return Response(content=str(respuesta), media_type="application/xml")


# =====================================================================
# == EJECUCIÓN: crear la app y sus endpoints ==
# =====================================================================

def crear_app(
    responder_fn: Callable[[str], str] | None = None,
    *,
    validar_firma: bool | None = None,
    auth_token: str | None = None,
    ruta_log: Path = LOG_PATH,
) -> FastAPI:
    """Crea la app. Los tests pasan un responder falso y apagan la firma."""
    cargar_env()
    responder_fn = responder_fn or _responder_por_defecto
    validar_firma = _firma_activada() if validar_firma is None else validar_firma
    auth_token = auth_token if auth_token is not None else os.getenv("TWILIO_AUTH_TOKEN")
    limite = LimitePorNumero(POR_MINUTO)

    if validar_firma and not auth_token:
        log.warning("Falta TWILIO_AUTH_TOKEN: el webhook rechazará todos los mensajes (403)")
    if not validar_firma:
        log.warning("Validación de firma APAGADA: úsalo solo en local")

    @asynccontextmanager
    async def al_arrancar(_app: FastAPI):
        # Precarga base y modelo para que el primer cliente no espere el arranque en frío
        if responder_fn is _responder_por_defecto:
            try:
                await asyncio.to_thread(_precargar_pipeline)
                log.info("Pipeline listo (base y modelo cargados)")
            except Exception:
                log.exception("No se pudo precargar el pipeline: cada mensaje recibirá el respaldo hasta corregirlo")
        yield

    app = FastAPI(title="Chatbot RAG WhatsApp", docs_url=None, redoc_url=None, lifespan=al_arrancar)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/whatsapp")
    async def whatsapp(request: Request) -> Response:
        inicio = time.perf_counter()
        formulario = {k: str(v) for k, v in (await request.form()).items()}

        # 1. Firma
        if validar_firma and not firma_valida(request, formulario, auth_token):
            log.warning("Firma de Twilio inválida o ausente")
            return Response(status_code=403)

        numero = formulario.get("From", "")
        pregunta = formulario.get("Body", "").strip()

        # 2. Guardrails (no llaman a OpenAI)
        if not limite.permitir(numero):
            texto, estado = MENSAJES["limite"], "limite"
        elif int(formulario.get("NumMedia", "0") or 0) > 0 and not pregunta:
            texto, estado = MENSAJES["solo_texto"], "media"
        elif len(pregunta) > MAX_ENTRADA:
            texto, estado = MENSAJES["muy_largo"].format(max=MAX_ENTRADA), "muy_largo"
        # 3. Responder
        else:
            texto, estado = await responder_seguro(responder_fn, pregunta)

        # 4. Registrar y 5. TwiML
        registrar(ruta_log, numero, pregunta, texto, estado, time.perf_counter() - inicio)
        return twiml(texto)

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = crear_app()
