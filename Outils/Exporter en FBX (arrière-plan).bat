@echo off
rem Glisser un fichier .blend sur ce fichier : Blender sans fenetre prepare l'export si besoin,
rem puis exporte chaque systeme en FBX (comme '4. Export all'). Voir export_arriere_plan.py et LISEZMOI.md.
set "BLENDER=C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
if "%~1"=="" (
    echo Glisser un fichier .blend sur ce fichier pour l'exporter.
    pause
    exit /b
)
if not exist "%BLENDER%" (
    echo Blender introuvable : %BLENDER%
    echo Corriger la ligne "set BLENDER=..." de ce fichier : clic droit, Modifier.
    pause
    exit /b
)
echo Export de %~nx1 en arriere-plan. Ne pas fermer cette fenetre avant "Fini".
echo.
"%BLENDER%" -b "%~1" --python "%~dp0export_arriere_plan.py"
echo.
echo Fini. Le rapport est a cote du .blend.
pause