import os
import sys
from functools import lru_cache

from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq

# Du plus fiable au plus répandu ; chaque méthode a droit à plusieurs essais.
METHODS = ("json_schema", "function_calling")


@lru_cache(maxsize=1)
def get_llm() -> ChatGroq:
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    return ChatGroq(model=model, temperature=0, max_retries=4, **extra)


def call_structured(schema, messages, attempts_per_method: int = 2):
    """Sortie structurée validée par Pydantic, avec nouvel essai automatique si invalide."""
    errors: list[str] = []
    last = None
    for method in METHODS:
        runnable = get_llm().with_structured_output(schema, method=method)
        for attempt in range(attempts_per_method):
            msgs = list(messages)
            if last:
                msgs.append(
                    HumanMessage(
                        f"Your previous answer was invalid: {last}\n"
                        "Return a corrected answer as valid JSON."
                    )
                )
            try:
                result = runnable.invoke(msgs)
                print(f"[structured] {method} OK", file=sys.stderr)
                return result
            except Exception as exc:  # noqa: BLE001
                last = str(exc)[:600]
                errors.append(f"{method} essai {attempt + 1} : {last}")
    raise RuntimeError("Structured output failed:\n" + "\n".join(errors))