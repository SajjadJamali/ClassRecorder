"""ساخت ClassRecorder.exe. این فایل و app.py را کنار run.py بگذارید و اجرا کنید: python build.py"""
import glob, os, shutil, subprocess, sys, urllib.request, zipfile

os.chdir(os.path.dirname(os.path.abspath(__file__)))


def find(tool):
    path = shutil.which(tool)
    if not path:
        sys.exit(f"{tool} not found. Install it, open a new PowerShell and run again.")
    return os.path.realpath(path)


subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller", "pillow", "truststore", "websocket-client"])
cmd = [sys.executable, "-m", "PyInstaller", "--onefile", "--noconsole", "--noconfirm", "--name", "ClassRecorder",
       "--collect-submodules", "connect2mp4", "--hidden-import", "truststore", "--hidden-import", "websocket"]
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def essentials():
    """نسخه کوچک FFmpeg (essentials) را یک بار دانلود می‌کند."""
    if not all(os.path.isfile(f"tools/{n}.exe") for n in ("ffmpeg", "ffprobe")):
        os.makedirs("tools", exist_ok=True)
        print("Downloading FFmpeg essentials...")
        urllib.request.urlretrieve(FFMPEG_URL, "tools/ffmpeg.zip")
        with zipfile.ZipFile("tools/ffmpeg.zip") as z:
            for member in z.namelist():
                name = member.rsplit("/", 1)[-1]
                if name in ("ffmpeg.exe", "ffprobe.exe"):
                    with z.open(member) as src, open("tools/" + name, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        os.remove("tools/ffmpeg.zip")
    return [os.path.abspath(f"tools/{n}.exe") for n in ("ffmpeg", "ffprobe")]


for path in essentials() if os.name == "nt" else [find("ffmpeg"), find("ffprobe")]:
    cmd += ["--add-binary", path + os.pathsep + "."]
pdf = find("pdftoppm")
if os.name == "nt":  # فقط pdftoppm و DLLهای کنارش
    for path in [pdf, *glob.glob(os.path.join(glob.escape(os.path.dirname(pdf)), "*.dll"))]:
        cmd += ["--add-binary", path + os.pathsep + "poppler"]
subprocess.check_call(cmd + ["app.py"])
print("\nDone:", os.path.abspath("dist"))
