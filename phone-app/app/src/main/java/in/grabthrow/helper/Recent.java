package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.provider.MediaStore;
import android.util.AtomicFile;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The last throws, for looking one up again. Kept only here, in the app's own storage. What is private is never in it: see quiet(). The laptop has the same rules in recent.py. */
final class Recent {
    static final String SENT = "sent", RECEIVED = "received";
    private static final int MOST = 500;
    private static final ExecutorService later = Executors.newSingleThreadExecutor();   // a throw never waits for the list

    enum Quiet {NOTHING, APP, ALL}

    // Pages and mails about signing in, and those with a code in them
    private static final Pattern CODE = Pattern.compile("(?i)passwor[dt]|passcode|passkey|one[- ]?time|\\botp\\b|\\b(verif\\w*|security|login|log-?in|sign-?in|access|confirmation|backup|recovery) codes?\\b|\\bcode\\b.{0,30}\\b\\d{4,8}\\b|\\b\\d{4,8}\\b.{0,30}\\bcode\\b|\\b2fa\\b|two[- ]factor|authenticat|\\b(log|sign)[ -]?in\\b|recovery (key|phrase)|seed phrase|private key");
    private static final Pattern SECRET = Pattern.compile("(?i)[?&#/](\\w*token|code|otp|pass\\w*|pwd|\\w*key|secret|auth\\w*|sess\\w*|sid|sig|signature|ticket|jwt)=|/(log-?in|sign-?in|oauth2?|sso|auth|2fa|otp|verify|reset|password\\w*)([/?#.]|$)|://(login|signin|accounts?|auth|sso|id)\\.|://[^/]*@");
    private static final Pattern MONEY = Pattern.compile("(?i)bank|\\bpay\\b|wallet|\\bupi\\b|authenticat|passw|vault|\\botp\\b");
    // Chats that aren't in apps.json, by their address and by the name of their app
    private static final Pattern TALK = Pattern.compile("(?i)://((web\\.)?(whatsapp|telegram|skype|snapchat)\\.\\w+|messages\\.google\\.com|(www\\.)?messenger\\.com|(www\\.)?instagram\\.com/direct|(\\w+\\.)?discord\\.com/channels|app\\.slack\\.com|teams\\.(live|microsoft|cloud\\.microsoft)\\b|(www\\.)?(x|twitter)\\.com/messages|(www\\.)?linkedin\\.com/messaging|(www\\.)?facebook\\.com/messages|chat\\.google\\.com|mail\\.google\\.com/chat|\\w+\\.signal\\.org)");
    private static final Pattern TALKS = Pattern.compile("(?i)signal|thoughtcrime|whatsapp|telegram|discord|slack|teams|messeng|messaging|skype|element|fractal|snapchat|viber|wechat|tencent\\.mm|wire\\b|threema|session|\\bsms\\b");

    private static SharedPreferences set(Context c) { return c.getSharedPreferences("recent", Context.MODE_PRIVATE); }
    static boolean on(Context c) { return set(c).getBoolean("keep", true); }
    static void on(Context c, boolean yes) { set(c).edit().putBoolean("keep", yes).apply(); }
    static boolean names(Context c) { return set(c).getBoolean("names", false); }
    static long last(Context c) { return set(c).getLong("last", 0); }

    static Quiet quiet(Context c, String url, String app, boolean chat, String... words) {
        if (Links.closed(c, app)) return Quiet.NOTHING;
        for (String w : words) if (CODE.matcher(w).find()) return Quiet.NOTHING;
        if (!url.isEmpty()) {
            Uri u = Uri.parse(url);
            for (String[] a : Links.apps(c)) if (Links.closed(c, a[1]) && Links.matches(a[0], u)) return Quiet.NOTHING;
            if (SECRET.matcher(url).find() || CODE.matcher(Uri.decode(url)).find() || MONEY.matcher(String.valueOf(u.getHost())).find()) return Quiet.NOTHING;
        }
        boolean known = false;
        for (String[] a : Links.apps(c)) known |= a[1].equals(app);
        if (!known) for (String w : new String[]{app, words.length > 0 ? words[0] : ""}) if (MONEY.matcher(w.replaceAll("[._-]", " ")).find()) return Quiet.NOTHING;
        return chat || TALK.matcher(url).find() || url.isEmpty() && (Links.chats(c, app) || TALKS.matcher(app).find()) ? Quiet.APP : Quiet.ALL;
    }

    /** Copied text that may be a password or a code: one word that isn't an ordinary one. */
    static boolean word(String text) {
        String t = text.trim();
        return CODE.matcher(t).find() || !t.matches("(?s).*\\s.*") && !t.matches("\\p{L}?\\p{Ll}*");
    }

    /** Something from the laptop has opened here. */
    static void received(Context c, JSONObject item, List<Uri> files, boolean phone) {
        Context all = c.getApplicationContext();
        List<Uri> saved = new ArrayList<>(files);
        quietly(all, phone, () -> {
            String send = item.optString("send"), url = item.optString("url"), told = item.optString("keep"), label = item.optString("label");
            if (told.equals("no")) return null;
            String app = send.equals("app") ? Links.app(all, item.optString("app"), item.optString("name")) : "", title = item.optString("title").isEmpty() ? label : item.optString("title");
            JSONObject chat = item.optJSONObject("chat");
            if (url.startsWith("athena:call")) return one(RECEIVED, "call", label.isEmpty() ? "Call" : label, "");   // its address holds the key of that one call
            if (url.startsWith("athena:notes/")) {
                Shelf.Book b = Shelf.find(all, Uri.decode(url.split("/")[1]));
                return one(RECEIVED, "notebook", b == null ? "A notebook" : b.name(), url);
            }
            if (send.equals("tabs")) return one(RECEIVED, "tabs", title, "");
            if (send.equals("text")) return word(item.optString("text")) ? null : one(RECEIVED, "text", "Copied text", "");
            String file = saved.isEmpty() || !send.equals("files") ? "" : name(all, saved.get(0));
            Quiet q = quiet(all, url, app, chat != null || told.equals("app"), send.equals("app") ? item.optString("name") : "", title, label, file);
            if (q == Quiet.NOTHING) return null;
            if (q == Quiet.APP) {
                String at = app.isEmpty() && !url.isEmpty() ? Links.chat(all, url) : app;
                return chat(one(RECEIVED, "chat", at == null || at.isEmpty() ? "A chat" : called(all, at, "A chat"), "").put("app", at == null ? "" : at), chat);
            }
            return switch (send) {
                case "link" -> one(RECEIVED, "link", title.isEmpty() ? String.valueOf(Uri.parse(url).getHost()) : title, url);
                case "app" -> one(RECEIVED, "app", item.optString("name", label), "").put("app", app);
                default -> one(RECEIVED, label.isEmpty() ? "picture" : "file", label.isEmpty() ? "A picture" : file.isEmpty() ? label : file + (saved.size() > 1 ? " +" + (saved.size() - 1) : ""), saved.isEmpty() ? "" : saved.get(0).toString());
            };
        });
    }

    /** What was on this screen is on the laptop now. */
    static void sent(Context c, Grabber.What w, boolean phone) {
        if (w == null) return;
        Context all = c.getApplicationContext();
        JSONObject said = w.said;
        quietly(all, phone, () -> made(all, w, said));
    }

    /** It waited, and now it is on the laptop. */
    static void landed(Context c, JSONObject line) { if (line != null) quietly(c.getApplicationContext(), false, () -> new JSONObject(line.toString()).put("at", System.currentTimeMillis())); }

    /** How it reads in the list, or null when nothing may be kept of it. */
    static JSONObject made(Context all, Grabber.What w, JSONObject said) throws JSONException {
        boolean secret = w.secret, paper = w.paper, copy = w.copied > 0;
        if (secret || said.optBoolean("private")) return null;
        if (copy) {   // what it said is never kept
            String text = said.optString("text");
            if (text.isEmpty()) return one(SENT, "file", "Copied file", "");
            return word(text) ? null : one(SENT, "text", "Copied text", "");
        }
        if (paper) return one(SENT, "picture", "A page", "");
        String app = said.optString("app"), label = said.optString("label"), url = said.optString("url", said.optString("link")), file = said.optString("file");
        JSONObject media = said.optJSONObject("media");
        String title = media != null && app.equals(media.optString("app")) ? media.optString("title") : "";
        if (title.isEmpty()) title = said.optString("title", said.optString("name"));
        if (!url.isEmpty() && !url.contains("://")) url = "https://" + url;
        Quiet q = quiet(all, url, app, said.has("chat"), label, title, file);
        if (q == Quiet.NOTHING) return null;
        if (said.optBoolean("call")) return one(SENT, "call", label.isEmpty() ? "Call" : label, "").put("app", app);
        if (q == Quiet.APP) return chat(one(SENT, "chat", label.isEmpty() ? "A chat" : label, "").put("app", app), said.optJSONObject("chat"));
        if (!file.isEmpty()) return one(SENT, "file", file, "").put("app", app);
        if (!url.isEmpty()) return one(SENT, "link", title.isEmpty() ? String.valueOf(Uri.parse(url).getHost()) : title, url).put("app", app);
        return one(SENT, "app", title.isEmpty() ? label : title, "").put("app", app);
    }

    private static JSONObject one(String way, String kind, String title, String open) throws JSONException {
        String t = title.replaceAll("\\s+", " ").trim();
        return new JSONObject().put("way", way).put("kind", kind).put("title", t.length() > 120 ? t.substring(0, 120) : t).put("open", open).put("at", System.currentTimeMillis()).put("n", 1);
    }
    private static JSONObject chat(JSONObject one, JSONObject chat) throws JSONException { return chat == null ? one : one.put("chat", chat.optString("name")); }

    private static String name(Context c, Uri u) {
        try (Cursor q = c.getContentResolver().query(u, new String[]{MediaStore.MediaColumns.DISPLAY_NAME}, null, null, null)) {
            return q != null && q.moveToFirst() && q.getString(0) != null ? q.getString(0) : "";
        } catch (RuntimeException e) {
            return "";
        }
    }
    static String called(Context c, String app, String or) {
        try { return c.getPackageManager().getApplicationLabel(c.getPackageManager().getApplicationInfo(app, 0)).toString(); } catch (Exception e) { return or; }
    }

    private interface Make { JSONObject it() throws Exception; }
    private static void quietly(Context c, boolean phone, Make m) {
        if (!on(c)) return;
        later.execute(() -> {
            try {
                JSONObject one = m.it();
                if (one != null) add(c, phone ? one.put("phone", true) : one);
            } catch (Exception e) {
                Log.w(Catch.TAG, "not in the list: " + e.getClass().getSimpleName());
            }
        });
    }

    // the list itself, the newest first
    private static AtomicFile file(Context c) { return new AtomicFile(new File(c.getFilesDir(), "recent.json")); }

    static synchronized List<JSONObject> all(Context c) {
        List<JSONObject> l = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(new String(file(c).readFully(), StandardCharsets.UTF_8));
            for (int i = 0; i < a.length(); i++) if (a.optJSONObject(i) != null) l.add(a.getJSONObject(i));
        } catch (Exception e) { /* nothing yet */ }
        return l;
    }

    private static void write(Context c, List<JSONObject> l) throws java.io.IOException {
        AtomicFile f = file(c);
        FileOutputStream out = f.startWrite();
        try {
            out.write(new JSONArray(l).toString().getBytes(StandardCharsets.UTF_8));
            f.finishWrite(out);
        } catch (java.io.IOException e) {
            f.failWrite(out);
            throw e;
        }
        set(c).edit().putLong("last", l.isEmpty() ? 0 : l.get(0).optLong("at")).apply();
    }

    static LocalDate day(JSONObject o) { return Instant.ofEpochMilli(o.optLong("at")).atZone(ZoneId.systemDefault()).toLocalDate(); }
    private static boolean same(JSONObject a, JSONObject b) {
        for (String k : new String[]{"way", "kind", "title", "open", "app", "chat", "phone"}) if (!a.optString(k).equals(b.optString(k))) return false;
        return day(a).equals(day(b));
    }

    /** The same thing again on the same day is one line, with the latest time. */
    static synchronized void add(Context c, JSONObject one) throws Exception {
        if (!on(c)) return;
        if (!names(c)) one.remove("chat");
        List<JSONObject> l = all(c);
        for (int i = 0; i < l.size(); i++) if (same(l.get(i), one)) { one.put("n", l.remove(i).optInt("n", 1) + 1); break; }
        l.add(0, one);
        write(c, l.size() > MOST ? l.subList(0, MOST) : l);
    }

    static synchronized void remove(Context c, JSONObject one) {
        List<JSONObject> l = all(c);
        l.removeIf(o -> o.optLong("at") == one.optLong("at") && same(o, one));
        keep(c, l);
    }
    static synchronized void clear(Context c) { keep(c, new ArrayList<>()); }
    static synchronized void names(Context c, boolean yes) {
        set(c).edit().putBoolean("names", yes).apply();
        if (yes) return;
        List<JSONObject> l = all(c);
        for (JSONObject o : l) o.remove("chat");
        keep(c, l);
    }
    private static void keep(Context c, List<JSONObject> l) { try { write(c, l); } catch (java.io.IOException e) { Log.w(Catch.TAG, "list", e); } }
}
