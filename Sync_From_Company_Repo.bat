@echo off
title ImportFlow ERP - Sync From Company Repo
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ========================================================
echo  ImportFlow ERP - مزامنة التحديثات من المشروع الأصلي
echo  Company: https://github.com/baraa-solutions/import_flow
echo  Backup:  https://github.com/ahmedsalahsorour88/Sorour_Logistics
echo ========================================================
echo.

echo [1/3] جاري جلب التحديثات من مشروع الشركة (company/main)...
git fetch company --prune
if errorlevel 1 (
    echo [ERROR] فشل الاتصال بمستودع الشركة.
    pause
    exit /b 1
)

echo.
echo [2/3] آخر تحديث في مشروع الشركة:
git log -1 --oneline company/main
echo.
echo [3/3] تم جلب كافة الفروع والتحديثات بنجاح.
echo.
echo ========================================================
echo  - لبدء ميزة جديدة من آخر كود معتمد:
echo      git switch -c feat/my-feature company/main
echo.
echo  - لرفع نسختك الاحتياطية الخاصة:
echo      git push origin feat/my-feature
echo ========================================================
pause
