package in.grabthrow.helper;

import android.app.*;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.util.Log;
import java.io.*;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONException;
import org.json.JSONObject;

/** Brings files, links and words to the laptop, also after you left the app. A line at the top shows how far it is and can stop it. */
public class Posting extends Service {
    private static final int GOING = 7000;
    private static final long PATIENCE = 90_000;
    private static final String STOP = "stop";
    private final ExecutorService line = Executors.newSingleThreadExecutor();   // one after the other: they share the same Wi-Fi
    private final Handler ui = new Handler(Looper.getMainLooper());
    private volatile boolean stop;

    /** From a screen of ours, which may read these files as long as it is open; the service goes on reading them after that. */
    static void files(Context c, List<Uri> files) {
        ClipData clip = ClipData.newRawUri(null, files.get(0));
        for (Uri u : files.subList(1, files.size())) clip.addItem(new ClipData.Item(u));
        Intent i = new Intent(c, Posting.class).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(clip);
        begin(c, i);
    }

    static void words(Context c, String text) {
        String t = text.trim();
        try {
            if (t.length() > Post.WORDS) { Start.say(c, "That is too much text. Send it as a file."); return; }
            JSONObject what = Post.link(t) ? new JSONObject().put("link", t) : new JSONObject().put("text", text);
            new Thread(() -> {
                String wrong = Post.go(() -> Door.open(c, 15_000), what, "", List.of(), s -> { }, () -> false, 8_000);
                Start.say(c, wrong != null ? wrong : what.has("link") ? "Open on your laptop" : "Copied. Paste it on your laptop.");
            }, "post").start();
        } catch (JSONException e) { /* cannot be */ }
    }

    private static void begin(Context c, Intent i) {
        if (!Door.known(c)) { Start.say(c, "Scan the code of your laptop first, in Athena."); return; }
        try { c.startForegroundService(i); } catch (RuntimeException e) {
            Log.w(Catch.TAG, "posting", e);
            Start.say(c, "This phone doesn't let Athena read that.");
        }
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int number) {
        if (i != null && STOP.equals(i.getAction())) stop = true;
        show("", 0);   // Android wants to see it at once
        ClipData clip = i == null ? null : i.getClipData();
        if (clip == null) { line.execute(() -> ui.post(() -> stopSelf(number))); return START_NOT_STICKY; }
        List<Uri> files = new ArrayList<>();
        for (int n = 0; n < clip.getItemCount(); n++) files.add(clip.getItemAt(n).getUri());
        line.execute(() -> {
            stop = false;
            String name = "", wrong;
            List<File> copies = new ArrayList<>();
            PowerManager.WakeLock awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "athena:posting");
            awake.acquire(60 * 60_000);
            try {
                List<Post.One> all = new ArrayList<>();
                for (Uri u : files) all.add(one(u, copies));
                name = all.size() == 1 ? all.get(0).name() : all.size() + " files";
                String label = name;
                long[] said = {0};
                wrong = Post.go(() -> Door.open(this, 15_000), new JSONObject(), "", all, share -> {
                    if (SystemClock.uptimeMillis() - said[0] < 500) return;
                    said[0] = SystemClock.uptimeMillis();
                    ui.post(() -> show(label, share));
                }, () -> stop, PATIENCE);
            } catch (IOException | RuntimeException e) {
                Log.w(Catch.TAG, "posting " + e.getClass().getSimpleName());
                wrong = "This phone doesn't let Athena read that file.";
            } finally {
                for (File f : copies) f.delete();
                awake.release();
            }
            if (wrong == null) Start.say(this, (name.isEmpty() ? "It" : name) + (files.size() > 1 ? " are" : " is") + " on your laptop");
            else if (!Arrived.note(this, GOING + 1, name.isEmpty() ? "Not sent" : name + (files.size() > 1 ? " are not on your laptop" : " is not on your laptop"), wrong, null)) Start.say(this, wrong);
            ui.post(() -> stopSelf(number));
        });
        return START_NOT_STICKY;
    }

    private void show(String name, double share) {
        PendingIntent end = PendingIntent.getService(this, 1, new Intent(this, Posting.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
        Notification n = Arrived.progress(this, "To your laptop", name, share, end);
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(GOING, n, android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            else startForeground(GOING, n);
        } catch (RuntimeException e) { Log.w(Catch.TAG, "posting shown", e); }   // it goes on as long as Android lets it
    }

    /** Its name and how long it is. An app that doesn't tell the length, or tells a wrong one, gets its file copied first. */
    private Post.One one(Uri u, List<File> copies) throws IOException {
        if (!ContentResolver.SCHEME_CONTENT.equals(u.getScheme())) throw new IOException("not shared");   // a bare path could name Athena's own files
        String name = null;
        try (Cursor q = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (q != null && q.moveToFirst()) name = q.getString(0);
        } catch (RuntimeException e) { /* it has none */ }
        if (name == null || name.isBlank()) {
            String ext = android.webkit.MimeTypeMap.getSingleton().getExtensionFromMimeType(getContentResolver().getType(u));
            name = "From my phone" + (ext == null ? "" : "." + ext);
        }
        long size = -1;
        try (ParcelFileDescriptor f = getContentResolver().openFileDescriptor(u, "r")) { if (f != null) size = f.getStatSize(); } catch (IOException | RuntimeException e) { /* a stream */ }
        if (size >= 0) return new Post.One(name, "", size, () -> open(u));
        File copy = File.createTempFile("post", null, getCacheDir());
        copies.add(copy);
        try (InputStream in = open(u); OutputStream out = new FileOutputStream(copy)) {
            byte[] b = new byte[1 << 16];
            for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
        }
        return new Post.One(name, "", copy.length(), () -> new FileInputStream(copy));
    }

    private InputStream open(Uri u) throws IOException {
        InputStream in = getContentResolver().openInputStream(u);
        if (in == null) throw new FileNotFoundException();
        return in;
    }

    /** Android ends such work after six hours in a day. */
    @Override public void onTimeout(int number, int type) {
        stop = true;
        stopSelf();
    }

    @Override public void onDestroy() {
        stop = true;
        line.shutdown();
        super.onDestroy();
    }
}
