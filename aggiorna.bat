@echo off
rem Aggiorna la piattaforma all'ultima versione: doppio clic su questo file.
rem Scarica il codice nuovo, ricostruisce i programmi, aggiorna le tabelle del database
rem (i dati restano), riavvia tutto e mostra il controllo di salute.
setlocal
cd /d "%~dp0"
chcp 65001 >nul

echo.
echo === 1/5 Controllo che Docker sia acceso ===
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop non e' acceso. Aprilo, aspetta che sia pronto e riprova.
  goto errore
)

echo.
echo === 2/5 Scarico la nuova versione ===
rem Git a volte e' installato ma non nel PATH: si usa la cartella standard.
set "GIT=git"
where git >nul 2>&1
if errorlevel 1 set "GIT=C:\Program Files\Git\cmd\git.exe"
if not "%GIT%"=="git" if not exist "%GIT%" (
  echo Git non trovato. Installalo da https://git-scm.com/download/win e riprova.
  goto errore
)
"%GIT%" pull
if errorlevel 1 goto errore

echo.
echo === 3/5 Ricostruisco i programmi (qualche minuto) ===
docker compose build
if errorlevel 1 goto errore

echo.
echo === 4/5 Aggiorno le tabelle del database e riavvio ===
docker compose run --rm api alembic upgrade head
if errorlevel 1 goto errore
docker compose up -d
if errorlevel 1 goto errore

echo.
echo === 5/5 Controllo di salute ===
docker compose ps
echo.
docker compose run --rm worker iip salute
echo.
echo Fatto. Interfaccia: http://localhost:3000
echo Gli aggiornamenti dei dati partono da soli ogni sera alle 23:00.
pause
exit /b 0

:errore
echo.
echo *** Aggiornamento interrotto: leggi il messaggio qui sopra. ***
echo I dati salvati non sono stati toccati.
pause
exit /b 1
