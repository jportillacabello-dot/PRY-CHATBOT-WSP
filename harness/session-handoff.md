# Traspaso de sesión (Session Handoff)

## Objetivo actual (Current Objective)

- Meta: MVP de chatbot RAG en WhatsApp (26-nov → 11-dic-2026), ≥ 18/20 preguntas correctas.
- Estado actual: código de Jhonatan (Fases 1 y 2) terminado y probado con el negocio de ejemplo. Bloqueado por la tarea 0.1 de Jenner (negocio real, documentos, 20 preguntas). Avance total 55 % (9-dic).
- Rama / commit: `main` en https://github.com/jportillacabello-dot/PRY-CHATBOT-WSP (último: ver `git log --oneline -1`).

## Completado en las sesiones del 26 y 28-nov

- [x] Harness (CLAUDE.md en la raíz; resto en `harness/`) y skill `harness-creator` en `.claude/skills/` (validador ajustado para buscar en `harness/`).
- [x] Estructura: `src/` (ingestion, chunking, embeddings, vectordb, retrieval, prompts, llm, pipeline, evaluation, api, utils), `tests/`, `data/` (documentos/, preguntas, ejemplo/), `docs/` (planificacion/, arquitectura/, referencias/), `harness/`, `main.py`, `config.yaml`.
- [x] Ingesta, búsqueda con umbral de relevancia, prompt (9 reglas) y `responder(pregunta) -> str`. Con el ejemplo: 18/18 en búsqueda, 20/20 en respuestas (2 corridas), máx. 4.2 s, 4/4 intentos de manipulación rechazados.
- [x] Guía general `docs/referencias/estructura-proyecto-rag.md` (copia global en `C:\Users\JHONATAN\.claude\instrucciones\`, referenciada desde el CLAUDE.md global).
- [x] Código comentado por pasos (`PASO N: objetivo`).
- [x] Excel del plan con % de avance por paso, tarea, fase y responsable.
- [x] Twilio (Trial) verificado; credenciales en `.env` (cuenta compartida por los dos).
- [x] README raíz, `docs/README.md`, diagrama en PNG visible en GitHub.
- [x] Versiones fijas en `requirements.txt`, `.python-version` = 3.11.9, GitHub Action de tests en verde.
- [x] Comparación con `JimeFioni/laburen-ai-agent`: lo pendiente quedó en `feat-007`.

## Evidencia de verificación (Verification Evidence)

| Chequeo | Comando | Resultado | Notas |
|---|---|---|---|
| Tests | `bash harness/init.sh` | 48 passed | También desde otra carpeta |
| Harness | `node .claude/skills/harness-creator/scripts/validate-harness.mjs --target .` | 100/100 | |
| CI | GitHub Actions `tests.yml` | success (40 s) | Usa "la última 3.11" |
| Búsqueda | `python main.py probar-busqueda --preguntas data/ejemplo/preguntas_prueba.csv` | 18/18 | Umbral sugerido 0.69 (actual 0.75) |
| Respuestas | `python main.py preguntar --csv data/ejemplo/preguntas_prueba.csv` | 20/20 | Revisado a mano |
| Instalación limpia | venv nuevo + `pip install -r requirements.txt` + `pip check` | OK | En Windows usar una ruta corta (límite de 260 caracteres) |

## Decisiones tomadas

- Código en `src/` con una carpeta por responsabilidad; `main.py` en la raíz; valores en `config.yaml`; reglas de dependencias verificadas por `tests/test_capas.py`.
- `docs/` es documentación; los documentos del negocio que se ingestan van en `data/documentos/`.
- Una sola cuenta de Twilio y una de Render (recomendado que la cree Jenner). Nunca compartir contraseñas.
- Sin coautoría de Claude en commits ni documentos. Al cierre (Fase 6), `CLAUDE.md`, `.claude/` y `harness/` salen del repo y de su historial (ver CLAUDE.md).

## Bloqueos / Riesgos (Blockers / Risks)

- Tarea 0.1 de Jenner (bloquea validar las Fases 1 y 2 con datos reales).
- Render gratis no guarda `chroma_db/`: hace falta ingesta al arrancar (en `feat-007`).
- Twilio corta el webhook a los 15 s.
- PDFs escaneados no tienen texto (harían falta OCR).

## Arranque de la siguiente sesión (Next Session Startup)

1. Lee `CLAUDE.md`.
2. Lee `harness/feature_list.json` y `harness/progress.md` (sección "Qué sigue").
3. Revisa este traspaso.
4. Ejecuta `bash harness/init.sh` antes de editar.

## Sesiones del 9 al 13-dic (WhatsApp)

- Twilio: número +1 980 455 7884 registrado (negocio "Detalia"), pero Meta dejó la cuenta **restringida** y para quitarla exige verificar el negocio con RUC, que Jhonatan no tiene. El canal `/whatsapp` (Twilio) queda listo pero inactivo
- **Plan B en uso:** canal Meta directo `/meta` (WhatsApp Cloud API) con el número de prueba **+1 555 644 2768**. Funciona de punta a punta (13-dic): webhook validado, `messages` suscrito, respuesta entregada en el celular
- OpenAI retiró `gpt-5-mini`; ahora se usa `gpt-5.4-mini` con `reasoning_effort: none`. 20/20 en las preguntas del ejemplo
- 75 tests pasan. Último commit: ver `git log`
- El bot y ngrok corren como tareas en segundo plano de la sesión de Claude: tras compactar o cerrar pueden estar apagados. Comprobar con `curl https://chaps-animate-shallot.ngrok-free.dev/health` y encender en orden: 1) `python main.py servidor`, 2) `ngrok http --url=chaps-animate-shallot.ngrok-free.dev 8000`

## Siguiente paso recomendado (Recommended Next Step)

1. Revisar el resultado de la prueba final de Jhonatan: 3 preguntas al +1 555 644 2768 ("¿Aceptan cheques?", "¿A qué hora abren los domingos?", "¿Quién ganó el último mundial?"). Verificarlo en `logs/log_preguntas.csv` (estado `ok`) y en el log del servidor
2. Si sale bien: marcar en el Excel 0.2.2, 3.2.1, 3.2.2 y 4.2.1 (comprobar antes que el Excel esté cerrado) y feat-003 → done, con su evidencia
3. Seguridad: token permanente de Meta (usuario del sistema en Meta Business; el temporal vence ~24 h después del 13-dic 15:10) y restablecer el App Secret (pasó por el chat). Jhonatan escribe los valores nuevos directo en `.env`
4. Opcional: subir `graph_version` a v27.0 (Meta ya la ofrece); Fase 5 (Render) usará la misma URL `/meta` cambiando ngrok por el dominio de Render
5. Datos reales de Jenner (tarea 0.1): ingesta + `probar-busqueda` + `preguntar --csv`
