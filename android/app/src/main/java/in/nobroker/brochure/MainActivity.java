package in.nobroker.brochure;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import androidx.webkit.WebViewAssetLoader;

import org.json.JSONTokener;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/**
 * NoBroker Brochure for Android: the Brochure Studio website (web/, bundled in assets/www) in a WebView.
 * Pages are served from https://appassets.androidplatform.net/assets/www/ so fetch() and the preview iframe work.
 * Extras a phone needs: a file picker for "Upload Excel" / photos, and saving downloads (PDF, HTML, Excel) to Downloads
 * through the NBAndroid JavaScript bridge (see save() in web/index.html).
 */
public class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final String START = "https://" + HOST + "/assets/www/index.html";
    private static final int PICK_FILES = 41;

    private WebView web;
    private FrameLayout root;
    private LinearLayout browserBox;
    private WebView browser;
    private TextView browserUrl;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private ValueCallback<Uri[]> pending;
    private final Map<String, OutputStream> saving = new HashMap<>();
    private final Map<String, Uri> savingUri = new HashMap<>();
    private final Map<String, String> savingName = new HashMap<>();
    private final Map<String, byte[]> fetched = new HashMap<>();
    private static final int MAX_BYTES = 80 * 1024 * 1024;
    private static final String UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        root = new FrameLayout(this);
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
        CookieManager.getInstance().setAcceptCookie(true);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setMediaPlaybackRequiresUserGesture(true);

        final WebViewAssetLoader loader = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return loader.shouldInterceptRequest(r.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (HOST.equals(u.getHost())) return false;
                if (!r.isForMainFrame()) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (ActivityNotFoundException ignored) { }
                return true;   // other sites (nobroker.in, links in the FAQ) open in the phone's browser
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (pending != null) pending.onReceiveValue(null);
                pending = callback;
                Intent pick = params.createIntent();
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                if (params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                String[] types = params.getAcceptTypes();
                boolean spreadsheet = false;
                for (String t : types) if (t != null && (t.contains("xlsx") || t.contains("zip"))) spreadsheet = true;
                if (spreadsheet) {   // ".xlsx,.zip" are extensions, not mime types: offer any file
                    pick.setType("*/*");
                    pick.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/zip",
                            "application/x-zip-compressed", "application/octet-stream"});
                }
                try { startActivityForResult(pick, PICK_FILES); }
                catch (ActivityNotFoundException e) { pending = null; return false; }
                return true;
            }
        });

        web.addJavascriptInterface(new Bridge(), "NBAndroid");
        if (state != null) web.restoreState(state); else web.loadUrl(START);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK_FILES || pending == null) return;
        Uri[] uris = null;
        if (result == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                int n = data.getClipData().getItemCount();
                uris = new Uri[n];
                for (int i = 0; i < n; i++) uris[i] = data.getClipData().getItemAt(i).getUri();
            } else if (data.getData() != null) {
                uris = new Uri[]{data.getData()};
            }
        }
        pending.onReceiveValue(uris);
        pending = null;
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    /* ------------------------------------------------------------ the built-in browser (the person searches and browses;
       "Import this page" hands the page or PDF to the studio's importer) */
    private Button pill(String label, int bg, int fg) {
        Button b = new Button(this); b.setText(label); b.setAllCaps(true); b.setTextColor(fg); b.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable d = new GradientDrawable(); d.setColor(bg); d.setCornerRadius(200); d.setStroke(4, Color.parseColor("#1B1B1B")); b.setBackground(d);
        b.setPadding(36, 0, 36, 0); return b;
    }

    private void buildBrowser() {
        browserBox = new LinearLayout(this); browserBox.setOrientation(LinearLayout.VERTICAL); browserBox.setBackgroundColor(Color.parseColor("#FFFAF5"));
        LinearLayout bar = new LinearLayout(this); bar.setGravity(Gravity.CENTER_VERTICAL); bar.setPadding(16, 16, 16, 16);
        Button back = pill("Back", Color.parseColor("#FFFAF5"), Color.parseColor("#1B1B1B")), close = pill("Close", Color.parseColor("#FFFAF5"), Color.parseColor("#1B1B1B"));
        browserUrl = new TextView(this); browserUrl.setSingleLine(true); browserUrl.setTextColor(Color.parseColor("#575757")); browserUrl.setPadding(20, 0, 20, 0);
        bar.addView(back); bar.addView(browserUrl, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)); bar.addView(close);
        browser = new WebView(this);
        WebSettings bs = browser.getSettings(); bs.setJavaScriptEnabled(true); bs.setDomStorageEnabled(true); bs.setLoadWithOverviewMode(true); bs.setUseWideViewPort(true);
        bs.setBuiltInZoomControls(true); bs.setDisplayZoomControls(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(browser, true);
        browser.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String sc = r.getUrl().getScheme(); if ("http".equals(sc) || "https".equals(sc)) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl())); } catch (Exception ignored) { } return true;
            }
            @Override public void onPageFinished(WebView v, String url) { browserUrl.setText(url); }
        });
        /* a brochure download (PDF) goes straight to the importer */
        browser.setDownloadListener((url, ua, disposition, mime, length) -> {
            boolean pdf = (mime != null && mime.contains("pdf")) || url.toLowerCase().contains(".pdf") || (disposition != null && disposition.toLowerCase().contains(".pdf"));
            if (!pdf) { Toast.makeText(this, "Only brochure PDFs and web pages can be imported", Toast.LENGTH_LONG).show(); return; }
            hideBrowser();
            web.evaluateJavascript("window.__nbBrowsed && window.__nbBrowsed('', " + q(url) + ", true, 0)", null);
        });
        Button imp = pill("Import this page", Color.parseColor("#FD3753"), Color.parseColor("#1B1B1B"));
        LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 150); ip.setMargins(24, 12, 24, 24);
        browserBox.addView(bar); browserBox.addView(browser, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)); browserBox.addView(imp, ip);
        back.setOnClickListener(v -> { if (browser.canGoBack()) browser.goBack(); else hideBrowser(); });
        close.setOnClickListener(v -> hideBrowser());
        imp.setOnClickListener(v -> {
            final String url = browser.getUrl() == null ? "" : browser.getUrl();
            if (url.toLowerCase().matches(".*\\.pdf(\\?.*)?$")) { hideBrowser(); web.evaluateJavascript("window.__nbBrowsed && window.__nbBrowsed('', " + q(url) + ", true, 0)", null); return; }
            browser.evaluateJavascript("(function(){return document.documentElement.outerHTML})()", val -> {
                String html = decode(val); String id = "b" + System.nanoTime();
                byte[] data = html.getBytes(StandardCharsets.UTF_8); synchronized (fetched) { fetched.put(id, data); }
                hideBrowser();
                web.evaluateJavascript("window.__nbBrowsed && window.__nbBrowsed(" + q(id) + ", " + q(url) + ", false, " + data.length + ")", null);
            });
        });
        browserBox.setVisibility(View.GONE);
        root.addView(browserBox, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void showBrowser(String url) {
        if (browserBox == null) buildBrowser();
        browserBox.setVisibility(View.VISIBLE);
        if (url != null && !url.isEmpty()) browser.loadUrl(url); else if (browser.getUrl() == null) browser.loadUrl("https://www.google.com/");
    }

    private void hideBrowser() { if (browserBox != null) browserBox.setVisibility(View.GONE); }

    private static String decode(String jsValue) {
        try { Object o = new JSONTokener(jsValue).nextValue(); return o instanceof String ? (String) o : ""; } catch (Exception e) { return ""; }
    }

    /* ------------------------------------------------------------ background browser: open a page invisibly, let its scripts
       run and its pictures load (scrolled to the end), then hand the finished page to the importer */
    private void renderHidden(final String id, final String url) {
        final WebView h = new WebView(this);
        WebSettings hs = h.getSettings(); hs.setJavaScriptEnabled(true); hs.setDomStorageEnabled(true); hs.setLoadsImagesAutomatically(false);
        final boolean[] done = {false};
        final Runnable finish = () -> {
            if (done[0]) return; done[0] = true;
            h.evaluateJavascript("(function(){return document.documentElement.outerHTML})()", val -> {
                byte[] data = decode(val).getBytes(StandardCharsets.UTF_8);
                synchronized (fetched) { fetched.put(id, data); }
                String fin = h.getUrl() == null ? url : h.getUrl();
                web.evaluateJavascript("window.__nbRenderDone(" + q(id) + ", " + (data.length > 0) + ", " + q(fin) + ", " + data.length + ")", null);
                root.removeView(h); h.destroy();
            });
        };
        h.setWebViewClient(new WebViewClient() {
            boolean scheduled = false;
            @Override public void onPageFinished(WebView v, String u) {
                if (scheduled) return; scheduled = true;
                ui.postDelayed(() -> v.evaluateJavascript("window.scrollTo(0, document.body ? document.body.scrollHeight : 0)", null), 1800);
                ui.postDelayed(finish, 4200);
            }
        });
        root.addView(h, 0, new FrameLayout.LayoutParams(360, 640));   /* under the studio, never seen */
        h.setVisibility(View.INVISIBLE);
        h.loadUrl(url);
        ui.postDelayed(finish, 25000);   /* a page that never finishes loading */
    }

    @Override
    public void onBackPressed() {
        if (browserBox != null && browserBox.getVisibility() == View.VISIBLE) { if (browser.canGoBack()) browser.goBack(); else hideBrowser(); return; }
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    /** Web access for the brochure importer (web/importer.js): the app fetches any address, so builder sites and the
     *  search page can be read (a web page cannot do this). Result bytes are kept until JS has read them in chunks. */
    private void fetchUrl(String id, String method, String address, String body, String type) {
        int status = -1; String ctype = ""; String finalUrl = address; byte[] data = new byte[0];
        try {
            URL url = new URL(address);
            HttpURLConnection c = null;
            for (int hop = 0; hop < 6; hop++) {
                c = (HttpURLConnection) url.openConnection();
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(20000); c.setReadTimeout(45000);
                c.setRequestProperty("User-Agent", isMap(url.getHost()) ? MAP_UA : UA);
                c.setRequestProperty("Accept", "text/html,application/pdf,*/*");
                String ck = CookieManager.getInstance().getCookie(url.toString());   /* sign-ins / forms done in the built-in browser */
                if (ck != null && !isMap(url.getHost())) c.setRequestProperty("Cookie", ck);
                if ("POST".equals(method)) {
                    c.setRequestMethod("POST"); c.setDoOutput(true);
                    c.setRequestProperty("Content-Type", type == null || type.isEmpty() ? "application/x-www-form-urlencoded" : type);
                    try (OutputStream o = c.getOutputStream()) { o.write(body.getBytes(StandardCharsets.UTF_8)); }
                }
                int code = c.getResponseCode();
                if (code >= 300 && code < 400 && c.getHeaderField("Location") != null) {
                    url = new URL(url, c.getHeaderField("Location")); method = "GET"; c.disconnect(); continue;
                }
                break;
            }
            status = c.getResponseCode(); ctype = c.getContentType() == null ? "" : c.getContentType(); finalUrl = url.toString();
            InputStream in = status >= 400 ? c.getErrorStream() : c.getInputStream();
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            if (in != null) {
                byte[] b = new byte[65536]; int n;
                while ((n = in.read(b)) > 0) { buf.write(b, 0, n); if (buf.size() > MAX_BYTES) throw new Exception("larger than 80 MB"); }
                in.close();
            }
            data = buf.toByteArray(); c.disconnect();
        } catch (Exception e) {
            status = -1; ctype = e.getMessage() == null ? e.toString() : e.getMessage();
        }
        synchronized (fetched) { fetched.put(id, data); }
        final String js = "window.__nbHttpDone(" + q(id) + "," + status + "," + q(ctype) + "," + data.length + "," + q(finalUrl) + ")";
        runOnUiThread(() -> web.evaluateJavascript(js, null));
    }

    /* OpenStreetMap services ask apps to name themselves */
    private static final String MAP_UA = "NoBrokerBrochure/1.0 (Android app; society brochure connectivity)";
    private static boolean isMap(String host) { return host != null && (host.endsWith("openstreetmap.org") || host.contains("overpass") || host.endsWith("project-osrm.org")); }

    private static String q(String s) {
        StringBuilder o = new StringBuilder("\"");
        for (char ch : (s == null ? "" : s).toCharArray()) {
            if (ch == '"' || ch == '\\') o.append('\\').append(ch);
            else if (ch < 32 || ch == 0x2028 || ch == 0x2029) o.append(String.format("\\u%04x", (int) ch));
            else o.append(ch);
        }
        return o.append('"').toString();
    }

    /** Saving a file in pieces (a brochure PDF can be tens of MB): begin -> append (base64) ... -> finish. */
    private class Bridge {
        @JavascriptInterface
        public void http(final String id, final String method, final String url, final String body, final String type) {
            new Thread(() -> fetchUrl(id, method, url, body, type)).start();
        }

        @JavascriptInterface
        public void browse(final String url) { runOnUiThread(() -> showBrowser(url)); }

        @JavascriptInterface
        public void render(final String id, final String url) { runOnUiThread(() -> renderHidden(id, url)); }

        @JavascriptInterface
        public String chunk(String id, int offset, int length) {
            byte[] d; synchronized (fetched) { d = fetched.get(id); }
            if (d == null || offset >= d.length) return "";
            return Base64.encodeToString(d, offset, Math.min(length, d.length - offset), Base64.NO_WRAP);
        }

        @JavascriptInterface
        public void drop(String id) { synchronized (fetched) { fetched.remove(id); } }

        @JavascriptInterface
        public String begin(String name, String mime) {
            String id = Long.toHexString(System.nanoTime());
            try {
                String safe = name.replaceAll("[\\\\/:*?\"<>|]", "_");
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues cv = new ContentValues();
                    cv.put(MediaStore.Downloads.DISPLAY_NAME, safe);
                    cv.put(MediaStore.Downloads.MIME_TYPE, mime);
                    cv.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
                    Uri uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                    saving.put(id, getContentResolver().openOutputStream(uri));
                    savingUri.put(id, uri);
                } else {
                    File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
                    dir.mkdirs();
                    File f = new File(dir, safe);
                    saving.put(id, new FileOutputStream(f));
                    savingUri.put(id, Uri.fromFile(f));
                }
                savingName.put(id, safe);
                return id;
            } catch (Exception e) {
                return "";
            }
        }

        @JavascriptInterface
        public boolean append(String id, String base64) {
            try { saving.get(id).write(Base64.decode(base64, Base64.DEFAULT)); return true; }
            catch (Exception e) { return false; }
        }

        @JavascriptInterface
        public boolean finish(String id) {
            try {
                saving.remove(id).close();
                final String name = savingName.remove(id);
                savingUri.remove(id);
                runOnUiThread(() -> Toast.makeText(MainActivity.this, "Saved to Downloads: " + name, Toast.LENGTH_LONG).show());
                return true;
            } catch (Exception e) {
                return false;
            }
        }
    }
}
