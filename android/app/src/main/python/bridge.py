"""واسط اندروید: فرمان‌های ffmpeg، ffprobe و pdftoppm موتور را به کتابخانه‌های اندروید می‌فرستد."""
import contextlib, glob, os, shutil, subprocess, traceback
import certifi
from java import jarray, jclass

os.environ["SSL_CERT_FILE"] = certifi.where()
TOOLS = ("ffmpeg", "ffprobe", "pdftoppm")
_which = shutil.which
shutil.which = lambda name, *a, **k: name if name in TOOLS else _which(name, *a, **k)


def _pdf(args):
    width, pdf, prefix = int(args[args.index("-scale-to-x") + 1]), args[-2], args[-1]
    File = jclass("java.io.File")
    fd = jclass("android.os.ParcelFileDescriptor").open(File(pdf), 0x10000000)
    doc = jclass("android.graphics.pdf.PdfRenderer")(fd)
    Bitmap, Config = jclass("android.graphics.Bitmap"), jclass("android.graphics.Bitmap$Config")
    Format = jclass("android.graphics.Bitmap$CompressFormat")
    for i in range(doc.getPageCount()):
        page = doc.openPage(i)
        bmp = Bitmap.createBitmap(width, round(width * page.getHeight() / page.getWidth()), Config.ARGB_8888)
        bmp.eraseColor(-1)
        page.render(bmp, None, None, 1)
        out = jclass("java.io.FileOutputStream")(f"{prefix}-{i + 1:03d}.png")
        bmp.compress(Format.PNG, 100, out)
        out.close(); page.close(); bmp.recycle()
    doc.close()


def _run(cmd, *a, check=False, **k):
    tool, args, out, code = os.path.basename(cmd[0]), [str(x) for x in cmd[1:]], "", 0
    if jclass("ir.classrec.ConvertService").cancelled:
        raise RuntimeError("cancelled")
    print("RUN", tool, args, flush=True)
    if tool == "ffmpeg" and "-preset" in args:
        args[args.index("-preset") + 1] = MODE[0][1]
    if tool == "pdftoppm":
        _pdf(args)
    else:
        kit = "FFprobeKit" if tool == "ffprobe" else "FFmpegKit"
        s = jclass("com.arthenica.ffmpegkit." + kit).executeWithArguments(jarray(jclass("java.lang.String"))(args))
        out, code = str(s.getOutput() or ""), s.getReturnCode().getValue()
    if check and code:
        raise RuntimeError(f"{tool}: {out[-600:]}")
    return subprocess.CompletedProcess(cmd, code, out, "")


subprocess.run = _run


LOG = [""]
MODES = ((10, "veryfast"), (5, "veryfast"), (5, "ultrafast"))  # (فریم در ثانیه، preset)
MODE = [MODES[0]]


def run(zip_path, tmp, host, cookie, log_path, mode=0):
    MODE[0] = MODES[mode]
    LOG[0] = log_path
    with open(log_path, "w", encoding="utf-8", buffering=1) as log, \
            contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        try:
            return _convert(zip_path, tmp, host, cookie)
        except BaseException:
            traceback.print_exc()
            raise


def _convert(zip_path, tmp, host, cookie):
    os.environ["TMPDIR"] = tmp
    from connect2mp4.cli import main
    out = os.path.join(tmp, "out")
    args = [zip_path, "--host", host, "-o", out, "--fps", str(MODE[0][0])]
    if cookie:
        args += ["--cookie", cookie]
    try:
        main(args)
    except SystemExit as e:
        if e.code:
            raise RuntimeError("ساخت ویدیو ناموفق بود\n" + open(LOG[0], encoding="utf-8", errors="replace").read()[-1500:])
    made = glob.glob(os.path.join(out, "*.mp4"))
    if not made:
        raise RuntimeError("ویدیویی ساخته نشد")
    return made[0]
