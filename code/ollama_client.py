"""Cliente Ollama con soporte de tool calling."""
import json
import requests
from config import OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_TIMEOUT


def chat(messages: list[dict], stream: bool = True, tools: list = None) -> str:
    """Si tools se pasan, no hay streaming (Ollama limitation)."""
    url = f"{OLLAMA_HOST}/api/chat"

    if tools:
        from tools import execute_tool_call

        max_iterations = 5
        for iteration in range(max_iterations):
            payload = {
                "model": OLLAMA_MODEL,
                "messages": messages,
                "stream": False,
                "tools": tools,
            }
            r = requests.post(url, json=payload, timeout=OLLAMA_TIMEOUT)
            r.raise_for_status()
            response = r.json()
            msg = response["message"]

            tool_calls = msg.get("tool_calls", [])
            if not tool_calls:
                return msg.get("content", "")

            messages.append(msg)
            for tc in tool_calls:
                fn_name = tc["function"]["name"]
                fn_args = tc["function"]["arguments"]
                if isinstance(fn_args, str):
                    fn_args = json.loads(fn_args)
                result = execute_tool_call(fn_name, fn_args)
                print(f"  [tool] {fn_name}({fn_args}) -> {result[:100]}")
                messages.append({
                    "role": "tool",
                    "content": result,
                })

        return "[error] Demasiadas iteraciones de tools (loop?)"

    payload = {"model": OLLAMA_MODEL, "messages": messages, "stream": stream}

    if not stream:
        r = requests.post(url, json=payload, timeout=OLLAMA_TIMEOUT)
        r.raise_for_status()
        return r.json()["message"]["content"]

    r = requests.post(url, json=payload, stream=True, timeout=OLLAMA_TIMEOUT)
    r.raise_for_status()
    full_response = []
    for line in r.iter_lines():
        if not line:
            continue
        chunk = json.loads(line)
        if "message" in chunk and "content" in chunk["message"]:
            token = chunk["message"]["content"]
            print(token, end="", flush=True)
            full_response.append(token)
        if chunk.get("done"):
            print()
            break
    return "".join(full_response)
