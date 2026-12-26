"""
Lab 6: A small LLM gateway.

Architecture:
    Agent / Benchmark -> Gateway :8001 -> Ollama :11434 or vLLM :8000

The gateway exposes Prometheus metrics for:
- Request count
- Prompt tokens
- Generated tokens
- Request latency
- Time to first token

Environment variables:
    LLM_UPSTREAM: Model server URL (default: http://localhost:11434)
    GATEWAY_PORT: Gateway port (default: 8001)
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = os.getenv(
    "LLM_UPSTREAM",
    "http://localhost:11434",
).rstrip("/")

PORT = int(os.getenv("GATEWAY_PORT", "8001"))

BUCKETS = (
    0.05,
    0.1,
    0.25,
    0.5,
    1,
    2.5,
    5,
    10,
    30,
    60,
    120,
    float("inf"),
)

_lock = threading.Lock()

_counters: dict[tuple, float] = {}
_hists: dict[tuple, list] = {}


def inc(name: str, labels: dict, value: float = 1.0) -> None:
    """Increment a Prometheus counter."""
    key = (name, tuple(sorted(labels.items())))

    with _lock:
        _counters[key] = _counters.get(key, 0.0) + value


def observe(name: str, labels: dict, value: float) -> None:
    """Record a value in a Prometheus histogram."""
    key = (name, tuple(sorted(labels.items())))

    with _lock:
        histogram = _hists.setdefault(
            key,
            [[0] * len(BUCKETS), 0.0, 0],
        )

        for index, bucket in enumerate(BUCKETS):
            if value <= bucket:
                histogram[0][index] += 1

        histogram[1] += value
        histogram[2] += 1


def _fmt(labels) -> str:
    """Format Prometheus labels."""
    return ",".join(
        f'{key}="{value}"'
        for key, value in labels
    )


def render_metrics() -> str:
    """Render metrics in Prometheus text format."""
    metric_types = {
        "llm_requests_total": "counter",
        "llm_prompt_tokens_total": "counter",
        "llm_generation_tokens_total": "counter",
        "llm_request_latency_seconds": "histogram",
        "llm_time_to_first_token_seconds": "histogram",
    }

    output = []

    with _lock:
        for metric, kind in metric_types.items():
            output.append(f"# TYPE {metric} {kind}")

            if kind == "counter":
                for (name, labels), value in sorted(_counters.items()):
                    if name == metric:
                        output.append(
                            f"{name}{{{_fmt(labels)}}} {value}"
                        )

                continue

            for (name, labels), (counts, total, count) in sorted(
                _hists.items()
            ):
                if name != metric:
                    continue

                for bucket, bucket_count in zip(BUCKETS, counts):
                    le = (
                        "+Inf"
                        if bucket == float("inf")
                        else str(bucket)
                    )

                    bucket_labels = labels + (("le", le),)

                    output.append(
                        f"{name}_bucket"
                        f"{{{_fmt(bucket_labels)}}} {bucket_count}"
                    )

                output.append(
                    f"{name}_sum{{{_fmt(labels)}}} {total}"
                )

                output.append(
                    f"{name}_count{{{_fmt(labels)}}} {count}"
                )

    return "\n".join(output) + "\n"


class Gateway(BaseHTTPRequestHandler):
    """HTTP gateway that forwards requests to the model server."""

    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):
        """Print one short line per request."""
        status = args[1] if len(args) > 1 else ""

        print(
            f"{self.command} {self.path} {status}",
            flush=True,
        )

    def _send(
        self,
        code: int,
        body: bytes,
        content_type: str = "application/json",
    ) -> None:
        """Send an HTTP response."""
        self.send_response(code)

        self.send_header(
            "Content-Type",
            content_type,
        )

        self.send_header(
            "Content-Length",
            str(len(body)),
        )

        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        """Handle GET requests."""
        if self.path == "/metrics":
            return self._send(
                200,
                render_metrics().encode(),
                "text/plain; version=0.0.4",
            )

        if self.path == "/health":
            return self._send(
                200,
                b'{"status":"ok"}',
            )

        self._proxy(None)

    def do_POST(self):
        """Handle POST requests."""
        content_length = int(
            self.headers.get("Content-Length") or 0
        )

        body = self.rfile.read(content_length)

        self._proxy(body)

    def _proxy(self, body: bytes | None) -> None:
        """Forward the request and collect LLM metrics."""
        payload = None
        model = "unknown"
        stream = False

        if body and self.path.endswith("/chat/completions"):
            try:
                payload = json.loads(body)

            except json.JSONDecodeError:
                return self._send(
                    400,
                    b'{"error":"Invalid JSON request"}',
                )

            model = payload.get("model", "unknown")
            stream = bool(payload.get("stream"))

            if stream:
                payload.setdefault(
                    "stream_options",
                    {},
                )["include_usage"] = True

            body = json.dumps(payload).encode()

        headers = {
            "Content-Type": "application/json",
        }

        authorization = self.headers.get("Authorization")

        if authorization:
            headers["Authorization"] = authorization

        request = urllib.request.Request(
            UPSTREAM + self.path,
            data=body,
            headers=headers,
            method=self.command,
        )

        start = time.perf_counter()

        first_token = None
        usage = None
        status = "ok"

        try:
            with urllib.request.urlopen(
                request,
                timeout=900,
            ) as response:

                self.send_response(response.status)

                self.send_header(
                    "Content-Type",
                    response.headers.get(
                        "Content-Type",
                        "application/json",
                    ),
                )

                if not stream:
                    data = response.read()

                    self.send_header(
                        "Content-Length",
                        str(len(data)),
                    )

                    self.end_headers()
                    self.wfile.write(data)

                    if payload is not None:
                        usage = json.loads(data).get("usage")

                else:
                    self.end_headers()

                    for raw in response:
                        self.wfile.write(raw)
                        self.wfile.flush()

                        line = raw.decode(
                            "utf-8",
                            "replace",
                        ).strip()

                        if (
                            not line.startswith("data:")
                            or line.endswith("[DONE]")
                        ):
                            continue

                        chunk = json.loads(line[5:])

                        if chunk.get("usage"):
                            usage = chunk["usage"]

                        choices = chunk.get("choices") or []

                        if (
                            first_token is None
                            and choices
                            and (
                                choices[0].get("delta") or {}
                            ).get("content")
                        ):
                            first_token = (
                                time.perf_counter() - start
                            )

        except urllib.error.HTTPError as error:
            status = "error"

            self._send(
                error.code,
                error.read(),
            )

        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
        ) as error:
            status = "error"

            error_body = json.dumps(
                {
                    "error": (
                        "Model server not reachable at "
                        f"{UPSTREAM}: {error}"
                    )
                }
            ).encode()

            self._send(
                502,
                error_body,
            )

        if payload is None:
            return

        labels = {
            "model": model,
        }

        inc(
            "llm_requests_total",
            {
                **labels,
                "status": status,
            },
        )

        if status == "ok":
            observe(
                "llm_request_latency_seconds",
                labels,
                time.perf_counter() - start,
            )

            if first_token is not None:
                observe(
                    "llm_time_to_first_token_seconds",
                    labels,
                    first_token,
                )

            if usage:
                inc(
                    "llm_prompt_tokens_total",
                    labels,
                    usage.get("prompt_tokens", 0),
                )

                inc(
                    "llm_generation_tokens_total",
                    labels,
                    usage.get("completion_tokens", 0),
                )


if __name__ == "__main__":
    print(
        f"LLM gateway on :{PORT} -> {UPSTREAM} "
        "(metrics on /metrics)",
        flush=True,
    )

    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT),
        Gateway,
    )

    server.serve_forever()