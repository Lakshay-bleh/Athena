package in.grabthrow.helper;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Log;
import android.webkit.MimeTypeMap;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** What the laptop sends without a hand: files lie in Downloads/Athena, a link opens, words can be pasted. Only the laptop that holds the key of {@link Door} gets here. */
final class Arrived {
    private static final int NOTE = 7100;
    private static final long KEEP = 3 * 86_400_000L;   // how long something half stays, in case the rest still comes

    /** On a thread of its own; closes the line. */
    static void serve(Context all, Wire w, JSONObject asks) {
        Context c = all.getApplicationContext();
        String id = asks.optString("id");
        PowerManager.WakeLock awake = c.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "athena:post");
        awake.acquire(30 * 60_000);
        try (w) {
            w.patience(30_000);
            try {
                if (!id.matches("[0-9a-f]{32}")) throw new Post.No("The phone didn't understand this.");
                w.send("{\"t\":\"wait\"}");
                if (!had(c, id)) {   // else its answer got lost
                    if (asks.has("link")) link(c, asks.optString("link"));
                    else if (asks.has("text")) words(c, asks.optString("text"));
                    else files(c, w, id, asks);
                    if (!asks.optBoolean("trial")) keep(c, id);
                }
                w.send("{\"t\":\"kept\"}");
            } catch (Post.No e) {
                w.send(new JSONObject().put("t", "no").put("why", e.getMessage()).toString());
            } catch (Exception e) {
                String why = Post.why(e);
                if (why == null) throw e;
                Log.w(Catch.TAG, "post", e);
                w.send(new JSONObject().put("t", "no").put("why", why).toString());
            }
        } catch (Exception e) {
            Log.i(Catch.TAG, "post " + e.getClass().getSimpleName());   // the laptop goes on when the Wi-Fi is back
        } finally {
            awake.release();
        }
    }

    private static synchronized boolean had(Context c, String id) { return notes(c).getString("had", "").contains(id); }
    private static synchronized void keep(Context c, String id) {
        String had = notes(c).getString("had", "") + id;
        notes(c).edit().putString("had", had.substring(Math.max(0, had.length() - 3200))).commit();   // the last hundred
    }
    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("post", Context.MODE_PRIVATE); }

    /** The laptop checks the way back: a few bytes go there, and it says how that went. */
    static void trial(Context c, Wire w) {
        try (w) {
            byte[] b = "Athena looks whether files arrive.".getBytes(StandardCharsets.UTF_8);
            String wrong = Post.go(() -> Door.open(c, 15_000), new JSONObject().put("trial", true), "", List.of(new Post.One("Athena test.txt", "", b.length, () -> new ByteArrayInputStream(b))), s -> { }, () -> false, 6_000);
            w.send(new JSONObject().put("t", "trial").put("why", wrong == null ? "" : wrong).toString());
        } catch (Exception e) { Log.i(Catch.TAG, "trial " + e.getClass().getSimpleName()); }
    }

    private static void link(Context c, String url) throws Post.No {
        if (!Post.link(url)) throw new Post.No("The phone opens only web addresses.");
        Context from = Grabber.on != null ? Grabber.on : c;
        boolean locked = c.getSystemService(android.app.KeyguardManager.class).isKeyguardLocked();
        try {
            if (!locked && (Grabber.on != null || Settings.canDrawOverlays(c))) { Links.open(from, url); return; }
        } catch (RuntimeException e) { Log.w(Catch.TAG, "link " + e.getClass().getSimpleName()); }
        if (!note(c, NOTE + 1, "A link from your laptop", url, new Intent(Intent.ACTION_VIEW, Uri.parse(url)))) throw new Post.No(locked ? "Unlock the phone first." : "The phone may not open it by itself. Switch on “Float on top” in Athena there.");
    }

    private static void words(Context c, String text) throws Post.No {
        if (text.isBlank()) throw new Post.No("There was nothing in it.");
        if (text.length() > Post.WORDS) throw new Post.No("That is too much text. Send it as a file.");
        new Handler(Looper.getMainLooper()).post(() -> c.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Thrown", text)));
        Start.say(c, "Copied on your laptop. Paste it here.");
    }

    private static void files(Context c, Wire w, String id, JSONObject asks) throws Exception {
        List<Post.Coming> files = Post.listed(asks);
        old(c);
        Downloads room = new Downloads(c, id, files, asks.optString("folder"));
        long began = SystemClock.uptimeMillis();
        long[] last = {0};
        String name = files.size() == 1 ? files.get(0).name() : files.size() + " files";
        try {
            Post.take(w, id, files, room, share -> {
                long t = SystemClock.uptimeMillis();
                if (t - began < 1500 || t - last[0] < 700) return;
                last[0] = t;
                going(c, NOTE, "From your laptop", name, share, null);
            });
        } catch (Exception e) {
            gone(c, NOTE);
            if (Post.why(e) != null) room.clear();   // it would stumble again over the same half
            throw e;
        }
        gone(c, NOTE);
        if (asks.optBoolean("trial")) { room.clear(); return; }
        try { arrived(c, id, files, name, room); } catch (RuntimeException e) { Log.w(Catch.TAG, "told", e); }   // the files are here all the same
    }

    private static void arrived(Context c, String id, List<Post.Coming> files, String name, Downloads room) {
        Uri first = room.uris.get(0);
        try { Recent.received(c, new JSONObject().put("send", "files").put("label", name), room.uris, false); } catch (JSONException e) { /* cannot be */ }
        String type = c.getContentResolver().getType(first);
        boolean app = "application/vnd.android.package-archive".equals(type);   // an app is installed by its person, not by a tap here
        Intent open = files.size() > 1 || app || type == null ? new Intent(android.app.DownloadManager.ACTION_VIEW_DOWNLOADS) : new Intent(Intent.ACTION_VIEW).setDataAndType(first, type).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        if (!note(c, NOTE + 2 + Math.floorMod(id.hashCode(), 500), name, files.size() == 1 ? "Is here from your laptop" : "Are here from your laptop", open)) Start.say(c, name + (files.size() == 1 ? " is" : " are") + " in Downloads/Athena");
    }

    // what it says

    static boolean may(Context c) { return c.getSystemService(NotificationManager.class).areNotificationsEnabled(); }

    /** False when this phone shows no notifications of Athena's. */
    static boolean note(Context c, int n, String title, String text, Intent tap) {
        if (!may(c)) return false;
        NotificationManager m = c.getSystemService(NotificationManager.class);
        m.createNotificationChannel(new NotificationChannel("arrived", "From and to your laptop", NotificationManager.IMPORTANCE_DEFAULT));
        Notification.Builder b = new Notification.Builder(c, "arrived").setSmallIcon(R.drawable.throwing).setContentTitle(title).setContentText(text).setAutoCancel(true);
        if (tap != null) b.setContentIntent(PendingIntent.getActivity(c, n, tap.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        m.notify(n, b.build());
        return true;
    }

    static Notification progress(Context c, String title, String name, double share, PendingIntent stop) {
        c.getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("going", "Files on their way", NotificationManager.IMPORTANCE_LOW));
        Notification.Builder b = new Notification.Builder(c, "going").setSmallIcon(R.drawable.throwing).setContentTitle(title).setContentText(name).setProgress(1000, (int) (share * 1000), share <= 0).setOngoing(true).setOnlyAlertOnce(true).setShowWhen(false);
        if (stop != null) b.addAction(new Notification.Action.Builder(null, "Stop", stop).build());
        return b.build();
    }

    static void going(Context c, int n, String title, String name, double share, PendingIntent stop) { if (may(c)) c.getSystemService(NotificationManager.class).notify(n, progress(c, title, name, share, stop)); }
    static void gone(Context c, int n) { c.getSystemService(NotificationManager.class).cancel(n); }

    // where they lie

    private static File box(Context c) {
        File d = new File(c.getFilesDir(), "coming");
        d.mkdirs();
        return d;
    }

    /** What never became whole goes after three days. */
    private static void old(Context c) {
        File[] all = box(c).listFiles();
        if (all != null) for (File f : all) if (System.currentTimeMillis() - f.lastModified() > KEEP) try {
            JSONArray uris = new JSONObject(new String(java.nio.file.Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8)).getJSONArray("uris");
            for (int i = 0; i < uris.length(); i++) drop(c, Uri.parse(uris.getString(i)));
            f.delete();
        } catch (IOException | JSONException e) { f.delete(); }
    }

    /** Only a file that Athena made and that isn't whole yet. */
    private static void drop(Context c, Uri u) {
        try { c.getContentResolver().delete(u, null, null); } catch (RuntimeException e) { Log.w(Catch.TAG, "half", e); }
    }

    /** Android's own list of downloads. A file is marked as pending there until all are whole: other apps don't see it, and Android gives a new name when one is taken. */
    private static final class Downloads implements Post.Room {
        private final Context c;
        private final File plan;
        private final List<Post.Coming> files;
        private final JSONArray ok;
        final List<Uri> uris = new ArrayList<>();

        Downloads(Context c, String id, List<Post.Coming> files, String folder) throws IOException, JSONException, Post.No {
            this.c = c;
            this.files = files;
            plan = new File(box(c), id + ".json");
            JSONArray names = new JSONArray();
            for (Post.Coming f : files) names.put(f.in() + "/" + f.name() + "/" + f.size());
            if (plan.exists()) {
                JSONObject was = new JSONObject(new String(java.nio.file.Files.readAllBytes(plan.toPath()), StandardCharsets.UTF_8));
                if (!was.getJSONArray("names").toString().equals(names.toString())) throw new Post.No("These are not the files that began to come. Send them again.");
                ok = was.getJSONArray("ok");
                for (int i = 0; i < files.size(); i++) uris.add(Uri.parse(was.getJSONArray("uris").getString(i)));
                return;
            }
            boolean one = files.size() == 1 && folder.isEmpty() && files.get(0).in().isEmpty();
            String label = folder.isEmpty() ? files.size() + " files " + new java.text.SimpleDateFormat("d MMM HH.mm", Locale.ENGLISH).format(new Date()) : Post.name(folder), place = one ? "" : "/" + Several.room(label);
            ok = new JSONArray();
            try {
                for (Post.Coming f : files) {
                    uris.add(make(f.name(), place + (f.in().isEmpty() ? "" : "/" + f.in())));
                    ok.put(false);
                }
                write(names);
            } catch (RuntimeException | IOException e) {
                for (Uri u : uris) drop(c, u);
                throw e;
            }
        }

        private void write(JSONArray names) throws IOException, JSONException {
            JSONArray l = new JSONArray();
            for (Uri u : uris) l.put(u.toString());
            android.util.AtomicFile f = new android.util.AtomicFile(plan);
            FileOutputStream out = f.startWrite();
            try { out.write(new JSONObject().put("names", names).put("uris", l).put("ok", ok).toString().getBytes(StandardCharsets.UTF_8)); f.finishWrite(out); } catch (IOException e) { f.failWrite(out); throw e; }
        }

        private Uri make(String name, String in) throws IOException {
            String ext = name.contains(".") ? name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT) : "", type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
            ContentValues v = new ContentValues();
            v.put(MediaStore.Downloads.DISPLAY_NAME, name);
            v.put(MediaStore.Downloads.MIME_TYPE, type == null ? "application/octet-stream" : type);
            v.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Athena" + in);
            v.put(MediaStore.Downloads.IS_PENDING, 1);
            Uri u = c.getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (u == null) throw new IOException("no place");
            return u;
        }

        /** Android makes the file itself only when something is written. Until then it can't be found. */
        @Override public long have(int n) throws IOException {
            try (ParcelFileDescriptor f = c.getContentResolver().openFileDescriptor(uris.get(n), "r")) { return f == null ? 0 : Math.max(0, f.getStatSize()); } catch (FileNotFoundException e) { return 0; }
        }
        @Override public boolean ready(int n) { return ok.optBoolean(n); }
        @Override public InputStream read(int n) throws IOException { return c.getContentResolver().openInputStream(uris.get(n)); }
        @Override public OutputStream write(int n, boolean anew) throws IOException { return new BufferedOutputStream(c.getContentResolver().openOutputStream(uris.get(n), anew ? "wt" : "wa"), 1 << 16); }
        @Override public void ready(int n, boolean yes) throws IOException {
            if (!yes) { write(n, true).close(); return; }
            try (ParcelFileDescriptor f = c.getContentResolver().openFileDescriptor(uris.get(n), "rw")) { if (f != null) f.getFileDescriptor().sync(); }
            if (have(n) != files.get(n).size()) throw new IOException("short");
            try {
                ok.put(n, true);
                JSONArray names = new JSONArray();
                for (Post.Coming f : files) names.put(f.in() + "/" + f.name() + "/" + f.size());
                write(names);
            } catch (JSONException e) { throw new IOException(e); }
        }
        @Override public void settle() {
            ContentValues v = new ContentValues();
            v.put(MediaStore.Downloads.IS_PENDING, 0);
            for (Uri u : uris) c.getContentResolver().update(u, v, null, null);
            plan.delete();
        }
        @Override public long free() { return new StatFs(Environment.getExternalStorageDirectory().getPath()).getAvailableBytes(); }
        @Override public void clear() {
            for (Uri u : uris) drop(c, u);
            plan.delete();
        }
    }
}
