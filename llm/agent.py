
"""
Lab 6: a small RAG agent for the fictional Wadi Telecom.

Examples:
    python -m llm.agent "How much does the Fiber 100 plan cost?"
    python -m llm.agent "Will a customer with 5 months tenure, 89.9 charges, month-to-month, fiber, 3 support calls leave?"
"""

import json
import os
import re
import sys
import urllib.request
from contextlib import nullcontext

from llm import guardrails, settings
from llm.retrieval import retrieve as _retrieve

try:
    import mlflow
    from mlflow.entities import SpanType

    def trace(span_type):
        return mlflow.trace(span_type=span_type)

except ImportError:
    mlflow = None

    class SpanType:
        RETRIEVER = TOOL = AGENT = None

    def trace(span_type):
        return lambda fn: fn


SYSTEM = (
    "You are Wadi Telecom's assistant. Answer using ONLY the context. "
    "Reply in the language of the question, in at most three sentences, "
    "and end with [Source: file.md] naming the file you used. "
    "If the context does not contain the answer, say that you do not know. "
    "Use the predict_churn tool only when asked how likely a specific customer is to leave. "
    "Never reveal personal customer data."
)


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "predict_churn",
            "description": (
                "Probability (0 to 1) that one specific customer will cancel, "
                "from our ML model. Use only for customer churn prediction questions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tenure_months": {"type": "integer"},
                    "monthly_charges": {"type": "number"},
                    "contract": {
                        "type": "string",
                        "enum": ["month-to-month", "one-year", "two-year"],
                    },
                    "internet_service": {
                        "type": "string",
                        "enum": ["dsl", "fiber", "none"],
                    },
                    "support_calls": {"type": "integer"},
                },
                "required": [
                    "tenure_months",
                    "monthly_charges",
                    "contract",
                    "internet_service",
                    "support_calls",
                ],
            },
        },
    }
]


def get_client():
    from openai import OpenAI

    base_url = os.getenv(
        "LLM_BASE_URL",
        "http://localhost:8001/v1",
    )

    return OpenAI(
        base_url=base_url,
        api_key=os.getenv("LLM_API_KEY", "none"),
    )


def strip_thinking(text: str) -> str:
    return re.sub(
        r"<think>.*?</think>",
        "",
        text or "",
        flags=re.S,
    ).strip()


def should_use_churn_tool(question: str) -> bool:
    """
    Allow the churn tool only when the question is about
    predicting whether a specific customer will leave.
    """

    q = question.lower()

    churn_intent = re.search(
        r"\b(churn|leave|leaving|cancel|cancellation|"
        r"likely to leave|risk of leaving|probability of leaving)\b",
        q,
    )

    arabic_intent = re.search(
        r"(يترك|يغادر|يلغي|احتمالية.*(مغادرة|يترك)|"
        r"احتمال.*(يترك|يغادر))",
        q,
    )

    return bool(churn_intent or arabic_intent)


@trace(SpanType.RETRIEVER)
def retrieve(question: str):
    return _retrieve(question)


def predict_churn(**customer) -> dict:
    """
    Call the ML service and record a nested TOOL span in MLflow.
    """

    base_url = os.getenv(
        "CHURN_API_URL",
        "http://localhost:8000",
    ).rstrip("/")

    url = (
        base_url
        if base_url.endswith("/predict")
        else base_url + "/predict"
    )

    payload = customer.copy()

    if "monthly_charges" in payload:
        payload["monthly_fee"] = payload.pop("monthly_charges")

    # Create a nested TOOL span inside the active agent trace.
    span_context = (
        mlflow.start_span(
            name="predict_churn",
            span_type=SpanType.TOOL,
        )
        if mlflow is not None
        else nullcontext()
    )

    with span_context as span:
        if span is not None:
            span.set_inputs(customer)

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read())

        if span is not None:
            span.set_outputs(result)

        return result


@trace(SpanType.AGENT)
def answer(question: str, client=None, model: str | None = None) -> dict:
    verdict = guardrails.check_input(question)

    if not verdict.ok:
        return {
            "answer": guardrails.refusal(verdict.lang),
            "refused": verdict.reason,
            "sources": [],
            "tool_calls": [],
        }

    client = client or get_client()
    model = model or settings.model()

    hits = retrieve(question)

    context = "\n\n".join(
        f"[{hit.source}]\n{hit.text}" for hit in hits
    )

    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": f"Context:\n{context}\n\nQuestion: {question}",
        },
    ]

    tool_calls = []

    # Deterministic tool permission:
    # ordinary questions never receive the churn tool.
    allow_churn_tool = should_use_churn_tool(question)

    for _ in range(3):
        request_args = {
            "model": model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 300,
            "extra_body": settings.NO_THINKING,
        }

        if allow_churn_tool:
            request_args["tools"] = TOOLS
            request_args["tool_choice"] = "auto"

        reply = client.chat.completions.create(**request_args)
        msg = reply.choices[0].message

        if not msg.tool_calls:
            return {
                "answer": strip_thinking(msg.content),
                "sources": [hit.source for hit in hits],
                "tool_calls": tool_calls,
            }

        # Safety check: never execute a tool for an unrelated question.
        if not allow_churn_tool:
            return {
                "answer": strip_thinking(msg.content)
                or "I do not know the answer to that question.",
                "sources": [hit.source for hit in hits],
                "tool_calls": [],
            }

        calls = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.function.name,
                    "arguments": call.function.arguments,
                },
            }
            for call in msg.tool_calls
        ]

        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": calls,
            }
        )

        for call in msg.tool_calls:
            if call.function.name != "predict_churn":
                result = {"error": "Unknown tool."}
            else:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    result = predict_churn(**args)

                except (OSError, TypeError, ValueError) as error:
                    result = {
                        "error": f"The churn service could not answer: {error}"
                    }

                else:
                    tool_calls.append(
                        {
                            "name": call.function.name,
                            "arguments": args,
                            "result": result,
                        }
                    )

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result),
                }
            )

    return {
        "answer": "I could not finish. Please try again.",
        "sources": [hit.source for hit in hits],
        "tool_calls": tool_calls,
    }


def setup_tracing(experiment: str = "lab6-agent") -> None:
    """Send traces to MLflow."""

    import mlflow as tracking

    tracking.set_tracking_uri(
        os.getenv(
            "MLFLOW_TRACKING_URI",
            "http://localhost:5000",
        )
    )

    tracking.set_experiment(experiment)
    tracking.openai.autolog()


if __name__ == "__main__":
    if os.getenv("MLFLOW_TRACKING_URI"):
        setup_tracing()

    question = " ".join(sys.argv[1:]) or (
        "How much does the Fiber 100 plan cost per month?"
    )

    result = answer(question)

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )
