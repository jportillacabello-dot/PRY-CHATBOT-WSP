"""Tests del webhook de WhatsApp (src/api/routes.py) sin Twilio ni OpenAI reales."""

import csv
import time

import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from src.api import routes
from src.api.routes import LimitePorNumero, anonimizar, crear_app, recortar

NUMERO = "whatsapp:+51999888777"
TOKEN = "token-de-prueba"


def _cliente(tmp_path, responder=lambda p: f"Respuesta a: {p}", **kwargs):
    kwargs.setdefault("validar_firma", False)
    app = crear_app(responder, ruta_log=tmp_path / "log.csv", **kwargs)
    return TestClient(app)


def _mensaje(body="¿A qué hora abren?", **extra):
    return {"From": NUMERO, "Body": body, "NumMedia": "0", **extra}


def test_health(tmp_path):
    r = _cliente(tmp_path).get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_responde_en_twiml(tmp_path):
    r = _cliente(tmp_path).post("/whatsapp", data=_mensaje())
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "<Message>Respuesta a: ¿A qué hora abren?</Message>" in r.text


def test_error_del_pipeline_da_respaldo(tmp_path):
    def falla(_):
        raise RuntimeError("OpenAI caído")

    r = _cliente(tmp_path, falla).post("/whatsapp", data=_mensaje())
    assert r.status_code == 200
    assert routes.MENSAJES["respaldo"] in r.text


def test_timeout_da_respaldo(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "TIMEOUT", 0.1)
    r = _cliente(tmp_path, lambda p: time.sleep(1) or "tarde").post("/whatsapp", data=_mensaje())
    assert routes.MENSAJES["respaldo"] in r.text


def test_mensaje_largo_no_llama_al_pipeline(tmp_path):
    llamadas = []
    cliente = _cliente(tmp_path, lambda p: llamadas.append(p) or "x")
    r = cliente.post("/whatsapp", data=_mensaje("a" * (routes.MAX_ENTRADA + 1)))
    assert "muy largo" in r.text and not llamadas


def test_solo_imagen_pide_texto(tmp_path):
    r = _cliente(tmp_path).post("/whatsapp", data=_mensaje("", NumMedia="1"))
    assert routes.MENSAJES["solo_texto"] in r.text


def test_limite_por_numero(tmp_path):
    cliente = _cliente(tmp_path)
    respuestas = [cliente.post("/whatsapp", data=_mensaje()).text for _ in range(routes.POR_MINUTO + 1)]
    assert all("Respuesta a:" in t for t in respuestas[:-1])
    assert routes.MENSAJES["limite"] in respuestas[-1]


def test_limite_se_libera_despues_de_la_ventana():
    limite = LimitePorNumero(2, ventana=60)
    assert limite.permitir("a", 0) and limite.permitir("a", 1)
    assert not limite.permitir("a", 2)
    assert limite.permitir("b", 2)          # otro número no se ve afectado
    assert limite.permitir("a", 61)


def test_respuesta_larga_se_recorta():
    texto = "palabra " * 500
    recortado = recortar(texto, 100)
    assert len(recortado) <= 100 and recortado.endswith("…")
    assert recortar("corto", 100) == "corto"


def test_log_anonimiza_el_telefono(tmp_path):
    _cliente(tmp_path).post("/whatsapp", data=_mensaje())
    with open(tmp_path / "log.csv", encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    assert len(filas) == 1
    assert filas[0]["telefono"] == anonimizar(NUMERO) != NUMERO
    assert "999888777" not in (tmp_path / "log.csv").read_text(encoding="utf-8")
    assert filas[0]["estado"] == "ok"


@pytest.mark.parametrize("firma", [None, "firma-falsa"])
def test_firma_invalida_es_rechazada(tmp_path, firma):
    llamadas = []
    cliente = _cliente(tmp_path, lambda p: llamadas.append(p) or "x", validar_firma=True, auth_token=TOKEN)
    headers = {"X-Twilio-Signature": firma} if firma else {}
    r = cliente.post("/whatsapp", data=_mensaje(), headers=headers)
    assert r.status_code == 403 and not llamadas


def test_firma_valida_es_aceptada(tmp_path):
    cliente = _cliente(tmp_path, validar_firma=True, auth_token=TOKEN)
    datos = _mensaje()
    url = "https://mi-bot.ngrok-free.app/whatsapp"   # la URL pública configurada en Twilio
    firma = RequestValidator(TOKEN).compute_signature(url, datos)
    headers = {
        "X-Twilio-Signature": firma,
        "X-Forwarded-Proto": "https",
        "X-Forwarded-Host": "mi-bot.ngrok-free.app",
    }
    r = cliente.post("/whatsapp", data=datos, headers=headers)
    assert r.status_code == 200 and "Respuesta a:" in r.text


def test_sin_token_rechaza_todo(tmp_path):
    cliente = _cliente(tmp_path, validar_firma=True, auth_token="")
    r = cliente.post("/whatsapp", data=_mensaje(), headers={"X-Twilio-Signature": "x"})
    assert r.status_code == 403


# ---------------------------------------------------------------------
# Canal Meta (WhatsApp Cloud API): /meta
# ---------------------------------------------------------------------

import hashlib
import hmac
import json

from src.api.routes import MensajesVistos, firma_meta_valida, mensajes_meta

SECRETO = "secreto-de-la-app"
VERIFY = "mi-token-de-verificacion"


def _cliente_meta(tmp_path, responder=lambda p: f"Respuesta a: {p}", **kwargs):
    enviados = []

    async def enviar_falso(destino, texto):
        enviados.append((destino, texto))

    kwargs.setdefault("validar_firma", False)
    app = crear_app(responder, ruta_log=tmp_path / "log.csv", enviar_fn=enviar_falso,
                    meta_secreto=SECRETO, meta_verify_token=VERIFY, **kwargs)
    return TestClient(app), enviados


def _notificacion(*mensajes):
    return {"object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": {"messages": list(mensajes)}}]}]}


def _texto(body="¿A qué hora abren?", id_="wamid.1", **remitente):
    remitente = remitente or {"from": "51999888777"}
    return {"id": id_, "type": "text", "text": {"body": body}, **remitente}


def _firmar(cuerpo: bytes) -> str:
    return "sha256=" + hmac.new(SECRETO.encode(), cuerpo, hashlib.sha256).hexdigest()


def test_meta_verificacion_del_webhook(tmp_path):
    cliente, _ = _cliente_meta(tmp_path)
    ok = cliente.get("/meta", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "123"})
    assert ok.status_code == 200 and ok.text == "123"
    malo = cliente.get("/meta", params={"hub.mode": "subscribe", "hub.verify_token": "otro", "hub.challenge": "123"})
    assert malo.status_code == 403


def test_meta_responde_por_la_graph_api(tmp_path):
    cliente, enviados = _cliente_meta(tmp_path)
    r = cliente.post("/meta", json=_notificacion(_texto()))
    assert r.status_code == 200
    assert enviados == [({"to": "51999888777"}, "Respuesta a: ¿A qué hora abren?")]


def test_meta_usuario_sin_telefono_usa_recipient(tmp_path):
    cliente, enviados = _cliente_meta(tmp_path)
    cliente.post("/meta", json=_notificacion(_texto(from_user_id="PE.abc123")))
    assert enviados[0][0] == {"recipient": "PE.abc123"}


def test_meta_mensaje_repetido_se_contesta_una_vez(tmp_path):
    cliente, enviados = _cliente_meta(tmp_path)
    for _ in range(2):
        cliente.post("/meta", json=_notificacion(_texto(id_="wamid.repetido")))
    assert len(enviados) == 1


def test_meta_imagen_pide_texto_y_estados_se_ignoran(tmp_path):
    cliente, enviados = _cliente_meta(tmp_path)
    imagen = {"id": "wamid.2", "type": "image", "from": "51999888777", "image": {"id": "x"}}
    reaccion = {"id": "wamid.3", "type": "reaction", "from": "51999888777"}
    cliente.post("/meta", json=_notificacion(imagen, reaccion))
    estados = {"entry": [{"changes": [{"value": {"statuses": [{"status": "delivered"}]}}]}]}
    cliente.post("/meta", json=estados)
    assert enviados == [({"to": "51999888777"}, routes.MENSAJES["solo_texto"])]


def test_meta_error_del_pipeline_envia_respaldo(tmp_path):
    def falla(_):
        raise RuntimeError("OpenAI caído")

    cliente, enviados = _cliente_meta(tmp_path, falla)
    cliente.post("/meta", json=_notificacion(_texto()))
    assert enviados[0][1] == routes.MENSAJES["respaldo"]


def test_meta_log_anonimiza(tmp_path):
    cliente, _ = _cliente_meta(tmp_path)
    cliente.post("/meta", json=_notificacion(_texto()))
    contenido = (tmp_path / "log.csv").read_text(encoding="utf-8")
    assert anonimizar("51999888777") in contenido and "999888777" not in contenido


@pytest.mark.parametrize("firma", [None, "sha256=falsa"])
def test_meta_firma_invalida_es_rechazada(tmp_path, firma):
    cliente, enviados = _cliente_meta(tmp_path, validar_firma=True)
    headers = {"X-Hub-Signature-256": firma} if firma else {}
    r = cliente.post("/meta", content=json.dumps(_notificacion(_texto())), headers=headers)
    assert r.status_code == 403 and not enviados


def test_meta_firma_valida_es_aceptada(tmp_path):
    cliente, enviados = _cliente_meta(tmp_path, validar_firma=True)
    cuerpo = json.dumps(_notificacion(_texto())).encode()
    r = cliente.post("/meta", content=cuerpo,
                     headers={"X-Hub-Signature-256": _firmar(cuerpo), "Content-Type": "application/json"})
    assert r.status_code == 200 and len(enviados) == 1


def test_firma_meta_sin_secreto_rechaza():
    assert not firma_meta_valida(b"{}", "sha256=abc", "")
    assert not firma_meta_valida(b"{}", "abc", SECRETO)


def test_mensajes_vistos_olvida_los_viejos():
    vistos = MensajesVistos(maximo=2)
    assert not vistos.repetido("a") and not vistos.repetido("b")
    assert vistos.repetido("a")
    assert not vistos.repetido("c")      # "a" sale de la memoria
    assert not vistos.repetido("a")
    assert not vistos.repetido("")       # sin id nunca se considera repetido


def test_mensajes_meta_ignora_notificaciones_vacias():
    assert mensajes_meta({}) == []
    assert mensajes_meta({"entry": [{"changes": [{"value": {}}]}]}) == []
