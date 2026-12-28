# این متن را در یک سلول Google Colab اجرا کنید و ZIP پوشه ClassRecorderAndroid را بدهید.
from google.colab import drive, files
import os, shutil
drive.mount('/content/drive')
os.chdir('/content')
script = r'''
set -e
cd /content
apt-get -qq update && apt-get -qq install -y openjdk-17-jdk-headless > /dev/null
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export ANDROID_HOME=/content/sdk
if [ ! -f sign.keystore ]; then
  $JAVA_HOME/bin/keytool -genkeypair -keystore sign.keystore -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=ClassRecorder"
fi
pip -q install uv
uv python install 3.11
PY=$(uv python find 3.11)
wget -q https://dl.google.com/android/repository/commandlinetools-linux-15859902_latest.zip -O cmd.zip
rm -rf sdk ClassRecorderAndroid ClassRecorder.apk && mkdir -p sdk/cmdline-tools
unzip -q cmd.zip -d sdk/cmdline-tools
mv sdk/cmdline-tools/cmdline-tools sdk/cmdline-tools/latest
yes | sdk/cmdline-tools/latest/bin/sdkmanager --licenses > /dev/null
wget -q https://services.gradle.org/distributions/gradle-8.9-bin.zip -O gradle.zip
unzip -qo gradle.zip
unzip -q app.zip
cd ClassRecorderAndroid
sed -i "s|buildPython 'py', '-3.11'|buildPython '$PY'|" app/build.gradle
/content/gradle-8.9/bin/gradle assembleRelease --console=plain -q
cp app/build/outputs/apk/release/app-release.apk /content/ClassRecorder.apk
'''
open('build.sh', 'w').write(script)
up = files.upload()
os.replace(next(iter(up)), 'app.zip')
folder = '/content/drive/MyDrive/ClassRecorder-key'
saved = folder + '/debug.keystore'
os.makedirs(folder, exist_ok=True)
if os.path.exists(saved):
    shutil.copy(saved, 'sign.keystore')
elif os.path.exists('sign.keystore'):
    os.remove('sign.keystore')
!bash build.sh
if os.path.exists('ClassRecorder.apk'):
    shutil.copy('sign.keystore', saved)
    shutil.copy('ClassRecorder.apk', '/content/drive/MyDrive/ClassRecorder-0.1.apk')
    print('OK: فایل در Drive ذخیره شد')
else:
    print('ساخت ناموفق بود')
