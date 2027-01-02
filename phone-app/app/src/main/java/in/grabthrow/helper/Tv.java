package in.grabthrow.helper;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.*;
import android.graphics.pdf.PdfRenderer;
import android.net.Uri;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.io.File;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONObject;

/** Athena on a TV: a screen that waits and shows what is thrown at it. A phone is paired with the code on it, and nobody else is heard.
 * It listens only while it is open. No camera, no accessibility service, and a remote is enough for everything. */
public class Tv extends Activity {
    static volatile Tv open;

    private Invite mine;
    private FrameLayout all;
    private boolean pairing;
    private volatile boolean taking;
    private int turn;

    // who may throw here

    /** Good for one phone, and only while the code is on the screen. */
    synchronized byte[] secret() { return pairing && mine != null ? mine.secret : null; }

    /** A phone has scanned the code. */
    void met(Wire w, JSONObject asks, String host) throws Exception {
        String id = asks.optString("pair");
        int port = asks.optInt("line");
        Friends.One f = new Friends.One();
        synchronized (this) {
            if (!pairing || !Invite.id(id) || id.equals(mine.id) || !Invite.port(port) || !Invite.address(host)) return;
            f.key = Friends.hex(mine.lasting(id));
            mine.secret = Friends.fresh(32);   // this code is used up
        }
        w.send("{\"t\":\"paired\",\"tv\":true}");
        f.id = id;
        f.name = Invite.name(asks.optString("name"));
        f.host = host;
        f.port = port;
        f.free = true;   // whoever read the code from this screen may throw to it
        Friends.keep(getApplicationContext(), f);
        Near.show(getApplicationContext());
        runOnUiThread(() -> { pairing = false; if (!isFinishing()) home(f.name + " can throw here now"); });
    }

    /** A paired phone rings. */
    void called(Friends.One f, Wire w, JSONObject asks, String host) throws Exception {
        int port = asks.optInt("port");
        String key = asks.optString("key");
        Friends.met(this, f, host, asks.optInt("line"));
        if (!Invite.port(port) || !key.matches("[\\w=-]{43,44}")) return;
        if (!asks.optString("call").equals("give")) { w.send("{\"t\":\"covered\"}"); return; }   // a hand can't let go here
        synchronized (this) {
            if (taking) { w.send("{\"t\":\"busy\"}"); return; }
            taking = true;
        }
        w.send("{\"t\":\"heard\"}");
        w.send("{\"t\":\"up\"}");
        new Thread(() -> {
            File dir = new File(getCacheDir(), "tv/" + System.currentTimeMillis());
            try (Wire in = Wire.reach(Base64.getUrlDecoder().decode(key), host, port, () -> open != this)) {
                in.patience(30_000);
                if (!dir.mkdirs()) throw new java.io.IOException("no folder");
                Arrival.take(in, dir, (item, files) -> shown(item, files));
            } catch (Exception e) { Log.i(Catch.TAG, "tv " + e.getClass().getSimpleName()); }
            taking = false;
        }, "tv").start();
    }

    // the waiting screen

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        all = new FrameLayout(this);
        all.setBackgroundColor(getColor(R.color.paper));
        setContentView(all);
    }

    @Override protected void onStart() {
        super.onStart();
        Line.start(getApplicationContext());
        mine = new Invite();
        mine.secret = Friends.fresh(32);
        mine.id = Friends.me(this);
        mine.name = Friends.name(this);
        mine.port = Line.port();
        mine.hosts.addAll(Friends.addresses());
        open = this;
        if (turn == 0) home("");
    }

    @Override protected void onStop() {
        super.onStop();
        if (open == this) open = null;
        if (Grabber.on == null) Line.stop();
        turn = 0;   // it begins with the waiting screen again
        clear();
        old(null);
    }

    private void home(String news) {
        clear();
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        List<Friends.One> phones = Friends.all(this);
        boolean lost = mine.hosts.isEmpty() || mine.port == 0;
        synchronized (this) { pairing = !lost && (pairing || phones.isEmpty()); }
        LinearLayout row = new LinearLayout(this), left = new LinearLayout(this);
        row.setGravity(Gravity.CENTER);
        row.setPadding(dp(48), dp(27), dp(48), dp(27));   // some TVs cut off the edge
        left.setOrientation(LinearLayout.VERTICAL);
        left.setGravity(Gravity.CENTER_VERTICAL);
        ImageView side = new ImageView(this);
        side.setAdjustViewBounds(true);
        left.addView(words(news.isEmpty() ? pairing ? "Throw to this TV" : "Ready to catch" : news, 38));
        left.addView(words(lost ? "Join the same Wi-Fi as your phone, then open Athena here again." : pairing ? "In Athena on your phone, tap Connect a device, then Scan a code, and point it at the code." : "Open something on your phone, press both volume buttons and choose this TV. A video, a picture, a PDF or a web page.", 21));
        if (pairing) side.setImageBitmap(Pairing.drawn(mine.text())); else side.setImageResource(R.drawable.athena);
        side.setContentDescription(pairing ? "Code for the phone" : "Athena");
        View first = null;
        if (!lost && !phones.isEmpty()) first = button(left, pairing ? "Hide the code" : "Pair another phone", () -> { synchronized (this) { pairing = !pairing; } home(""); });
        if (!pairing) for (Friends.One f : phones) button(left, "Forget " + f.name, () -> { Friends.forget(this, f); home(""); });
        ScrollView many = new ScrollView(this);
        many.setFillViewport(true);
        many.addView(left);
        row.addView(many, new LinearLayout.LayoutParams(0, -1, 1));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(300), dp(300));
        p.leftMargin = dp(40);
        row.addView(side, p);
        all.addView(row, new FrameLayout.LayoutParams(-1, -1));
        if (first != null) first.requestFocus();
        turn++;
    }

    private View button(LinearLayout to, String text, Runnable go) {
        TextView t = words(text, 22);
        t.setPadding(dp(20), dp(12), dp(20), dp(14));
        t.setFocusable(true);
        t.setClickable(true);
        t.setBackground(new Ink(this, Ink.Is.PANEL, R.color.card));
        t.setOnFocusChangeListener((v, on) -> v.setBackground(new Ink(this, Ink.Is.PANEL, on ? R.color.butter : R.color.card)));   // where the remote is
        t.setOnClickListener(v -> go.run());
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
        p.topMargin = dp(14);
        to.addView(t, p);
        return t;
    }

    private TextView words(String s, int size) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(getColor(R.color.ink));
        t.setTypeface(getResources().getFont(R.font.patrick_hand));
        t.setPadding(0, dp(4), 0, dp(4));
        return t;
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    // what was thrown

    private List<File> files = List.of();
    private int at;
    private PdfRenderer pdf;
    private ParcelFileDescriptor paper;
    private boolean wide;
    private ScrollView leaf;
    private ImageView picture;
    private WebView web;
    private VideoView film;

    /** From the line's own thread. Null when it is on the screen, else why it isn't. */
    private String shown(JSONObject item, List<File> came) throws Exception {
        FutureTask<String> f = new FutureTask<>(() -> open != this ? "Athena isn't open on the TV any more." : show(item, came));
        runOnUiThread(f);
        try { return f.get(15, TimeUnit.SECONDS); }
        catch (ExecutionException e) { Log.w(Catch.TAG, "tv", e.getCause()); runOnUiThread(() -> home("")); return "The TV could not show it."; }
    }

    private String show(JSONObject item, List<File> came) throws Exception {
        String send = item.optString("send"), url = Arrival.address(item);
        if (send.equals("app")) {
            Intent i = getPackageManager().getLeanbackLaunchIntentForPackage(item.optString("app"));
            if (i == null) return "This TV doesn't have this app.";
            startActivity(i);
            return null;
        }
        String kind = came.isEmpty() ? "" : Arrival.kind(came.get(0).getName());
        if (send.equals("files") && kind.isEmpty()) return "A TV can't show this kind of file.";
        clear();
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        turn++;
        if (url != null) { if (!inApp(url)) browse(url); return null; }
        if (send.equals("text")) { read(item.optString("text")); return null; }
        files = came;
        at = 0;
        switch (kind) {
            case "pdf" -> {
                paper = ParcelFileDescriptor.open(came.get(0), ParcelFileDescriptor.MODE_READ_ONLY);
                pdf = new PdfRenderer(paper);   // one with a password can't be opened, and says so on the phone
                at = Math.max(0, Math.min(pdf.getPageCount(), item.optInt("page", 1)) - 1);
                sheet();
            }
            case "picture" -> {
                files = new ArrayList<>(came);
                files.removeIf(x -> !Arrival.kind(x.getName()).equals("picture"));
                sheet();
            }
            case "text" -> read(new String(java.nio.file.Files.readAllBytes(came.get(0).toPath()), "UTF-8"));
            default -> play(came.get(0), item.optInt("at"));
        }
        old(came.get(0).getParentFile());
        return null;
    }

    /** A video opens in the TV's own app for it, when there is one. */
    private boolean inApp(String url) {
        Uri u = Uri.parse(url);
        List<Intent> ways = new ArrayList<>();
        if (Links.matches("youtube.com", u) || Links.matches("youtu.be", u)) ways.add(new Intent(Intent.ACTION_VIEW, u).setPackage("com.google.android.youtube.tv"));
        if (Build.VERSION.SDK_INT >= 30) ways.add(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE).addFlags(Intent.FLAG_ACTIVITY_REQUIRE_NON_BROWSER | Intent.FLAG_ACTIVITY_NEW_TASK));
        for (Intent i : ways) try { startActivity(i); return true; } catch (ActivityNotFoundException | SecurityException e) { /* the next way */ }
        return false;
    }

    /** Most TVs have no browser, so the page is shown here. The arrows go from link to link. */
    @android.annotation.SuppressLint("SetJavaScriptEnabled")
    private void browse(String url) {
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !"https".equals(r.getUrl().getScheme()); }   // no page opens another app
        });
        web.setWebChromeClient(new WebChromeClient() {
            private View big;
            @Override public void onShowCustomView(View v, CustomViewCallback c) { big = v; all.addView(v, new FrameLayout.LayoutParams(-1, -1)); }
            @Override public void onHideCustomView() { if (big != null) all.removeView(big); big = null; }
        });
        all.addView(web, new FrameLayout.LayoutParams(-1, -1));
        web.requestFocus();
        web.loadUrl(url.replaceFirst("(?i)^http:", "https:"));   // Android lets no page through that anybody on the way could change
    }

    private void read(String text) {
        ScrollView s = new ScrollView(this);
        TextView t = words(text.length() > 200_000 ? text.substring(0, 200_000) : text, 24);
        t.setPadding(dp(64), dp(40), dp(64), dp(40));
        s.addView(t);
        s.setFocusable(true);
        all.addView(s, new FrameLayout.LayoutParams(-1, -1));
        s.requestFocus();
    }

    private void play(File f, int from) {
        film = new VideoView(this);
        all.setBackgroundColor(Color.BLACK);
        all.addView(film, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        MediaController c = new MediaController(this);
        c.setAnchorView(film);
        film.setMediaController(c);
        film.setOnPreparedListener(m -> { if (from > 0) film.seekTo(from * 1000); film.start(); });
        film.setOnErrorListener((m, x, y) -> { home("This TV can't play it"); return true; });
        film.setVideoPath(f.getPath());
        film.requestFocus();
    }

    /** A page of the PDF, or one of the pictures. */
    private void sheet() throws Exception {
        if (leaf == null) {
            all.setBackgroundColor(pdf == null ? Color.BLACK : 0xFFE9E5DB);
            leaf = new ScrollView(this);
            leaf.setFillViewport(true);
            leaf.setFocusable(true);
            picture = new ImageView(this);
            picture.setScaleType(ImageView.ScaleType.FIT_CENTER);
            leaf.addView(picture, new FrameLayout.LayoutParams(-1, -2));
            all.addView(leaf, new FrameLayout.LayoutParams(-1, -1));
            leaf.requestFocus();
        }
        int w = getResources().getDisplayMetrics().widthPixels, h = getResources().getDisplayMetrics().heightPixels;
        Bitmap b;
        if (pdf != null) try (PdfRenderer.Page p = pdf.openPage(at)) {
            float k = wide ? w / (float) p.getWidth() : Math.min(w / (float) p.getWidth(), h / (float) p.getHeight());
            b = Bitmap.createBitmap(Math.max(1, Math.round(p.getWidth() * k)), Math.max(1, Math.min(4 * h, Math.round(p.getHeight() * k))), Bitmap.Config.ARGB_8888);
            b.eraseColor(Color.WHITE);
            p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
        }
        else b = ImageDecoder.decodeBitmap(ImageDecoder.createSource(files.get(at)), (d, i, s) -> {
            float k = Math.min(1, Math.min(w / (float) i.getSize().getWidth(), h / (float) i.getSize().getHeight()));
            d.setTargetSize(Math.max(1, Math.round(i.getSize().getWidth() * k)), Math.max(1, Math.round(i.getSize().getHeight() * k)));
        });
        picture.setImageBitmap(b);
        picture.setContentDescription((pdf == null ? "Picture " : "Page ") + (at + 1) + " of " + count());
        leaf.scrollTo(0, 0);
    }

    private int count() { return pdf != null ? pdf.getPageCount() : files.size(); }

    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        int k = e.getKeyCode();
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN, showing = leaf != null || web != null || film != null || all.getChildCount() > 0 && all.getChildAt(0) instanceof ScrollView;
        if (k == KeyEvent.KEYCODE_BACK && showing) {
            if (down) return true;
            if (web != null && web.canGoBack()) web.goBack(); else home("");
            return true;
        }
        if (leaf != null) {
            int step = step(k), to = Math.max(0, Math.min(count() - 1, at + step));
            boolean up = k == KeyEvent.KEYCODE_DPAD_UP, low = k == KeyEvent.KEYCODE_DPAD_DOWN, ok = k == KeyEvent.KEYCODE_DPAD_CENTER || k == KeyEvent.KEYCODE_ENTER;
            if (step == 0 && !up && !low && !ok) return super.dispatchKeyEvent(e);
            if (!down) return true;
            try {
                if (step != 0 && to != at) { at = to; sheet(); }
                else if (ok && pdf != null) { wide = !wide; sheet(); }   // closer, to read it from the sofa
                else if (up || low) leaf.smoothScrollBy(0, (int) (leaf.getHeight() * (up ? -.7f : .7f)));
            } catch (Exception x) { home("The TV could not show it"); }
            return true;
        }
        return super.dispatchKeyEvent(e);
    }

    static int step(int key) {
        return switch (key) {
            case KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_PAGE_DOWN, KeyEvent.KEYCODE_MEDIA_NEXT, KeyEvent.KEYCODE_CHANNEL_DOWN -> 1;
            case KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_PAGE_UP, KeyEvent.KEYCODE_MEDIA_PREVIOUS, KeyEvent.KEYCODE_CHANNEL_UP -> -1;
            default -> 0;
        };
    }

    private void clear() {
        WebView old = web;
        if (film != null) film.stopPlayback();
        try { if (pdf != null) pdf.close(); if (paper != null) paper.close(); } catch (Exception e) { /* closed */ }
        film = null;
        web = null;
        pdf = null;
        paper = null;
        leaf = null;
        picture = null;
        wide = false;
        files = List.of();
        all.removeAllViews();
        all.setBackgroundColor(getColor(R.color.paper));
        if (old != null) old.destroy();   // only once it is off the screen
    }

    /** A TV has little room, so a thing stays only as long as it is on the screen. but: the folder of what is shown now. */
    private void old(File but) {
        File[] dirs = new File(getCacheDir(), "tv").listFiles();
        if (dirs != null && !taking || but != null && dirs != null) for (File d : dirs) if (!d.equals(but)) {
            File[] in = d.listFiles();
            if (in != null) for (File f : in) f.delete();
            d.delete();
        }
    }
}
