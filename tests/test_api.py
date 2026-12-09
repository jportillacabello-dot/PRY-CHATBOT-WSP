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
