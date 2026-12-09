"""API (Fase 3): webhook de WhatsApp en routes.py.

    python main.py servidor          (o: uvicorn src.api.routes:app)

routes.py:
    - GET /health y POST /whatsapp (Twilio envía formulario, se responde TwiML)
    - valida la firma X-Twilio-Signature, solo texto, largo máximo y límite por número
    - llama solo a src.pipeline.rag_pipeline.responder(pregunta), con tiempo máximo
    - si falla o tarda, responde el mensaje de respaldo (nunca un error a Twilio)
    - registra cada consulta en logs/log_preguntas.csv (teléfono anonimizado)

Valores en config.yaml (sección api y mensajes). Pruebas: tests/test_api.py.
Es la única carpeta que puede importar FastAPI y Twilio.
"""
