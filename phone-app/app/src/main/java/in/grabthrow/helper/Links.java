package in.grabthrow.helper;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;

/** Opens a link in its own app when that app is installed, otherwise in the browser. */
final class Links {
    /** site (and optional path start), app, and whether opening just the app is better than the website. */
    static final String[][] APPS = {
        {"mail.google.com", "com.google.android.gm", "home"}, {"web.whatsapp.com", "com.whatsapp", "home"}, {"web.whatsapp.com", "com.whatsapp.w4b", "home"},
        {"web.telegram.org", "org.telegram.messenger", "home"}, {"calendar.google.com", "com.google.android.calendar", "home"},
        {"outlook.live.com", "com.microsoft.office.outlook", "home"}, {"outlook.office.com", "com.microsoft.office.outlook", "home"},
        {"messages.google.com", "com.google.android.apps.messaging", "home"}, {"app.slack.com", "com.Slack", "home"}, {"teams.microsoft.com", "com.microsoft.teams", "home"},
        {"keep.google.com", "com.google.android.keep", "home"}, {"photos.google.com", "com.google.android.apps.photos", "home"},
        {"docs.google.com/document", "com.google.android.apps.docs.editors.docs", ""}, {"docs.google.com/spreadsheets", "com.google.android.apps.docs.editors.sheets", ""},
        {"docs.google.com/presentation", "com.google.android.apps.docs.editors.slides", ""}, {"drive.google.com", "com.google.android.apps.docs", ""},
        {"meet.google.com", "com.google.android.apps.tachyon", ""}, {"google.com/maps", "com.google.android.apps.maps", ""}, {"maps.google.com", "com.google.android.apps.maps", ""},
        {"music.youtube.com", "com.google.android.apps.youtube.music", ""}, {"youtube.com", "com.google.android.youtube", ""}, {"youtu.be", "com.google.android.youtube", ""},
        {"open.spotify.com", "com.spotify.music", ""}, {"instagram.com", "com.instagram.android", ""}, {"x.com", "com.twitter.android", ""}, {"twitter.com", "com.twitter.android", ""},
        {"linkedin.com", "com.linkedin.android", ""}, {"facebook.com", "com.facebook.katana", ""}, {"reddit.com", "com.reddit.frontpage", ""}, {"github.com", "com.github.android", ""},
        {"amazon.in", "in.amazon.mShop.android.shopping", ""}, {"flipkart.com", "com.flipkart.android", ""}, {"netflix.com", "com.netflix.mediaclient", ""},
        {"primevideo.com", "com.amazon.avod.thirdpartyclient", ""}, {"hotstar.com", "in.startv.hotstar", ""}, {"discord.com", "com.discord", ""},
        {"notion.so", "notion.id", ""}, {"chatgpt.com", "com.openai.chatgpt", ""}, {"claude.ai", "com.anthropic.claude", ""}, {"zoom.us", "us.zoom.videomeetings", ""},
    };

    static boolean matches(String rule, Uri u) {
        int s = rule.indexOf('/'); String site = s < 0 ? rule : rule.substring(0, s), path = s < 0 ? "" : rule.substring(s);
        String h = u.getHost() == null ? "" : u.getHost().toLowerCase(java.util.Locale.ROOT), p = u.getPath() == null ? "" : u.getPath();
        return (h.equals(site) || h.endsWith("." + site)) && (path.isEmpty() || p.equals(path) || p.startsWith(path + "/"));
    }

    /** Returns how it was opened. Throws only if even the browser failed. */
    static String open(Context c, String url) { return open(c, url, ""); }
    /** An opened mail has no link its app accepts, but the app can be asked to find it. title: "Subject - me@x.com - Gmail" */
    /** The app on this phone for an app on the laptop: the known one, else the one with the same name. Empty when there is none. */
    static String app(Context c, String known, String name) {
        android.content.pm.PackageManager m = c.getPackageManager(); if (!known.isEmpty() && m.getLaunchIntentForPackage(known) != null) return known;
        String n = plain(name); if (n.length() < 3) return "";
        for (var a : m.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) if (plain(a.loadLabel(m).toString()).equals(n)) return a.activityInfo.packageName;
        return "";
    }
    static String plain(String s) { return s.toLowerCase(java.util.Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]", "").replaceAll("(desktop|web|latest)$", ""); }
    static String subject(Uri u, String title) {
        String f = u.getFragment(); if (!"mail.google.com".equals(u.getHost()) || f == null || title == null || !f.matches("[^?]*/[A-Za-z0-9]{16,}.*")) return null;
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("^(.+) - \\S+@\\S+ - .*$").matcher(title); return m.matches() ? m.group(1).replace('"', ' ').trim() : null;
    }
    static String open(Context c, String url, String title) {
        Uri u = Uri.parse(url); String mail = subject(u, title);
        if (mail != null && go(c, new Intent("com.google.android.gms.actions.SEARCH_ACTION").setPackage("com.google.android.gm").putExtra("query", "subject:\"" + mail + "\"").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))) return "mail";
        for (String[] a : APPS) {
            if (!matches(a[0], u)) continue;
            if (go(c, view(u).setPackage(a[1]))) return "app link " + a[1];
            Intent home = a[2].isEmpty() ? null : c.getPackageManager().getLaunchIntentForPackage(a[1]);
            if (home != null && go(c, home.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))) return "app home " + a[1];
        }
        if (Build.VERSION.SDK_INT >= 30 && go(c, view(u).addFlags(Intent.FLAG_ACTIVITY_REQUIRE_NON_BROWSER))) return "some app";
        c.startActivity(view(u)); return "browser";
    }
    private static Intent view(Uri u) { return new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); }
    private static boolean go(Context c, Intent i) { try { c.startActivity(i); return true; } catch (RuntimeException e) { return false; } }
}
