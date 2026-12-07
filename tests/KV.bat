@echo off
cd /d D:\K3
if exist "%~dp0make_egypt_wide2.py" copy /y "%~dp0make_egypt_wide2.py" D:\K3\make_egypt_wide2.py >nul
python make_egypt_wide2.py "D:\K3\SDHC\map\KOR_G30\HM_LE_3d.hafp" "D:\K3\HM_LE_3D_KV.hafp" 4 2 || goto err
python make_egypt_wide2.py "D:\K3\SDHC\map\KOR_G30\HM_LE_3d.hafp" "D:\K3\HM_LE_3D_K2.hafp" 2 1 || goto err
echo.
echo ===== DONE: KV and K2 are in D:\K3. Copy ONE of them to I:\map\KOR_G30\HM_LE_3d.hafp =====
pause
exit /b
:err
echo.
echo ===== ERROR - send a photo of this window =====
pause
