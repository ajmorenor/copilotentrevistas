@echo off
setlocal

REM 1. Crear el venv si no existe
if not exist "venv" (
    echo Creando entorno virtual...
    python -m venv venv
)

REM 2. Activar el venv solo si no esta activo
if "%VIRTUAL_ENV%"=="" (
    echo Activando entorno virtual...
    call venv\Scripts\activate.bat
)

REM 3. Verificar si las librerias de requirements.txt estan instaladas
python -c "import fastapi, uvicorn, websockets, openai, dotenv" >nul 2>&1
if errorlevel 1 (
    echo Instalando dependencias de requirements.txt...
    pip install -r requirements.txt
) else (
    echo Dependencias ya instaladas.
)

REM 4. Levantar el servidor
uvicorn main:app --reload --port 8000