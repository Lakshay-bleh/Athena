package in.grabthrow.helper;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONObject;

/** A throw that lands on a TV: no hand, no camera and no question, because only what was paired with the TV's own code gets here. No Android in here, so it can be tested on a computer. */
final class Arrival {
    private Arrival() { }

    interface Screen {
        /** Shows it. Null, or why it can't, for a person. */
        String show(JSONObject item, List<File> files) throws Exception;
    }

    /** Takes one thing and shows it when the other side lets go. dir: an empty folder for its files. */
    static void take(Wire w, File dir, Screen screen) throws Exception {
        JSONObject item = null;
        List<File> files = new ArrayList<>();
        OutputStream out = null;
        long got = 0, most = 0;
        String no = null;   // said at the end, when the other side listens. Until then the rest is thrown away
        boolean all = false, open = false;
        w.send("{\"t\":\"ready\"}");
        try {
            while (true) {
                byte[] b = w.read();
                if (b[0] == Wire.DATA) {
                    got += b.length - 1;
                    if (no == null && out == null) throw new IOException("no file");
                    if (no == null && got > most) no = "More came than was said.";
                    if (no != null) { if (got > most + (64 << 20) || got > 256 << 20) return; continue; }   // but not hours of it
                    out.write(b, 1, b.length - 1);
                    continue;
                }
                if (b[0] != Wire.JSON) continue;   // the small picture for a hand's card
                JSONObject j = new JSONObject(new String(b, 1, b.length - 1, "UTF-8"));
                switch (j.optString("t")) {
                    case "item" -> {
                        item = Thing.safe(j);
                        if (item == null) { no = "This can't be opened there."; continue; }
                        most = item.optLong("size");
                        if (most > dir.getUsableSpace() - (50L << 20)) no = "There is no room for it on the TV.";
                    }
                    case "file" -> {
                        if (no != null) continue;
                        if (item == null || !item.optString("send").equals("files") || out != null || files.size() >= 50) throw new IOException("not expected");
                        File f = new File(dir, Thing.name(files.size() + 1 + " " + j.optString("name")));   // two pictures may have the same name
                        files.add(f);
                        out = new FileOutputStream(f);
                    }
                    case "endfile" -> { if (out != null) out.close(); out = null; }
                    case "all" -> all = true;
                    case "open" -> open = true;
                    case "cancel", "left", "back" -> { return; }
                    default -> { }
                }
                if (!all || !open) continue;
                if (no != null || item == null) { failed(w, no == null ? "Nothing came." : no); return; }
                if (item.optString("send").equals("files") && (files.isEmpty() || got != most)) { failed(w, "The file did not come through."); return; }
                String why = screen.show(item, files);
                if (why == null) w.send("{\"t\":\"opened\",\"how\":\"itself\"}"); else failed(w, why);
                return;
            }
        } finally { if (out != null) out.close(); }
    }

    private static void failed(Wire w, String why) throws Exception { w.send(new JSONObject().put("t", "failed").put("why", why).toString()); }

    /** "picture", "film", "sound", "pdf", "text" or "" for what a TV can't show. */
    static String kind(String name) {
        String end = name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
        return switch (end) {
            case "jpg", "jpeg", "png", "webp", "gif", "heic", "heif", "bmp", "avif" -> "picture";
            case "mp4", "m4v", "mkv", "webm", "mov", "3gp", "ts" -> "film";
            case "mp3", "m4a", "ogg", "opus", "flac", "wav", "aac" -> "sound";
            case "pdf" -> "pdf";
            case "txt", "md", "csv" -> "text";
            default -> "";
        };
    }

    /** The tab that was in front, when several come: a TV shows one page. Null when there is no address in it. */
    static String address(JSONObject item) {
        if (item.optString("send").equals("link")) return item.optString("url");
        var l = item.optJSONArray("urls");
        return l == null || l.length() == 0 ? null : l.optString(Math.min(item.optInt("front"), l.length() - 1));
    }
}
