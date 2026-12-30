package in.grabthrow.helper;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * The chat that is open in an app, and the way back to it: by its own number or address, never by looking for a name.
 * Two people can have the same name, so fingerprints of the messages on the screen go along; the messages themselves never do.
 */
final class Chat {
    private static final int TEXTS = 14;

    static String plain(String s) {
        String l = Normalizer.normalize(s, Normalizer.Form.NFC).toLowerCase(Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]", "");
        return l.isEmpty() ? s.replaceAll("\\s", "") : l;
    }

    static String mark(String s) {
        try {
            byte[] h = MessageDigest.getInstance("SHA-256").digest(plain(s).getBytes("UTF-8"));
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < 8; i++) b.append(String.format(Locale.ROOT, "%02x", h[i]));
            return b.toString();
        } catch (Exception e) {
            throw new IllegalStateException(e);   // every phone has these
        }
    }

    static final String MESSAGES = "com.google.android.apps.messaging";
    private static final Pattern FILL = Pattern.compile("[\\s().\\-\\u2010-\\u2015\\p{Cf}]");

    /** A phone number as it is dialled, or null when this is something else, such as a name. */
    static String number(String s) {
        String n = FILL.matcher(s).replaceAll("");
        return n.matches("\\+?\\d{5,15}") ? n : null;
    }

    /** The address that leads to this very chat in the app, or null when the laptop couldn't tell which it was. */
    static String address(String app, String id) {
        if (app.startsWith("org.telegram.messenger") && id.matches("-?\\d{1,19}")) return "tg://openmessage?" + (id.startsWith("-") ? "chat_id=" + id.substring(1) : "user_id=" + id);
        if (app.equals("com.instagram.android") && id.matches("@[A-Za-z0-9._]{1,30}")) return "https://ig.me/m/" + id.substring(1);
        if (app.equals("com.instagram.android") && id.matches("t/\\d{5,40}")) return "https://www.instagram.com/direct/" + id + "/";
        if (app.equals("com.microsoft.teams") && id.matches("19:[\\w.-]{1,200}@(thread\\.v2|unq\\.gbl\\.spaces)")) return "https://teams.microsoft.com/l/chat/" + id + "/conversations";
        if (app.equals(MESSAGES) && id.matches("\\+?\\d{5,15}")) return "smsto:" + id;   // only opens the chat, with an empty line to write in
        return null;
    }

    /** What opens the very chat, or null. */
    static Intent exact(String app, String id) {
        if (app.startsWith("com.whatsapp") && id.matches("\\d{5,20}(-\\d{5,20})?@(s\\.whatsapp\\.net|g\\.us)")) return new Intent("com.whatsapp.Conversation").setPackage(app).putExtra("jid", id);
        String to = address(app, id);
        if (to == null) return null;
        return to.startsWith("smsto:") ? new Intent(Intent.ACTION_SENDTO, Uri.parse(to)).setPackage(app) : new Intent(Intent.ACTION_VIEW, Uri.parse(to)).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(app);
    }

    private static boolean says(String s) { return s.replaceAll("[^\\p{L}]", "").length() > 3; }

    /** The box to write in, at the bottom. */
    static Page.Bit box(Page p, String app) {
        Page.Bit box = null;
        for (Page.Bit x : p.bits) if ((x.field || app.equals(MESSAGES) && x.id.startsWith("Compose")) && x.b > p.t + (p.b - p.t) * (p.typing ? .35f : .7f) && (box == null || x.b > box.b)) box = x;
        return box;
    }

    /** What is half written in it, or null. In Google Messages the lowest thing can be a button, and its words are only what a screen reader says. */
    static String draft(Page p, String app) {
        Page.Bit box = box(p, app);
        return box == null || !box.field || box.text.trim().isEmpty() || box.text.equals(box.hint) ? null : box.text;
    }

    /** What the laptop needs to open this chat, or null when the screen isn't a chat: one has a name on top and a box to write in at the bottom. */
    static JSONObject of(Page p, String app) throws JSONException {
        Page.Bit box = box(p, app), name = null;
        String number = null;
        if (box == null) return null;   // Google Messages doesn't say that its line is one to write in, only what the buttons beside it are
        Page.Bit back = app.equals(MESSAGES) ? p.back() : null;
        if (back != null) for (Page.Bit x : p.bits) {   // somebody who isn't in the contacts: the number stands beside the way back, where the name would. A code in a message stands lower
            String n = x.field || (x.t + x.b) / 2 < back.t || (x.t + x.b) / 2 > back.b ? null : number(x.text);
            if (n == null || n.equals(number)) continue;
            if (number != null) return null;   // two of them: a group
            number = n;
            name = x;
        }
        if (name == null && p.title == null) return null;
        for (Page.Bit x : p.bits) if (name == null && plain(x.text).equals(plain(p.title)) && x.b - p.t < 130 * p.dp) name = x;
        if (name == null) return null;
        JSONArray seen = new JSONArray();
        List<Page.Bit> said = new ArrayList<>();
        for (Page.Bit x : p.bits) if (x != box && !x.spoken && x.t > name.b + 8 * p.dp && x.b <= box.t + 4 * p.dp && says(x.text)) said.add(x);
        said.sort((a, b) -> a.t - b.t);
        for (Page.Bit x : said.subList(Math.max(0, said.size() - TEXTS), said.size())) seen.put(mark(x.text));
        JSONObject chat = new JSONObject().put("name", number == null ? p.title : name.text.trim()).put("seen", seen);
        if (number != null) chat.put("id", number);
        for (Page.Bit x : p.bits) if (x != name && x.t >= name.t + 8 * p.dp && x.b < name.b + 40 * p.dp && Math.abs(x.l - name.l) < 24 * p.dp && x.text.matches("(?!online$|typing)[a-z0-9_][a-z0-9._]{1,28}[a-z0-9_]")) chat.put("user", x.text);   // Instagram's own name of this person, under the one they gave themselves
        return chat;
    }

    /** Puts what was typed on the laptop into the box of this very chat. It is never sent, and never written over something. */
    static void write(String app, String name, String text, Runnable failed) {
        new Thread(() -> {
            long end = SystemClock.uptimeMillis() + 15_000;
            while (SystemClock.uptimeMillis() < end) {
                SystemClock.sleep(250);
                Grabber g = Grabber.eyes();
                AccessibilityNodeInfo root = g == null ? null : g.getRootInActiveWindow();
                if (root == null || !app.contentEquals(root.getPackageName() == null ? "" : root.getPackageName())) continue;
                try {
                    Page p = g.page(root);
                    JSONObject here = of(p, app);
                    if (here == null || !plain(here.getString("name")).equals(plain(name))) continue;
                    Page.Bit box = box(p, app);
                    if (box.text.equals(text)) return;   // the app had it already
                    if (!box.text.trim().isEmpty() && !box.text.equals(box.hint)) break;
                    Bundle b = new Bundle();
                    b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
                    if (((AccessibilityNodeInfo) box.from).performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b)) return;
                } catch (RuntimeException | JSONException e) {
                    android.util.Log.w(Catch.TAG, "write " + e.getClass().getSimpleName());   // the screen changed while it was read
                }
            }
            failed.run();
        }, "write").start();
    }
}
