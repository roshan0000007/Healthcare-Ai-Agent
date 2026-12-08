@echo off
REM Batch file to run seed_data.py with OpenBLAS threading disabled
REM This fixes the "OpenBLAS error: Memory allocation" issue

echo.
echo ╔════════════════════════════════════════════════════════════════╗
echo ║           Running seed_data.py with optimized settings        ║
echo ╚════════════════════════════════════════════════════════════════╝
echo.

REM Disable OpenBLAS and other threading libraries
set OPENBLAS_NUM_THREADS=1
set MKL_NUM_THREADS=1
set OMP_NUM_THREADS=1
set NUMEXPR_NUM_THREADS=1

echo ✓ Threading settings applied
echo ✓ Running: python seed_data.py
echo.

REM Run the seed script
python seed_data.py

REM Pause to see results
echo.
pause
