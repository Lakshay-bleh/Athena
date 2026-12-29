package in.grabthrow.helper;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;

/** Pages as one PDF. The pictures go in as the JPEGs they are; Android's own PDF maker would unpack them and make a file many times as big. */
final class Pdf {
    private static final int BIG = 700_000, SIDE = 2000;
    private static final float WIDE = 595;   // points, as wide as A4

    static void write(List<File> pages, File to) throws IOException {
        List<Long> at = new ArrayList<>();
        try (Count out = new Count(new java.io.BufferedOutputStream(new FileOutputStream(to)))) {
            out.say("%PDF-1.4\n%\u00e2\u00e3\u00cf\u00d3\n");
            StringBuilder kids = new StringBuilder();
            for (int i = 0; i < pages.size(); i++) kids.append(3 + 3 * i).append(" 0 R ");
            begin(out, at, "<< /Type /Catalog /Pages 2 0 R >>");
            begin(out, at, "<< /Type /Pages /Count " + pages.size() + " /Kids [" + kids + "] >>");
            for (int i = 0; i < pages.size(); i++) {
                byte[] jpeg = small(pages.get(i));
                int[] is = size(jpeg);
                int me = 3 + 3 * i;
                String w = "595", h = String.valueOf(Math.round(WIDE * is[1] / is[0])), draw = "q " + w + " 0 0 " + h + " 0 0 cm /P Do Q";
                begin(out, at, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + w + " " + h + "] /Resources << /XObject << /P " + (me + 2) + " 0 R >> >> /Contents " + (me + 1) + " 0 R >>");
                begin(out, at, "<< /Length " + draw.length() + " >>\nstream\n" + draw + "\nendstream");
                at.add(out.n);
                out.say(at.size() + " 0 obj\n<< /Type /XObject /Subtype /Image /Width " + is[0] + " /Height " + is[1] + " /BitsPerComponent 8 /ColorSpace /" + (is[2] == 1 ? "DeviceGray" : "DeviceRGB") + " /Filter /DCTDecode /Length " + jpeg.length + " >>\nstream\n");
                out.write(jpeg);
                out.say("\nendstream\nendobj\n");
            }
            long table = out.n;
            out.say("xref\n0 " + (at.size() + 1) + "\n0000000000 65535 f \n");
            for (long a : at) out.say(String.format(java.util.Locale.ROOT, "%010d 00000 n \n", a));
            out.say("trailer\n<< /Size " + (at.size() + 1) + " /Root 1 0 R >>\nstartxref\n" + table + "\n%%EOF\n");
        }
    }

    private static void begin(Count out, List<Long> at, String body) throws IOException {
        at.add(out.n);
        out.say(at.size() + " 0 obj\n" + body + "\nendobj\n");
    }

    /** The page as it is, or a lighter copy of a heavy one. */
    private static byte[] small(File f) throws IOException {
        byte[] b = Files.readAllBytes(f.toPath());
        if (b.length <= BIG) return b;
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(b, 0, b.length, o);
        int side = Math.max(o.outWidth, o.outHeight);
        o.inJustDecodeBounds = false;
        o.inSampleSize = Math.max(1, Integer.highestOneBit(Math.max(1, side / SIDE)));
        Bitmap p = BitmapFactory.decodeByteArray(b, 0, b.length, o);
        if (p == null) return b;
        float k = Math.min(1, SIDE / (float) Math.max(p.getWidth(), p.getHeight()));
        Bitmap s = k < 1 ? Bitmap.createScaledBitmap(p, Math.round(p.getWidth() * k), Math.round(p.getHeight() * k), true) : p;
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        s.compress(Bitmap.CompressFormat.JPEG, 80, out);
        if (s != p) s.recycle();
        p.recycle();
        return out.size() < b.length ? out.toByteArray() : b;
    }

    /** Width, height and number of colours, as the JPEG says itself. */
    private static int[] size(byte[] b) throws IOException {
        for (int i = 2; i + 9 < b.length; ) {
            if ((b[i] & 255) != 0xFF) break;
            int m = b[i + 1] & 255;
            if (m == 0xFF) { i++; continue; }
            if (m >= 0xC0 && m <= 0xCF && m != 0xC4 && m != 0xC8 && m != 0xCC) return new int[]{(b[i + 7] & 255) << 8 | b[i + 8] & 255, (b[i + 5] & 255) << 8 | b[i + 6] & 255, b[i + 9] & 255};
            i += 2 + ((b[i + 2] & 255) << 8 | b[i + 3] & 255);
        }
        throw new IOException("not a picture");
    }

    private static final class Count extends OutputStream {
        private final OutputStream to;
        long n;
        Count(OutputStream to) { this.to = to; }
        void say(String s) throws IOException { write(s.getBytes(StandardCharsets.ISO_8859_1)); }
        @Override public void write(int b) throws IOException { to.write(b); n++; }
        @Override public void write(byte[] b, int from, int many) throws IOException { to.write(b, from, many); n += many; }
        @Override public void close() throws IOException { to.close(); }
    }
}
