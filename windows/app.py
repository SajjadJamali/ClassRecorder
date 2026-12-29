"""کلاس‌بردار: دانلود ضبط کلاس Adobe Connect و تبدیل به MP4 در یک پنجره."""
import glob, json, os, re, shutil, ssl, subprocess, sys, tempfile, threading, time, uuid, zipfile
import urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
try:  # بررسی گواهی مثل مرورگر
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

FROZEN = getattr(sys, "frozen", False)
BASE = os.path.dirname(os.path.abspath(__file__))
if FROZEN:
    os.environ["PATH"] = os.pathsep.join([sys._MEIPASS, os.path.join(sys._MEIPASS, "poppler"), os.environ.get("PATH", "")])
PORT = 8765
PORTAL = "https://sess.shirazu.ac.ir/"
VC = "https://vc2.shirazu.ac.ir"
APP = f"http://127.0.0.1:{PORT}"
JOBS, PROCS = {}, set()
LOG = None   # در نقش مبدل: فایل گزارش
MAIN = None  # تنها پنجره برنامه


class QuietPopen(subprocess.Popen):  # هیچ ترمینالی باز نشود
    def __init__(self, *a, **k):
        if os.name == "nt":
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
        if LOG:
            k.setdefault("stdin", subprocess.DEVNULL)
            k.setdefault("stdout", LOG)
            k.setdefault("stderr", LOG)
        super().__init__(*a, **k)


subprocess.Popen = QuietPopen


def default_browser():
    """مرورگر پیش‌فرض ویندوز، اگر از خانواده Chrome باشد."""
    try:
        import winreg
    except ImportError:
        return None
    base = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https"
    for sub in (r"\UserChoiceLatest\ProgId", r"\UserChoice"):  # ویندوز 11 جدید، سپس قدیمی‌تر
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + sub) as k:
                progid = winreg.QueryValueEx(k, "ProgId")[0]
            cmd = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, progid + r"\shell\open\command")
            m = re.match(r'"([^"]+)"|(\S+)', cmd)
            path = m and (m[1] or m[2])
            if path and os.path.basename(path).lower() in ("chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe") \
                    and os.path.isfile(path):
                return path
        except (OSError, TypeError):
            pass


def find_chrome():
    if default_browser():
        return default_browser()
    roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    for sub in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
        for root in roots:
            if root and os.path.isfile(os.path.join(root, sub)):
                return os.path.join(root, sub)
    found = os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
    if not found:
        raise RuntimeError("Chrome پیدا نشد.")
    return found


ONE_WINDOW = """window.open=function(u){if(u){const x=new URL(u,location.href).href;
try{top.location.href=x}catch(e){location.href=x}}return window};
document.addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[target=_blank]');if(a)a.target='_self'},true);"""


class Chrome:
    """یک پنجره Chrome با پروفایل جدا که از راه DevTools کنترل می‌شود."""

    def __init__(self, url, extra=()):
        data = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ClassRecorder", os.path.splitext(os.path.basename(find_chrome()))[0])
        os.makedirs(data, exist_ok=True)
        port_file = os.path.join(data, "DevToolsActivePort")
        if os.path.exists(port_file):
            os.remove(port_file)
        self.proc = subprocess.Popen([find_chrome(), f"--user-data-dir={data}",
                                      "--remote-debugging-port=0", "--no-first-run",
                                      "--no-default-browser-check", "--disable-background-mode",
                                      "--hide-crash-restore-bubble", "--window-size=1100,850", *extra, url])
        for _ in range(100):
            time.sleep(0.2)
            try:
                with open(port_file) as f:
                    self.base = f"http://127.0.0.1:{int(f.readline())}"
                pages = [t for t in self.pages() if t["url"].startswith(url)]  # زبانه خود برنامه
                if pages:
                    break
            except (OSError, ValueError):
                pass
        else:
            raise RuntimeError("Chrome باز نشد.")
        import websocket
        self.id, self.lock, self.n = pages[0]["id"], threading.Lock(), 0
        self.ws = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], suppress_origin=True, timeout=20)
        self.call("Page.enable")
        self.call("Page.addScriptToEvaluateOnNewDocument", source=ONE_WINDOW)

    def pages(self):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # بدون پراکسی
        with opener.open(self.base + "/json/list", timeout=5) as r:
            return [t for t in json.load(r) if t["type"] == "page"]

    def call(self, method, **params):
        with self.lock:
            self.n += 1
            self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
            while True:
                m = json.loads(self.ws.recv())
                if m.get("id") == self.n:
                    return m.get("result", {})

    def load_url(self, url):
        self.call("Page.navigate", url=url)

    def evaluate_js(self, code):
        return self.call("Runtime.evaluate", expression=code, returnByValue=True).get("result", {}).get("value")

    def get_current_url(self):
        return next((t["url"] for t in self.pages() if t["id"] == self.id), "")

    def get_cookies(self, url):
        found = self.call("Network.getCookies", urls=[url]).get("cookies", [])
        return "; ".join(f"{c['name']}={c['value']}" for c in found)

    def watch(self):
        """تا بسته شدن پنجره می‌ماند و هر زبانه اضافه را به همین پنجره برمی‌گرداند."""
        while True:
            time.sleep(1)
            try:
                pages = self.pages()
                if not any(t["id"] == self.id for t in pages):
                    return
                for t in pages:
                    if t["id"] != self.id and t["url"].startswith("http"):
                        self.load_url(t["url"])
                        self.call("Target.closeTarget", targetId=t["id"])
                on_loaded()
            except Exception:
                if self.proc.poll() is not None:
                    return


def ask_path(kind):
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if kind == "zip":
            return filedialog.askopenfilename(parent=root, filetypes=[("ZIP", "*.zip")]) or ""
        return filedialog.askdirectory(parent=root) or ""
    finally:
        root.destroy()


def make_job(d):
    local = d.get("mode") == "zip"
    zpath = d.get("zip", "").strip().strip('"')
    if local and not zipfile.is_zipfile(zpath):
        raise ValueError("یک فایل ZIP سالم انتخاب کنید.")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", d.get("name", "")).strip(" .")
    if not name:
        raise ValueError("نام ویدیو را وارد کنید.")
    out = d.get("out", "").strip().strip('"') or os.path.join(os.path.expanduser("~"), "Videos")
    os.makedirs(out, exist_ok=True)
    return dict(id=uuid.uuid4().hex, local=local, zip=zpath, name=name, host=VC, out=out,
                url="", link="", insecure=bool(d.get("insecure")), cookie="",
                state="downloading", done=0, total=0, percent=None, log="", error="", mp4="", cancel=False)


def fetch(job, cookie):
    """False یعنی سرور ورود می‌خواهد."""
    ctx = ssl.create_default_context()
    if job["insecure"]:
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    headers = {"User-Agent": "Mozilla/5.0", **({"Cookie": cookie} if cookie else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(job["url"], headers=headers), context=ctx, timeout=60) as r:
            chunk = r.read(1 << 18)
            if not chunk.startswith(b"PK"):
                return False
            job.update(state="downloading", done=0, total=int(r.headers.get("Content-Length") or 0), cookie=cookie)
            with open(job["zip"], "wb") as f:
                while chunk:
                    if job["cancel"]:
                        raise RuntimeError("متوقف شد")
                    f.write(chunk)
                    job["done"] += len(chunk)
                    chunk = r.read(1 << 18)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False
        raise
    if not zipfile.is_zipfile(job["zip"]):
        raise RuntimeError("دانلود ناقص ماند. دوباره تلاش کنید.")
    return True


def class_id(link):
    u = urlparse(link)
    seg = [p for p in u.path.split("/") if p]
    if u.scheme == "https" and u.netloc != urlparse(PORTAL).netloc and seg and re.fullmatch(r"[\w-]{6,}", seg[0]):
        return seg[0]


def browse_and_fetch(job):
    """سامانه باز می‌شود؛ کاربر وارد کلاس می‌شود و دکمه «ادامه» را می‌زند."""
    job["state"] = "login"
    MAIN.load_url(PORTAL)
    while not job["link"]:
        if job["cancel"]:
            raise RuntimeError("متوقف شد")
        time.sleep(1)
    rid = class_id(job["link"])
    job["host"] = "https://" + urlparse(job["link"]).netloc
    job["url"] = f"{job['host']}/{rid}/output/{rid}.zip?download=zip"
    session = parse_qs(urlparse(job["link"]).query).get("session")
    if session:
        job["url"] += "&session=" + urllib.parse.quote(session[0])
    job["state"] = "downloading"
    if not fetch(job, MAIN.get_cookies(job["url"])):
        raise RuntimeError("سرور فایل کلاس را نداد. دوباره از سامانه وارد کلاس شوید و بعد «ادامه» را بزنید.")


def run_job(job):
    tmp = tempfile.mkdtemp(prefix="classrec_")  # همه فایل‌های موقت؛ در پایان پاک می‌شود
    try:
        if not job["local"]:
            job["zip"] = os.path.join(tmp, job["name"] + ".zip")
            browse_and_fetch(job)
        convert(job, tmp)
    except Exception as e:
        job.update(state="failed", error="فرایند به درخواست شما متوقف شد." if job["cancel"] else str(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def convert(job, tmp):
    job.update(state="converting", percent=None)
    logfile = os.path.join(tmp, "log.txt")
    open(logfile, "w").close()
    worker = [sys.executable, "--cli"] if FROZEN else [sys.executable, os.path.abspath(__file__), "--cli"]
    cmd = worker + [logfile, job["zip"], "--host", job["host"], "-o", tmp]
    if job["cookie"]:
        cmd += ["--cookie", job["cookie"]]
    if job["insecure"]:
        cmd += ["--insecure"]
    p = subprocess.Popen(cmd, env={**os.environ, "TEMP": tmp, "TMP": tmp, "TMPDIR": tmp})
    PROCS.add(p)
    length = None
    while True:
        running = p.poll() is None
        with open(logfile, encoding="utf-8", errors="replace") as f:
            text = f.read()
        length = length or re.search(r"length ([\d.]+) min", text)
        times = re.findall(r"time=(\d+):(\d+):([\d.]+)", text[-2000:])
        if length and times and float(length[1]) > 0:
            h, m, s = map(float, times[-1])
            job["percent"] = min(99, int((h * 3600 + m * 60 + s) / (float(length[1]) * 60) * 100))
        job["log"] = text[-3000:]
        if running and job["cancel"]:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                p.kill()
            p.wait()
            PROCS.discard(p)
            raise RuntimeError("متوقف شد")
        if not running:
            break
        time.sleep(1)
    PROCS.discard(p)
    made = glob.glob(os.path.join(glob.escape(tmp), "*.mp4"))
    if p.returncode or not made:
        raise RuntimeError("ساخت ویدیو ناموفق بود. جزئیات فنی را ببینید.")
    dest, n = os.path.join(job["out"], job["name"] + ".mp4"), 2
    while os.path.exists(dest):
        dest, n = os.path.join(job["out"], f"{job['name']} ({n}).mp4"), n + 1
    shutil.move(made[0], dest)
    job.update(state="ready", percent=100, mp4=dest)

PAGE = r"""<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>کلاس‌بردار</title>
<link href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;800&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:#e9f0f4;--card:#fff;--ink:#10233f;--mute:#5a6b80;--line:#d3dee6;--a:#1746a2;--b:#0b8f94;--on:#fff;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#0a1220;--card:#121e33;--ink:#eaf1fb;--mute:#9aabc2;--line:#2a3b58;--a:#7ea6ff;--b:#3fcfc9;--on:#08111f;--bad:#ff8a80}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:1rem;background:var(--bg);color:var(--ink);font:16px/1.8 Vazirmatn,Tahoma,sans-serif}
main{width:100%;max-width:32rem;background:var(--card);border-radius:28px;padding:2rem;box-shadow:0 30px 60px -35px #10233f80}
h1{margin:0;font-size:2rem;font-weight:800}p{margin:.4rem 0}.mute{color:var(--mute)}
ol{display:flex;gap:.5rem;list-style:none;padding:0;margin:1.4rem 0;counter-reset:s}
li{flex:1;border-top:5px solid var(--line);padding-top:.4rem;color:var(--mute);font-size:.85rem;counter-increment:s}
li:before{content:counter(s,persian) ". "}li.done{border-color:var(--b)}li.now{border-color:var(--a);color:var(--ink);font-weight:800}
label{display:block;font-weight:500;margin-top:1rem}
input[type=url],input[type=text]{width:100%;margin-top:.3rem;padding:.8rem 1rem;font:inherit;color:inherit;background:transparent;border:2px solid var(--line);border-radius:14px}
input:focus-visible,button:focus-visible,.go:focus-visible,summary:focus-visible{outline:3px solid var(--b);outline-offset:2px}
details{margin-top:1rem;color:var(--mute);font-size:.9rem}summary{cursor:pointer}
.go{display:block;width:100%;margin-top:1.2rem;padding:.85rem;border:0;border-radius:14px;background:var(--a);color:var(--on);font:800 1.05rem Vazirmatn,Tahoma,sans-serif;text-align:center;text-decoration:none;cursor:pointer}
.plain{background:transparent;color:var(--a);border:2px solid var(--line)}
.err{color:var(--bad)}progress{width:100%;height:12px;accent-color:var(--b)}
#drop{display:block;border:2px dashed var(--b);border-radius:18px;padding:1.5rem;text-align:center;cursor:pointer}
#drop input{width:100%;margin-top:.8rem}a{color:var(--a)}
pre{direction:ltr;text-align:left;white-space:pre-wrap;font-size:12px;max-height:12rem;overflow:auto}
</style><main><h1>کلاس‌بردار</h1><p class="mute">ضبط کلاس را به یک ویدیوی معمولی تبدیل کنید.</p>
<ol><li class="now">مشخصات</li><li>دانلود</li><li>ساخت ویدیو</li></ol>
<form id="f">
<label><input type="radio" name="mode" value="link" checked> دانلود از سامانه</label>
<label><input type="radio" name="mode" value="zip"> فایل ZIP دارم</label>
<div id="zipbox" hidden><button type="button" class="go plain" data-pick="zip">انتخاب فایل ZIP</button><input type="text" id="zip" dir="ltr" readonly></div>
<label>نام ویدیو<input type="text" id="name" required></label>
<label>پوشه ذخیره (خالی: پوشه Videos)<input type="text" id="out" dir="ltr"></label>
<button type="button" class="go plain" data-pick="out">انتخاب پوشه</button>
<label><input type="checkbox" id="insecure"> نادیده گرفتن خطای گواهی SSL</label>
<button class="go">ساخت ویدیو</button></form>
<section id="s" hidden><h2 id="title"></h2><progress id="bar" max="100"></progress><p id="info" class="mute"></p>
<button class="go" id="open" hidden>باز کردن پوشه ویدیو</button>
<details id="more"><summary>جزئیات فنی</summary><pre id="log"></pre></details>
<button class="go plain" id="stop" hidden onclick="if(confirm('دانلود و ساخت ویدیو متوقف شود؟'))post('/stop?id='+id)">⏹ توقف</button>
<button class="go plain" id="again" hidden onclick="location.href='/'">ویدیوی دیگر</button></section>
<p id="msg" class="err"></p></main>
<script>
const $=i=>document.getElementById(i), mode=()=>document.querySelector("[name=mode]:checked").value;
const post=async(u,d)=>(await fetch(u,{method:"POST",headers:{"X-App":"1"},body:JSON.stringify(d||{})})).json();
let id=new URLSearchParams(location.search).get("id");
for(const k of ["out"]){try{$(k).value=localStorage.getItem(k)||""}catch(e){}}
document.querySelectorAll("[name=mode]").forEach(r=>r.onchange=()=>{$("zipbox").hidden=mode()!="zip"});
document.querySelectorAll("[data-pick]").forEach(b=>b.onclick=async()=>{const k=b.dataset.pick,r=await post("/pick",{kind:k});
 if(r.path){$(k).value=r.path;if(k=="zip"&&!$("name").value)$("name").value=r.path.split(/[\\/]/).pop().replace(/\.zip$/i,"")}});
$("f").onsubmit=async e=>{e.preventDefault();$("msg").textContent="";
 const d={mode:mode(),insecure:$("insecure").checked};
 for(const k of ["zip","name","out"])d[k]=$(k).value;
 try{localStorage.setItem("out",d.out)}catch(e){}
 const r=await post("/start",d);
 if(r.error){$("msg").textContent=r.error;return}
 id=r.id;show()};
function show(){$("f").hidden=true;$("s").hidden=false;poll()}
const T={login:"وارد کلاس شوید",downloading:"در حال دانلود…",converting:"در حال ساخت ویدیو…",ready:"ویدیوی شما ذخیره شد",failed:"کار انجام نشد"};
async function poll(){
 const j=await (await fetch("/status?id="+id)).json(), n={login:1,downloading:1,converting:2,failed:2,ready:3}[j.state];
 const busy=j.state!="ready"&&j.state!="failed", b=$("bar");
 document.querySelectorAll("li").forEach((l,i)=>l.className=i<n?"done":i==n?"now":"");
 let p=null,info=j.error;
 if(j.state=="downloading"){info=(j.done/1e6).toFixed(1)+" مگابایت";if(j.total){p=Math.floor(100*j.done/j.total);info=p+"٪ — "+info+" از "+(j.total/1e6).toFixed(1)}else info+=" (سرور حجم کل را اعلام نکرده است)"}
 if(j.state=="converting"){p=j.percent;info=p==null?"آماده‌سازی…":p+"٪"}
 if(j.state=="ready")info=j.mp4;
 b.hidden=!busy;if(p==null)b.removeAttribute("value");else b.value=p;
 $("title").textContent=T[j.state];$("info").textContent=info;$("log").textContent=j.log;
 $("open").hidden=j.state!="ready";$("again").hidden=busy;$("stop").hidden=!busy;
 if(busy)setTimeout(poll,1000)}
$("open").onclick=()=>post("/open?id="+id);
if(id)show();
</script></html>"""


BUTTON = """if(!document.getElementById('crb')){const b=document.createElement('button');b.id='crb';
b.textContent='ادامه ساخت ویدیو';
b.style.cssText='position:fixed;bottom:16px;left:16px;z-index:2147483647;padding:14px 22px;font:bold 16px Tahoma;background:#1746a2;color:#fff;border:2px solid #fff;border-radius:12px;cursor:pointer';
b.onclick=()=>{if(location.host==='sess.shirazu.ac.ir'){alert('اول وارد کلاس مورد نظر شوید (روی «لینک ورود» بزنید)، بعد این دکمه را بزنید.');return}
location.href='%s&u='+encodeURIComponent(location.href)};document.documentElement.appendChild(b)}"""


def on_loaded():
    url = MAIN.get_current_url() or ""
    if url.startswith("http") and not url.startswith(APP):
        for jid, job in JOBS.items():
            if job["state"] == "login":
                MAIN.evaluate_js(BUTTON % f"{APP}/?id={jid}")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json", code=200):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def job(self):
        return JOBS.get(parse_qs(urlparse(self.path).query).get("id", [""])[0])

    def do_GET(self):
        path, job = urlparse(self.path).path, self.job()
        if self.headers.get("Host") != f"127.0.0.1:{PORT}":
            return self.send({}, code=403)
        if path == "/":
            link = parse_qs(urlparse(self.path).query).get("u", [""])[0]
            if job and job["state"] == "login" and class_id(link):
                job["link"], job["state"] = link, "downloading"
            return self.send(PAGE, "text/html")
        if path == "/status" and job:
            return self.send({k: job[k] for k in ("state", "done", "total", "percent", "log", "error", "mp4")})
        self.send({}, code=404)

    def do_POST(self):
        if self.headers.get("Host") != f"127.0.0.1:{PORT}" or self.headers.get("X-App") != "1":
            return self.send({}, code=403)
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
        path = urlparse(self.path).path
        if path == "/pick":
            return self.send({"path": ask_path(d["kind"])})
        if path == "/open" and self.job() and os.name == "nt":
            os.startfile(self.job()["out"])
        if path == "/stop" and self.job():
            self.job()["cancel"] = True
        if path != "/start":
            return self.send({})
        try:
            job = make_job(d)
        except Exception as e:
            return self.send({"error": str(e)})
        JOBS[job["id"]] = job
        threading.Thread(target=run_job, args=(job,), daemon=True).start()
        self.send({"id": job["id"]})


def main():
    global MAIN, LOG
    if sys.argv[1:2] == ["--cli"]:  # همین برنامه در نقش مبدل
        LOG = open(sys.argv[2], "a", encoding="utf-8", errors="replace", buffering=1)
        sys.stdout = sys.stderr = LOG
        sys.path.insert(0, BASE)
        from connect2mp4.cli import main as convert_main
        return convert_main(sys.argv[3:])
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        return  # برنامه از قبل باز است
    threading.Thread(target=server.serve_forever, daemon=True).start()
    MAIN = Chrome(APP)
    MAIN.watch()
    for p in list(PROCS):  # با بستن پنجره، تبدیل هم متوقف و فایل موقت پاک شود
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)])
        else:
            p.kill()
    time.sleep(1)
    for d in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), "classrec_*")):
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
