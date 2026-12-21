@echo off
rem Lance l'appli. Au premier lancement (ou s'il manque un module), installe d'abord les modules Python
rem de requirements.txt avec pip, dans le compte de l'utilisateur. Ensuite, lance l'appli sans fenetre noire.
setlocal
cd /d "%~dp0"

rem 1. Trouver Python (la ou il est installe d'habitude)
set "PY="
set "PYW="
if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    set "PY="%LOCALAPPDATA%\Python\bin\python.exe""
    set "PYW="%LOCALAPPDATA%\Python\bin\pythonw.exe""
    goto :trouve
)
where py >nul 2>nul && py -3 -c "import sys" >nul 2>nul && (
    set "PY=py -3"
    set "PYW=pyw -3"
    goto :trouve
)
rem "python" seul peut etre le faux raccourci du Microsoft Store : on verifie qu'il marche vraiment
python -c "import sys" >nul 2>nul && (
    set "PY=python"
    set "PYW=pythonw"
    goto :trouve
)
echo.
echo Python n'est pas installe.
echo Installe-le depuis https://www.python.org/downloads/  ^(cocher "Add Python to PATH"^), puis relance ce fichier.
echo.
pause
exit /b 1

:trouve
rem 2. Les modules sont-ils la ? Sinon, on les installe une fois pour toutes.
%PY% -c "import PIL, numpy, matplotlib, openpyxl, fitz, win32com.client" >nul 2>nul
if not errorlevel 1 goto :lancer
echo.
echo Premier lancement : installation des modules Python necessaires.
echo Cela peut prendre quelques minutes, il faut une connexion internet. Ne ferme pas cette fenetre.
echo.
%PY% -m pip install --user --upgrade pip
%PY% -m pip install --user -r "%~dp0requirements.txt"
%PY% -c "import PIL, numpy, matplotlib, openpyxl, fitz, win32com.client" >nul 2>nul
if errorlevel 1 (
    echo.
    echo L'installation des modules n'a pas abouti. Verifie la connexion internet, puis relance ce fichier.
    echo Tu peux aussi taper dans ce dossier :  pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)
echo.
echo Modules installes. L'appli demarre.

:lancer
rem 3. Lancer l'appli sans fenetre noire
start "" %PYW% "%~dp0genealogie.py"
endlocal
