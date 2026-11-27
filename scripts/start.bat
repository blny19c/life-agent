@echo off
rem Life Agent one-click start: build frontend if needed, then run backend
rem (backend serves web/dist on the same port). ASCII only: cmd parses
rem batch files with the GBK codepage, Chinese text here breaks parsing.
setlocal
cd /d %~dp0..

if "%LIFE_AGENT_PYTHON%"=="" set LIFE_AGENT_PYTHON=python

if not exist web\dist\index.html (
  echo [Life Agent] First run: installing frontend deps and building...
  pushd web
  call npm install --no-audit --no-fund
  call npm run build
  popd
  if not exist web\dist\index.html (
    echo [Life Agent] Frontend build failed - API only: http://localhost:8000/api/docs
  )
)

echo [Life Agent] Starting: http://localhost:8000
echo [Life Agent] LAN access: http://^<your-ip^>:8000
"%LIFE_AGENT_PYTHON%" -m app
