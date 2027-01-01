package in.grabthrow.helper;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.HashSet;
import java.util.Set;
import org.json.JSONException;
import org.json.JSONObject;

/** A newer Athena for this phone. The laptop says with a throw that it has one, and hands it over on its own line when you tap. Android asks before anything is installed. */
final class Newer {
    private Newer() { }

    private static final long MOST = 400_000_000;
    private static Runnable watcher;
    /** What the card says: how far it is, or what went wrong. Null at first. */
    static volatile String says;
    private static volatile boolean busy;
    private static volatile File here;

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("newer", Context.MODE_PRIVATE); }

    static void learn(Context c, JSONObject hello) {
        JSONObject a = hello.optJSONObject("app");
        if (a == null || a.optInt("code") < 1 || !a.optString("name").matches("[\\w.]{1,20}")) notes(c).edit().clear().apply();
        else notes(c).edit().putInt("code", a.optInt("code")).putString("name", a.optString("name")).apply();
    }

    /** Its version, or null when this phone has it already. */
    static String name(Context c) { return notes(c).getInt("code", 0) > BuildConfig.VERSION_CODE ? notes(c).getString("name", "") : null; }

    /** draw: something has changed. Null when nobody looks any more. */
    static void watch(Runnable draw) { watcher = draw; }

    private static void tell(String s) {
        says = s;
        new Handler(Looper.getMainLooper()).post(() -> { if (watcher != null) watcher.run(); });
    }

    /** Fetches it, and opens it with the first tap if you are still there, else with the next. */
    static void tap(Activity a) {
        if (busy) return;
        if (here != null && here.exists()) { open(a, here); return; }
        busy = true;
        Context c = a.getApplicationContext();
        tell("Fetching it from your laptop…");
        new Thread(() -> {
            File f = new File(c.getCacheDir(), "share/Athena.apk");
            String wrong = bring(c, f);
            if (wrong == null) here = f; else f.delete();
            busy = false;
            tell(wrong == null ? "It is here. Tap to install it." : wrong);
            if (wrong == null) new Handler(Looper.getMainLooper()).post(() -> { if (watcher != null && !a.isDestroyed()) open(a, f); });
        }, "newer").start();
    }

    /** Null when the whole file is here and is ours, else what a person should know. */
    private static String bring(Context c, File f) {
        f.getParentFile().mkdirs();
        String[] no = {null};
        long[] size = {0, 0};   // what it said, what came
        boolean whole = false;
        try (FileOutputStream out = new FileOutputStream(f)) {
            int[] last = {-1};
            whole = Door.fetch(c, new JSONObject().put("t", "app"), null, (s, part) -> {
                if (part != null) {
                    size[1] += part.length - 1;
                    if (part[0] != Wire.DATA || size[1] > size[0]) throw new IOException("more than it said");
                    out.write(part, 1, part.length - 1);
                    int now = (int) (size[1] * 100 / size[0]);
                    if (now != last[0]) tell("On its way… " + (last[0] = now) + "%");
                } else if (s.optString("t").equals("app")) {
                    size[0] = s.optLong("size");
                    if (size[0] > MOST) throw new IOException("too big");
                } else if (s.optString("t").equals("no")) no[0] = s.optString("why");
            });
        } catch (IOException | JSONException e) {
            Log.w(Catch.TAG, "newer", e);
        }
        if (no[0] != null) return no[0];
        if (!whole || size[0] == 0 || size[1] != size[0]) return "Your laptop didn't answer. Wake it and join the same Wi-Fi";
        PackageManager m = c.getPackageManager();
        try {
            int all = PackageManager.GET_SIGNING_CERTIFICATES | PackageManager.GET_SIGNATURES;   // the second for phones that read the first only from installed apps
            PackageInfo it = m.getPackageArchiveInfo(f.getPath(), all), own = m.getPackageInfo(c.getPackageName(), all);
            if (it == null || !own.packageName.equals(it.packageName) || !same(signers(it), signers(own))) return "This file isn't signed like the Athena on this phone, so it was thrown away.";
            return it.getLongVersionCode() > own.getLongVersionCode() ? null : "Your phone already has this version.";
        } catch (PackageManager.NameNotFoundException e) {
            throw new IllegalStateException(e);   // it is this very app
        }
    }

    @SuppressWarnings("deprecation") private static Set<String> signers(PackageInfo p) {
        Signature[] s = p.signingInfo != null ? p.signingInfo.getApkContentsSigners() : p.signatures;
        Set<String> all = new HashSet<>();
        if (s != null) for (Signature one : s) all.add(one.toCharsString());
        return all;
    }

    /** All of them, and at least one. An unknown signer is never the same as another unknown one. */
    static boolean same(Set<String> a, Set<String> b) { return !a.isEmpty() && a.equals(b); }

    private static void open(Activity a, File f) {
        try {
            a.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(androidx.core.content.FileProvider.getUriForFile(a, "in.grabthrow.helper.share", f), "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        } catch (RuntimeException e) {
            Log.w(Catch.TAG, "newer", e);
            tell("This phone doesn't let Athena install anything.");
        }
    }
}
