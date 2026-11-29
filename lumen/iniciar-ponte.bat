@echo off
rem Liga a ponte: deixa o Lumen que roda em outro computador cuidar deste. Edite as duas linhas abaixo.
set SERVIDOR=http://192.168.0.50:7860
set CHAVE=cole-aqui-a-sua-chave
cd /d "%~dp0"
py -3 ponte.py --servidor %SERVIDOR% --chave %CHAVE% || python ponte.py --servidor %SERVIDOR% --chave %CHAVE%
pause
