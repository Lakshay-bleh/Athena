package in.grabthrow.helper;
import java.util.*;
import java.util.regex.Pattern;

/** Says what one thing a screen is about, in any app, from the pieces of text on it. When it isn't sure it says nothing. No Android in here, so screens can be tested on a computer. */
final class Page {
    /** One piece of text on the screen. size: how tall its letters are, 0 when the app doesn't tell. */
    static final class Bit { String text = "", id = "", hint = "", says = ""; int l, t, r, b; boolean heading, tap, field, spoken, picked, box, button, system, web; float size; Object from;
        int high() { return b - t; } }
    interface Ruler { float size(Bit b); }
    final List<Bit> bits = new ArrayList<>(); int l, t, r, b; float dp = 1; String label = "", window = "", up = ""; boolean login, typing, picker, call;
    String title, search, link;

    private static Pattern p(String s) { return Pattern.compile(s, Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE); }
    private static final Pattern STRONG = p("headline|collaps\\w*title|title\\w*collaps|(product|item|article|story|post|news|song|track|album|artist|playlist|podcast|episode|video|movie|show|book|recipe|place|poi|event|hotel|restaurant|store|shop|merchant|business|property|listing|job|course|doc(ument)?|file|note|page|details?|content|chat|conversation|contact|channel|group|thread)s?_?(details?|page|header|info)?_?(title|name|heading|subject)"),
        WEAK = p("(^|_)(title|heading|subject|name)(_|$|text|view)|title$"), BACK = p("^(navigate up|back|go back|close|collapse|minimi[sz]e|return|previous)\\b.{0,20}$"), BACK_ID = p("(^|_)(up|back|close)(_?(button|btn|icon|arrow|image|view|iv))?$|navigate_up|nav_?back"),
        PLACE = p("url|address"), BUTTON = p("btn|button|icon|lang|voice|mic|clear|close|title"), SHARE = p("^share\\b.{0,30}$"), CLEAR = p("^clear\\b.{0,20}$"),
        SEARCH = p("search|query"), ASKS = p("^(search|find|look|try|ask|type|enter|where|what)\\b.*|.*(\u2026|\\.\\.\\.)$"), DIALOG = p("^(alertTitle|button1|button2|button3|parentPanel)$"),
        /** Names of parts of an app, not of a thing in it. */
        PART = p("(home|feed|for you|following|search( results)?|results( for .*)?|explore|discover|browse|trending|(my |your )?(library|account|profile|orders?|cart|bag|wish ?list|list|activity|downloads?|history|favou?rites|collections?|playlists|purchases)|order (history|details|summary)|watch later|inbox|sent|drafts|spam|trash|archived?|chats?|messages|messaging|conversations|calls|recents?|status|updates|communities|contacts|people|settings|.{0,30} settings|preferences|menu|more( options)?|notifications?|alerts|shopping cart|checkout|payments?|wallet|sign (in|up).*|log ?(in|on).*|register|(create|add) (an? )?(new )?account.*|welcome.*|get started|continue.*|skip|next|done|cancel|ok|saved|bookmarks|categories|all|recommended.*|suggest(ed|ions).*|popular.*|top (stories|picks|rated|charts).*|latest.*|new( arrivals)?|what('|\u2019)?s new|news|today|yesterday|tomorrow|details|(product|item|article|post) ?(details|info(rmation)?)?|description|about( .*)?|overview|summary|contents|reviews?|ratings?.*|comments?|replies|related.*|similar.*|more (from|like|to|in) .*|(you|people|customers) (may|might|also) .*|photos?|videos?|images|shorts|reels|stories|loading.*|please wait.*|error.*|oops.*|something went wrong.*|no (internet|connection|network|results).*|you('|\u2019)?re offline.*|offline|untitled|help( .*)?|share|directions|start|open|install|install(ed|ing).*|play|pause|follow|subscribe|add to .*|buy now|sponsored|ad|advertisement|promoted|see (all|more).*|view (all|more).*|show (all|more).*|read more.*)[.!:\u2026]*");
    private static final Pattern NOISE = p("[^\\p{L}]*|[^\\p{L}]*(\\p{L}{1,3})?[\\s\\d.,:%+/\u2013-]*(\\p{L}{1,2})?|.*https?://\\S+.*|\\S+@\\S+\\.\\S+|(by|von|par) .{2,40}|.*\\b(ago|min read|(k|m|b)? ?(views|likes|followers|subscribers|reviews|ratings|comments|members|online))\\b.{0,20}|last seen.*|(typing|recording).*|updated .*|published .*");
    private static final Pattern FULL = p("https?://[\\w-]+(\\.[\\w-]+)+(:\\d+)?([/?#]\\S*)?"), ADDRESS = p("(https?://)?[\\w-]+(\\.[\\w-]+)*\\.[a-z][a-z-]{1,20}(:\\d+)?([/?#]\\S*)?");

    private static final Pattern PANE = p("\\p{L}+: (\\S.{2,150})");
    static String plain(String s) { return s.toLowerCase(Locale.ROOT).replaceAll("[^\\p{L}\\p{N}\\p{M}]+", " ").trim(); }
    private static String tidy(String s) { return s.replaceAll("[\\p{Cf}\\uFFFC]", "").replaceAll("\\s+", " ").trim(); }
    private float at(Bit x) { return (x.t - t) / (float) Math.max(1, b - t); }
    private boolean bar(Bit x) { return x.t - t < 110 * dp; }   // the bar at the top, with the status line above it
    /** An address in the bar of a browser this app doesn't know by name. */
    String address() { for (Bit x : bits) if ((bar(x) || b - x.b < 130 * dp) && x.r - x.l > (r - l) * .25f && !x.heading && !x.text.contains("@") && ADDRESS.matcher(x.text.trim()).matches()) return x.text.trim(); return null; }

    void judge(Ruler ruler) {
        link(); if (login) return;
        search(); title(ruler);
    }
    /** An address is this page's own when it stands alone in the bar or in a field for it, not when somebody wrote it in a text. */
    private void link() {
        Set<String> all = new LinkedHashSet<>();
        for (Bit x : bits) if (!x.field && FULL.matcher(x.text.trim()).matches() && (bar(x) || p("url|link|address|website").matcher(x.id).find())) all.add(x.text.trim());
        if (all.size() == 1) link = all.iterator().next();
    }
    private void search() {
        if (typing) return;   // not finished
        boolean clear = false, back = back() != null; for (Bit x : bits) if (at(x) < .25f && CLEAR.matcher(x.text).matches()) clear = true;
        for (boolean typed : new boolean[]{true, false}) for (Bit x : bits) {   // the field itself first, then a box that only shows what was asked
            String s = tidy(x.text); if (x.field != typed || x.spoken && !named(x) || x.button || BUTTON.matcher(x.id).find() || at(x) > .3f || s.isEmpty() || s.length() > 120 || s.equals(tidy(x.hint)) || ASKS.matcher(s).matches() || ADDRESS.matcher(s).matches() && s.contains("/")) continue;
            if (x.field ? named(x) || clear : named(x) && (clear || back) && !WEAK.matcher(x.id).find()) { search = s; return; }
        }
    }
    private static boolean named(Bit x) { return !PLACE.matcher(x.id).find() && (SEARCH.matcher(x.id).find() || SEARCH.matcher(x.hint).find()); }
    /** Only a question of the app is there to read, not the page behind it. */
    boolean dialog() { for (Bit x : bits) if (DIALOG.matcher(x.id).matches()) return true; return false; }
    /** The size of the letters when the app doesn't say: how many lines would this text fill in this place? */
    private float guess(Bit x) { for (int k = 1; k < 8; k++) { float z = x.high() / (1.28f * k); if (x.text.length() * .52f * z / k <= x.r - x.l) return z < 44 * dp ? z : 0; } return 0; }
    private Bit back() {
        for (Bit x : bits) if (at(x) < .2f && leads(x)) return x;
        return null;
    }
    /** A way back is shown, so this is not the app's first page. */
    boolean leads() { return back() != null; }
    private boolean leads(Bit x) { return (x.tap || x.spoken) && x.high() < 90 * dp && x.r - x.l < 160 * dp && (BACK.matcher(x.text).matches() || !up.isEmpty() && x.text.equals(up) || BACK_ID.matcher(x.id).find()); }
    private boolean level(Bit x, Bit y) { return Math.abs(x.t + x.b - y.t - y.b) < 60 * dp; }
    /** Buttons often say what they are for: "Directions to the museum", "Share The Long Way Home". */
    private boolean echoed(String q) { if (q.length() < 4) return false; for (Bit x : bits) if ((x.tap || x.spoken) && x.text.length() > q.length() + 2 && x.text.length() < q.length() + 40) { String o = plain(x.text); if (o.endsWith(" " + q) && !NOISE.matcher(x.text).matches()) return true; } return false; }
    private void title(Ruler ruler) {
        int rows = 0, boxes = 0; boolean share = false; Bit back = back(); List<Bit> shares = new ArrayList<>(), leads = new ArrayList<>(); Map<String, Set<String>> same = new HashMap<>();
        int blanks = 0; if (dialog()) return;
        for (Bit x : bits) {
            if (x.field && !named(x)) blanks++;
            if (x.system && x.id.equals("title")) rows++; if (x.box && !x.button) boxes++;
            if (SHARE.matcher(x.text).matches() && (x.tap || x.spoken)) { if (at(x) < .2f) share = true; if (shares.stream().noneMatch(y -> level(x, y))) shares.add(x); } if (leads(x)) leads.add(x);
            if (!x.id.isEmpty() && !x.text.isEmpty()) same.computeIfAbsent(x.id, k -> new HashSet<>()).add(x.text);
        }
        if (rows > 1 || boxes > 2 || blanks > 1) return;   // a page of settings, or a form
        boolean inside = back != null || share || shares.size() == 1; String own = plain(label), named = plain(window); Set<String> tabs = new HashSet<>(); for (Bit x : bits) if (x.picked) tabs.add(plain(x.text));
        List<Bit> all = new ArrayList<>(); Map<Bit, Float> worth = new HashMap<>(); Set<Bit> led = new HashSet<>();
        for (Bit x : bits) {
            String s = tidy(x.text), q = plain(s); if (x.field || x.button || x.box || x.picked || s.length() < 2 || s.length() > 250 || x.high() < 8 * dp || at(x) > .85f || x == back) continue;
            if (q.isEmpty() || q.equals(own) || !own.isEmpty() && own.startsWith(q + " ") || tabs.contains(q) || PART.matcher(s).matches() || NOISE.matcher(s).matches() || SEARCH.matcher(x.id).find()) continue;
            boolean strong = STRONG.matcher(x.id).find(), weak = WEAK.matcher(x.id).find(); if (x.spoken && !x.heading && !strong && !x.web) continue;
            float v = strong ? 5 : weak ? 2 : 0; if (x.heading) v += 3; if (!named.isEmpty() && !named.equals(own) && named.contains(" ") && (named.equals(q) || q.length() > 7 && named.startsWith(q))) v += 3; if (x.web) v += 5; boolean echo = echoed(q); if (echo) v += 4; else if (search != null && q.equals(plain(search))) continue;
            if (same.getOrDefault(x.id, Set.of()).size() > 1 && !x.heading) v -= strong ? 4 : 2;   // rows of a list
            if (x.web && back == null || !x.tap && leads.stream().anyMatch(y -> level(x, y) && x.l < y.l + 60 * dp || y == back && level(x, y))) { v += 2; led.add(x); }
            if (x.tap && !x.heading) v -= 1; if (at(x) > .6f && !echo) v -= 2; if (s.length() > 140) v -= 1;
            worth.put(x, v); all.add(x);
        }
        // Letter sizes are asked only for the few that could be it: every question costs a moment.
        all.sort((x, y) -> { int c = Float.compare(worth.get(y) + Math.min(2, y.high() / dp / 30), worth.get(x) + Math.min(2, x.high() / dp / 30)); return c != 0 ? c : x.t - y.t; }); if (all.size() > 9) all = new ArrayList<>(all.subList(0, 9));
        float most = 0; for (Bit x : all) { if (x.size == 0 && !x.web) x.size = ruler.size(x); if (x.size == 0) x.size = guess(x); most = Math.max(most, x.size); }
        float next = 0; for (Bit x : all) if (x.size < most * .97f) next = Math.max(next, x.size);
        Bit best = null; float top = 0;
        for (Bit x : all) { float z = x.web ? 21 : x.size / dp, v = worth.get(x) + (z >= 21 ? 2 : z >= 17 ? 1 : z > 0 && z < 13.5f ? -2 : 0); if (x.size > 0 && x.size >= most * .97f) v += z >= 21 && most >= next * 1.25f ? 2 : 1; worth.put(x, v); if (best == null || v > top || v == top && x.t < best.t) { best = x; top = v; } }
        java.util.regex.Matcher m = PANE.matcher(tidy(window)); if (back != null && (best == null || top < 6) && m.matches() && !PART.matcher(m.group(1)).matches()) { title = m.group(1); return; }   // "Page: Banyan"
        if (best == null || top < (back != null && share ? 3 : inside || led.contains(best) ? 4 : 7)) return;
        int twins = 0; for (Bit x : all) if (x != best && !plain(x.text).equals(plain(best.text)) && worth.get(x) >= top - .5f && Math.abs(x.size - best.size) < 1.5f * dp && Math.abs(x.l - best.l) < 40 * dp) twins++;
        if (twins > (inside && best.t < b * .5f && (bar(best) || best.heading) ? 1 : 0)) return;   // several alike: a list or a feed
        if (best.web) for (Bit x : all) if (x.heading && x.text.trim().length() > 3 && best.text.trim().startsWith(x.text.trim())) { best = x; break; }   // without the website's own name behind it
        title = tidy(best.text);
    }
    /** For the tests: one line for each piece. What somebody is writing isn't in it. */
    static String line(Bit x) { return String.join("\t", (x.field && !named(x) ? "" : x.text).replaceAll("[\\t\\n]", " "), x.id, x.hint.replaceAll("[\\t\\n]", " "), x.l + "," + x.t + "," + x.r + "," + x.b, (x.heading ? "h" : "") + (x.tap ? "t" : "") + (x.field ? "f" : "") + (x.spoken ? "s" : "") + (x.picked ? "p" : "") + (x.box ? "x" : "") + (x.button ? "b" : "") + (x.system ? "a" : "") + (x.web ? "w" : "") + "-", String.valueOf(x.size)); }
}
