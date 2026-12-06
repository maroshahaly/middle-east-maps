@echo off
cd /d D:\K3
if not exist D:\K3\make_test_Z.py copy /y "%USERPROFILE%\Downloads\make_test_Z.py" D:\K3\make_test_Z.py
python make_test_Z.py Z6 "D:\K3\SDHC\map\KOR_G30\HM_LE_3d.hafp" "D:\K3\HM_LE_3D_Z6.hafp" || goto err
copy /y D:\K3\HM_LE_3D_Z6.hafp I:\map\KOR_G30\HM_LE_3d.hafp || goto err
echo.
echo ===== DONE: Z6 is on the card. Put the card in the car. =====
pause
exit /b
:err
echo.
echo ===== ERROR - send a photo of this window =====
pause
