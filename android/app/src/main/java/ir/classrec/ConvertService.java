package ir.classrec;

import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import com.arthenica.ffmpegkit.FFmpegKit;
import com.arthenica.ffmpegkit.FFmpegSession;
import com.arthenica.ffmpegkit.SessionState;
import com.arthenica.ffmpegkit.Statistics;
import com.chaquo.python.Python;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.file.Files;

/** دانلود و ساخت ویدیو در پس‌زمینه */
public class ConvertService extends Service {
    static volatile boolean running;
    public static volatile boolean cancelled;  // کاربر «توقف» را زده است
    static volatile String stage = "";
    static volatile int percent = -1;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private NotificationManager manager;
    private boolean started;

    @Override public IBinder onBind(Intent i) { return null; }

    Notification note(String channel, String title, String text, boolean ongoing) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder b = new Notification.Builder(this, channel)
                .setSmallIcon(ongoing ? android.R.drawable.stat_sys_download : android.R.drawable.stat_sys_download_done)
                .setContentTitle(title).setContentText(text).setContentIntent(open)
                .setOngoing(ongoing).setOnlyAlertOnce(true).setAutoCancel(!ongoing);
        if (ongoing) {
            b.setProgress(100, Math.max(0, percent), percent < 0);
            b.addAction(0, "توقف", PendingIntent.getService(this, 1,
                    new Intent(this, ConvertService.class).setAction("stop"), PendingIntent.FLAG_IMMUTABLE));
        }
        return b.build();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && "stop".equals(intent.getAction())) {
            if (started) {
                cancelled = true;
                stage = "در حال توقف…";
                FFmpegKit.cancel();
            } else stopSelf();
            return START_NOT_STICKY;
        }
        if (started || intent == null) return START_NOT_STICKY;
        started = true;
        cancelled = false;
        running = true;
        manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel("work", "در حال ساخت", NotificationManager.IMPORTANCE_LOW));
        manager.createNotificationChannel(new NotificationChannel("done", "پایان کار", NotificationManager.IMPORTANCE_HIGH));
        manager.cancel(2);
        startForeground(1, note("work", "کلاس‌بردار", stage, true), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        PowerManager.WakeLock lock = getSystemService(PowerManager.class)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "classrec:work");
        lock.acquire(6 * 60 * 60 * 1000L);
        handler.post(new Runnable() {
            @Override public void run() {
                if (!running) return;
                if (cancelled) FFmpegKit.cancel();
                int p = progress();
                if (p >= 0) { percent = p; stage = "در حال ساخت ویدیو…"; }
                manager.notify(1, note("work", "کلاس‌بردار" + (percent >= 0 ? " " + percent + "٪" : ""), stage, true));
                handler.postDelayed(this, 2000);
            }
        });
        Uri local = intent.getData();
        String url = intent.getStringExtra("url"), cookie = intent.getStringExtra("cookie"), n = intent.getStringExtra("name");
        SharedPreferences prefs = getSharedPreferences("app", MODE_PRIVATE);
        new Thread(() -> {
            File tmp = new File(getCacheDir(), "job"), log = new File(getFilesDir(), "last.log");
            String message; boolean ok = false;
            try {
                delete(tmp); log.delete(); tmp.mkdirs();
                File z = new File(tmp, "class.zip");
                if (local != null) {
                    say("خواندن فایل ZIP…");
                    try (InputStream in = getContentResolver().openInputStream(local)) { Files.copy(in, z.toPath()); }
                } else download(url, cookie, z);
                percent = -1;
                say("آماده‌سازی ویدیو…");
                String mp4 = Python.getInstance().getModule("bridge").callAttr("run",
                        z.getPath(), tmp.getPath(), "https://" + prefs.getString("host", MainActivity.HOST), cookie, log.getPath(),
                        prefs.getInt("mode", 0)).toString();
                if (cancelled) throw new IOException();
                say("ذخیره ویدیو…");
                save(new File(mp4), n);
                ok = true; message = "Movies/ClassRecorder/" + n + ".mp4";
            } catch (Throwable e) {
                message = String.valueOf(e.getMessage());
            }
            if (cancelled && !ok) message = "فرایند به درخواست شما متوقف شد.";
            delete(tmp);
            prefs.edit().putBoolean("busy", false).putBoolean("ok", ok).putString("message", message).commit();
            boolean done = ok;
            handler.post(() -> {
                running = false;
                if (lock.isHeld()) lock.release();
                stopForeground(STOP_FOREGROUND_REMOVE);
                manager.notify(2, note("done", done ? "ویدیو ساخته شد ✓" : cancelled ? "فرایند متوقف شد" : "ساخت ویدیو ناموفق بود", n, false));
                stopSelf();
            });
        }).start();
        return START_NOT_STICKY;
    }

    /** اندروید 15: سقف زمانی کار پس‌زمینه */
    @Override public void onTimeout(int startId, int type) {
        running = false;
        stopSelf();
    }

    void say(String t) { stage = t; }

    /** درصد ساخت: زمان ساخته‌شده توسط FFmpeg نسبت به طول کلاس؛ -1 یعنی هنوز معلوم نیست */
    int progress() {
        try {
            java.util.List<FFmpegSession> all = FFmpegKit.listSessions();
            if (all.isEmpty()) return -1;
            FFmpegSession session = all.get(all.size() - 1);
            if (session.getState() != SessionState.RUNNING) return -1;
            java.util.List<Statistics> stats = session.getStatistics();
            if (stats.isEmpty()) return -1;
            String log = new String(Files.readAllBytes(new File(getFilesDir(), "last.log").toPath()), "UTF-8");
            java.util.regex.Matcher m = java.util.regex.Pattern.compile("length ([\\d.]+) min").matcher(log);
            if (!m.find()) return -1;
            double total = Double.parseDouble(m.group(1)) * 60000;
            double done = stats.get(stats.size() - 1).getTime();
            return total > 0 ? (int) Math.max(0, Math.min(99, done * 100 / total)) : -1;
        } catch (Exception e) {
            return -1;
        }
    }

    void download(String url, String cookie, File out) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setRequestProperty("Cookie", cookie);
        c.setRequestProperty("User-Agent", "Mozilla/5.0");
        c.setReadTimeout(60000);
        long total = c.getContentLengthLong(), done = 0, last = -1;
        try (InputStream in = new BufferedInputStream(c.getInputStream()); OutputStream o = new FileOutputStream(out)) {
            byte[] buf = new byte[1 << 18];
            for (int k; (k = in.read(buf)) > 0; ) {
                if (cancelled) throw new IOException("متوقف شد");
                o.write(buf, 0, k); done += k;
                if (done >> 20 != last) { last = done >> 20; say("دانلود: " + last + " مگابایت" + (total > 0 ? " (" + 100 * done / total + "٪)" : "")); }
            }
        }
        try (InputStream in = new FileInputStream(out)) {
            if (in.read() != 'P' || in.read() != 'K') throw new IOException("سرور فایل کلاس را نداد؛ دوباره وارد کلاس شوید.");
        }
    }

    void save(File f, String n) throws IOException {
        ContentValues v = new ContentValues();
        v.put(MediaStore.Video.Media.DISPLAY_NAME, n + ".mp4");
        v.put(MediaStore.Video.Media.MIME_TYPE, "video/mp4");
        v.put(MediaStore.Video.Media.RELATIVE_PATH, "Movies/ClassRecorder");
        Uri u = getContentResolver().insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v);
        try (OutputStream o = getContentResolver().openOutputStream(u)) { Files.copy(f.toPath(), o); }
    }

    static void delete(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) delete(k);
        f.delete();
    }
}
