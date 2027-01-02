package in.grabthrow.helper;
import android.content.Context;
import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.security.SecureRandom;
import java.util.*;
import org.json.*;

/** The laptop calls here directly. It comes at once, also during a call or a film. Only the laptop that knows the key of {@link Door} is heard, and the phones in {@link Friends}. */
final class Line {
    private static ServerSocket open;
    /** Runs as long as the accessibility service does, and costs nothing while nobody calls. */
    static synchronized void start(Context c) {
        if (open != null) return;
        var notes = c.getSharedPreferences("line", Context.MODE_PRIVATE);
        try { open = new ServerSocket(); open.setReuseAddress(true); open.bind(new InetSocketAddress(notes.getInt("port", 0))); }
        catch (IOException e) { try { open = new ServerSocket(0); } catch (IOException x) { open = null; return; } }
        notes.edit().putInt("port", open.getLocalPort()).apply(); ServerSocket s = open;
        Thread t = new Thread(() -> { while (!s.isClosed()) try { Socket who = s.accept(); boolean stays = false; try { stays = answer(c, who); } finally { if (!stays) who.close(); } } catch (Exception e) { SystemClock.sleep(50); } }, "line"); t.setDaemon(true); t.start();
        new Thread(() -> Near.show(c), "near").start();
    }
    static synchronized void stop() { Near.hide(); try { if (open != null) open.close(); } catch (IOException e) { /* closed */ } open = null; }
    static synchronized int port() { return open == null ? 0 : open.getLocalPort(); }

    /** Who may call: the laptop, the phones this one was paired with, and while its code is on the screen, whoever scanned it. True when the line stays open for a call. */
    private static boolean answer(Context c, Socket s) throws Exception {
        String door = Door.key(c); List<byte[]> keys = new ArrayList<>(); List<Friends.One> friends = Friends.all(c); Pairing p = Pairing.open; Tv tv = Tv.open; byte[] secret = p != null ? p.secret() : tv != null ? tv.secret() : null;
        for (Friends.One f : friends) keys.add(f.key());
        int phones = keys.size(), laptop = door.isEmpty() ? -1 : phones; if (laptop >= 0) keys.add(Door.bytes(door)); keys.addAll(Laptops.others(c)); int last = keys.size() - 1;   // laptops that are connected but not in use may call too
        if (secret != null) keys.add(secret);
        if (keys.isEmpty()) return false;
        s.setSoTimeout(1500); s.setTcpNoDelay(true); byte[] mine = new byte[16], theirs = new byte[16]; new SecureRandom().nextBytes(mine); s.getOutputStream().write(mine);
        DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream())); in.readFully(theirs);
        for (int i = 0; i < keys.size(); i++) keys.set(i, Invite.mac(keys.get(i), "athena line", mine, theirs));
        Wire w; try { w = Wire.first(keys, s, in, 1); } catch (IOException e) { if (p != null && "a stranger".equals(e.getMessage())) p.missed(); throw e; }
        JSONObject asks = w.hear(); String say = asks.optString("call");
        if (w.which < phones && tv != null) { tv.called(friends.get(w.which), w, asks, Friends.seen(s.getInetAddress().getHostAddress())); return false; }
        if (w.which < phones) return phone(c, friends.get(w.which), w, asks, Friends.seen(s.getInetAddress().getHostAddress()));
        if (w.which > last) { if (p == null) tv.met(w, asks, Friends.seen(s.getInetAddress().getHostAddress())); else p.met(w, asks, Friends.seen(s.getInetAddress().getHostAddress())); return false; }
        if (w.which == laptop) Door.met(c, Friends.seen(s.getInetAddress().getHostAddress()));
        if (asks.optString("ask").equals("health")) { w.send(new JSONObject().put("t", "health").put("steps", Care.look(c)).toString()); return false; }
        if (asks.optString("ask").equals("straight")) { w.send(new JSONObject().put("t", "straight").put("ok", Care.straight(c)).toString()); return false; }
        if (asks.optString("ask").equals("awake")) { w.send(new JSONObject().put("t", "awake").put("ok", awake(c)).put("post", 1).put("trial", 1).toString()); return false; }
        if (asks.optString("ask").equals("post")) { new Thread(() -> Arrived.serve(c, w, asks), "post").start(); return true; }
        if (asks.optString("ask").equals("trial")) { new Thread(() -> Arrived.trial(c, w), "trial").start(); return true; }
        if (asks.optString("ask").equals("call")) { s.setSoTimeout(0); new Thread(() -> Headset.serve(c, w, asks.optString("app")), "call").start(); return true; }
        if (asks.optString("ask").equals("keys")) { JSONObject may = Keys.may(c); w.send(may.toString()); if (!may.optBoolean("ok")) return false; s.setSoTimeout(12_000); new Thread(() -> Keys.serve(c, w), "keys").start(); return true; }
        JSONObject more = Together.hear(c, asks); if (more != null) { w.send(more.toString()); return false; }
        if (Opener.is(say)) ring(c, w, say);
        return false;
    }
    /** Whether somebody is using this phone, so that a throw that waited can land. */
    private static boolean awake(Context c) {
        return c.getSystemService(android.os.PowerManager.class).isInteractive() && !c.getSystemService(android.app.KeyguardManager.class).isKeyguardLocked()
            && !Catch.busy() && Between.on == null && c.getSystemService(android.media.AudioManager.class).getMode() == android.media.AudioManager.MODE_NORMAL;
    }
    /** A paired phone calls. It is met where it really called from, whatever it says, and its throw is marked with a P: what comes over it is looked through first.
     * Who isn't let in always is asked about, and until then nothing starts here: no camera, no file. True when the line stays open for that. */
    private static boolean phone(Context c, Friends.One f, Wire w, JSONObject asks, String host) throws Exception {
        int port = asks.optInt("port"); String key = asks.optString("key");
        Friends.met(c, f, host, asks.optInt("line"));
        if (!Invite.port(port) || !key.matches("[\\w=-]{43,44}")) return false;
        boolean give = asks.optString("call").equals("give");
        if (!give && Between.leads(c, f)) { w.send("{\"t\":\"mine\"}"); return false; }
        if (Catch.busy() || Between.on != null) { w.send("{\"t\":\"busy\"}"); return false; }
        String say = "GT1 " + host + " " + port + " " + key + (give ? " Q" : " P");   // Q: it comes without a hand
        if (f.free) { Catch.promised = null; ring(c, w, say); return false; }
        Thread t = new Thread(() -> { try (w) {
            String what = give ? Thing.brief(asks.optString("what"), 60) : "";
            Let.Said said = Let.in(c, f, give && what.isEmpty() ? "something" : what, () -> w.send("{\"t\":\"asks\"}"));
            if (said == Let.Said.ONCE || said == Let.Said.ALWAYS) { SystemClock.sleep(150); if (Catch.busy() || Between.on != null) w.send("{\"t\":\"busy\"}"); else { Catch.promised = said == Let.Said.ONCE ? what : null; ring(c, w, say); } }   // the question is gone before the screen is looked at
            else w.send("{\"t\":\"" + Let.word(said) + "\"}");
        } catch (Exception e) { android.util.Log.i(Catch.TAG, "let " + e.getClass().getSimpleName()); } }, "let"); t.setDaemon(true); t.start();
        return true;
    }
    private static void ring(Context c, Wire w, String say) throws Exception {
        w.send("{\"t\":\"heard\"}"); Opener.answer(c, say);
        for (long end = SystemClock.uptimeMillis() + 3000; SystemClock.uptimeMillis() < end; SystemClock.sleep(40)) if (Catch.up(say)) { Setup.came(c, true); w.send("{\"t\":\"up\"}"); return; }
        Setup.came(c, false); w.send("{\"t\":\"covered\"}");   // something on this phone lets no other screen in front
    }
}
