package in.grabthrow.helper;

import android.content.*;
import android.database.Cursor;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.text.StaticLayout;
import android.text.TextPaint;
import android.text.TextUtils;
import android.util.Log;
import android.webkit.MimeTypeMap;
import java.io.*;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONException;

/** What was copied on this phone a moment ago. It is thrown instead of the app in front, as on the laptop. */
final class Copied {
    private static final long FRESH = 20_000, SETTLED = 6_000;
    private static final int MOST = 100_000;
    private static volatile long gone;   // when the copy was made that went over already, or was put back

    /** When the copy was made, or 0 when there is none to throw. Android tells this only to the app in front. Nothing of the copy itself is read here. */
    static long fresh(Context c) {
        try {
            ClipDescription d = c.getSystemService(ClipboardManager.class).getPrimaryClipDescription();
            if (d == null || "Thrown".contentEquals(d.getLabel() == null ? "" : d.getLabel())) return 0;   // it came from the laptop
            PersistableBundle more = d.getExtras();
            if (more != null && more.getBoolean("android.content.extra.IS_SENSITIVE")) return 0;   // a password stays here
            long at = d.getTimestamp();
            if (BuildConfig.DEBUG) Log.i(Catch.TAG, "copy: made " + (Grabber.pressed - at) + " ms before, app here for " + (Grabber.pressed - Grabber.since) + " ms, used " + (at == gone));
            long asked = Grabber.pressed > 0 ? Grabber.pressed : System.currentTimeMillis();   // this screen can take seconds to come up on a slow phone, and they don't count
            return meant(at, asked, Grabber.since, gone) ? at : 0;
        } catch (RuntimeException e) {
            return 0;
        }
    }

    /** Is it the copy that is meant, or the app in front? Another app opened by accident doesn't matter, but whoever stays in it has moved on. since: when the app in front came there. */
    static boolean meant(long copied, long now, long since, long gone) {
        if (copied <= 0 || copied == gone || copied > now || now - copied >= FRESH) return false;
        return since <= copied || now - since < SETTLED;
    }

    /** What the label calls it, going only by its kind; the copy itself isn't read for that. */
    static String kind(Context c) {
        ClipDescription d = c.getSystemService(ClipboardManager.class).getPrimaryClipDescription();
        return d != null && d.hasMimeType("image/*") ? "Copied picture" : d != null && !d.hasMimeType("text/*") ? "Copied file" : "Copied text";
    }

    /** It went over, or was put back because the app was meant. Either way the next throw takes the app. */
    static void went(long at) {
        gone = at;
    }

    /** Reads it, now that a hand has grabbed it. Null when nothing of it can be thrown. Not on the main thread: a picture may come from another app. */
    static Grabber.What take(Context c, long at, int wide, int tall) {
        try {
            ClipData clip = c.getSystemService(ClipboardManager.class).getPrimaryClip();
            if (clip == null || clip.getItemCount() == 0) return null;
            Grabber.What w = new Grabber.What();
            w.paper = w.read = true;
            w.copied = at;
            w.said.put("app", c.getPackageName()).put("label", "Copy");
            Uri from = clip.getItemAt(0).getUri();
            CharSequence text = clip.getItemAt(0).getText();
            if (from != null && "content".equals(from.getScheme())) {
                w.said.put("copied", "file");
                if (clip.getItemCount() > 1) w.said.put("more", clip.getItemCount() - 1);
                List<File> real = new ArrayList<>();
                for (int i = 0; i < clip.getItemCount(); i++) {
                    File f = clip.getItemAt(i).getUri() == null ? null : Several.real(clip.getItemAt(i).getUri());
                    if (f != null) real.add(f);
                }
                boolean folder = real.size() == 1 && real.get(0).isDirectory();
                String type = String.valueOf(c.getContentResolver().getType(from)), name = name(c, from, type);
                w.shot = type.startsWith("image/") ? picture(c, from, wide, tall) : null;
                if (w.shot == null) w.shot = words(name, wide, tall);
                w.search = new Thread(() -> {
                    if (real.size() == clip.getItemCount() && (folder || real.size() > 1)) w.many = Several.of(real);
                    else if (clip.getItemCount() > 1) w.many = keep(c, clip);
                    if (w.many == null && !folder) w.file = keep(c, from, name);
                }, "copy");
                w.search.start();
                return w;
            }
            if (text == null) text = clip.getItemAt(0).coerceToText(c);
            if (text == null || text.toString().isBlank()) return null;
            if (text.length() > MOST) w.said.put("cut", true);
            w.said.put("copied", "text").put("text", text.subSequence(0, Math.min(MOST, text.length())).toString());
            w.shot = words(text, wide, tall);
            return w;
        } catch (JSONException | RuntimeException e) {
            Log.w(Catch.TAG, "copied", e);
            return null;
        }
    }

    private static String name(Context c, Uri from, String type) {
        String name = null;
        try (Cursor q = c.getContentResolver().query(from, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (q != null && q.moveToFirst()) name = q.getString(0);
        } catch (RuntimeException e) { /* it has none */ }
        if (name == null || name.isBlank()) name = "Copied " + new java.text.SimpleDateFormat("d MMM HH.mm.ss", Locale.ENGLISH).format(new java.util.Date());
        name = name.replaceAll("[/\\\\\\p{Cntrl}]", "_");
        String end = MimeTypeMap.getSingleton().getExtensionFromMimeType(type);
        return name.contains(".") && name.lastIndexOf('.') > name.length() - 7 && name.indexOf(' ', name.lastIndexOf('.')) < 0 || end == null ? name : name + "." + end;
    }

    /** All of them, or none when one can't be read: a part would look like everything. */
    private static Several keep(Context c, ClipData clip) {
        File box = box(c);
        List<File> all = new ArrayList<>();
        for (int i = 0; i < clip.getItemCount() && all.size() < Several.MOST; i++) {
            Uri u = clip.getItemAt(i).getUri();
            if (u == null) return null;
            String name = name(c, u, String.valueOf(c.getContentResolver().getType(u)));
            File to = new File(box, name);
            for (int n = 2; to.exists(); n++) to = new File(box, n + " " + name);
            if (!keep(c, u, to)) return null;
            all.add(to);
        }
        return all.size() == clip.getItemCount() ? Several.of(all) : null;
    }

    private static File box(Context c) {
        File box = new File(c.getCacheDir(), "copied");
        box.mkdirs();
        File[] old = box.listFiles();
        if (old != null) for (File f : old) f.delete();
        return box;
    }

    /** The other app lends it only for a moment, so it is kept here until the next one. */
    private static Shown keep(Context c, Uri from, String name) {
        File to = new File(box(c), name);
        return keep(c, from, to) ? Shown.of(to) : null;
    }

    private static boolean keep(Context c, Uri from, File to) {
        try (InputStream in = c.getContentResolver().openInputStream(from); OutputStream out = new FileOutputStream(to)) {
            if (in == null) return false;
            byte[] part = new byte[1 << 16];
            for (int n; (n = in.read(part)) > 0; ) out.write(part, 0, n);
        } catch (IOException | RuntimeException e) {
            Log.w(Catch.TAG, "copied file " + e.getClass().getSimpleName());
            to.delete();
            return false;
        }
        return to.length() > 0;
    }

    private static Bitmap paper(int wide, int tall) {
        Bitmap b = Bitmap.createBitmap(wide, tall, Bitmap.Config.ARGB_8888);
        b.eraseColor(0xFFF1EEE6);
        return b;
    }

    private static Bitmap picture(Context c, Uri from, int wide, int tall) {
        try {
            Bitmap p = ImageDecoder.decodeBitmap(ImageDecoder.createSource(c.getContentResolver(), from), (d, i, s) -> {
                d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                float k = Math.min(1, Math.min(wide * .9f / i.getSize().getWidth(), tall * .9f / i.getSize().getHeight()));
                d.setTargetSize(Math.max(1, Math.round(i.getSize().getWidth() * k)), Math.max(1, Math.round(i.getSize().getHeight() * k)));
            });
            Bitmap b = paper(wide, tall);
            new Canvas(b).drawBitmap(p, (wide - p.getWidth()) / 2f, (tall - p.getHeight()) / 2f, new Paint(Paint.FILTER_BITMAP_FLAG));
            return b;
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    /** The first lines, large enough to read while the card is in the hand. */
    private static Bitmap words(CharSequence text, int wide, int tall) {
        Bitmap b = paper(wide, tall);
        String s = text.subSequence(0, Math.min(600, text.length())).toString();
        TextPaint p = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(0xFF23211D);
        p.setTextSize(wide / (s.length() < 80 ? 11f : 17f));
        int edge = wide / 10;
        StaticLayout l = StaticLayout.Builder.obtain(s, 0, s.length(), p, wide - 2 * edge).setMaxLines(s.length() < 80 ? 8 : 22).setEllipsize(TextUtils.TruncateAt.END).setLineSpacing(0, 1.2f).build();
        Canvas on = new Canvas(b);
        on.translate(edge, Math.max(edge, (tall - l.getHeight()) / 2f));
        l.draw(on);
        return b;
    }
}
