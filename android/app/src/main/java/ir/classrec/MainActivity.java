package ir.classrec;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.view.*;
import android.webkit.CookieManager;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.*;
import java.io.*;
import java.nio.file.Files;

public class MainActivity extends Activity {
    static final String PORTAL = "https://sess.shirazu.ac.ir/", HOST = "vc2.shirazu.ac.ir";
    static final int BLUE = 0xFF1746A2, INK = 0xFF10233F, MUTE = 0xFF5A6B80, BG = 0xFFE9F0F4, TEAL = 0xFF0B8F94;
    static final String VERSION = "0.2";
    WebView web;
    SharedPreferences prefs;
    String name = "";

    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("app", MODE_PRIVATE);
        name = prefs.getString("name", "");
        getWindow().setStatusBarColor(BLUE);
        if (prefs.getBoolean("accepted", false)) render(); else welcome();
    }

    /** بار اول: توضیح مجوزها و گرفتن رضایت، پیش از هر کار دیگر */
    void welcome() {
        LinearLayout card = page(-1);
        text(card, "پیش از شروع", 20, INK);
        text(card, "🌐 اینترنت: ورود به سامانه و دریافت فایل کلاس\n\n"
                + "🔔 اعلان: نمایش پیشرفت و خبر پایان کار\n\n"
                + "⚙️ اجرا در پس‌زمینه و بیدار نگه داشتن پردازنده: ادامه ساخت ویدیو بعد از خروج\n\n"
                + "برنامه به مخاطبین، پیامک، دوربین، میکروفون و موقعیت مکانی دسترسی نمی‌خواهد.", 15, INK);
        button(card, "موافقم و ادامه می‌دهم", true, () -> {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != 0)
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 2);
            else accept();
        });
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        if (code == 2) accept();
    }

    void accept() {
        prefs.edit().putBoolean("accepted", true).apply();
        render();
    }

    /** صفحه مناسب وضعیت فعلی: در حال ساخت، نتیجه، یا شروع */
    void render() {
        if (ConvertService.running) progressPage();
        else if (prefs.getBoolean("busy", false)) {
            prefs.edit().putBoolean("busy", false).apply();
            result(false, "ساخت قبلی ناگهان متوقف شد.");
        } else if (prefs.contains("message")) result(prefs.getBoolean("ok", false), prefs.getString("message", ""));
        else home();
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (web == null) render();
    }

    // ---------- اجزای ظاهری ----------
    int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    GradientDrawable shape(int color, int radius) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color); g.setCornerRadius(dp(radius));
        return g;
    }

    GradientDrawable gradient(int radius) {
        GradientDrawable g = new GradientDrawable(GradientDrawable.Orientation.TL_BR, new int[]{BLUE, TEAL});
        g.setCornerRadius(dp(radius));
        return g;
    }

    TextView text(ViewGroup p, String s, int size, int color) {
        TextView t = new TextView(this);
        t.setText(s); t.setTextSize(size); t.setTextColor(color);
        t.setGravity(Gravity.CENTER); t.setPadding(0, dp(6), 0, dp(6));
        p.addView(t, new LinearLayout.LayoutParams(-1, -2));
        return t;
    }

    Button button(ViewGroup p, String s, boolean main, Runnable action) {
        Button btn = new Button(this);
        btn.setText(s); btn.setTextSize(16); btn.setAllCaps(false);
        btn.setTextColor(main ? Color.WHITE : BLUE);
        btn.setBackground(main ? gradient(16) : shape(0xFFDFE8F8, 16));
        btn.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, dp(54));
        lp.setMargins(0, dp(12), 0, 0);
        p.addView(btn, lp);
        return btn;
    }

    LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        l.setFitsSystemWindows(true);
        l.setBackgroundColor(BG);
        return l;
    }

    /** صفحه کارتی با نشانگر مرحله */
    LinearLayout page(int step) {
        LinearLayout root = column();
        root.setPadding(dp(20), dp(20), dp(20), dp(20));
        root.setGravity(Gravity.CENTER);
        LinearLayout head = column();
        head.setFitsSystemWindows(false);
        head.setBackground(gradient(24));
        head.setPadding(dp(16), dp(22), dp(16), dp(22));
        head.setElevation(dp(6));
        text(head, "🎓", 40, Color.WHITE);
        text(head, "کلاس‌بردار", 30, Color.WHITE).getPaint().setFakeBoldText(true);
        text(head, "ضبط کلاس را به ویدیو تبدیل کنید • نسخه " + VERSION, 13, 0xFFDDEBFF);
        root.addView(head, new LinearLayout.LayoutParams(-1, -2));
        String[] steps = {"۱. نام", "۲. دریافت", "۳. ساخت ویدیو"};
        LinearLayout row = new LinearLayout(this);
        for (int i = 0; i < 3; i++) {
            TextView t = new TextView(this);
            t.setText(steps[i]); t.setGravity(Gravity.CENTER); t.setPadding(0, dp(8), 0, dp(8));
            t.setTextColor(i <= step ? Color.WHITE : MUTE);
            t.setBackground(shape(i < step ? TEAL : i == step ? BLUE : 0xFFD3DEE6, 12));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1);
            lp.setMargins(dp(3), dp(10), dp(3), dp(20));
            row.addView(t, lp);
        }
        root.addView(row);
        LinearLayout card = column();
        card.setFitsSystemWindows(false);
        card.setBackground(shape(Color.WHITE, 24));
        card.setPadding(dp(20), dp(20), dp(20), dp(24));
        card.setElevation(dp(4));
        root.addView(card, new LinearLayout.LayoutParams(-1, -2));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(BG);
        scroll.addView(root);
        setContentView(scroll);
        return card;
    }

    // ---------- مرحله‌ها ----------
    void home() {
        web = null;
        LinearLayout card = page(0);
        text(card, "نام ویدیو را وارد کنید", 18, INK);
        EditText field = new EditText(this);
        field.setSingleLine(); field.setText(name); field.setHint("مثلاً ریاضی، جلسه ۳");
        field.setGravity(Gravity.CENTER); field.setTextColor(INK); field.setHintTextColor(MUTE);
        field.setBackground(shape(BG, 14));
        card.addView(field, new LinearLayout.LayoutParams(-1, dp(54)));
        text(card, "روش ساخت ویدیو", 17, INK);
        String[] modes = {
            "کیفیت کامل\nروان‌ترین تصویر، حجم کم، ولی بیشترین زمان ساخت",
            "سریع\nسریع‌تر؛ وضوح تقریباً همان، ولی حرکت‌ها کمی بریده‌تر",
            "خیلی سریع\nکمترین زمان؛ حرکت‌ها بریده‌تر و حجم فایل بیشتر"};
        RadioGroup group = new RadioGroup(this);
        for (int i = 0; i < modes.length; i++) {
            RadioButton option = new RadioButton(this);
            option.setId(100 + i);
            option.setText(modes[i]); option.setTextSize(14); option.setTextColor(INK);
            option.setButtonTintList(android.content.res.ColorStateList.valueOf(BLUE));
            option.setBackground(shape(BG, 12));
            option.setPadding(dp(10), dp(10), dp(10), dp(10));
            RadioGroup.LayoutParams lp = new RadioGroup.LayoutParams(-1, -2);
            lp.setMargins(0, dp(6), 0, 0);
            group.addView(option, lp);
        }
        group.check(100 + prefs.getInt("mode", 0));
        group.setOnCheckedChangeListener((g, id) -> prefs.edit().putInt("mode", id - 100).apply());
        card.addView(group);
        button(card, "ساخت ویدیو", true, () -> {
            keep(field.getText().toString());
            if (name.isEmpty()) field.setError("نام را وارد کنید"); else browser();
        });
        button(card, "فایل ZIP دارم", false, () -> {
            keep(field.getText().toString());
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), 1);
        });
    }

    void keep(String n) {
        name = n.replaceAll("[\\\\/:*?\"<>|]+", "_").trim();
        prefs.edit().putString("name", name).apply();
    }

    void browser() {
        LinearLayout root = column();
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        web.setWebViewClient(new WebViewClient());
        web.loadUrl(PORTAL);
        TextView hint = text(root, "وارد کلاس شوید و بعد دکمه پایین را بزنید", 15, INK);
        root.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        button(root, "ادامه ساخت ویدیو", true, () -> {
            Uri u = Uri.parse(String.valueOf(web.getUrl()));
            String host = String.valueOf(u.getEncodedAuthority());
            if (!"https".equals(u.getScheme()) || host.equals(Uri.parse(PORTAL).getHost()) || u.getPathSegments().isEmpty()) {
                hint.setText("هنوز داخل کلاس نیستید. اول کلاس را باز کنید."); return;
            }
            String id = u.getPathSegments().get(0);
            prefs.edit().putString("host", host).apply();
            String url = "https://" + host + "/" + id + "/output/" + id + ".zip?download=zip";
            String s = u.getQueryParameter("session");
            if (s != null) url += "&session=" + Uri.encode(s);
            start(null, url, String.valueOf(CookieManager.getInstance().getCookie(url)));
        });
        setContentView(root);
    }

    void result(boolean ok, String message) {
        LinearLayout card = page(ok ? 3 : 2);
        text(card, ok ? "✓ ویدیو آماده شد" : "کار انجام نشد", 22, ok ? TEAL : 0xFFB3261E);
        if (ok) text(card, "✓ دریافت فایل\n✓ ساخت ویدیو\n✓ ذخیره در گوشی\nتمام مراحل با موفقیت انجام شد.", 16, INK);
        text(card, message, 15, INK).setTextIsSelectable(true);
        if (!ok) button(card, "کپی گزارش خطا", false, () -> {
            String log = "";
            try { log = new String(Files.readAllBytes(new File(getFilesDir(), "last.log").toPath())); } catch (IOException ignored) { }
            ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("log",
                    message + "\n" + log.substring(Math.max(0, log.length() - 4000))));
        });
        button(card, "ویدیوی جدید", true, () -> { prefs.edit().remove("message").apply(); keep(""); home(); });
    }

    @Override public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else if (web != null) home();
        else super.onBackPressed();
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        if (req != 1 || res != RESULT_OK) return;
        Uri uri = data.getData();
        if (name.isEmpty()) {  // نام خالی: از نام فایل
            try (Cursor c = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (c != null && c.moveToFirst()) keep(c.getString(0).replaceAll("(?i)\\.zip$", ""));
            }
            if (name.isEmpty()) keep("class");
        }
        start(uri, null, "");
    }

    void start(Uri local, String url, String cookie) {
        if (local != null) prefs.edit().remove("host").apply();
        web = null;
        ConvertService.running = true;
        ConvertService.stage = "آماده‌سازی…";
        ConvertService.percent = -1;
        prefs.edit().remove("message").putBoolean("busy", true).commit();
        Intent i = new Intent(this, ConvertService.class)
                .putExtra("url", url).putExtra("cookie", cookie).putExtra("name", name);
        if (local != null) i.setData(local).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startForegroundService(i);
        progressPage();
    }

    void progressPage() {
        web = null;
        LinearLayout card = page(1);
        ProgressBar bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        TextView percent = text(card, "", 34, BLUE);
        card.addView(bar, new LinearLayout.LayoutParams(-1, dp(24)));
        TextView status = text(card, ConvertService.stage, 17, INK);
        text(card, "می‌توانید از برنامه خارج شوید. پایان کار با اعلان خبر داده می‌شود.", 13, MUTE);
        button(card, "⏹ توقف", false, () -> new android.app.AlertDialog.Builder(this)
                .setMessage("دانلود و ساخت ویدیو متوقف شود؟")
                .setPositiveButton("بله، متوقف کن", (d, w) -> {
                    if (ConvertService.running)
                        startService(new Intent(this, ConvertService.class).setAction("stop"));
                })
                .setNegativeButton("ادامه بده", null).show());
        Handler handler = new Handler(Looper.getMainLooper());
        handler.post(new Runnable() {
            @Override public void run() {
                if (isDestroyed()) return;
                if (!ConvertService.running) { render(); return; }
                int p = ConvertService.percent;
                bar.setIndeterminate(p < 0);
                if (p >= 0) bar.setProgress(p);
                percent.setText(p >= 0 ? p + "٪" : "");
                status.setText(ConvertService.stage);
                handler.postDelayed(this, 1000);
            }
        });
    }
}
