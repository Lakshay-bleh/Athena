package in.grabthrow.helper;

import java.io.UnsupportedEncodingException;
import java.net.URLEncoder;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Where exactly somebody was on a screen, so the other side goes on there. The laptop has the same in spot.py. No Android in here, so it can be tested on a computer. */
final class Spot {
    static final int EARLY = 5, MOST = 20_000;   // seconds from the beginning that aren't worth a jump; characters of a draft
    private static final int WORDS = 12;
    private static final Pattern MAIL = Pattern.compile("[^\\s@,;<>\"()]+@[^\\s@,;<>\"()]+\\.[^\\s@,;<>\"()]+");
    private static final Pattern MODE = Pattern.compile("(?i)(driving|transit|walking|bicycling|cycling) mode\\b.*");

    /** One song, by the name both sides call it. Some put the maker behind the title; then both must also last as long. All in seconds. */
    static boolean same(String a, String b, long lasts, long other) {
        a = Page.plain(a);
        b = Page.plain(b);
        if (a.isEmpty() || b.isEmpty()) return false;
        boolean told = lasts > 0 && other > 0, close = told && Math.abs(lasts - other) <= 2;
        if (a.equals(b)) return close || !told;
        return close && Math.min(a.length(), b.length()) > 3 && (a.startsWith(b) || b.startsWith(a));
    }

    /** The address of these words on a page, as browsers know it. Pages that use this part of the address themselves are left alone. */
    static String words(String url, String text) {
        String t = text.trim().replaceAll("\\s+", " ");
        int hash = url.indexOf('#');
        String name = hash < 0 ? "" : url.substring(hash + 1);
        if (t.split(" ").length < 4 || t.length() > 300 || name.matches("[!/].*|.*[=&].*|.*:~:.*") || !Thing.web(url)) return url;
        return url + (hash < 0 ? "#" : "") + ":~:text=" + code(t).replace("-", "%2D");
    }

    private static String code(String s) {
        try {
            return URLEncoder.encode(s, "UTF-8").replace("+", "%20");
        } catch (UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }

    /** The first words of the line nearest to the middle of a web page. Null when they stand there twice, because then they could lead to the wrong place. */
    static String middle(Page p) {
        Page.Bit best = null;
        int mid = (p.t + p.b) / 2, high = p.b - p.t;
        for (Page.Bit x : p.bits) {
            if (x.field || x.tap || x.button || x.spoken || x.web || x.t < p.t + high * .2f || x.t > p.t + high * .85f || x.high() < 8 * p.dp || first(x.text) == null) continue;
            if (best == null || Math.abs(x.t - mid) < Math.abs(best.t - mid)) best = x;
        }
        if (best == null) return null;
        String words = first(best.text);
        for (Page.Bit x : p.bits) if (x != best && !x.web && x.text.replaceAll("\\s+", " ").contains(words)) return null;
        return words;
    }

    private static String first(String s) {
        String[] w = s.trim().split("\\s+");
        if (w.length < 4 || s.replaceAll("[^\\p{L}]", "").length() < 12) return null;
        return String.join(" ", java.util.Arrays.copyOf(w, Math.min(WORDS, w.length)));
    }

    /** Start, stops, destination and way of travel from the page of Google Maps that shows a way, or null. Read only in English; with another language the destination goes along as before. */
    static JSONObject way(Page p) throws JSONException {
        List<Page.Bit> rows = new ArrayList<>();
        String mode = null;
        for (Page.Bit x : p.bits) {
            if (!x.spoken && x.says.endsWith(", " + x.text)) rows.add(x);
            Matcher m = MODE.matcher(x.says);
            if (x.picked && m.matches()) mode = m.group(1).toLowerCase(Locale.ROOT).replaceFirst("^cycling", "bicycling");
        }
        rows.sort((a, b) -> a.t - b.t);
        int n = rows.size();
        if (n < 2 || !rows.get(0).says.startsWith("Start location, ") || !rows.get(n - 1).says.startsWith("Destination, ")) return null;
        JSONArray over = new JSONArray();
        for (Page.Bit x : rows.subList(1, n - 1)) over.put(x.text);
        JSONObject way = new JSONObject().put("to", rows.get(n - 1).text);
        if (!rows.get(0).text.equals("Your location")) way.put("from", rows.get(0).text);   // left out, it is wherever the other device is
        if (over.length() > 0) way.put("over", over);
        if (mode != null) way.put("mode", mode);
        return way;
    }

    /** The address that opens this way on any device. */
    static String route(JSONObject way) {
        StringBuilder u = new StringBuilder("https://www.google.com/maps/dir/?api=1");
        if (way.has("from")) u.append("&origin=").append(code(way.optString("from")));
        u.append("&destination=").append(code(way.optString("to")));
        JSONArray over = way.optJSONArray("over");
        List<String> stops = new ArrayList<>();
        for (int i = 0; over != null && i < over.length(); i++) stops.add(over.optString(i));
        if (!stops.isEmpty()) u.append("&waypoints=").append(code(String.join("|", stops)));
        if (way.has("mode")) u.append("&travelmode=").append(way.optString("mode"));
        return u.toString();
    }

    /** The page of Gmail on which a mail is written has a field for the subject; an opened mail only shows it. */
    static Page.Bit subject(Page p) {
        for (Page.Bit x : p.bits) if (x.field && x.id.equals("subject")) return x;
        return null;
    }

    /** The mail as far as it is written, or null when there is nothing in it. */
    static JSONObject letter(Page p) throws JSONException {
        Page.Bit subject = subject(p), text = null;
        if (subject == null) return null;
        List<Page.Bit> labels = new ArrayList<>();
        for (Page.Bit x : p.bits) {
            if (x.field && x != subject && x.t >= subject.b - 4 * p.dp && !x.text.equals(x.hint) && (text == null || x.text.length() > text.text.length())) text = x;
            if (!x.field && x.text.matches("(?i)(from|to|cc|bcc):?") && x.t < subject.t) labels.add(x);
        }
        labels.sort((a, b) -> a.t - b.t);
        JSONObject mail = new JSONObject();
        for (Page.Bit x : p.bits) {
            if (x.t >= subject.t || x.id.contains("from")) continue;
            String row = "to";
            for (Page.Bit l : labels) if (l.t <= x.t + x.high() / 2) row = l.text.toLowerCase(Locale.ROOT).replace(":", "");
            if (row.equals("from")) continue;   // your own address
            for (Matcher m = MAIL.matcher(x.text + " " + x.says); m.find(); ) {
                JSONArray to = mail.optJSONArray(row);
                if (to == null) mail.put(row, to = new JSONArray());
                boolean there = false;
                for (int i = 0; i < to.length(); i++) there |= to.optString(i).equals(m.group());
                if (!there) to.put(m.group());
            }
        }
        if (!subject.text.trim().isEmpty() && !subject.text.equals(subject.hint)) mail.put("subject", most(subject.text));
        if (text != null && !text.text.trim().isEmpty()) mail.put("text", most(text.text));
        return mail.length() == 0 ? null : mail;
    }

    static String most(String s) { return s.length() > MOST ? s.substring(0, MOST) : s; }

    /** What else the other phone needs, next to the address. Nothing that somebody is writing: that goes only to one's own laptop. */
    static void more(JSONObject what, JSONObject item) throws JSONException {
        JSONObject m = what.optJSONObject("media");
        if (m != null && m.optString("app").equals(what.optString("app")) && m.optLong("at") > EARLY * 1000L && !m.optString("title").isEmpty())
            item.put("song", m.optString("title")).put("at", m.optLong("at") / 1000).put("long", m.optLong("long") / 1000);
        if (what.has("words")) item.put("words", what.optString("words"));
    }

    /** The same from somebody else's phone. */
    static void safe(JSONObject from, JSONObject to) throws JSONException {
        long at = from.optLong("at"), lasts = from.optLong("long");
        if (at > EARLY && at < 1_000_000) to.put("at", at).put("long", Math.max(0, lasts)).put("song", Thing.brief(from.optString("song"), 300));
        if (from.has("words")) to.put("words", Thing.brief(from.optString("words"), 300));
    }
}
