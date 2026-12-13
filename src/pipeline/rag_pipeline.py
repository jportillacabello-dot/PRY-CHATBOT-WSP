"""Pipeline RAG: pregunta -> fragmentos -> LLM (gpt-5.4-mini) -> respuesta.

Expone el contrato que usa la API: responder(pregunta) -> str.

Pasos:
    1. Abrir base y modelo   una sola vez por proceso (precargar() al arrancar el servidor)
    2. Responder             buscar, filtrar por umbral y llamar al LLM con lo relevante
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_core.language_models.chat_models import BaseChatModel

from src.llm.llm_client import crear_llm, extraer_texto
from src.prompts.prompt_templates import MENSAJE_SIN_INFO, MENSAJE_VACIO, armar_mensajes
from src.retrieval.retriever import K, UMBRAL_DISTANCIA, buscar, filtrar_relevantes
from src.vectordb.vector_store import abrir_base


# =====================================================================
# == CONFIGURACIÓN: forma de la respuesta detallada ==
# =====================================================================

@dataclass
class Respuesta:
    """Resultado completo de una consulta (para evaluar y depurar)."""

    texto: str
    fuentes: list[str] = field(default_factory=list)
    distancias: list[float] = field(default_factory=list)
    uso_llm: bool = False


# =====================================================================
# == PASO 1: Abrir base y modelo — se crean en la primera pregunta ==
# =====================================================================

@lru_cache(maxsize=1)
def _base_por_defecto() -> Chroma:
    return abrir_base()


@lru_cache(maxsize=1)
def _llm_por_defecto() -> BaseChatModel:
    return crear_llm()


def precargar() -> None:
    """Abre la base y el modelo antes de la primera pregunta (evita ~7 s en frío)."""
    _base_por_defecto()
    _llm_por_defecto()


# =====================================================================
# == PASO 2: Responder — búsqueda, umbral y LLM ==
# =====================================================================

def responder_con_detalle(
    pregunta: str,
    *,
    base: Chroma | None = None,
    llm: BaseChatModel | None = None,
    k: int = K,
    umbral: float = UMBRAL_DISTANCIA,
) -> Respuesta:
    """Responde y devuelve también las fuentes y distancias (para evaluar)."""
    # 2.1 Pregunta vacía: saludo, sin buscar ni gastar
    pregunta = (pregunta or "").strip()
    if not pregunta:
        return Respuesta(MENSAJE_VACIO)

    # 2.2 Buscar fragmentos (retrieval)
    resultados = buscar(pregunta, base or _base_por_defecto(), k)
    distancias = [round(d, 3) for _, d in resultados]

    # 2.3 Guardrail: al LLM solo llegan los fragmentos relevantes. Si no hay
    #     ninguno, igual se le llama con el CONTEXTO vacío: así responde a un
    #     saludo o agradecimiento, y para lo demás el prompt lo obliga a decir
    #     el mensaje de "sin información"
    relevantes = filtrar_relevantes(resultados, umbral)

    # 2.4 Llamar al LLM con reglas + contexto + pregunta (prompts, llm)
    salida = (llm or _llm_por_defecto()).invoke(armar_mensajes(pregunta, relevantes))
    texto = extraer_texto(salida) or MENSAJE_SIN_INFO
    fuentes = list(dict.fromkeys(d.metadata.get("fuente", "?") for d in relevantes))
    return Respuesta(texto, fuentes=fuentes, distancias=distancias, uso_llm=True)


# =====================================================================
# == CONTRATO CON api/: la única función que usa la capa de entrada ==
# =====================================================================

def responder(pregunta: str) -> str:
    """Recibe el texto del cliente y devuelve la respuesta.

    Puede lanzar excepciones (OpenAI caído, timeout, base inexistente):
    api/ las captura y envía el mensaje de respaldo.
    """
    return responder_con_detalle(pregunta).texto
