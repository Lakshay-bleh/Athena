package in.grabthrow.helper;

import android.content.*;
import android.database.Cursor;
import android.graphics.*;
import android.graphics.pdf.PdfRenderer;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.util.Log;
import java.io.File;
import java.util.*;

/** The file behind what a viewer shows. Drive, Files or a PDF app only show it; here is where it really lies. */
final class Shown {
    private static final Set<String> KINDS = Set.of("pdf", "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp", "epub", "djvu",
        "zip", "jpg", "jpeg", "png", "webp", "gif", "heic", "mp4", "mkv", "mov", "webm", "mp3", "m4a", "flac", "wav", "ogg", "opus");
    private static final int ROUGH = 48, FINE = 96, RECENT = 25, BEST = 3;
    private static final long PATIENCE = 3500, WALK = 1200;
    /** Two sheets of the same lecture look alike, so nearly right isn't enough. */
    private static final float SURE = .8f, AHEAD = .06f, SAME = .02f;

    static boolean may() {
        return Build.VERSION.SDK_INT >= 30 && Environment.isExternalStorageManager();
    }

    static boolean named(String s) {
        return s != null && s.length() < 256 && KINDS.contains(ending(s)) && s.lastIndexOf('.') > 0 && !s.contains("://") && !s.contains("\n");
    }

    /** An app that opens PDFs handed over by others. Only there may a title without an ending be a file. */
    static boolean viewer(Context c, String app) {
        Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse("content://x/y"), "application/pdf").setPackage(app);
        return !c.getPackageManager().queryIntentActivities(i, 0).isEmpty();
    }

    /** An app that plays films handed over by others, such as VLC. */
    static boolean plays(Context c, String app) {
        Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse("content://x/y"), "video/mp4").setPackage(app);
        return !c.getPackageManager().queryIntentActivities(i, 0).isEmpty();
    }

    /** The file such an app plays: its name or title, and exactly its length. Null when none or several fit. */
    static Shown song(Context c, String title, long lasts) {
        if (!may() || title.isEmpty() || lasts <= 0) return null;
        String[] want = {MediaStore.MediaColumns.DATA, MediaStore.MediaColumns.TITLE};
        String[] from = {String.valueOf(lasts - 1500), String.valueOf(lasts + 1500)};
        Set<File> hits = new HashSet<>();
        for (Uri u : new Uri[]{MediaStore.Video.Media.EXTERNAL_CONTENT_URI, MediaStore.Audio.Media.EXTERNAL_CONTENT_URI}) {
            try (Cursor q = c.getContentResolver().query(u, want, "duration between ? and ?", from, null)) {
                while (q != null && q.moveToNext()) {
                    if (q.getString(0) == null) continue;
                    File f = new File(q.getString(0));
                    if (f.exists() && (fits(plain(title), plain(f.getName())) || plain(title).equals(plain(q.getString(1))))) hits.add(f);
                }
            } catch (RuntimeException e) {
                Log.w(Catch.TAG, "song", e);
            }
        }
        return hits.size() == 1 ? new Shown(hits.iterator().next(), 0) : null;
    }

    final File file;
    /** The page that was being read, or 0. */
    final int page;

    private Shown(File file, int page) {
        this.file = file;
        this.page = page;
    }

    /** A file that is known already. */
    static Shown of(File f) {
        return new Shown(f, 0);
    }

    /** name: what the viewer calls it, if it says so. shot: the screen. Null when it isn't on this phone. */
    static Shown find(Context c, String name, Bitmap shot) {
        List<File> all = files(c);
        List<File> same = new ArrayList<>();
        String want = plain(name);
        for (File f : all) if (!want.isEmpty() && fits(want, plain(f.getName()))) same.add(f);
        if (!same.isEmpty() && !pdf(same)) return new Shown(same.get(0), 0);   // the newest

        // The picture tells which page it is. It also decides when several have this name, or none has: WhatsApp often saves a file under another one
        if (!same.isEmpty() || !named(name) || "pdf".equals(ending(name))) {
            List<File> some = same;
            if (same.isEmpty()) {
                some = new ArrayList<>();
                for (File f : all) if (some.size() < RECENT && ending(f.getName()).equals("pdf")) some.add(f);
            }
            Shown s = shot == null ? null : looksLike(some, shot, !same.isEmpty());
            if (s != null) return s;
        }
        return same.isEmpty() ? null : new Shown(same.get(0), 0);
    }

    private static boolean pdf(List<File> l) {
        for (File f : l) if (!ending(f.getName()).equals("pdf")) return false;
        return true;
    }

    private static boolean fits(String want, String is) {
        if (want.endsWith("…")) return want.length() > 6 && is.startsWith(want.substring(0, want.length() - 1).trim());
        return is.equals(want) || !named(want) && named(is) && is.substring(0, is.lastIndexOf('.')).equals(want);
    }

    private static String plain(String s) {
        return s == null ? "" : java.text.Normalizer.normalize(s, java.text.Normalizer.Form.NFC).trim().toLowerCase(Locale.ROOT);
    }

    static String ending(String s) {
        return s.substring(s.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
    }

    /** Every document on the shared storage, the newest first. Other apps' own folders stay closed to everyone. */
    private static List<File> files(Context c) {
        Set<File> out = new LinkedHashSet<>();
        String[] want = {MediaStore.Files.FileColumns.DATA};
        try (Cursor q = c.getContentResolver().query(MediaStore.Files.getContentUri("external"), want, null, null, null)) {
            while (q != null && q.moveToNext()) {
                String path = q.getString(0);
                if (path != null && named(new File(path).getName())) out.add(new File(path));
            }
        } catch (RuntimeException e) {
            Log.w(Catch.TAG, "files", e);
        }

        // Android's own list leaves out what lies next to a .nomedia file, such as all documents of a chat that WhatsApp keeps out of the gallery
        long end = SystemClock.uptimeMillis() + WALK;
        File all = Environment.getExternalStorageDirectory();
        for (String first : new String[]{"Android/media", "Download", "Documents", ""}) walk(new File(all, first), out, first.isEmpty() ? 4 : 7, end);

        Map<File, Long> age = new HashMap<>();
        for (File f : out) {
            long t = f.lastModified();
            if (t > 0) age.put(f, t);   // 0: it is gone
        }
        List<File> l = new ArrayList<>(age.keySet());
        l.sort(Comparator.comparing(age::get, Comparator.reverseOrder()));
        Log.i(Catch.TAG, "files " + l.size() + ", ms " + (SystemClock.uptimeMillis() - end + WALK));
        return l;
    }

    private static void walk(File folder, Set<File> out, int deep, long end) {
        File[] in = deep < 0 || SystemClock.uptimeMillis() > end ? null : folder.listFiles();
        if (in == null) return;
        for (File f : in) {
            String n = f.getName();
            if (named(n)) out.add(f);
            else if (!n.startsWith(".") && !n.equals("data") && !n.equals("obb") && f.isDirectory()) walk(f, out, deep - 1, end);
        }
    }

    /** Viewers leave a different margin around a page, so a few are tried. */
    private static final float[] MARGINS = {0, .02f, .0385f, .055f};

    private static Shown looksLike(List<File> some, Bitmap shot, boolean named) {
        long end = SystemClock.uptimeMillis() + PATIENCE;
        Bitmap soft = shot.copy(Bitmap.Config.ARGB_8888, false);
        if (soft == null) return null;
        if (some.size() > BEST) {   // a rough look at all of them, a careful one at the best
            List<float[]> small = bands(soft, ROUGH);
            Map<File, Float> rough = new HashMap<>();
            for (File f : some) if (SystemClock.uptimeMillis() < end - PATIENCE / 3) rough.put(f, match(f, small, ROUGH, 12, end)[0]);
            some = new ArrayList<>(rough.keySet());
            some.sort(Comparator.comparing(rough::get, Comparator.reverseOrder()));
            some = some.subList(0, Math.min(BEST, some.size()));
        }

        List<float[]> seen = bands(soft, FINE);
        Map<File, float[]> like = new HashMap<>();
        for (File f : some) like.put(f, match(f, seen, FINE, some.size() == 1 ? 60 : 12, end));
        List<File> order = new ArrayList<>(some);
        order.sort((a, b) -> Float.compare(like.get(b)[0], like.get(a)[0]));

        File best = null;
        float top = 0, second = 0;
        for (File f : order) {
            float is = like.get(f)[0];
            if (best == null) {
                best = f;
                top = is;
            } else if (is >= SURE && top - is < SAME) {
                if (f.lastModified() > best.lastModified()) best = f;   // the same PDF saved twice
            } else second = Math.max(second, is);
        }
        Log.i(Catch.TAG, "looks like " + top + ", next " + second + ", ms " + (SystemClock.uptimeMillis() - end + PATIENCE));
        return best != null && top >= SURE && (named || top - second >= AHEAD) ? new Shown(best, (int) like.get(best)[1]) : null;
    }

    private static List<float[]> bands(Bitmap shot, int wide) {
        List<float[]> out = new ArrayList<>();
        int w = shot.getWidth(), from = shot.getHeight() / 10, h = shot.getHeight() * 8 / 10;
        for (float m : MARGINS) {
            int edge = Math.round(w * m), in = w - 2 * edge;
            Bitmap cut = Bitmap.createBitmap(shot, edge, from, in, h);
            out.add(grey(Bitmap.createScaledBitmap(cut, wide, Math.max(8, wide * h / in), true)));
        }
        return out;
    }

    /** How much one of its pages is like the screen, and which one. */
    private static float[] match(File f, List<float[]> seen, int wide, int pages, long end) {
        float best = 0;
        int at = 0;
        try (ParcelFileDescriptor d = ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY); PdfRenderer r = new PdfRenderer(d)) {
            for (int i = 0; i < Math.min(pages, r.getPageCount()) && best < .95f && SystemClock.uptimeMillis() < end; i++) {
                float[] sheet = draw(r, i, wide);
                for (float[] s : seen) {
                    float is = alike(s, sheet, wide);
                    if (is > best) {
                        best = is;
                        at = i + 1;
                    }
                }
            }
        } catch (Exception e) {
            Log.i(Catch.TAG, "not opened: " + e.getClass().getSimpleName());   // locked with a password, or not really a PDF
        }
        return new float[]{best, at};
    }

    private static float[] draw(PdfRenderer r, int i, int wide) {
        try (PdfRenderer.Page p = r.openPage(i)) {
            Bitmap b = Bitmap.createBitmap(wide * 4, Math.max(16, Math.min(4000, wide * 4 * p.getHeight() / p.getWidth())), Bitmap.Config.ARGB_8888);
            b.eraseColor(Color.WHITE);
            p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
            return grey(Bitmap.createScaledBitmap(b, wide, b.getHeight() / 4, true));
        }
    }

    private static float[] grey(Bitmap b) {
        int w = b.getWidth(), h = b.getHeight();
        int[] all = new int[w * h];
        b.getPixels(all, 0, w, 0, 0, w, h);
        float[] out = new float[all.length];
        for (int i = 0; i < out.length; i++) out[i] = (Color.red(all[i]) + Color.green(all[i]) + Color.blue(all[i])) / 3f;
        return out;
    }

    /** 1 when some band of the screen is on this page, however far it was scrolled. Between the bands there may be the gap to the next page. */
    static float alike(float[] seen, float[] sheet, int wide) {
        int band = wide * 3 / 4, step = wide / 4;
        int a = seen.length / wide, b = sheet.length / wide, n = Math.min(band, b) * wide;
        float best = 0;
        for (int from = 0; from + n / wide <= a; from += step) {
            double x = 0, xx = 0;
            for (int i = 0; i < n; i++) {
                float p = seen[from * wide + i];
                x += p;
                xx += p * p;
            }
            double sx = xx - x * x / n;
            if (sx < n * 20) continue;   // blank paper is like any other blank paper
            for (int off = 0; off + n / wide <= b; off++) {
                double y = 0, yy = 0, xy = 0;
                for (int i = 0; i < n; i++) {
                    float p = seen[from * wide + i], q = sheet[off * wide + i];
                    y += q;
                    yy += q * q;
                    xy += p * q;
                }
                double sy = yy - y * y / n;
                if (sy > n * 20) best = Math.max(best, (float) ((xy - x * y / n) / Math.sqrt(sx * sy)));
            }
        }
        return best;
    }
}
