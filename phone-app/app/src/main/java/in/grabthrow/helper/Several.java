package in.grabthrow.helper;

import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract;
import android.util.Log;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.*;
import java.util.*;
import org.json.*;

/** Several files, or a whole folder, in one throw. */
final class Several {
    static final int MOST = 300;
    private static final long WALK = 1500;

    /** One of them, and the folder it lies in on the other side. */
    record One(File file, String in) {}

    /** Its name there; empty when they only happen to travel together. */
    final String folder;
    final List<One> all;

    private Several(String folder, List<One> all) {
        this.folder = folder;
        this.all = all;
    }

    // what is ticked or open in a file manager

    /** ticked: all the words on each ticked thing, its name among them. count: how many the bar at the top says there are, also those out of sight. */
    private record Seen(String app, String title, List<Set<String>> ticked, int count, List<String> names) {}
    private static volatile Seen seen;

    static boolean manager(String app) { return app.matches("(?i).*(myfiles|documentsui|filemanager|fileexplorer|fileorganizer|files?|solidexplorer|amaze.*)$") || app.equals("com.google.android.apps.nbu.files"); }

    /** While the screen is read anyway: which names are on it, and which of them are ticked. Only in a file manager. */
    static void saw(String app, String title, Page page) {
        seen = null;
        if (!manager(app)) return;
        List<Page.Bit> marks = new ArrayList<>();
        List<String> names = new ArrayList<>();
        Map<Page.Bit, Set<String>> ticked = new LinkedHashMap<>();
        int count = 0;
        for (Page.Bit x : page.bits) if (x.from instanceof AccessibilityNodeInfo o && (o.isCheckable() && o.isChecked() || o.isSelected())) marks.add(x);
        for (Page.Bit x : page.bits) {
            if (x.field || x.spoken || x.text.isEmpty() || x.text.length() > 255 || x.text.contains("\n")) continue;
            names.add(x.text);
            for (Page.Bit m : marks) if (beside(m, x)) ticked.computeIfAbsent(m, k -> new LinkedHashSet<>()).add(x.text);
            if (x.t - page.t < (page.b - page.t) * .15f) count = Math.max(count, count(x.text));
        }
        seen = new Seen(app, title, new ArrayList<>(ticked.values()), count, names);
    }

    /** "3 selected", in any language. */
    static int count(String s) {
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("[^\\d]*(\\d{1,5})([^\\d.][^\\d]*)?").matcher(s);
        return m.matches() && s.length() < 40 ? Integer.parseInt(m.group(1)) : 0;
    }

    /** In the same row, or the row or the tile itself. */
    static boolean beside(Page.Bit mark, Page.Bit name) {
        int middle = (name.t + name.b) / 2, line = Math.max(1, name.b - name.t), tall = mark.b - mark.t, wide = mark.r - mark.l;
        if (mark.t > middle || middle > mark.b) return false;
        boolean around = mark.l <= name.l && name.r <= mark.r, apart = mark.r <= name.l || mark.l >= name.r;
        return tall < 6 * line && (around || apart && wide < 4 * line) || around && tall < 16 * line && wide < 14 * line;
    }

    /** What a throw from this app takes: the ticked ones, else the open folder. Null when it can't be told for certain. */
    static Several find(String app) {
        Seen s = seen;
        if (s == null || !s.app.equals(app) || !Shown.may()) return null;
        return find(s.title, s.ticked, s.count, s.names, Environment.getExternalStorageDirectory(), System.nanoTime() / 1_000_000 + WALK);
    }

    /** The folder that holds what is on the screen. Several that would do: none, rather than the wrong one. */
    static Several find(String title, List<Set<String>> ticked, int count, List<String> names, File root, long end) {
        List<File> fit = new ArrayList<>();
        int best = 0;
        Deque<File> line = new ArrayDeque<>(List.of(root));
        while (!line.isEmpty() && System.nanoTime() / 1_000_000 < end) {
            File d = line.poll(), in[] = d.listFiles();
            if (in == null) continue;
            Set<String> has = new HashSet<>();
            for (File f : in) {
                has.add(f.getName());
                if (f.isDirectory() && !f.getName().startsWith(".") && !f.getPath().endsWith("/Android/data") && !f.getPath().endsWith("/Android/obb")) line.add(f);
            }
            int n = 0;
            for (String s : new HashSet<>(names)) if (has.contains(s)) n++;
            if (n == 0) continue;
            // the open folder's own name stands above its files. Never a whole Download or DCIM: nobody means that
            boolean open = (d.getName().equals(title) || names.contains(d.getName())) && !d.equals(root) && !root.equals(d.getParentFile());
            if (ticked.isEmpty() ? !open : meant(ticked, count, has).isEmpty()) continue;
            if (n > best) fit.clear();
            if (n >= best) fit.add(d);
            best = Math.max(best, n);
        }
        if (fit.size() != 1 || !line.isEmpty()) return null;
        File d = fit.get(0);
        if (ticked.isEmpty()) return of(List.of(d));
        return of(meant(ticked, count, new HashSet<>(Arrays.asList(Objects.requireNonNullElse(d.list(), new String[0])))).stream().map(s -> new File(d, s)).toList());
    }

    /** The ticked names that are in this folder; none unless they are all there. Dates and sizes are ticked too, so the bar's number decides. More may be ticked further down, and a part would look like everything. */
    private static List<String> meant(List<Set<String>> ticked, int count, Set<String> has) {
        Set<String> all = new LinkedHashSet<>();
        boolean each = true;
        for (Set<String> t : ticked) {
            each &= !Collections.disjoint(t, has);
            all.addAll(t);
        }
        all.retainAll(has);
        return count > 0 ? all.size() == count ? new ArrayList<>(all) : List.of() : each ? new ArrayList<>(all) : List.of();
    }

    /** Null when there is nothing in them, or far too much. */
    static Several of(List<File> files) {
        List<One> all = new ArrayList<>();
        for (File f : files) if (!add(f, files.size() == 1 && f.isDirectory() ? "" : f.isDirectory() ? f.getName() : "", all)) return null;
        return all.isEmpty() ? null : new Several(files.size() == 1 && files.get(0).isDirectory() ? files.get(0).getName() : "", all);
    }

    private static boolean add(File f, String in, List<One> all) {
        if (!f.isDirectory()) {
            if (f.canRead()) all.add(new One(f, in));
            return f.canRead() && all.size() <= MOST;
        }
        File[] inside = f.listFiles();
        if (inside == null) return false;
        Arrays.sort(inside);
        for (File k : inside) if (!add(k, k.isDirectory() ? in.isEmpty() ? k.getName() : in + "/" + k.getName() : in, all)) return false;
        return true;
    }

    /** The real place of something a file manager copied, so that also a folder can be taken. Null for everything else. */
    static File real(Uri u) {
        try {
            if (!Shown.may() || !"com.android.externalstorage.documents".equals(u.getAuthority())) return null;
            String[] at = DocumentsContract.getDocumentId(u).split(":", 2);
            File f = new File(at[0].equals("primary") ? Environment.getExternalStorageDirectory() : new File("/storage", at[0]), at[1]);
            return f.canRead() ? f : null;
        } catch (RuntimeException e) {
            return null;
        }
    }

    /** For the laptop: {"file", "size"} is the first one, which is all an older laptop takes. */
    void tell(JSONObject said) throws JSONException {
        JSONArray l = new JSONArray();
        for (One o : all) l.put(new JSONObject().put("name", o.file.getName()).put("size", o.file.length()).put("in", o.in));
        said.put("files", l).put("folder", folder).put("file", all.get(0).file.getName()).put("size", all.get(0).file.length());
        said.remove("more");
        said.remove("lost");
    }

    // what came from the laptop

    /** A folder of its own in Downloads/Athena, not one that is there already. */
    static String room(String name) {
        String safe = safe(name);
        File home = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "Athena");
        for (int n = 1; ; n++) {
            String s = n == 1 ? safe : safe + " (" + n + ")";
            if (n > 999 || !new File(home, s).exists()) return s;
        }
    }

    /** Only a name: no way out of the folder. */
    static String safe(String part) {
        String s = part.replaceAll("[/\\\\:*?\"<>|\\p{Cntrl}]", "_").trim().replaceAll("^\\.+", "");
        return s.isEmpty() ? "_" : s.length() > 80 ? s.substring(0, 80).trim() : s;
    }

    static String inside(String folder, String in) {
        StringBuilder s = new StringBuilder(folder);
        for (String p : in.split("/")) if (!p.isEmpty()) s.append('/').append(safe(p));
        return s.toString();
    }

    /** The throw was taken back: its folder goes too, if nothing is in it any more. */
    static void clear(String folder) {
        File f = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "Athena/" + folder);
        File[] in = f.listFiles();
        if (in != null) for (File k : in) if (k.isDirectory()) clear(folder + "/" + k.getName());
        f.delete();   // Android refuses when there is still something in it
    }

    static void show(Context c, String folder) {
        Uri at = DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:" + Environment.DIRECTORY_DOWNLOADS + "/Athena/" + folder);
        Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(at, DocumentsContract.Document.MIME_TYPE_DIR).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            c.startActivity(i);
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.w(Catch.TAG, "folder " + e.getClass().getSimpleName());
            c.startActivity(new Intent(android.app.DownloadManager.ACTION_VIEW_DOWNLOADS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        }
    }
}
