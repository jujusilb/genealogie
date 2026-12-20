@echo off
rem Lance l'appli sans fenêtre noire. Cherche Python là où il est installé d'habitude.
if exist "%LOCALAPPDATA%\Python\bin\pythonw.exe" (
    start "" "%LOCALAPPDATA%\Python\bin\pythonw.exe" "%~dp0genealogie.py"
    goto :eof
)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0genealogie.py" & goto :eof)
where pyw >nul 2>nul && (start "" pyw -3 "%~dp0genealogie.py" & goto :eof)
echo Python n'est pas installe : https://www.python.org/downloads/ (cocher "Add Python to PATH").
pause
