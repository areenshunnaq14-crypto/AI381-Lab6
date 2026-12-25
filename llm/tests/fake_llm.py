"""A fake LLM client for tests: the same call shape as the OpenAI client, but no model and no network.

It lets the tests check the agent's own logic (guardrails, retrieval, the tool call and the final answer) in a few
milliseconds. It is NOT a model: it quotes the first retrieved document, or asks for the churn tool.
"""

import json
import re
from types import SimpleNamespace as NS


class FakeClient:
    def __init__(self):
        self.calls = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, model, messages, **kwargs):
        self.calls.append(messages)
        question = messages[1]["content"].split("Question:", 1)[-1]
        already_called = any(m["role"] == "tool" for m in messages)
        if "leave" in question and not already_called:
            args = {"tenure_months": 5, "monthly_charges": 89.9, "contract": "month-to-month",
                    "internet_service": "fiber", "support_calls": 3}
            call = NS(id="call_1", function=NS(name="predict_churn", arguments=json.dumps(args)))
            return NS(choices=[NS(message=NS(content=None, tool_calls=[call]))])
        if already_called:
            text = "The chance of leaving is " + messages[-1]["content"] + " [Source: model]"
        else:
            context = messages[1]["content"]
            source = re.search(r"\[([\w.]+\.md)\]", context).group(1)
            body = [ln for ln in context.splitlines() if ln and not ln.startswith(("#", "[", "Context", "Question"))]
            text = (max(body, key=len) if body else context) + f" [Source: {source}]"
        return NS(choices=[NS(message=NS(content=text, tool_calls=None))])
