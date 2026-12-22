@echo off
rem Met l'appli a jour depuis GitHub (si le dossier vient de "git clone"), puis la lance. Au premier lancement (ou s'il manque un module), installe d'abord les modules Python
rem de requirements.txt avec pip, dans le compte de l'utilisateur. Ensuite, lance l'appli sans fenetre noire.
setlocal
cd /d "%~dp0"

rem 0. Mise a jour. Sans git, sans dossier .git (ZIP) ou sans internet : on continue avec la version deja la.
rem    --ff-only : ne touche jamais a un fichier modifie sur cet ordinateur. La base et les documents ne sont pas dans git.
rem    Ce fichier peut lui-meme etre remplace par la mise a jour : tout tient sur UNE ligne, puis on le relit du debut.
if "%~1"=="deja" goto :python
if not exist ".git" goto :python
rem    Sur l'ordinateur ou l'appli est developpee, le fichier .git\pas_de_maj desactive cette etape.
if exist ".git\pas_de_maj" goto :python
where git >nul 2>nul || goto :python
echo Recherche d'une mise a jour...
set "GIT_TERMINAL_PROMPT=0"
(git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=10 pull --ff-only --quiet || echo Pas de mise a jour possible : l'appli demarre avec la version deja la.) & call "%~f0" deja & exit /b

:python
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
