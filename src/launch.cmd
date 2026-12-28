@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "ZHOME=%LOCALAPPDATA%\Zbereginator"
set "PY=%ZHOME%\venv\Scripts\python.exe"
if not exist "%PY%" (
  py -3.14 -m venv "%ZHOME%\venv" || goto fail
)
"%PY%" -B -c "import aiogram,numpy,tokenizers,onnxruntime,pymorphy3,pymorphy3_dicts_ru; assert hasattr(tokenizers.Tokenizer,'encode')" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto fail
)
if not exist "%ZHOME%\e5.onnx" goto fetch
if not exist "%ZHOME%\tokenizer.json" goto fetch
goto run
:fetch
"%PY%" -B model.py || goto fail
:run
if "%~1"=="check" (
  "%PY%" -B checks.py || goto fail
  exit /b 0
)
if "%~1"=="telegram" (
  "%PY%" -B bot.py || goto fail
  exit /b 0
)
"%PY%" -B preview.py || goto fail
exit /b 0
:fail
echo Запуск прерван. Проверь Python 3.14 x64 и доступ к интернету при установке.
pause
exit /b 1
