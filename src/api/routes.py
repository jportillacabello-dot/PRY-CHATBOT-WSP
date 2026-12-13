"""API de WhatsApp: dos canales que comparten guardrails y responder(pregunta).

Se levanta con:  uvicorn src.api.routes:app --port 8000   (o: python main.py servidor)

Endpoints:
    GET  /health     el servidor está vivo (para Render y para probar)
    POST /whatsapp   canal Twilio: Twilio llama con cada mensaje y espera TwiML
    GET  /meta       canal Meta: verificación del webhook (hub.challenge)
    POST /meta       canal Meta: WhatsApp Cloud API; la respuesta se envía aparte por la Graph API

Pasos de cada mensaje:
    1. Validar firma     X-Twilio-Signature o X-Hub-Signature-256 (descarta llamadas falsas)
    2. Guardrails        solo texto, largo máximo, límite por número, mensajes repetidos (Meta)
    3. Responder         responder(pregunta) con tiempo máximo; si falla, respaldo
    4. Registrar         logs/log_preguntas.csv con el teléfono anonimizado
    5. Contestar         Twilio: TwiML en la respuesta HTTP · Meta: POST a /{phone_id}/messages
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import json
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Awaitable, Callable

import httpx
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import PlainTextResponse, Response
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from src.utils.config import CONFIG, ruta
from src.utils.helpers import cargar_env


# =====================================================================
# == CONFIGURACIÓN: límites y mensajes (config.yaml) ==
# =====================================================================

API = CONFIG["api"]
META = API["meta"]
MENSAJES = CONFIG["mensajes"]
MAX_ENTRADA = API["max_caracteres_entrada"]
MAX_RESPUESTA = API["max_caracteres_respuesta"]
POR_MINUTO = API["mensajes_por_minuto"]
TIMEOUT = API["timeout_respuesta"]
LOG_PATH = ruta("logs") / "log_preguntas.csv"
COLUMNAS_LOG = ["fecha", "telefono", "pregunta", "respuesta", "estado", "segundos"]
TIPOS_MEDIA = {"image", "audio", "video", "document", "sticker", "location", "contacts"}

log = logging.getLogger("chatbot.api")

EnviarFn = Callable[[dict, str], Awaitable[None]]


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
# == PASO 1: Validar firma — solo Twilio o Meta pueden llamar al webhook ==
# =====================================================================

def url_publica(request: Request) -> str:
    """URL tal como la ve Twilio (detrás de ngrok o Render llega como http interno)."""
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", request.url.netloc)
    consulta = f"?{request.url.query}" if request.url.query else ""
    return f"{proto}://{host}{request.url.path}{consulta}"


def firma_valida(request: Request, formulario: dict, token: str | None) -> bool:
    """Twilio: X-Twilio-Signature calculada con la URL pública y el formulario."""
    firma = request.headers.get("x-twilio-signature", "")
    if not token or not firma:
        return False
    return RequestValidator(token).validate(url_publica(request), formulario, firma)


def firma_meta_valida(cuerpo: bytes, cabecera: str, secreto: str | None) -> bool:
    """Meta: X-Hub-Signature-256 = "sha256=" + HMAC-SHA256 del cuerpo con el App Secret."""
    if not secreto or not cabecera.startswith("sha256="):
        return False
    esperado = hmac.new(secreto.encode("utf-8"), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(cabecera.removeprefix("sha256="), esperado)


# =====================================================================
# == PASO 2: Guardrails — límite por número y mensajes repetidos ==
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


class MensajesVistos:
    """Recuerda los últimos ids: Meta reenvía la notificación si no recibe 200 a tiempo."""

    def __init__(self, maximo: int = 1000):
        self._orden: deque[str] = deque(maxlen=maximo)
        self._ids: set[str] = set()

    def repetido(self, id_mensaje: str) -> bool:
        if not id_mensaje:
            return False
        if id_mensaje in self._ids:
            return True
        if len(self._orden) == self._orden.maxlen:
            self._ids.discard(self._orden[0])
        self._orden.append(id_mensaje)
        self._ids.add(id_mensaje)
        return False


# =====================================================================
# == PASO 3: Responder — guardrails, tiempo máximo y mensaje de respaldo ==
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


async def atender(
    limite: LimitePorNumero,
    responder_fn: Callable[[str], str],
    numero: str,
    pregunta: str,
    es_media: bool,
) -> tuple[str, str]:
    """Mismos guardrails para los dos canales; solo llama a OpenAI si pasan todos."""
    # 3.1 Guardrails (no llaman a OpenAI)
    if not limite.permitir(numero):
        return MENSAJES["limite"], "limite"
    if es_media and not pregunta:
        return MENSAJES["solo_texto"], "media"
    if len(pregunta) > MAX_ENTRADA:
        return MENSAJES["muy_largo"].format(max=MAX_ENTRADA), "muy_largo"
    # 3.2 Respuesta del pipeline RAG
    return await responder_seguro(responder_fn, pregunta)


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
# == PASO 5: Contestar — TwiML (Twilio) o Graph API (Meta) ==
# =====================================================================

def recortar(texto: str, maximo: int = MAX_RESPUESTA) -> str:
    texto = texto.strip()
    if len(texto) <= maximo:
        return texto
    corte = texto[: maximo - 1].rsplit(" ", 1)[0]
    return corte.rstrip(" ,;:") + "…"


def twiml(texto: str | None) -> Response:
    """Twilio: TwiML con el mensaje; sin texto, TwiML vacío (no se envía nada)."""
    respuesta = MessagingResponse()
    if texto:
        respuesta.message(recortar(texto))
    return Response(content=str(respuesta), media_type="application/xml")


def mensajes_meta(payload: dict) -> list[dict]:
    """Meta: saca los mensajes entrantes de la notificación (ignora estados de entrega).

    Con los nombres de usuario de WhatsApp, Meta puede omitir el teléfono ("from") y mandar
    solo el id de usuario ("from_user_id"/"user_id"); en ese caso se responde con "recipient".
    """
    salida = []
    for entrada in payload.get("entry") or []:
        for cambio in entrada.get("changes") or []:
            for mensaje in (cambio.get("value") or {}).get("messages") or []:
                tipo = mensaje.get("type", "")
                if tipo != "text" and tipo not in TIPOS_MEDIA:
                    continue  # reacciones, botones, etc.: no se contestan
                telefono = mensaje.get("from") or ""
                usuario = mensaje.get("from_user_id") or mensaje.get("user_id") or ""
                if not (telefono or usuario):
                    continue
                salida.append({
                    "id": mensaje.get("id", ""),
                    "numero": telefono or usuario,
                    "destino": {"to": telefono} if telefono else {"recipient": usuario},
                    "texto": ((mensaje.get("text") or {}).get("body") or "").strip(),
                    "es_media": tipo in TIPOS_MEDIA,
                })
    return salida


async def enviar_meta(destino: dict, texto: str) -> None:
    """Meta: envía la respuesta con la Graph API. Nunca lanza excepciones."""
    token = os.getenv("META_ACCESS_TOKEN")
    phone_id = os.getenv("META_PHONE_NUMBER_ID")
    if not token or not phone_id:
        log.error("Faltan META_ACCESS_TOKEN o META_PHONE_NUMBER_ID: no se puede responder por Meta")
        return
    url = f"{META['url_base']}/{META['graph_version']}/{phone_id}/messages"
    cuerpo = {"messaging_product": "whatsapp", **destino, "type": "text", "text": {"body": recortar(texto)}}
    try:
        async with httpx.AsyncClient(timeout=META["timeout_envio"]) as cliente:
            r = await cliente.post(url, json=cuerpo, headers={"Authorization": f"Bearer {token}"})
        if r.status_code >= 400:
            log.error("Meta rechazó el envío (%s): %s", r.status_code, r.text[:300])
    except httpx.HTTPError:
        log.exception("No se pudo enviar la respuesta a Meta")


# =====================================================================
# == EJECUCIÓN: crear la app y sus endpoints ==
# =====================================================================

def crear_app(
    responder_fn: Callable[[str], str] | None = None,
    *,
    validar_firma: bool | None = None,
    auth_token: str | None = None,
    meta_secreto: str | None = None,
    meta_verify_token: str | None = None,
    enviar_fn: EnviarFn | None = None,
    ruta_log: Path = LOG_PATH,
) -> FastAPI:
    """Crea la app. Los tests pasan un responder y un enviar falsos, y apagan la firma."""
    cargar_env()
    responder_fn = responder_fn or _responder_por_defecto
    enviar_fn = enviar_fn or enviar_meta
    validar_firma = _firma_activada() if validar_firma is None else validar_firma
    auth_token = auth_token if auth_token is not None else os.getenv("TWILIO_AUTH_TOKEN")
    meta_secreto = meta_secreto if meta_secreto is not None else os.getenv("META_APP_SECRET")
    meta_verify_token = meta_verify_token if meta_verify_token is not None else os.getenv("META_VERIFY_TOKEN")
    limite = LimitePorNumero(POR_MINUTO)
    vistos = MensajesVistos()

    if validar_firma and not auth_token:
        log.warning("Falta TWILIO_AUTH_TOKEN: el canal Twilio rechazará todos los mensajes (403)")
    if validar_firma and not meta_secreto:
        log.warning("Falta META_APP_SECRET: el canal Meta rechazará todos los mensajes (403)")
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

    # --- Canal Twilio: la respuesta va en el mismo HTTP (TwiML) ---
    @app.post("/whatsapp")
    async def whatsapp(request: Request) -> Response:
        inicio = time.perf_counter()
        formulario = {k: str(v) for k, v in (await request.form()).items()}

        if validar_firma and not firma_valida(request, formulario, auth_token):
            log.warning("Firma de Twilio inválida o ausente")
            return Response(status_code=403)

        numero = formulario.get("From", "")
        pregunta = formulario.get("Body", "").strip()
        es_media = int(formulario.get("NumMedia", "0") or 0) > 0
        texto, estado = await atender(limite, responder_fn, numero, pregunta, es_media)

        registrar(ruta_log, numero, pregunta, texto, estado, time.perf_counter() - inicio)
        return twiml(texto)

    # --- Canal Meta: verificación del webhook (se hace una vez al configurarlo) ---
    @app.get("/meta")
    def meta_verificar(request: Request) -> Response:
        p = request.query_params
        token = p.get("hub.verify_token", "")
        if p.get("hub.mode") == "subscribe" and meta_verify_token and hmac.compare_digest(token, meta_verify_token):
            return PlainTextResponse(p.get("hub.challenge", ""))
        log.warning("Verificación del webhook de Meta rechazada (token distinto)")
        return Response(status_code=403)

    # --- Canal Meta: responde 200 al instante y contesta aparte ---
    async def atender_meta(mensaje: dict) -> None:
        inicio = time.perf_counter()
        texto, estado = await atender(limite, responder_fn, mensaje["numero"], mensaje["texto"], mensaje["es_media"])
        await enviar_fn(mensaje["destino"], texto)
        registrar(ruta_log, mensaje["numero"], mensaje["texto"], texto, estado, time.perf_counter() - inicio)

    @app.post("/meta")
    async def meta(request: Request, tareas: BackgroundTasks) -> Response:
        cuerpo = await request.body()
        if validar_firma and not firma_meta_valida(cuerpo, request.headers.get("x-hub-signature-256", ""), meta_secreto):
            log.warning("Firma de Meta inválida o ausente")
            return Response(status_code=403)
        try:
            payload = json.loads(cuerpo or b"{}")
        except ValueError:
            return Response(status_code=400)

        for mensaje in mensajes_meta(payload):
            if not vistos.repetido(mensaje["id"]):
                tareas.add_task(atender_meta, mensaje)
        return Response(status_code=200)

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = crear_app()
