package in.grabthrow.helper;

import java.net.URI;
import java.net.URLEncoder;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Turns what one phone says it shows into what the other can open, and looks through everything that arrives. No Android in here, so it can be tested on a computer. */
final class Thing {
    /** It can't be moved. The text is for a person; {from} is the phone it is on. */
    static final class Stays extends Exception {
        Stays(String why) { super(why); }
    }

    /** Finds the very video: title, channel, where it is and how long it lasts, both in seconds. */
    interface Videos { String find(String title, String who, long at, long lasts, boolean music); }

    private static final Set<String> TUBES = Set.of("com.google.android.youtube", "com.google.android.apps.youtube.music");
    private static final Pattern MEET = Pattern.compile("[a-z]{3}-[a-z]{4}-[a-z]{3}");
    private static final Pattern CALLS = Pattern.compile("(.+\\.)?(zoom\\.us|teams\\.microsoft\\.com|teams\\.live\\.com|teams\\.cloud\\.microsoft|webex\\.com|meet\\.jit\\.si)");

    /** known: this app in apps.json, or an empty object. */
    static JSONObject of(JSONObject what, JSONObject known, Videos videos) throws Stays, JSONException {
        String app = what.optString("app"), label = what.optString("label");
        if (what.optBoolean("home")) throw new Stays("Only the home screen is open on {from}. Open something first.");
        JSONObject item = new JSONObject().put("t", "item").put("label", label);
        if (what.has("copied")) return copied(what, item);
        if (what.has("paper")) return page(what, item);
        if (app.isEmpty()) throw new Stays("{from} couldn't tell which app is open. Try again.");

        JSONObject itself = item.put("send", "app").put("app", app).put("name", label);
        if (what.optBoolean("private")) return itself;   // which app it is, and nothing else
        String meeting = meeting(what.optString("meeting"));
        if (meeting != null) return link(item, meeting, "");
        if (what.optBoolean("call")) throw new Stays("Calls can't move between phones yet. It goes on on {from}.");
        if (what.has("file")) return more(what, item).put("send", "files").put("name", name(what.getString("file"))).put("size", what.optLong("size")).put("page", what.optInt("page"));
        String page = address(what);
        if (page != null) return more(what, link(item, page, what.optString("window")));
        if (what.has("chat")) return itself.put("chat", what.getJSONObject("chat"));
        if ("ask".equals(what.optString("lost"))) throw new Stays("Open Athena on {from} and tap \"Find the PDF you're reading\" first.");
        if ("slow".equals(what.optString("lost"))) throw new Stays("{from} is still looking for this file. Try again in a moment.");
        if (what.has("lost")) throw new Stays("This file isn't saved on {from}. Download it there first.");
        String place = place(what, known, videos);
        return more(what, place == null ? itself : link(item, place, what.optString("subject").isEmpty() ? "" : what.optString("subject") + " - me@gmail.com - Gmail"));
    }

    private static JSONObject more(JSONObject what, JSONObject item) throws JSONException {
        Spot.more(what, item);
        return item;
    }

    private static JSONObject page(JSONObject what, JSONObject item) throws Stays, JSONException {
        switch (what.optString("paper")) {
            case "none": throw new Stays("Take the picture of the page on {from} first, then throw it.");
            case "reading": throw new Stays("{from} is still reading the page. Throw it again in a moment.");
            case "text": return item.put("send", "text").put("text", what.optString("text"));
            default: return item.put("send", "files").put("name", "Page.jpg").put("shot", true);
        }
    }

    /** What was just copied: a link opens there, words are ready to paste, a file opens. */
    private static JSONObject copied(JSONObject what, JSONObject item) throws Stays, JSONException {
        String text = what.optString("text");
        if (web(text.trim())) return link(item, text.trim(), "");
        if (!text.isEmpty()) return item.put("send", "text").put("text", text);
        if (!what.has("file")) throw new Stays("What you copied on {from} did not come through. Try again.");
        return item.put("send", "files").put("name", name(what.getString("file"))).put("size", what.optLong("size"));
    }

    private static JSONObject link(JSONObject item, String url, String title) throws JSONException {
        item.remove("app");
        item.remove("name");
        return item.put("send", "link").put("url", url).put("title", title);
    }

    private static String meeting(String m) {
        if (MEET.matcher(m).matches()) return "https://meet.google.com/" + m;
        return web(m) && m.startsWith("https://") && CALLS.matcher(URI.create(m).getHost()).matches() ? m : null;
    }

    /** The page's own address. A link on the screen wins over an address that names only its site. */
    private static String address(JSONObject what) {
        String url = whole(what.optString("url")), link = whole(what.optString("link")), site = whole(what.optString("site"));
        if (url != null && link != null && bare(url) && !bare(link) && host(url).equals(host(link))) return link;
        return url != null ? url : link != null ? link : site;
    }

    private static String whole(String u) {
        u = u.trim();
        if (!u.isEmpty() && !u.matches("(?i)https?://.*")) u = "https://" + u;
        return web(u) && URI.create(u).getHost().contains(".") ? u : null;
    }

    private static boolean bare(String u) {
        URI i = URI.create(u);
        return (i.getPath() == null || i.getPath().length() < 2) && i.getQuery() == null && i.getFragment() == null;
    }

    private static String host(String u) { return URI.create(u).getHost().toLowerCase(Locale.ROOT).replaceFirst("^www\\.", ""); }

    /** Apps that say no address: what plays there, else the thing by its name through the app's own search. */
    private static String place(JSONObject what, JSONObject known, Videos videos) {
        String app = what.optString("app"), title = tidy(what.optString("title"));
        JSONObject m = what.optJSONObject("media");
        if (m != null && m.optString("app").equals(app) && !m.optString("title").isEmpty()) {
            for (String k : new String[]{"uri", "id"}) if (on(m.optString(k), known)) return m.optString(k);
            Matcher song = Pattern.compile("spotify:(track|episode):(\\w+)").matcher(m.optString("id") + " " + m.optString("uri"));
            if (app.equals("com.spotify.music") && song.find()) return "https://open.spotify.com/" + song.group(1) + "/" + song.group(2);
            if (TUBES.contains(app)) return videos.find(m.optString("title"), m.optString("artist"), m.optLong("at") / 1000, m.optLong("long") / 1000, app.contains("music"));
            title = tidy(m.optString("title") + " " + m.optString("artist"));
        }
        if (what.has("way")) return Spot.route(what.optJSONObject("way"));
        if (known.optBoolean("exact")) title = "";   // one song or product is meant, and a list of similar ones isn't it
        // Links finds the mail again by its subject, which it takes from the title an opened mail has on the website.
        if (app.equals("com.google.android.gm") && !what.optString("subject").isEmpty()) return "https://mail.google.com/mail/u/0/#inbox/" + "x".repeat(16);
        if (!title.isEmpty() && what.optBoolean("route") && known.has("route")) return fill(known.optString("route"), title);
        if (title.isEmpty()) title = tidy(what.optString("search"));
        return title.isEmpty() || !known.has("find") ? null : fill(known.optString("find"), title);
    }

    private static boolean on(String url, JSONObject known) {
        JSONArray sites = known.optJSONArray("sites");
        if (sites == null || !url.startsWith("https://") || !web(url) || bare(url)) return false;
        String h = host(url);
        for (int i = 0; i < sites.length(); i++) {
            String s = sites.optString(i).split("/")[0];
            if (h.equals(s) || h.endsWith("." + s)) return true;
        }
        return false;
    }

    private static String fill(String template, String q) {
        String before = template.split("%s")[0];
        if (!before.contains("?") && !before.contains("#")) q = q.replace('/', ' ');
        try {
            return template.replace("%s", URLEncoder.encode(q, "UTF-8").replace("+", "%20"));
        } catch (java.io.UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String tidy(String s) { return s.replaceAll("[\\p{Cntrl}\\p{So}\\p{Cs}\\p{Cf}]", " ").replaceAll("\\s+", " ").trim(); }

    // What arrives is somebody else's word, so only what is expected here gets through.

    static boolean web(String url) {
        if (url.length() > 4000 || !url.matches("(?i)https?://[^\\s\\p{Cntrl}\"<>\\\\]+")) return false;
        try {
            String h = URI.create(url).getHost();
            return h != null && !h.isEmpty() && URI.create(url).getUserInfo() == null;
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    /** The first page of a website or its inbox. An app that only opens is at the same place then. */
    static boolean front(String url) {
        try {
            URI u = URI.create(url);
            String path = u.getPath() == null ? "" : u.getPath(), part = u.getFragment() == null ? "" : u.getFragment();
            return u.getQuery() == null && path.matches("(/(u|mail|\\d|inbox|home|feed|app|files|zm|v2|web|))*") && part.matches("[!/]*(inbox|home)?/?");
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    /** A file name that stays in its folder. */
    static String name(String s) {
        String n = s.replaceAll("[/\\\\:*?\"<>|\\p{Cntrl}\\p{Cf}]", "_").replaceAll("^[.\\s]+", "").trim();
        if (n.length() > 120) {
            int dot = n.lastIndexOf('.');
            String end = dot > 0 && n.length() - dot < 10 ? n.substring(dot) : "";
            n = n.substring(0, 120 - end.length()) + end;
        }
        return n.isEmpty() ? "File" : n;
    }

    /** The item with only the fields known here, or null when it isn't one this phone should open. */
    static JSONObject safe(JSONObject j) throws JSONException {
        String send = j.optString("send"), app = j.optString("app");
        JSONObject s = new JSONObject().put("t", "item").put("send", send).put("label", brief(j.optString("label"), 120));
        if (!send.equals("text")) Spot.safe(j, s);
        switch (send) {
            case "link":
                return web(j.optString("url")) ? s.put("url", j.getString("url")).put("title", brief(j.optString("title"), 300)) : null;
            case "text":
                String t = j.optString("text");
                return t.isEmpty() || t.length() > 400_000 ? null : s.put("text", t);
            case "tabs":
                JSONArray urls = j.optJSONArray("urls"), good = new JSONArray();
                for (int i = 0; urls != null && i < urls.length() && i < Tabs.MOST; i++) if (web(urls.optString(i))) good.put(urls.getString(i));
                return good.length() == 0 || good.length() != urls.length() ? null : s.put("urls", good).put("front", Math.max(0, j.optInt("front"))).put("title", brief(j.optString("title"), 80));
            case "files":
                long size = j.optLong("size");
                return size < 0 ? null : s.put("name", name(j.optString("name"))).put("size", size).put("page", Math.max(0, j.optInt("page")));
            case "app":
                if (!app.matches("[A-Za-z]\\w*(\\.\\w+)+") || app.length() > 200) return null;
                s.put("app", app).put("name", brief(j.optString("name"), 80));
                JSONObject chat = j.optJSONObject("chat");
                if (chat != null && !chat.optString("name").trim().isEmpty()) s.put("chat", chat(chat));
                return s;
            default:
                return null;
        }
    }

    private static JSONObject chat(JSONObject c) throws JSONException {
        JSONArray seen = new JSONArray(), all = c.optJSONArray("seen");
        for (int i = 0; all != null && i < all.length() && seen.length() < 14; i++) if (all.optString(i).matches("[0-9a-f]{16}")) seen.put(all.getString(i));
        JSONObject one = new JSONObject().put("name", brief(c.optString("name"), 200)).put("seen", seen);
        return c.optString("id").matches("\\+?\\d{5,15}") ? one.put("id", c.getString("id")) : one;   // a phone number is the same on every phone
    }

    static String brief(String s, int most) {
        String n = s.replaceAll("\\p{Cntrl}", " ").trim();
        return n.length() > most ? n.substring(0, most) : n;
    }

    /** The results page of YouTube, as {id, title, channel, seconds} for each video. */
    static java.util.List<String[]> videos(String page) {
        java.util.List<String[]> all = new java.util.ArrayList<>();
        int from = page.indexOf("var ytInitialData = "), to = from < 0 ? -1 : page.indexOf(";</script>", from);
        if (to < 0) return all;
        try {
            walk(new JSONObject(page.substring(from + 20, to)), all);
        } catch (JSONException e) { /* it looks different today */ }
        return all;
    }

    private static void walk(Object o, java.util.List<String[]> all) {
        if (o instanceof JSONArray) {
            for (int i = 0; i < ((JSONArray) o).length(); i++) walk(((JSONArray) o).opt(i), all);
        } else if (o instanceof JSONObject) {
            JSONObject j = (JSONObject) o, v = j.optJSONObject("videoRenderer");
            if (v != null && v.optString("videoId").matches("[\\w-]{11}")) all.add(new String[]{v.optString("videoId"), runs(v.optJSONObject("title")), runs(v.optJSONObject("ownerText")), String.valueOf(seconds(v.optJSONObject("lengthText")))});
            for (java.util.Iterator<String> k = j.keys(); k.hasNext(); ) walk(j.opt(k.next()), all);
        }
    }

    private static String runs(JSONObject o) {
        StringBuilder b = new StringBuilder();
        JSONArray r = o == null ? null : o.optJSONArray("runs");
        for (int i = 0; r != null && i < r.length(); i++) b.append(r.optJSONObject(i) == null ? "" : r.optJSONObject(i).optString("text"));
        return b.toString();
    }

    private static long seconds(JSONObject o) {
        String clock = o == null ? "" : o.optString("simpleText");
        if (!clock.matches("\\d+(:\\d\\d)*")) return 0;
        long n = 0;
        for (String p : clock.split(":")) n = n * 60 + Long.parseLong(p);
        return n;
    }

    /** The one video with this title and maker, or null: never a wrong one. A song's artist may have a channel with another name, so there its length decides. */
    static String same(java.util.List<String[]> found, String title, String who, long lasts, boolean music) {
        String second = null;
        for (String[] v : found) {
            if (!plain(v[1]).equals(plain(title))) continue;
            if (who.isEmpty() || maker(v[2]).equals(maker(who))) return v[0];
            if (music && lasts > 0 && Math.abs(Long.parseLong(v[3]) - lasts) <= 1 && second == null) second = v[0];
        }
        return second;
    }

    private static String maker(String s) { return plain(s.replaceFirst(" - Topic$", "")); }

    private static String plain(String s) { return s.toLowerCase(Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]+", " ").trim(); }
}
