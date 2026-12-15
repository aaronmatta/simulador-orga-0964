"""Puente personal para el simulador ORGA. Ejecutar con Python 3.10+."""
import base64
import getpass
import json
import os
import secrets
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError

ORIGIN = "https://aaronmatta.github.io"
HOST = "127.0.0.1:8794"


def solve(data, key):
    prompt = data["prompt"]
    photos = data["photos"]
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= 15000:
        raise ValueError
    if not isinstance(photos, list) or len(photos) > 3:
        raise ValueError
    content = [{"type": "input_text", "text": prompt}]
    for image in photos:
        header, payload = image.split(",", 1)
        if header not in ("data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"):
            raise ValueError
        if len(base64.b64decode(payload, validate=True)) > 4194304:
            raise ValueError
        content.append({"type": "input_image", "image_url": image})
    body = {"model": "gpt-4.1-mini", "store": False, "max_output_tokens": 4000,
            "input": [{"role": "user", "content": content}]}
    request = urllib.request.Request("https://api.openai.com/v1/responses",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.load(response)
    answer = "\n".join(part.get("text") or part.get("refusal", "")
                       for item in result["output"] for part in item.get("content", []))
    if not answer:
        raise ValueError
    if result.get("status") == "incomplete":
        answer += "\n\nRespuesta incompleta. Prueba con una pregunta más breve."
    return answer


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        return (self.headers.get("Origin") == ORIGIN and self.headers.get("Host") == HOST
                and self.path == "/consulta")

    def reply(self, status, message):
        body = json.dumps({"message": message}).encode()
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Orga")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if self.allowed():
            self.reply(200, "")
        else:
            self.send_error(403)

    def do_POST(self):
        if not self.allowed() or not secrets.compare_digest(self.headers.get("X-Orga", "").encode(), token.encode()):
            return self.reply(403, "Revisa el código temporal que muestra la consola.")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 18000000:
                raise ValueError
            answer = solve(json.loads(self.rfile.read(size)), api_key)
        except HTTPError as exc:
            return self.reply(502, {401: "La clave de la API fue rechazada.",
                429: "Comprueba la cuota, el saldo y los límites de la API.",
                400: "Revisa el formato del texto y las imágenes."}.get(exc.code, "Error de OpenAI " + str(exc.code)))
        except (ValueError, TypeError, KeyError, AttributeError):
            return self.reply(400, "Revisa la consulta o el formato de las imágenes.")
        except OSError:
            return self.reply(502, "No se pudo contactar con OpenAI.")
        self.reply(200, answer)


if __name__ == "__main__":
    api_key = os.getenv("OPENAI_API_KEY") or getpass.getpass("Clave de OpenAI API (oculta): ").strip()
    if not api_key:
        raise SystemExit("Falta la clave.")
    token = secrets.token_hex(12)
    with HTTPServer(("127.0.0.1", 8794), Handler) as server:
        print("Código temporal para el simulador:", token)
        print("Ctrl+C para cerrar. Cada consulta usa tu saldo de la API.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
