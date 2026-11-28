"""SIMULADOR LOCAL de provedores — NÃO é integração real.

Servidor HTTP em 127.0.0.1 que imita os protocolos da OpenAI (/models, /chat/completions),
Anthropic (/v1/models, /v1/messages) e Gemini (/models, :generateContent). Serve para:

* testes automatizados (o caminho HTTP, cabeçalhos de autenticação e parsing são reais);
* experimentar a interface sem chaves (modo ``--simulator``; a interface rotula tudo como SIMULADO).

Chaves aceitas: qualquer uma que comece com ``sim-``; ``sim-bad...`` devolve 401, ``sim-slow...``
demora 3 s, ``sim-429...`` devolve 429. As respostas são determinísticas e não inteligentes:
ecoam a tarefa e calculam aritmética simples quando a encontram.
"""

from __future__ import annotations

import ast
import json
import operator
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODELS = {"openai": ["sim-gpt-a", "sim-gpt-b"], "anthropic": ["sim-claude-a"], "gemini": ["sim-gemini-a"]}
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}


def _arith(text: str) -> str | None:
    m = re.search(r"(-?\d+(?:\s*[-+*]\s*-?\d+)+)", text)
    if not m:
        return None

    def ev(n):
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.Constant) and isinstance(n.value, int):
            return n.value
        raise ValueError
    try:
        return str(ev(ast.parse(m.group(1), mode="eval").body))
    except (ValueError, SyntaxError):
        return None


def _answer(model: str, system: str, prompt: str) -> str:
    if "Responda SOMENTE com JSON" in prompt:  # planejador: plano determinístico com dependência
        return json.dumps({"subtasks": [
            {"id": "s1", "title": "levantamento", "instructions": "Liste os fatos: 17 * 23 + 4", "role": "pesquisador",
             "depends_on": []},
            {"id": "s2", "title": "análise", "instructions": "Analise o levantamento", "role": "analista", "depends_on": ["s1"]},
            {"id": "s3", "title": "riscos", "instructions": "Liste riscos", "role": "auditor", "depends_on": []}]})
    task = prompt.split("<<<DADO", 1)[0].strip()
    first = task.splitlines()[-1] if task else ""
    calc = _arith(task)
    if calc is None and "entrada do usuário" in prompt:  # entrada de workflow chega como DADO delimitado
        calc = _arith(prompt.split("entrada do usuário", 1)[1].split("<<<FIM", 1)[0])
    bias = "" if model.endswith("-a") else " (variante b: arredondei de propósito)"
    if calc is not None and model.endswith("-b"):
        calc = str(int(calc) + 1)
    body = f"[{model} · SIMULADO] " + (f"Resultado: {calc}.{bias}" if calc is not None else f"Resumo da tarefa: {first[:200]}")
    if "Critique" in prompt:
        body = f"[{model} · SIMULADO] Crítica: verifique os números; as respostas divergem quando há cálculo."
    if "CONSOLIDADO" in prompt:
        body = (f"[{model} · SIMULADO] CONSOLIDADO: ver respostas. CONCORDÂNCIAS: parciais. "
                "DIVERGÊNCIAS: há números diferentes entre modelos. NÃO VERIFICADO: tudo (simulador).")
    return body


class _H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _key(self) -> str:
        auth = self.headers.get("authorization", "")
        return (auth.removeprefix("Bearer ") if auth else "") or self.headers.get("x-api-key", "") \
            or self.headers.get("x-goog-api-key", "")

    def _reply(self, code: int, obj: dict) -> None:
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _guard(self) -> bool:
        k = self._key()
        if not k.startswith("sim-") or k.startswith("sim-bad"):
            self._reply(401, {"error": {"message": "invalid api key"}})
            return False
        if k.startswith("sim-429"):
            self._reply(429, {"error": {"message": "rate limited"}})
            return False
        if k.startswith("sim-slow"):
            time.sleep(3)
        return True

    def _fam(self) -> str:
        return self.path.split("/")[1]

    def do_GET(self):
        if not self._guard():
            return
        fam = self._fam()
        if fam == "anthropic":
            self._reply(200, {"data": [{"id": m, "display_name": m, "type": "model"} for m in MODELS[fam]], "has_more": False})
        elif fam == "gemini":
            self._reply(200, {"models": [{"name": f"models/{m}", "displayName": m, "inputTokenLimit": 32768,
                                          "outputTokenLimit": 2048, "supportedGenerationMethods": ["generateContent"]}
                                         for m in MODELS[fam]]})
        else:
            self._reply(200, {"data": [{"id": m, "object": "model"} for m in MODELS["openai"]]})

    def do_POST(self):
        # lê o corpo ANTES de responder: responder 401/429 com corpo não lido faz o Windows reiniciar a conexão
        # (o cliente veria "erro de rede" em vez do código HTTP) — achado na CI do Windows
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        if not self._guard():
            return
        fam = self._fam()
        if fam == "anthropic":
            text = _answer(body["model"], body.get("system", ""), body["messages"][-1]["content"])
            self._reply(200, {"content": [{"type": "text", "text": text}], "model": body["model"], "stop_reason": "end_turn",
                              "usage": {"input_tokens": len(json.dumps(body)) // 4, "output_tokens": len(text) // 4}})
        elif fam == "gemini":
            model = self.path.split("/models/")[1].split(":")[0]
            prompt = body["contents"][-1]["parts"][0]["text"]
            text = _answer(model, "", prompt)
            self._reply(200, {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
                              "usageMetadata": {"promptTokenCount": len(prompt) // 4, "candidatesTokenCount": len(text) // 4}})
        else:
            msgs = body["messages"]
            text = _answer(body["model"], msgs[0]["content"], msgs[-1]["content"])
            self._reply(200, {"model": body["model"], "choices": [{"message": {"role": "assistant", "content": text},
                                                                    "finish_reason": "stop"}],
                              "usage": {"prompt_tokens": len(json.dumps(msgs)) // 4, "completion_tokens": len(text) // 4}})


class Simulator:
    """Inicia em porta efêmera; ``base_url(provider)`` dá o endereço a usar no lugar do oficial."""

    def __init__(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), _H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def base_url(self, provider: str) -> str:
        fam = {"openai": "openai", "deepseek": "openai", "xai": "openai", "anthropic": "anthropic", "gemini": "gemini"}[provider]
        return f"http://127.0.0.1:{self.srv.server_address[1]}/{fam}"

    def close(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
