@echo off
setlocal
set "PY="
where python3 >nul 2>nul && set "PY=python3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY set "PY=C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe"
"%PY%" "%~dp0..\hermesm.py" %*
