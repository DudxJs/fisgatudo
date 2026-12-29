@echo off
setlocal
rem Instalador do FisgaTudo (Windows)
set "APP=%LOCALAPPDATA%\FisgaTudo"
set "BIN=%APP%\bin"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
    echo Python 3.10+ nao encontrado. Rode: winget install Python.Python.3.13
    echo Depois abra um novo terminal e execute este instalador novamente.
    exit /b 1
)

if not exist "%BIN%" mkdir "%BIN%"
%PY% -m venv "%APP%\venv" || goto :fail
"%APP%\venv\Scripts\python.exe" -m pip install --disable-pip-version-check -U -r "%~dp0requirements.txt" || goto :fail
copy /y "%~dp0main.py" "%APP%\main.py" >nul || goto :fail
xcopy /e /i /y /q "%~dp0ordenacao" "%APP%\ordenacao" >nul || goto :fail

> "%BIN%\fisgatudo.cmd" echo @echo off
>> "%BIN%\fisgatudo.cmd" echo "%%LOCALAPPDATA%%\FisgaTudo\venv\Scripts\python.exe" "%%LOCALAPPDATA%%\FisgaTudo\main.py" %%*

rem Adiciona ao PATH do usuario sem truncar nem expandir as entradas existentes
powershell -NoProfile -Command "$k=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment',$true); $p=[string]$k.GetValue('Path','','DoNotExpandEnvironmentNames'); if(($p -split ';') -notcontains $env:BIN){ $k.SetValue('Path',($p.TrimEnd(';')+';'+$env:BIN).TrimStart(';'),'ExpandString'); [Environment]::SetEnvironmentVariable('FISGATUDO_REFRESH',$null,'User') }" || goto :fail

where ffmpeg >nul 2>nul || echo AVISO: instale o FFmpeg com: winget install Gyan.FFmpeg
where deno >nul 2>nul || where node >nul 2>nul || echo AVISO: para o YouTube, rode: winget install DenoLand.Deno

echo.
echo Pronto! Abra um NOVO terminal e digite: fisgatudo
exit /b 0

:fail
echo Falha na instalacao. Verifique a mensagem acima.
exit /b 1
