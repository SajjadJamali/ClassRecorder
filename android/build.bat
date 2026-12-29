@echo off
cd /d "%~dp0"
set "SDK=%~dp0tools\sdk"
winget install -e --id EclipseAdoptium.Temurin.17.JDK --accept-source-agreements --accept-package-agreements
py -3.11 -V >nul 2>nul || winget install -e --id Python.Python.3.11 --accept-source-agreements --accept-package-agreements
py -3.11 -V >nul 2>nul || (echo Python 3.11 is NOT installed. Install it from python.org, then run build.bat again. & goto fail)
for /d %%d in ("%ProgramFiles%\Eclipse Adoptium\jdk-17*") do set "JAVA_HOME=%%d"
if not exist tools mkdir tools
if not exist "%SDK%\cmdline-tools\latest\bin\sdkmanager.bat" (
  echo [1/3] Downloading Android tools from dl.google.com
  curl -fL --retry 3 -o tools\cmd.zip https://dl.google.com/android/repository/commandlinetools-win-15859902_latest.zip || goto fail
  mkdir "%SDK%\cmdline-tools"
  tar -xf tools\cmd.zip -C "%SDK%\cmdline-tools" || goto fail
  ren "%SDK%\cmdline-tools\cmdline-tools" latest
)
if not exist tools\gradle-8.9 (
  echo [2/3] Downloading Gradle from services.gradle.org
  curl -fL --retry 3 -o tools\gradle.zip https://services.gradle.org/distributions/gradle-8.9-bin.zip || goto fail
  tar -xf tools\gradle.zip -C tools || goto fail
)
echo [3/3] Building the APK
(for /l %%i in (1,1,30) do @echo y) | call "%SDK%\cmdline-tools\latest\bin\sdkmanager.bat" --licenses >nul
call "%SDK%\cmdline-tools\latest\bin\sdkmanager.bat" "platforms;android-35" "build-tools;34.0.0" || goto fail
set "ANDROID_HOME=%SDK%"
call tools\gradle-8.9\bin\gradle.bat assembleDebug || goto fail
copy /y app\build\outputs\apk\debug\app-debug.apk ClassRecorder.apk
echo DONE: ClassRecorder.apk
pause
exit /b
:fail
echo BUILD FAILED - send a screenshot of the error.
pause
