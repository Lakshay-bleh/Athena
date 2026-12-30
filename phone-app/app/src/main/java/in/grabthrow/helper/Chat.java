package in.grabthrow.helper;

import android.content.Context;
import android.content.Intent;
import android.graphics.Rect;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * The chat that is open in an app, and the way back to it. The laptop does the same on the app's website.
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

    /** Apps in which every chat has a number or name of its own, the same on both sides. */
    static boolean numbered(String app) { return app.startsWith("com.whatsapp") || app.startsWith("org.telegram.messenger") || app.equals("com.instagram.android"); }

    /** What opens the very chat, or null when the laptop couldn't tell which it was. */
    static Intent exact(String app, String id) {
        if (app.startsWith("com.whatsapp") && id.matches("\\d{5,20}(-\\d{5,20})?@(s\\.whatsapp\\.net|g\\.us)")) return new Intent("com.whatsapp.Conversation").setPackage(app).putExtra("jid", id);
        String to = null;
        if (app.startsWith("org.telegram.messenger") && id.matches("-?\\d{1,19}")) to = "tg://openmessage?" + (id.startsWith("-") ? "chat_id=" + id.substring(1) : "user_id=" + id);
        if (app.equals("com.instagram.android") && id.matches("@[A-Za-z0-9._]{1,30}")) to = "https://ig.me/m/" + id.substring(1);
        if (app.equals("com.instagram.android") && id.matches("t/\\d{5,40}")) to = "https://www.instagram.com/direct/" + id + "/";
        return to == null ? null : new Intent(Intent.ACTION_VIEW, Uri.parse(to)).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(app);
    }

    private static boolean says(String s) { return s.replaceAll("[^\\p{L}]", "").length() > 3; }

    /** The box to write in, at the bottom. */
    static Page.Bit box(Page p) {
        Page.Bit box = null;
        for (Page.Bit x : p.bits) if (x.field && x.b > p.t + (p.b - p.t) * (p.typing ? .35f : .7f) && (box == null || x.b > box.b)) box = x;
        return box;
    }

    /** What the laptop needs to open this chat, or null when the screen isn't a chat: one has a name on top and a box to write in at the bottom. */
    static JSONObject of(Page p) throws JSONException {
        Page.Bit box = box(p), name = null;
        if (box == null || p.title == null) return null;
        for (Page.Bit x : p.bits) if (name == null && plain(x.text).equals(plain(p.title)) && x.b - p.t < 130 * p.dp) name = x;
        if (name == null) return null;
        JSONArray seen = new JSONArray();
        List<Page.Bit> said = new ArrayList<>();
        for (Page.Bit x : p.bits) if (x != box && !x.spoken && x.t > name.b + 8 * p.dp && x.b <= box.t + 4 * p.dp && says(x.text)) said.add(x);
        said.sort((a, b) -> a.t - b.t);
        for (Page.Bit x : said.subList(Math.max(0, said.size() - TEXTS), said.size())) seen.put(mark(x.text));
        JSONObject chat = new JSONObject().put("name", p.title).put("seen", seen);
        for (Page.Bit x : p.bits) if (x != name && x.t >= name.t + 8 * p.dp && x.b < name.b + 40 * p.dp && Math.abs(x.l - name.l) < 24 * p.dp && x.text.matches("(?!online$|typing)[a-z0-9_][a-z0-9._]{1,28}[a-z0-9_]")) chat.put("user", x.text);   // Instagram's own name of this person, under the one they gave themselves
        return chat;
    }

    /** What one look at the app led to. */
    enum Step { WAIT, OPEN, MANY, NONE }

    private final Grabber eyes;
    private final String app, name, want;
    private final Set<String> seen = new HashSet<>();
    private int looks, typed, pressed, backs;
    private boolean asked;

    private Chat(Grabber eyes, String app, JSONObject chat) {
        this.eyes = eyes;
        this.app = app;
        name = chat.optString("name").trim();
        want = plain(name);
        JSONArray a = chat.optJSONArray("seen");
        for (int i = 0; a != null && i < Math.min(a.length(), TEXTS); i++) seen.add(a.optString(i));
    }

    /** Opens the chat in the app that is just starting. told: hears how it went, not on the main thread. */
    static void find(Context c, String app, JSONObject chat, java.util.function.Consumer<Step> told) {
        Grabber g = Grabber.eyes();
        if (chat.optString("name").trim().isEmpty()) return;
        new Thread(() -> {
            Step s = Step.WAIT;
            if (g != null) {
                Chat one = new Chat(g, app, chat);
                long end = SystemClock.uptimeMillis() + 15_000;
                while (s == Step.WAIT && SystemClock.uptimeMillis() < end) {
                    SystemClock.sleep(200);
                    try {
                        s = one.step();
                    } catch (RuntimeException | JSONException e) {
                        android.util.Log.w(Catch.TAG, "chat " + e.getClass().getSimpleName());   // the screen changed while it was read
                    }
                }
            }
            told.accept(s);
        }, "chat").start();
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
                    JSONObject here = of(p);
                    if (here == null || !plain(here.getString("name")).equals(plain(name))) continue;
                    Page.Bit box = box(p);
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

    private Step step() throws JSONException {
        AccessibilityNodeInfo root = eyes.getRootInActiveWindow();
        if (root == null || !app.contentEquals(root.getPackageName() == null ? "" : root.getPackageName())) return Step.WAIT;
        looks++;
        Page p = eyes.page(root);
        JSONObject here = of(p);
        if (here != null && plain(here.getString("name")).equals(want)) {
            boolean sure = pressed > 0 || seen.isEmpty();
            JSONArray a = here.getJSONArray("seen");
            for (int i = 0; i < a.length(); i++) sure |= seen.contains(a.getString(i));
            if (sure) return Step.OPEN;
        }
        if (pressed > 0 && looks - pressed < 12) return Step.WAIT;   // on its way

        List<Page.Bit> hits = new ArrayList<>();
        List<AccessibilityNodeInfo> rows = new ArrayList<>();
        if (here == null) for (Page.Bit x : sorted(p)) {
            if (x.field || !plain(x.text).equals(want)) continue;
            AccessibilityNodeInfo row = row((AccessibilityNodeInfo) x.from, p);
            if (row == null || rows.contains(row)) continue;
            hits.add(x);
            rows.add(row);
        }
        for (AccessibilityNodeInfo r : rows) if (last(r)) return press(r);

        if (typed == 0) {
            Page.Bit field = null, way = null;
            for (Page.Bit x : sorted(p)) {
                if (x.t > p.t + (p.b - p.t) * .35f || here != null) break;
                boolean search = (x.id + " " + x.hint + " " + x.text).toLowerCase(Locale.ROOT).contains("search");
                if (x.field && field == null) field = x;
                else if (search && way == null && tap((AccessibilityNodeInfo) x.from) != null) way = x;
            }
            if (field != null) {
                AccessibilityNodeInfo f = (AccessibilityNodeInfo) field.from;
                Bundle text = new Bundle();
                text.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, name);
                f.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                if (f.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, text)) typed = looks;
            } else if (way != null) {
                if (!asked || looks % 8 == 0) { asked = true; tap((AccessibilityNodeInfo) way.from).performAction(AccessibilityNodeInfo.ACTION_CLICK); }
            } else if (looks > 3 && backs < 3 && looks % 4 == 0 && p.leads()) {   // it opened where it was left, inside another chat
                backs++;
                eyes.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK);
            }
            return Step.WAIT;
        }
        if (looks - typed < 5) return Step.WAIT;   // the list is still being filled
        int first = hits.size();
        for (Page.Bit x : sorted(p)) {   // after the chats come the messages that hold the name, under a line of their own
            if (hits.size() < 2 || x.t < bottom(rows.get(0)) - 4 * p.dp || x.field || row((AccessibilityNodeInfo) x.from, p) != null) continue;
            first = 0;
            for (Page.Bit h : hits) if (h.t < x.t) first++;
            break;
        }
        if (first == 1) return press(rows.get(0));
        return looks - typed < 14 ? Step.WAIT : first > 1 ? Step.MANY : Step.NONE;
    }

    private Step press(AccessibilityNodeInfo row) {
        if (row.performAction(AccessibilityNodeInfo.ACTION_CLICK)) pressed = looks;
        return Step.WAIT;
    }

    private static List<Page.Bit> sorted(Page p) {
        List<Page.Bit> all = new ArrayList<>();
        for (Page.Bit x : p.bits) if (!x.text.isEmpty() || x.field || x.id.contains("search")) all.add(x);
        all.sort((a, b) -> a.t - b.t);
        return all;
    }

    private static int bottom(AccessibilityNodeInfo o) {
        Rect at = new Rect();
        o.getBoundsInScreen(at);
        return at.bottom;
    }

    private static AccessibilityNodeInfo tap(AccessibilityNodeInfo o) {
        for (int i = 0; o != null && i < 5; i++, o = o.getParent()) if (o.isClickable()) return o;
        return null;
    }

    /** The line of the list this name stands in. */
    private static AccessibilityNodeInfo row(AccessibilityNodeInfo o, Page p) {
        AccessibilityNodeInfo r = tap(o);
        for (int i = 0; r != null && i < 4; i++, r = tap(r.getParent())) {
            Rect at = new Rect();
            r.getBoundsInScreen(at);
            if (at.height() > 200 * p.dp) return null;
            if (at.width() > (p.r - p.l) * .6f && at.height() > 40 * p.dp) return r;
        }
        return null;
    }

    /** Whether the last message of this line was on the other screen. */
    private boolean last(AccessibilityNodeInfo row) {
        ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>();
        line.add(row);
        for (int n = 0; !line.isEmpty() && n < 60; n++) {
            AccessibilityNodeInfo o = line.poll();
            String t = o.getText() == null ? "" : o.getText().toString();
            if (!plain(t).equals(want)) for (String s : new String[]{t, t.replaceFirst("^[^:]{1,40}: ", "")}) if (says(s) && seen.contains(mark(s))) return true;
            for (int i = 0; i < o.getChildCount(); i++) { AccessibilityNodeInfo k = o.getChild(i); if (k != null) line.add(k); }
        }
        return false;
    }
}
