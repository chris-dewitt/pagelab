@echo off
setlocal
cd /d "%~dp0"
set "finder=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%finder%" goto missing
for /f "usebackq tokens=*" %%i in (`"%finder%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "vsdir=%%i"
if not defined vsdir goto missing
call "%vsdir%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release || exit /b 1
cmake --build build || exit /b 1
ctest --test-dir build --output-on-failure
exit /b %errorlevel%
:missing
echo Install Visual Studio Build Tools with Desktop development with C++ and CMake.
exit /b 1
