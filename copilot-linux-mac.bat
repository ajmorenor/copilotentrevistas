#!/usr/bin/env bash
set -e

# 1. Crear el venv si no existe
if [ ! -d "venv" ]; then
    echo "Creando entorno virtual..."
    python3 -m venv venv
fi

# 2. Activar el venv solo si no está activo
if [ -z "$VIRTUAL_ENV" ]; then
    echo "Activando entorno virtual..."
    source venv/bin/activate
fi

# 3. Verificar si las librerías de requirements.txt están instaladas
if ! python -c "import fastapi, uvicorn, websockets, openai, dotenv" 2>/dev/null; then
    echo "Instalando dependencias de requirements.txt..."
    pip install -r requirements.txt
else
    echo "Dependencias ya instaladas."
fi

# 4. Levantar el servidor
uvicorn main:app --reload --port 8000