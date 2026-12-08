import asyncio
import json
import os
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI
from pydantic import BaseModel
import websockets

load_dotenv(override=True)

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite").strip()
LLM_BASE_URL = os.getenv(
    "LLM_BASE_URL",
    "https://generativelanguage.googleapis.com/v1beta/openai/",
).strip()

print(f"--> LLM_BASE_URL activa: {LLM_BASE_URL}")
print(f"--> LLM_MODEL activo: {LLM_MODEL}")

client = AsyncOpenAI(
    api_key=os.getenv("OPENAI_API_KEY", "").strip(),
    base_url=LLM_BASE_URL,
)

app = FastAPI(title="Interview Copilot Web MVP")
app.mount("/static", StaticFiles(directory="static"), name="static")


class SuggestRequest(BaseModel):
    transcript: str
    cv_context: str = ""
    job_description: str = ""


@app.get("/")
async def serve_ui():
    return FileResponse("static/index.html")


@app.websocket("/ws/transcribe")
async def transcribe_ws(websocket: WebSocket, lang: str = "es"):
    await websocket.accept()
    dg_url = (
        f"wss://api.deepgram.com/v1/listen"
        f"?model=nova-2&language={lang}&smart_format=true"
        f"&interim_results=true&endpointing=400"
    )

    try:
        async with websockets.connect(
            dg_url,
            additional_headers={"Authorization": f"Token {DEEPGRAM_API_KEY}"},
        ) as dg_ws:

            async def client_to_deepgram():
                try:
                    while True:
                        audio_chunk = await websocket.receive_bytes()
                        await dg_ws.send(audio_chunk)
                except WebSocketDisconnect:
                    await dg_ws.send(json.dumps({"type": "CloseStream"}))

            async def deepgram_to_client():
                async for message in dg_ws:
                    data = json.loads(message)
                    channel = data.get("channel", {})
                    alternatives = channel.get("alternatives", [])
                    if not alternatives:
                        continue

                    transcript = alternatives[0].get("transcript", "").strip()
                    if transcript:
                        await websocket.send_json({
                            "text": transcript,
                            "is_final": data.get("is_final", False),
                            "speech_final": data.get("speech_final", False),
                        })

            tasks = [
                asyncio.create_task(client_to_deepgram()),
                asyncio.create_task(deepgram_to_client()),
            ]
            done, pending = await asyncio.wait(
                tasks, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()

    except Exception as e:
        print(f"Error en WebSocket: {e}")
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@app.post("/api/suggest")
async def suggest_answer(req: SuggestRequest):
    system_prompt = f"""Eres un copiloto de entrevistas técnicas en tiempo real.
Tu objetivo es dar respuestas ultra-concisas que el candidato pueda leer en 2 segundos mientras habla.

PERFIL DEL CANDIDATO:
{req.cv_context or "No especificado"}

DESCRIPCIÓN DE LA VACANTE:
{req.job_description or "No especificada"}

REGLAS ESTRICTAS DE FORMATO:
- Responde en el mismo idioma que la pregunta del entrevistador.
- NUNCA escribas párrafos largos ni introducciones.
- Usa exactamente esta estructura:
  **Idea central:** (1 frase directa para empezar a hablar)
  **Puntos clave (PAR):**
  • (Problema/Contexto o concepto técnico concreto)
  • (Acción ejecutada / arquitectura o decisión técnica)
  • (Resultado medible o beneficio clave)
  **Cierre opcional:** (1 pregunta corta para devolverle la palabra al entrevistador)
"""

    async def stream_response():
        try:
            stream = await client.chat.completions.create(
                model=LLM_MODEL,
                temperature=0.3,
                max_tokens=1024,
                stream=True,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": f"Último fragmento del entrevistador:\n{req.transcript}",
                    },
                ],
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except Exception as e:
            print(f"Error en /api/suggest (URL={LLM_BASE_URL} | MODEL={LLM_MODEL}): {e}")
            yield f"\n[Error del LLM]: {e}"

    return StreamingResponse(stream_response(), media_type="text/plain; charset=utf-8")