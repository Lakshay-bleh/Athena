package in.grabthrow.helper;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;

/** Opens a link in its own app when that app is installed, otherwise in the browser. */
final class Links {
    /** site (and optional path start), app, "app" when its website's address means nothing to the app, so the app itself opens. From assets/apps.json, which the laptop reads too. */
    private static java.util.List<String[]> known;
    /** Website addresses the app understands only in its own words, such as one chat: {pattern, address for the app, app}. */
    private static final java.util.List<String[]> inside = new java.util.ArrayList<>();
    private static boolean place(Context c, String url) {
        apps(c); for (String[] a : inside) { var m = java.util.regex.Pattern.compile(a[0]).matcher(url); if (m.matches() && c.getPackageManager().getLaunchIntentForPackage(a[2]) != null && go(c, view(Uri.parse(m.replaceFirst(a[1]))).setPackage(a[2]))) return true; }
        return false;
    }
    /** Apps for money, identity and passwords: marked private in apps.json. Nothing on their screen ever leaves the phone. */
    private static final java.util.Set<String> closed = new java.util.HashSet<>();
    /** Apps with chats that can go on at the other side: "chat" in apps.json. */
    private static final java.util.Set<String> chats = new java.util.HashSet<>();
    static synchronized boolean chats(Context c, String app) { apps(c); return chats.contains(app); }
    /** "books" in apps.json: trips and tickets, whose steps of booking stay here. "hides": chat apps that tell no other app which chat is open. */
    private static final java.util.Set<String> books = new java.util.HashSet<>(), hides = new java.util.HashSet<>();
    static synchronized boolean books(Context c, String app) { apps(c); return books.contains(app); }
    /** What to say when an app opened, but maybe not at the very place. how: what open() returned, or "app home " and the app. Null when nothing is missing. */
    static String only(Context c, String how, String url) {
        if (!how.startsWith("app home ")) return null; String app = how.substring(9), name; apps(c);
        try { var m = c.getPackageManager(); name = m.getApplicationLabel(m.getApplicationInfo(app, 0)).toString(); } catch (Exception e) { name = "The app"; }
        return hides.contains(app) ? name + " is open. It doesn't tell other apps which chat it was, so open the chat there yourself." : url == null || Thing.front(url) ? null : name + " is open, but it doesn't open this page from outside.";
    }
    /** Whether this address is one chat, or another place the app has its own words for. */
    static boolean tells(Context c, String url) { apps(c); for (String[] a : inside) if (url.matches(a[0])) return true; return false; }
    /** The app on this phone for the chat website at this address, or null. */
    static String chat(Context c, String url) { Uri u = Uri.parse(url); for (String[] a : apps(c)) if (matches(a[0], u) && chats.contains(a[1]) && c.getPackageManager().getLaunchIntentForPackage(a[1]) != null) return a[1]; return null; }
    static synchronized boolean closed(Context c, CharSequence app) { apps(c); return app != null && closed.contains(app.toString()); }
    /** Where an installed web page begins: the address stands in the app itself, put there by the browser that made it or by the maker who wrapped a website as an app. Null for every other app. */
    static String site(Context c, String app) {
        try {
            var m = c.getPackageManager(); int all = android.content.pm.PackageManager.GET_META_DATA; var b = m.getApplicationInfo(app, all).metaData; String u = b == null ? null : b.getString("org.chromium.webapk.shell_apk.startUrl");
            if (u == null) { Intent i = m.getLaunchIntentForPackage(app); b = i == null ? null : m.getActivityInfo(i.getComponent(), all).metaData; u = b == null ? null : b.getString("android.support.customtabs.trusted.DEFAULT_URL"); }
            return u != null && u.startsWith("https://") ? u : null;
        } catch (Exception e) { return null; }
    }
    /** An installed web page is drawn by the browser, so the browser seems to be in front. Its window can carry the page's name; only when exactly one installed web page is called that, it is the one. */
    static String page(Context c, String name) {
        if (name == null || name.isEmpty()) return null; var m = c.getPackageManager(); String found = null;
        for (var a : m.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
            if (!name.contentEquals(a.loadLabel(m)) || closed(c, a.activityInfo.packageName)) continue; String u = site(c, a.activityInfo.packageName);
            if (u != null) { if (found != null && !found.equals(u)) return null; found = u; }
        }
        return found;
    }
    /** Android before 13 can't read a stream to its end by itself. */
    private static byte[] all(java.io.InputStream in) throws java.io.IOException {
        var out = new java.io.ByteArrayOutputStream(); byte[] b = new byte[16384]; for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n); return out.toByteArray();
    }
    static synchronized java.util.List<String[]> apps(Context c) {
        if (known != null) return known;
        java.util.List<String[]> l = new java.util.ArrayList<>();
        try (java.io.InputStream in = c.getAssets().open("apps.json")) {
            var all = new org.json.JSONArray(new String(android.os.Build.VERSION.SDK_INT >= 33 ? in.readAllBytes() : all(in), "UTF-8"));
            for (int i = 0; i < all.length(); i++) { var o = all.getJSONObject(i); if (o.has("chat")) for (int k = 0; k < o.getJSONArray("android").length(); k++) chats.add(o.getJSONArray("android").getString(k));
                var same = o.optJSONArray("links"); for (int n = 0; same != null && n < same.length(); n++) for (int k = 0; k < o.getJSONArray("android").length(); k++) inside.add(new String[]{same.getJSONArray(n).getString(0), same.getJSONArray(n).getString(1), o.getJSONArray("android").getString(k), o.getString("name")}); var sites = o.optJSONArray("sites"); var ids = o.getJSONArray("android"); if (o.optBoolean("private")) for (int k = 0; k < ids.length(); k++) closed.add(ids.getString(k));
                for (int k = 0; k < ids.length(); k++) { if (o.optBoolean("books")) books.add(ids.getString(k)); if (o.optBoolean("hides")) hides.add(ids.getString(k)); }
                for (int s = 0; sites != null && s < sites.length(); s++) for (int k = 0; k < ids.length(); k++) l.add(new String[]{sites.getString(s), ids.getString(k), o.optString("open"), o.optString("web"), o.getString("name")}); }
        } catch (Exception e) { android.util.Log.e(Catch.TAG, "apps", e); }
        return known = l;
    }

    /** Whether this app is the camera: one that takes a photo when it is asked to. */
    static boolean camera(Context c, String app) {
        if (app.isEmpty()) return false;
        return !c.getPackageManager().queryIntentActivities(new Intent(android.provider.MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA).setPackage(app), 0).isEmpty();
    }
    /** An app that would open this page, when the page is no use without it and it is not installed: {name, package}. */
    static String[] missing(Context c, String url) {
        String[] first = null; Uri u = Uri.parse(url);
        for (String[] a : apps(c)) if (a[2].equals("app") && matches(a[0], u)) { if (c.getPackageManager().getLaunchIntentForPackage(a[1]) != null) return null; if (first == null) first = new String[]{a[4], a[1]}; }
        if (!url.startsWith("http")) for (String[] a : inside) if (url.matches(a[0])) { if (c.getPackageManager().getLaunchIntentForPackage(a[2]) != null) return null; if (first == null) first = new String[]{a[3], a[2]}; }
        return first;
    }
    /** The app's page in the phone's store, where the person can install it. Without a known app: a search for its name. */
    static void store(Context c, String app, String name) {
        Uri u = Uri.parse(app.isEmpty() ? "market://search?c=apps&q=" + Uri.encode(name) : "market://details?id=" + app);
        if (!go(c, new Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)))
            c.startActivity(view(Uri.parse(app.isEmpty() ? "https://play.google.com/store/search?c=apps&q=" + Uri.encode(name) : "https://play.google.com/store/apps/details?id=" + app)));
    }
    static boolean matches(String rule, Uri u) {
        int s = rule.indexOf('/'); String site = s < 0 ? rule : rule.substring(0, s), path = s < 0 ? "" : rule.substring(s);
        String h = u.getHost() == null ? "" : u.getHost().toLowerCase(java.util.Locale.ROOT), p = u.getPath() == null ? "" : u.getPath();
        return (h.equals(site) || h.endsWith("." + site)) && (path.isEmpty() || p.equals(path) || p.startsWith(path + "/"));
    }

    /** Returns how it was opened. Throws only if even the browser failed. */
    static String open(Context c, String url) { return open(c, url, "", ""); }
    /** An opened mail has no link its app accepts, but the app can be asked to find it. title: "Subject - me@x.com - Gmail" */
    /** The app on this phone for an app on the laptop: the known one, else the one with the same name. Empty when there is none. */
    static String app(Context c, String known, String name) {
        android.content.pm.PackageManager m = c.getPackageManager(); for (String k : known.split(" ")) if (!k.isEmpty() && m.getLaunchIntentForPackage(k) != null) return k;
        String n = plain(name); if (n.length() < 3) return "";
        for (var a : m.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) if (plain(a.loadLabel(m).toString()).equals(n)) return a.activityInfo.packageName;
        return "";
    }
    static String plain(String s) { return s.toLowerCase(java.util.Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]", "").replaceAll("(desktop|web|latest)$", ""); }
    static String subject(Uri u, String title) {
        String f = u.getFragment(); if (!"mail.google.com".equals(u.getHost()) || f == null || title == null || !f.matches("[^?]*/[A-Za-z0-9]{16,}.*")) return null;
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("^(.+) - \\S+@\\S+ - .*$").matcher(title); return m.matches() ? m.group(1).replace('"', ' ').trim() : null;
    }
    /** words: what stood in the middle of the page. Only a browser finds them again. */
    static String open(Context c, String url, String title, String words) {
        Uri u = Uri.parse(url); String mail = subject(u, title);
        if (mail != null && go(c, new Intent("com.google.android.gms.actions.SEARCH_ACTION").setPackage("com.google.android.gm").putExtra("query", "subject:\"" + mail + "\"").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))) return "mail";
        if (place(c, url)) return "same place";
        for (String[] a : apps(c)) {
            if (!matches(a[0], u)) continue;
            Intent home = c.getPackageManager().getLaunchIntentForPackage(a[1]); if (home == null) continue;   // not on this phone
            boolean itself = a[2].equals("app") || u.getPath() == null || u.getPath().length() < 2;   // a link to the front page: the app is that
            if (!itself && go(c, view(u).setPackage(a[1]))) return "app link " + a[1];
            if ((itself || !a[3].isEmpty()) && go(c, home.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))) return "app home " + a[1];
        }
        if (Build.VERSION.SDK_INT >= 30 && go(c, view(u).addFlags(Intent.FLAG_ACTIVITY_REQUIRE_NON_BROWSER))) return "some app";
        c.startActivity(view(Uri.parse(Spot.words(url, words)))); return "browser";
    }
    /** A new mail with what was written on the laptop, in the app of the website it was written on. It stays open; sending is up to you. */
    static boolean write(Context c, org.json.JSONObject d, String url) {
        Intent i = new Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        String[] row = {"to", "cc", "bcc"}, name = {Intent.EXTRA_EMAIL, Intent.EXTRA_CC, Intent.EXTRA_BCC};
        for (int k = 0; k < row.length; k++) { var a = d.optJSONArray(row[k]); if (a == null) continue; String[] to = new String[a.length()]; for (int n = 0; n < to.length; n++) to[n] = a.optString(n); i.putExtra(name[k], to); }
        i.putExtra(Intent.EXTRA_SUBJECT, d.optString("subject")).putExtra(Intent.EXTRA_TEXT, d.optString("text"));
        Uri u = Uri.parse(url); if (!"mail.google.com".equals(u.getHost())) { for (String[] a : apps(c)) if (matches(a[0], u) && go(c, new Intent(i).setPackage(a[1]))) return true; return false; }   // another app would send it from another address
        return go(c, new Intent(i).setPackage(Grabber.GMAIL)) || go(c, i);
    }
    private static Intent view(Uri u) { return new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); }
    private static boolean go(Context c, Intent i) { try { c.startActivity(i); return true; } catch (RuntimeException e) { return false; } }
}
