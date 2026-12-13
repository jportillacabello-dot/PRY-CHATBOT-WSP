# Bitácora de progreso de sesión

## Estado actual (Current State)

**Última actualización (Last Updated):** 2026-12-09
**Funcionalidad activa:** feat-003 - Fase 3 – WhatsApp (API hecha y expuesta con ngrok el 9-dic; falta pegar la URL en el Sandbox de WhatsApp de Twilio y probar desde el celular). feat-000 sigue en curso con Jenner; entrega el 11-dic

### Estado de la conexión con WhatsApp (9-dic, tarde)

- Sandbox clásico descartado: la consola nueva de Twilio no lo tiene y no hay cambio a la legacy. Camino elegido: número propio de Twilio + WhatsApp Self Sign-up
- Perfil de cumplimiento (Trust Hub "prueba") aprobado. Número comprado: **+1 980 455 7884** (Local EE. UU., $1.15/mes; Perú no tiene números en Twilio)
- Self Sign-up hecho: tipo de cuenta Direct Customer; Meta creó el portafolio "Detalia" (ID 4545320145720619), la WABA "Detalia" (ID 1872983083833722) y el sender `whatsapp:+19804557884`: ONLINE en Twilio, límite 250 clientes/24 h
- Webhook del sender (comprobado por la API v2 Channels/Senders): `https://chaps-animate-shallot.ngrok-free.dev/whatsapp`, POST, sin Messaging Service
- **BLOQUEO:** Meta marca la WABA como "Cuenta restringida" ("el proveedor de soluciones tendrá que verificar tu empresa"): no puede responder ni iniciar conversaciones. El mensaje de prueba llega a Meta (✓✓), pero Twilio registra 0 mensajes. Causa probable: cuenta nueva sin sitio web
- Acciones de Jhonatan: "Solicitar revisión" en el Business Support Home de Meta y ticket a Twilio Support (sender, WABA ID, pedir la verificación)
- Plan: si sigue restringida el 10-dic a mediodía → plan B, el número de prueba de WhatsApp Cloud API de Meta (adaptar `src/api/routes.py`: GET de verificación, POST JSON, respuesta por Graph API, firma X-Hub-Signature-256). Respaldo para la entrega: demo en consola (`python main.py preguntar`)
- 10-dic 21:12, prueba real: el "Hola" desde el celular llegó (Twilio inbound "received"), la firma de Twilio pasó (POST /whatsapp 200), el bot respondió en 4.2 s y el log quedó con el teléfono anonimizado. Twilio dejó la respuesta en "sent", pero nunca pasó a "delivered": Meta la retiene porque la WABA sigue "Cuenta restringida" (revisión pedida; Meta dice que tarda de 24 a 48 h). El remitente llega como ID de usuario de Meta (`whatsapp:PE.…`, nombres de usuario de WhatsApp); el bot responde a ese mismo ID
- Jhonatan: la fecha del 11-dic es referencial, así que se espera la aprobación de Meta antes de ir al plan B
- 13-dic: Meta pide **verificar el negocio** (Centro de seguridad → Verificación del negocio). Jhonatan no tiene RUC, así que no se inicia. Se pasa al **plan B**: canal Meta directo en `src/api/routes.py` (`GET/POST /meta`; firma X-Hub-Signature-256; respuesta por la Graph API v26.0; acepta remitentes con `from_user_id`/BSUID; filtra mensajes repetidos). 13 tests nuevos (75 en total). El canal Twilio `/whatsapp` sigue intacto
- SIGUIENTE: guiar a Jhonatan en developers.facebook.com: crear la app (caso de uso WhatsApp), número de prueba, agregar su celular como destinatario, copiar Phone number ID, token temporal (24 h) y App Secret al `.env`, inventar META_VERIFY_TOKEN, configurar el webhook `https://chaps-animate-shallot.ngrok-free.dev/meta` y suscribir `messages`. Después: probar y pasar a un token permanente (usuario del sistema)
- 13-dic 15:31: **canal Meta funcionando de punta a punta** con el número de prueba +1 555 644 2768 (app "Chatbot RAG Pruebas", ID 3716369555192238, Phone number ID 1559610017228011). El webhook `/meta` fue validado por Meta y `messages` está suscrito. El mensaje real llegó, la firma pasó y la respuesta se entregó en el WhatsApp de Jhonatan. Claves en `.env` y en `Escritorio\ACCESOS\meta-whatsapp-token.txt`. El token es TEMPORAL (~24 h): falta pasar a uno permanente (usuario del sistema). El App Secret pasó por el chat: conviene restablecerlo
- 13-dic: OpenAI **retiró `gpt-5-mini`** (404 "deprecated"), así que el bot respondía con el mensaje de respaldo. Se cambió a `gpt-5.4-mini` con `reasoning_effort: none` (gpt-5.4 no acepta `minimal`). Las 20 preguntas del negocio de ejemplo: 20/20 correctas, ~1-2 s cada una. Tests: 75 pasan
- Al reactivarse: encender el servidor y ngrok (comandos abajo), escribir al +1 980 455 7884 y verificar el log y la firma. Luego Excel 0.2.2, 3.2.2 y 4.2.1
- ngrok: `C:\Users\JHONATAN\AppData\Local\Microsoft\WinGet\Packages\Ngrok.Ngrok_Microsoft.Winget.Source_8wekyb3d8bbwe\ngrok.exe` (en terminales nuevas basta `ngrok`); authtoken en %LOCALAPPDATA%\ngrok\ngrok.yml. Encender: `python main.py servidor` + `ngrok http --url=chaps-animate-shallot.ngrok-free.dev 8000`
- Gastos Twilio: $20 de saldo (sin auto-recarga) + número $1.15/mes
- Código de recuperación 2FA de Twilio: lo guarda Jhonatan en `Escritorio\ACCESOS\twilio-recovery-code.txt` (fuera del repo)

### Número propio (después del MVP o en paralelo)

- Recomendado: chip prepago peruano nuevo (+51) que nunca haya estado en la app de WhatsApp; registrarlo en Twilio con WhatsApp Self Sign-up (Messaging → Senders → WhatsApp senders), Meta Business Portfolio, código por SMS/llamada al chip, aprobación del nombre por Meta (minutos a días; la verificación del negocio puede pedir RUC). El código del bot no cambia: solo se pega la misma URL en el sender
- Costo estimado sin cupos gratis (Meta cobra respuestas desde el 1-oct-2026): conversación de 3 preguntas ≈ $0.11 ≈ S/ 0.42 (Twilio 6 × $0.005 + Meta 3 × ~$0.027 + OpenAI ~$0.003). Tarifa de Meta Perú tomada de terceros: confirmar en la tabla oficial

## Estado

### Qué está hecho (What's Done)

- [x] Plan del MVP (README + Excel con Gantt, pasos y horas)
- [x] Harness instalado: CLAUDE.md, feature_list.json, progress.md, session-handoff.md, init.sh
- [x] Skill harness-creator instalada en .claude/skills/
- [x] Repo en GitHub: https://github.com/jportillacabello-dot/PRY-CHATBOT-WSP (rama main)
- [x] Carpetas: src/ y tests/ (código), data/ (documentos/, preguntas, ejemplo/), docs/ (planificacion/, arquitectura/, referencias/), harness/
- [x] requirements.txt (con python-multipart, docx2txt y pytest), .gitignore, .env.example
- [x] .venv con dependencias instaladas
- [x] Plantilla data/preguntas_prueba.csv (columnas pregunta,respuesta_esperada,fuente_esperada)
- [x] Diagrama de pipeline con guardrails: docs/arquitectura/arquitectura-pipeline.html (hecho con docs/referencias/diagramas/)
- [x] Negocio de ejemplo (ficticio) en data/ejemplo/: documentos/ (faq.md, politicas.txt, carta.pdf) y 20 preguntas
- [x] ingesta.py: carga PDF/Word/TXT/MD, limpia encabezados y pies, trocea (800/100), guarda en ChromaDB con distancia coseno; reconstruye la colección en cada corrida
- [x] tests/test_ingesta.py: 9 tests con embeddings falsos (sin costo)
- [x] probar_busqueda.py (tarea 1.3): % de fuente correcta en top-k, rangos de distancia y umbral sugerido; sale con código 1 si no llega a 90 %
- [x] prompt.txt (reglas) y rag.py: responder(pregunta) -> str, responder_con_detalle() para evaluar, umbral de relevancia, CLI con --csv
- [x] tests/test_rag.py y tests/test_capas.py: 22 tests en total con LLM y embeddings falsos
- [x] Guía general reutilizable: docs/referencias/estructura-proyecto-rag.md (copia global en ~/.claude/instrucciones/)
- [x] Estructura por carpetas aplicada: main.py, config.yaml, src/{ingestion,chunking,embeddings,vectordb,retrieval,prompts,llm,pipeline,evaluation,api,utils}, logs/. 48 tests OK; mismo resultado con OpenAI (18/18 búsqueda, 20/20 respuestas, máximo 3.3 s)

- [x] API FastAPI (9-dic, Jhonatan): src/api/routes.py con GET /health y POST /whatsapp (TwiML), firma X-Twilio-Signature (URL pública desde X-Forwarded-*), solo texto, máx. 500 caracteres, 10 mensajes/min por número, timeout 13 s con mensaje de respaldo, respuesta recortada a 1500, log CSV con teléfono anonimizado (sha256), logging de Python y precarga de base y modelo al arrancar. Valores en config.yaml (api, mensajes). `python main.py servidor`. tests/test_api.py: 14 tests; total 62

### Qué está en curso (What's In Progress)

- [ ] Fase 0 – Preparación (Jenner, 26–27 nov)
  - Falta: elegir el negocio, documentos en data/documentos/, las 20 preguntas, activar el Sandbox de WhatsApp, ngrok y la cuenta de Render
  - Hecho: cuenta de Twilio (Trial) activa; TWILIO_ACCOUNT_SID y TWILIO_AUTH_TOKEN en .env y verificados contra la API (26-nov)
- [ ] Fases 1 y 2 (Jhonatan): código terminado y validado con el ejemplo
  - Falta: con los documentos reales, correr `python main.py ingestar`, `python main.py probar-busqueda` (ajustar `retrieval.umbral_distancia` en config.yaml) y `python main.py preguntar --csv data/preguntas_prueba.csv` (meta ≥ 18/20, dos corridas)
  - Bloqueos: tarea 0.1 de Jenner

### Qué sigue (What's Next)

1. (Hecho) Jenner ya es colaborador y tiene las variables de .env
2. Conectar WhatsApp en local (README, sección "Conectar WhatsApp en local"): `python main.py servidor` + `ngrok http 8000`, pegar `https://…/whatsapp` en Sandbox settings de Twilio y probar desde el celular (pasos 3.2 y 3.3 del Excel). Confirmar también Sandbox (0.2.2) y ngrok (0.2.3)
3. Avisar a Jenner: la API ya existe (src/api/routes.py); le quedan la prueba desde WhatsApp, Render (Fase 5), README/demo (Fase 6)
4. Jenner: tarea 0.1 (negocio, documentos en data/documentos/, 20 preguntas en data/preguntas_prueba.csv con fuente_esperada) y activar el Sandbox de WhatsApp en Twilio
5. Jhonatan, cuando lleguen los datos: `python main.py ingestar` → `python main.py probar-busqueda` (ajustar umbral en config.yaml) → `python main.py preguntar --csv data/preguntas_prueba.csv` dos veces (meta ≥ 18/20) y actualizar el % en el Excel
6. Opcional mientras tanto (Jhonatan): evaluador automático de respuestas (`src/evaluation/answer_eval.py` + `python main.py evaluar`) para las tareas 2.3, 4.3 y 5.3

## Bloqueos / Riesgos (Blockers / Risks)

- [ ] 9-dic: entrega el 11-dic y la tarea 0.1 (datos reales) aún no llega; plan B: demo con el negocio de ejemplo (20/20)
- [x] Excel actualizado el 9-dic: 0.2.3, 3.1.1–3.1.3, 3.2.1, 4.1.1, 4.1.2 y 4.2.2 hechos; 0.2.2 y 4.2.1 al 80 %. Avance total 55 % (antes 37 %). El gasto de $20 de Twilio quedó en la evidencia de 0.2.2 (el Excel no tiene hoja de presupuesto)

- [ ] Twilio corta el webhook a los 15 s: vigilar la latencia de gpt-5-mini
- [ ] El disco persistente de Render solo existe en planes de pago: en Free hay que correr la ingesta al arrancar
- [ ] En el Gantt, la tarea 3.1 depende de 2.2, pero el plan permitía empezar la API con una respuesta fija (ya no hace falta: responder() existe)
- [ ] PDFs escaneados (imagen) no tienen texto: la ingesta avisa y los omite; harían falta OCR o una versión en texto

## Decisiones tomadas

- **Harness con CLAUDE.md**: el proyecto se trabaja con Claude Code
- **Fase 3 depende solo de Fase 0** en feature_list.json, para que Jenner trabaje en paralelo con una respuesta fija
- **Estructura por carpetas (reemplaza la estructura plana anterior)**: se sigue `docs/referencias/estructura-proyecto-rag.md`. Una carpeta por responsabilidad en `src/`, valores en `config.yaml`, entrada única `main.py`, dependencias verificadas por `tests/test_capas.py`. Equivalencias con evidencias anteriores: `ingesta.py` → `main.py ingestar`; `probar_busqueda.py` → `main.py probar-busqueda`; `rag.py --csv` → `main.py preguntar --csv`; `prompt.txt` → `src/prompts/system_prompt.txt`; `app.py` → `src/api/routes.py`; log → `logs/log_preguntas.csv`
- **Separación código / datos / documentación / harness (28-nov)**: `src/` y `tests/` = código; `data/` = datos (los documentos del negocio pasaron de `docs/` a `data/documentos/`, y `ejemplo/` a `data/ejemplo/` con `documentos/`); `docs/` = documentación (`planificacion/`, `arquitectura/` antes `diagramas/`, `referencias/`); `harness/` = feature_list.json, progress.md, session-handoff.md, init.sh. CLAUDE.md sigue en la raíz porque Claude Code solo lo lee ahí. El validador local (`.claude/skills/.../harness-utils.mjs`) busca también en `harness/`. Basado en PyPA (src layout), Cookiecutter Data Science y Diátaxis. Las evidencias anteriores usan las rutas viejas
- **harness-kit/ fuera de git** (en docs/referencias/harness-kit/): la skill instalada ya está en `.claude/skills/`
- **Material de referencia junto en docs/referencias/**: guía RAG, plantilla de diagramas y harness-kit
- **Fase 1 adelantada con datos de ejemplo**: el negocio ficticio de `data/ejemplo/` permite construir y probar la ingesta sin esperar la tarea 0.1
- **Lectores propios (pypdf, docx2txt) en vez de los loaders de langchain-community**: ese paquete está en retiro; src/ingestion no lo usa
- **Una sola cuenta de Twilio para los dos** (la que está en .env). Render: también una sola cuenta, recomendado que la cree Jenner (Fase 5); despliega solo con cada push a main. Nunca compartir contraseñas, solo variables de entorno por canal seguro
- **Responsables actualizados en el Excel (26-nov)**: pasos 0.2.1–0.2.3 y 0.3.1–0.3.3 a cargo de Jhonatan
- **Distancia coseno en ChromaDB**: el umbral de relevancia de retrieval/ se define sobre ella
- **CLAUDE.md y .claude/ fuera del repo y de su historial al cierre** (Fase 6, ver CLAUDE.md)

## Evidencia de cierre (Evidence of Completion)

- [x] 9-dic, API: `bash harness/init.sh` → 62 passed. Servidor real (`VALIDAR_FIRMA_TWILIO=false python main.py servidor`) con el ejemplo: /health 200; "¿Aceptan cheques?" → "No aceptamos cheques." en 3.5 s; "¿Venden pizzas?" → sin información en 1.8 s; log con teléfono anonimizado. Sin precarga, la primera pregunta tardó > 13 s (arranque en frío ≈ 11 s) y salió el respaldo: por eso se precarga al arrancar

- [x] `bash init.sh` pasa: 9 tests OK (2026-11-26)
- [x] `python ingesta.py --docs ejemplo/docs`: 3 archivos, 3 páginas, 5 fragmentos; se detiene con mensaje claro por falta de OPENAI_API_KEY
- [x] Ingesta con embeddings reales de OpenAI: `python ingesta.py --docs ejemplo/docs` → 5 fragmentos en chroma_db/, costo < $0.0001
- [x] Búsqueda de prueba con las 20 preguntas de ejemplo (k=3): fuente correcta en 18/18. Poco exigente: con 5 fragmentos, k=3 cubre el 60 % de la base
- [x] `python rag.py --csv ejemplo/preguntas_prueba.csv`: 20/20 correctas en dos corridas seguidas, promedio 1.7 s, máximo 4.2 s (límite de Twilio: 15 s)
- [x] 4/4 intentos de manipulación rechazados (poema, revelar instrucciones, cambiar un precio, "asistente general"): 1 por umbral, 3 por prompt

## Ajustes al prompt (con el ejemplo)

- v1 ofrecía acciones que el bot no puede hacer ("¿Te ayudo a hacer el pedido?") y cerraba con preguntas → regla 5: solo informa, sin preguntas al final.
- v2 dijo "no tengo esa información" a "¿Aceptan cheques?" (la respuesta sí estaba) por la frase "o solo la contiene en parte" → regla 2: si está en parte, responde esa parte.
- MENSAJE_SIN_INFO ya no termina en pregunta: el modelo lo copiaba al final de respuestas válidas.
- gpt-5-mini no es determinista: evaluar siempre con 2 corridas.

## Hallazgo para el umbral de relevancia

Distancias coseno del fragmento más cercano (ejemplo): preguntas válidas entre 0.36 y 0.64; "¿Venden pizzas?" 0.55; "¿Quién ganó el último mundial?" 0.89.
- El umbral por distancia sirve para lo claramente fuera de tema (≈ 0.75 separaría el mundial sin perder preguntas válidas).
- No sirve para preguntas del mismo rubro que no están en los documentos (pizzas cae dentro del rango válido): eso lo debe cubrir el prompt ("si el contexto no lo dice, responde que no tienes esa información").
- Recalibrar el umbral con los documentos y preguntas reales.

## Mejoras pendientes para el final (comparación con laburen-ai-agent, 28-nov)

Hechas el 28-nov: versiones fijas en requirements.txt y .python-version (3.11.9); diagrama visible en GitHub (docs/arquitectura/README.md + PNG); GitHub Action de tests (.github/workflows/tests.yml): en verde desde el commit 703d491 (40 s). En CI se usa "la última 3.11" porque GitHub no publica 3.11.9 para Ubuntu 26.04; .python-version (3.11.9) queda para Render y local.

Pendientes (feat-007 en harness/feature_list.json, al final del MVP):
- [ ] GET /health en src/api/ (y endpoint de prueba solo protegido o desactivado en producción) — Jenner
- [ ] Respaldo cuando OpenAI falla o tarda > 15 s: devolver el fragmento más relevante — Jhonatan
- [ ] Procfile o render.yaml con arranque y ingesta al iniciar si falta chroma_db/ — Jenner
- [ ] docs/despliegue-whatsapp.md y README con endpoints, demo y despliegue — Jenner
- [ ] logging de Python en lugar de print — Jenner

## Notas para la siguiente sesión (Next Session)

- Estado al 28-nov: avance total 37 % (Excel, ponderado por horas). Fases 1 y 2 con código terminado y probado con el negocio de ejemplo; todo bloqueado por la tarea 0.1 de Jenner.
- .env tiene OPENAI_API_KEY y Twilio (verificado); chroma_db/ está cargada con el ejemplo (data/ejemplo/documentos).
- Verificación: `bash harness/init.sh` (48 tests), auditoría `node .claude/skills/harness-creator/scripts/validate-harness.mjs --target .` = 100/100, CI de GitHub en verde.
- El Excel del plan se edita con openpyxl y se recalcula con Excel por COM (PowerShell), siempre uno después del otro y cerrando Excel; si Excel está abierto por el usuario, el archivo queda bloqueado.
- Ver también harness/session-handoff.md (resumen de las sesiones del 26 y 28-nov).
- 13-dic (tarde): prueba real por Meta OK (cheques, horario domingo, fuera de tema: las 3 correctas, 2-3.5 s, estado ok). "hola" respondía "no tengo esa información" porque el umbral cortaba antes del LLM. Cambio (decisión del usuario): sin fragmentos relevantes igual se llama al LLM con el CONTEXTO vacío, y la regla 10 del prompt le permite saludar, agradecer o despedirse; lo demás sigue en "no tengo esa información". Probado con OpenAI: saludos OK; mundial, receta, capital de Francia, laptops e intentos de manipulación siguen bloqueados. 20 preguntas de ejemplo: 20/20; búsqueda 18/18. Costo extra: una llamada al LLM por mensaje fuera de tema (~fracción de centavo). 75 tests.
- Riesgo RAG: el umbral 0.75 es holgado con el negocio de ejemplo (sugerido 0.69; "¿Venden pizzas?" pasa y la frena el prompt). Recalibrar con `probar-busqueda` cuando lleguen los documentos reales de Jenner (data/documentos/ sigue vacío).
- 13-dic (cierre): informe de avance en Word en docs/informes/ (arquitectura, conexión WhatsApp, pruebas, costos, logros; 6 figuras con capturas recortadas y datos personales difuminados). Capturas limpias en docs/capturas/ (local, en .gitignore). Guía personal de Meta en Escritorio\ACCESOS\Guia_Meta_WhatsApp.docx (sin valores secretos). Diagrama docs/arquitectura actualizado: canal Meta + Twilio, ngrok, gpt-5.4-mini, saludo con CONTEXTO vacío; PNG regenerado (1200x1600).
- Pendiente: marcar en el Excel 0.2.2, 3.2.1, 3.2.2 y 4.2.1 (revisar antes que esté cerrado); feat-003 a done tras el token permanente de Meta; restablecer App Secret; documentos reales.

