package in.grabthrow.helper;

import android.content.Context;
import android.os.SystemClock;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URL;
import java.net.URLEncoder;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Leads a throw between two phones, without a laptop. The phone that starts does what the laptop does otherwise: both phones, itself too,
 * open {@link Catch} and tell what their cameras see, and here it is decided who has the card. So it works the same in both directions.
 */
final class Between {
    static volatile Between on;

    private static final int HERE = 0, THERE = 1;
    /** Seconds: until both are there, without a hand before and after the grab, altogether, and to open once everything has arrived. */
    private static final double COME = 9, SOLO = 2.5, SHOW = 20, WALK = 90, WHOLE = 200, OPENS = 8, SILENT = 30;
    /** To fly off one screen before it comes in at the other. */
    private static final double GAP = .1;

    private final Context c;
    private final Friends.One friend;
    private final String[] names;
    private final String[] keys = new String[2];
    private final Wire[] wires = new Wire[2];
    private final boolean[] ready = new boolean[2], looks = new boolean[2], armed = new boolean[2];
    private final BlockingQueue<Event> events = new LinkedBlockingQueue<>();
    private final Judge judge = new Judge();
    private ServerSocket door;

    /** Where the thing comes from, or -1 while nothing is in the hand; and which phone shows the card. */
    private volatile int from = -1;
    private int at;
    private volatile boolean over, pictured, file, sent;
    private volatile double moved;
    private long left;
    private JSONObject page;
    private boolean missing;   // the other phone offers to install the app, and that offer stays
    private byte[] shot;
    /** Who else gets it once it has landed, and what that is. */
    private List<Friends.One> also = new ArrayList<>();
    private final Send.What whole = new Send.What();
    /** The devices without a camera in this throw. alone: the other phone isn't in it, so only one of these can get the thing. */
    private final Aim aim = new Aim();
    private volatile boolean alone;
    private boolean straight;   // this phone can't see, so it asks for a tap
    private volatile double asked;   // when the other phone last said that its person is being asked

    private static final class Event {
        int side;
        JSONObject said;
        byte[] picture;
    }

    /** Why it stays where it is. An empty text: because the person wanted that. */
    private static final class Ends extends Exception {
        Ends(String why) { super(why); }
    }

    private Between(Context c, Friends.One f) {
        this.c = c;
        friend = f;
        names = new String[]{Friends.name(c), f.name};
        if (names[0].equals(names[1])) names[0] = "this phone";
        String last = last(c);
        if (Door.known(c)) aim.add(Aim.LAPTOP, "Laptop", last);
        aim.add(f.id, f.name, "");   // also for the phone that looks: it may stand where it can't see the hand
        for (Friends.One o : Friends.all(c)) if (!o.id.equals(f.id)) aim.add(o.id, o.name, last);
    }

    /** What was chosen last: the number of a phone or TV, {@link Aim#LAPTOP}, or nothing yet. */
    static String last(Context c) { return c.getSharedPreferences("aim", Context.MODE_PRIVATE).getString("last", ""); }

    static void last(Context c, String id) { c.getSharedPreferences("aim", Context.MODE_PRIVATE).edit().putString("last", id).apply(); }

    static void start(Context c, Friends.One f) { start(c, f, new ArrayList<>()); }

    static synchronized void start(Context c, Friends.One f, List<Friends.One> also) {
        if (Grabber.on == null) {
            Start.say(c, "Switch Athena on under Accessibility first.");
            return;
        }
        if (on != null || Catch.busy()) return;
        List<Friends.One> to = new ArrayList<>(also);
        to.add(0, f);
        Friends.One first = to.stream().filter(o -> !o.tv).findFirst().orElse(null);
        if (first == null) { Everyone.start(c, to); return; }   // a TV sees no hand, so the thing goes there by itself
        to.remove(first);
        f = first;
        also = to;
        Between b = on = new Between(c.getApplicationContext(), f);
        b.also = new ArrayList<>(also);
        new Thread(b::run, "between").start();
    }

    /** The shortcut a second time. False when nothing was going on. */
    static boolean quit() {
        Between b = on;
        if (b == null) return false;
        b.put(HERE, "quit");
        return true;
    }

    /** Both people started at once. The phone with the smaller number leads, the other one gives way. True: this one does. */
    static boolean leads(Context c, Friends.One f) {
        Between b = on;
        if (b == null || !b.friend.id.equals(f.id)) return false;
        if (Friends.me(c).compareTo(f.id) < 0) return true;
        if (b.from < 0) {
            quit();
            for (int i = 0; i < 40 && (on != null || Catch.busy()); i++) SystemClock.sleep(50);
        }
        return false;
    }

    private static double now() { return SystemClock.elapsedRealtimeNanos() / 1e9; }

    private void put(int side, String t) {
        try {
            put(side, new JSONObject().put("t", t), null);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private void put(int side, JSONObject said, byte[] picture) {
        Event e = new Event();
        e.side = side;
        e.said = said;
        e.picture = picture;
        events.add(e);
    }

    private void run() {
        String why = null;
        try {
            begin();
            lead();
        } catch (Ends e) {
            why = e.getMessage();
        } catch (Exception e) {
            Log.w(Catch.TAG, "between", e);
            why = "The throw was interrupted, so everything stays where it is.";
        }
        finish(why);
    }

    private void begin() throws IOException {
        door = new ServerSocket();
        door.setReuseAddress(true);
        door.setReceiveBufferSize(1 << 17);   // or seconds of a big file would lie between the hand and here
        try {
            door.bind(new InetSocketAddress(Line.port() + 1));
        } catch (IOException | IllegalArgumentException e) {
            door = new ServerSocket(0);
        }
        for (int i = 0; i < 2; i++) keys[i] = Base64.getUrlEncoder().withoutPadding().encodeToString(Friends.fresh(32));
        thread("doorman", () -> {
            while (!over) {
                Socket s = door.accept();
                thread("guest", () -> welcome(s));
            }
        });
        thread("ring", () -> {
            String[] said = {null};
            String gone = Friends.call(c, friend, w -> {
                w.send(new JSONObject().put("call", "throw").put("port", door.getLocalPort()).put("key", keys[THERE]).put("line", Line.port()).toString());
                String t = w.hear().optString("t");
                while (t.equals("heard") || t.equals("asks")) {
                    if (t.equals("asks")) put(THERE, "asks");
                    t = w.hear().optString("t");
                }
                if (t.equals("no") || t.equals("locked") || t.equals("busy")) said[0] = Send.turned(friend.name, t);
                if (t.equals("covered")) said[0] = friend.name + " lets nothing in front right now. Go to its home screen first.";
            });
            String wrong = gone != null ? gone : said[0];
            if (wrong != null) put(THERE, new JSONObject().put("t", "away").put("why", wrong), null);
        });
        Opener.answer(c, "GT1 127.0.0.1 " + door.getLocalPort() + " " + keys[HERE] + (friend.free ? " P" : " A"));   // A: what lands here is asked about
    }

    private interface Work { void go() throws Exception; }

    private void thread(String name, Work w) {
        Thread t = new Thread(() -> {
            try {
                w.go();
            } catch (Exception e) {
                if (!over) Log.i(Catch.TAG, name + " " + e.getClass().getSimpleName());
            }
        }, name);
        t.setDaemon(true);
        t.start();
    }

    /** One of the two calls back. Anybody else doesn't know the key and is sent away. */
    private void welcome(Socket s) throws Exception {
        s.setSoTimeout(4000);
        s.setTcpNoDelay(true);
        s.setSendBufferSize(1 << 17);
        DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 16));
        List<byte[]> both = new ArrayList<>();
        for (String k : keys) both.add(Base64.getUrlDecoder().decode(k));
        Wire w;
        try {
            w = Wire.first(both, s, in, 0);
        } catch (Exception e) {
            s.close();
            throw e;
        }
        int side = w.which;
        synchronized (this) {
            if (wires[side] != null || over || alone && side == THERE) {
                w.close();
                return;
            }
            wires[side] = w;
        }
        s.setSoTimeout(0);
        w.send("{\"t\":\"hello\",\"grab\":\"fist\",\"light\":true}");
        try {
            while (true) hear(side, w.read());
        } catch (Exception e) {
            Log.i(Catch.TAG, names[side] + ": " + e.getClass().getSimpleName());
            put(side, "gone");
        }
        w.close();
    }

    /** Parts of a file go straight on to the other phone, everything else waits its turn. */
    private void hear(int side, byte[] m) throws Exception {
        if (m[0] == Wire.DATA) {
            if (side != from || !file || over) return;
            left -= m.length - 1;
            if (left < 0) throw new IOException("more than it said");
            send(1 - side, Wire.DATA, java.util.Arrays.copyOfRange(m, 1, m.length));
            moved = now();
            return;
        }
        if (m[0] == Wire.CARD) {
            if (side == from) put(side, new JSONObject().put("t", "picture"), java.util.Arrays.copyOfRange(m, 1, m.length));
            return;
        }
        JSONObject j = new JSONObject(new String(m, 1, m.length - 1, "UTF-8"));
        String t = j.optString("t");
        if (side == from && t.equals("what")) take(j);
        else if (side == from && t.equals("endfile")) {
            if (!file || left != 0) throw new IOException("less than it said");
            file = false;
            say(1 - side, "endfile");
            all();
        } else put(side, j, null);
    }

    /** Nothing is sent to a phone that isn't in the throw. */
    private void send(int side, int kind, byte[] b) throws Exception {
        Wire w = wires[side];
        if (w != null) w.send(kind, b);
        else if (!alone) throw new IOException("nobody there");
    }

    private void send(int side, JSONObject j) throws Exception {
        Wire w = wires[side];
        if (w != null) w.send(j.toString());
        else if (!alone) throw new IOException("nobody there");
    }

    /** The other phone can't have it. The throw goes on when there is another device to choose. False: it ends. */
    private synchronized boolean without() {
        if (aim.empty() || from == THERE || at == THERE) return false;
        alone = true;
        ready[THERE] = false;
        Wire w = wires[THERE];
        wires[THERE] = null;
        if (w != null) w.close();
        return true;
    }

    private void say(int side, String t) { say(side, t, "", ""); }

    private void say(int side, String t, String k, String v) {
        Wire w = wires[side];
        try {
            if (w != null) w.send(new JSONObject().put("t", t).put(k.isEmpty() ? "s" : k, v).toString());
        } catch (Exception e) {
            Log.i(Catch.TAG, "say " + t + " " + e.getClass().getSimpleName());
        }
    }

    private void all() {
        say(1 - from, "all");
        moved = now();
        sent = true;
    }

    /** What the hand took. A file follows at once, so it must be announced before this returns. */
    private void take(JSONObject what) throws Exception {
        if (what.has("file")) give(what);
        else thread("find", () -> give(what));
    }

    private void give(JSONObject what) throws Exception {
        JSONObject item;
        try {
            item = Thing.of(what, known(what.optString("app")), Between::video);
        } catch (Thing.Stays e) {
            put(from, new JSONObject().put("t", "stays").put("why", e.getMessage().replace("{from}", names[from])), null);
            return;
        } catch (RuntimeException | JSONException e) {
            Log.w(Catch.TAG, "give", e);
            put(from, new JSONObject().put("t", "stays").put("why", "Athena couldn't tell what is open on " + names[from] + "."), null);
            return;
        }
        if (item.optBoolean("shot")) {
            synchronized (this) {
                page = item;
            }
            page();
            return;
        }
        whole.item = item;
        Grabber.What seen = Grabber.seen;
        if (from == HERE && seen != null && seen.file != null) whole.file = seen.file.file;
        send(1 - from, item);
        if (!item.optString("send").equals("files")) {
            all();
            return;
        }
        left = item.optLong("size");
        send(1 - from, new JSONObject().put("t", "file").put("name", item.getString("name")));
        moved = now();
        file = true;
    }

    /** A page on paper is its own picture. */
    private void page() throws Exception {
        JSONObject item;
        synchronized (this) {
            if (page == null || shot == null) return;
            item = page;
            page = null;
        }
        whole.item = item;
        whole.bytes = shot;
        send(1 - from, item.put("size", shot.length));
        send(1 - from, new JSONObject().put("t", "file").put("name", item.getString("name")));
        for (int i = 0; i < shot.length; i += 1 << 18) send(1 - from, Wire.DATA, java.util.Arrays.copyOfRange(shot, i, Math.min(shot.length, i + (1 << 18))));
        say(1 - from, "endfile");
        all();
    }

    private void lead() throws Exception {
        double start = now(), hand = 0, grabbed = 0, let = 0, enter = 0;
        boolean told = false, rightwards = true;   // the card leaves where the hand left the picture, and comes in from the other edge
        while (true) {
            for (Event e = events.poll(15, TimeUnit.MILLISECONDS); e != null; e = events.poll()) {
                if (heard(e)) return;
                if (e.said.optString("t").equals("see")) hand = now();
            }
            double t = now();
            if (enter > 0 && t >= enter) {   // it has left the other screen, now it comes in here
                enter = 0;
                say(at, "hold", "side", rightwards ? "right" : "left");
            }
            if (let > 0) {
                if (sent ? t - Math.max(moved, let) > OPENS : t - Math.max(moved, let) > SILENT) throw new Ends(names[at] + " took too long, so it is back on " + names[from] + ".");
                continue;
            }
            if (from < 0) {
                boolean both = ready[HERE] && (ready[THERE] || alone);
                if (ready[HERE] && !both && t - (asked == 0 ? start + SOLO : asked + COME) > 0 && without()) continue;   // the others don't wait for a phone that sleeps
                if (!both && t - Math.max(start, asked) > COME) throw new Ends(names[ready[HERE] ? THERE : HERE] + " didn't answer. Unlock it and check its Wi-Fi.");
                if (!both) continue;
                if (!told && (looks[0] && (looks[1] || alone) || t - start > 4)) {
                    told = true;
                    hand = t;
                    say(HERE, "now");
                    say(THERE, "now");
                    Start.say(c, alone ? "Grab here" : "Grab here or on " + friend.name);
                }
                if (hand > 0 && t - hand > SHOW) throw new Ends("No hand came, so nothing moved.");
                for (int i = 0; i < 2; i++) if (armed[i] && judge.shape(i, t) == Judge.Shape.FIST && from < 0) {
                    int may = judge.grab(i, t);
                    if (may < 0) armed[i] = false;
                    if (may <= 0) continue;
                    from = at = i;
                    judge.begin(i);
                    grabbed = hand = t;
                    say(i, "grab");
                }
                continue;
            }
            if (t - hand > WALK || t - grabbed > WHOLE) throw new Ends("Nobody let go of it, so it is back on " + names[from] + ".");
            int who = judge.owner(t);
            if (from == HERE && at == HERE && who == HERE && enter == 0 && judge.shape(HERE, t) != Judge.Shape.OPEN && aim.hand(judge.x(HERE), t)) names();
            if (who < 0 || enter > 0) continue;
            if (who == at && (judge.opened(at, t) || judge.opened(1 - at, t) && judge.shape(at, t) != Judge.Shape.FIST)) {
                if (at == from) {
                    String to = from == HERE ? aim.chosen() : null;
                    if (to != null) last(c, to.isEmpty() ? "" : to);
                    if (to == null || to.isEmpty()) throw new Ends("");
                    to(to);
                    return;
                }
                let = t;
                say(at, "open");
            } else if (who != at && !alone && pictured && (judge.holds(who, t) || judge.opened(who, t))) {
                rightwards = judge.x(at) >= .5;
                say(at, "drop", "side", rightwards ? "left" : "right");
                at = who;
                aim.fresh();
                Log.i(Catch.TAG, at == from ? "comes back" : "goes over");
                enter = t + GAP;
            }
        }
    }

    private void names() {
        Wire w = wires[HERE];
        try {
            if (w != null) w.send(new JSONObject().put("t", "names").put("names", new JSONArray(aim.names())).put("on", aim.on()).toString());
        } catch (Exception e) {
            Log.i(Catch.TAG, "names " + e.getClass().getSimpleName());
        }
    }

    /** The hand opened on a name: it goes there without a camera, and leaves this phone only when it has opened. */
    private void to(String id) throws Exception {
        without();
        double end = now() + SILENT;
        while (!sent) {   // it is still being found out what is on this screen
            Event e = events.poll(50, TimeUnit.MILLISECONDS);
            if (e != null && e.side == HERE) heard(e);
            if (now() > Math.max(end, moved + SILENT)) throw new Ends("Athena couldn't tell what is open here, so it stays.");
        }
        whole.picture = shot;
        say(HERE, "drop", "side", "left");
        if (!id.equals(Aim.LAPTOP)) {
            Friends.One f = Friends.all(c).stream().filter(o -> o.id.equals(id)).findFirst().orElse(null);
            String wrong = f == null ? "This phone doesn't know it any more." : Send.one(c, f, whole);
            for (int i = 0; i < 8 && f != null && id.equals(friend.id) && Send.turned(f.name, "busy").equals(wrong); i++) {   // it is just closing its camera
                SystemClock.sleep(300);
                wrong = Send.one(c, f, whole);
            }
            if (wrong != null) throw new Ends(wrong + " It stays here.");
            return;
        }
        Grabber.What w = Grabber.seen;
        if (w == null || w.secret || w.paper) throw new Ends("This screen stays on this phone.");
        JSONObject what = Later.what(w), said = Later.deliver(c, Later.one(w, what, Recent.made(c, w, what)));
        if (said != null && said.optBoolean("ok")) return;
        if (said == null || said.optBoolean("later")) {
            boolean waits = false;
            try { waits = Later.put(c, w); } catch (Thing.Stays e) { /* it can't wait */ }
            if (waits) Later.go(c);
            throw new Ends(waits ? "Waiting for your laptop" : Door.AWAY);
        }
        throw new Ends("It didn't open on your laptop. " + Thing.brief(said.optString("why"), 200));
    }

    /** True when it has arrived. */
    private boolean heard(Event e) throws Exception {
        String name = names[e.side];
        switch (e.said.optString("t")) {
            case "see":
                Judge.Shape s = Judge.shape(e.said.optString("shape"));
                if (from < 0 && s == Judge.Shape.FIST && e.said.optBoolean("loose")) s = Judge.Shape.BETWEEN;   // a hand around a mug takes nothing
                double score = e.said.optDouble("score", 0), x = e.said.optDouble("x", .5);
                if (Double.isNaN(score) || Double.isNaN(x)) break;
                judge.feed(e.side, s, Math.min(2, Math.max(0, score)), now(), x);
                if (s == Judge.Shape.OPEN) armed[e.side] = true;   // only a hand that was open can grab
                break;
            case "ready": ready[e.side] = true; break;
            case "asks":   // its person has to say yes first
                if (asked == 0) Start.say(c, name + " is asked first");
                asked = now();
                break;
            case "asking": moved = now() + Let.PATIENCE - OPENS + 4; break;   // the same here, about what has just arrived
            case "looking": looks[e.side] = true; break;
            case "locked": if (e.side == THERE && without()) break; throw new Ends(name + " is locked. Unlock it, then grab again.");
            case "nocamera": if (e.side == THERE && without()) { aim.mark(friend.id); break; } throw new Ends("Allow the camera in the Athena app on " + name + ".");
            case "blindfold":
                if (e.side == THERE && without()) { aim.mark(friend.id); break; }
                if (e.side == HERE && from < 0) straight = true;
                throw new Ends(straight ? "" : "Another app is using the camera of " + name + ", so it can't see your hand.");
            case "away": if (!ready[THERE] && !alone && !without()) throw new Ends(e.said.optString("why")); break;
            case "quit": throw new Ends("");
            case "left": if (e.side == THERE && (alone || without())) break; throw new Ends(e.said.optBoolean("quit") || from < 0 ? "" : name + " let go of it, so it is back on " + names[from] + ".");
            case "gone": if (e.side == THERE && (alone || without())) break; throw new Ends("The line to " + name + " broke, so it stays " + (from < 0 ? "where it is." : "on " + names[from] + "."));
            case "stays": throw new Ends(e.said.optString("why"));
            case "nofile": throw new Ends("The file couldn't be read, so it stays on " + name + ".");
            case "blind": throw new Ends("Switch Athena on under Accessibility on " + name + ".");
            case "asleep": throw new Ends(name + " can't see its screen. Turn Athena's accessibility off and on.");
            case "picture":
                shot = e.picture;
                send(1 - from, Wire.CARD, e.picture);
                pictured = true;
                page();
                break;
            case "failed":
                String why = Thing.brief(e.said.optString("why"), 200);
                throw new Ends((why.isEmpty() ? "That didn't work." : why) + (from < 0 ? "" : " It stays on " + names[from] + "."));
            case "opened":
                if (e.side != 1 - from) break;
                missing = e.said.optString("how").equals("missing");
                if (missing) throw new Ends(name + " doesn't have this app, so it stays on " + names[from] + ".");
                return true;
            default:
        }
        return false;
    }

    /** Only now does it leave the phone it came from, or go back there. */
    private void finish(String why) {
        if (why == null) {
            say(from, "landed");
            whole.picture = shot;
            if (!also.isEmpty() && from == HERE && whole.item != null) Send.all(c, also, whole);
        }
        else {
            if (from >= 0) say(from, "stay", "why", from == HERE ? "" : why);
            for (int i = 0; i < 2; i++) if (i != from && !missing) say(i, "cancel", "why", i == HERE ? "" : why);
            if (!why.isEmpty()) Start.say(c, why);
        }
        over = true;
        if (wires[HERE] == null) Catch.drop(keys[HERE]);
        try {
            door.close();
        } catch (IOException | NullPointerException e) { /* it never opened */ }
        SystemClock.sleep(why == null ? 300 : 900);   // the last word must arrive before the line closes
        synchronized (this) {
            for (Wire w : wires) if (w != null) w.close();
        }
        on = null;
        if (straight) ask();
    }

    /** This phone's camera is somebody's webcam just now, so a tap does what the hand would. */
    private void ask() {
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
            Grabber g = Grabber.on;
            if (g == null) return;
            java.util.Map<String, Runnable> rows = new java.util.LinkedHashMap<>();
            rows.put("Send to " + friend.name, () -> Everyone.start(c, List.of(friend)));
            rows.put(Aim.STAY, () -> { });
            Choose.ask(g, "The camera is taken", rows, () -> { }, 15);
        }, 500);
    }

    private JSONObject known(String app) { return known(c, app); }

    static JSONObject known(Context c, String app) {
        try (java.io.InputStream in = c.getAssets().open("apps.json")) {
            JSONArray all = new JSONArray(read(in));
            for (int i = 0; i < all.length(); i++) {
                JSONArray ids = all.getJSONObject(i).getJSONArray("android");
                for (int k = 0; k < ids.length(); k++) if (ids.getString(k).equals(app)) return all.getJSONObject(i);
            }
        } catch (IOException | JSONException e) {
            Log.w(Catch.TAG, "known", e);
        }
        return new JSONObject();
    }

    private static String read(java.io.InputStream in) throws IOException {
        java.io.ByteArrayOutputStream all = new java.io.ByteArrayOutputStream();
        byte[] part = new byte[1 << 16];
        for (int n; all.size() < 4_000_000 && (n = in.read(part)) > 0; ) all.write(part, 0, n);
        return all.toString("UTF-8");
    }

    /** YouTube doesn't say which video is playing, so its own search is asked, as on the laptop. The very video, or null: a list of similar ones isn't it. */
    static String video(String title, String who, long at, long lasts, boolean music) {
        try {
            String look = "https://www.youtube.com/results?search_query=" + URLEncoder.encode((title + " " + who).trim(), "UTF-8");
            HttpURLConnection h = (HttpURLConnection) new URL(look).openConnection();
            h.setConnectTimeout(2500);
            h.setReadTimeout(3500);
            h.setRequestProperty("User-Agent", "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/142 Safari/537.36");
            h.setRequestProperty("Accept-Language", "en");
            h.setRequestProperty("Cookie", "SOCS=CAI");
            try (java.io.InputStream in = h.getInputStream()) {
                String id = Thing.same(Thing.videos(read(in)), title, who, lasts, music);
                if (id != null) return "https://" + (music ? "music" : "www") + ".youtube.com/watch?v=" + id + (at > 5 && !music ? "&t=" + at + "s" : "");
            }
        } catch (IOException | RuntimeException e) {
            Log.i(Catch.TAG, "video " + e.getClass().getSimpleName());
        }
        return null;
    }
}
