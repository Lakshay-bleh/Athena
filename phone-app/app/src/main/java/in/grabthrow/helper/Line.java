package in.grabthrow.helper;
import android.content.Context;
import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.*;

/** The laptop calls here directly. KDE Connect's notification takes longer, and during a call or a film it may not come at all. Only the laptop that knows the key of {@link Door} is heard. */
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
    }
    static synchronized void stop() { try { if (open != null) open.close(); } catch (IOException e) { /* closed */ } open = null; }
    static synchronized int port() { return open == null ? 0 : open.getLocalPort(); }

    /** True when the line stays open for a call. */
    private static boolean answer(Context c, Socket s) throws Exception {
        String key = Door.key(c); if (key.isEmpty()) return false;
        s.setSoTimeout(1500); s.setTcpNoDelay(true); byte[] mine = new byte[16], theirs = new byte[16]; new SecureRandom().nextBytes(mine); s.getOutputStream().write(mine);
        DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream())); in.readFully(theirs);
        Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(Door.bytes(key), "HmacSHA256")); m.update("athena line".getBytes("UTF-8")); m.update(mine); m.update(theirs);
        Wire w = new Wire(m.doFinal(), s, in); byte[] b = w.read(); JSONObject asks = new JSONObject(new String(b, 1, b.length - 1, "UTF-8")); String say = asks.optString("call");
        if (asks.optString("ask").equals("health")) { w.send(new JSONObject().put("t", "health").put("steps", Care.look(c)).toString()); return false; }
        if (asks.optString("ask").equals("call")) { s.setSoTimeout(0); new Thread(() -> Headset.serve(c, w, asks.optString("app")), "call").start(); return true; }
        if (!Opener.is(say)) return false;
        w.send("{\"t\":\"heard\"}"); Opener.answer(c, say);
        for (long end = SystemClock.uptimeMillis() + 3000; SystemClock.uptimeMillis() < end; SystemClock.sleep(40)) if (Catch.up(say)) { w.send("{\"t\":\"up\"}"); return false; }
        w.send("{\"t\":\"covered\"}");   // something on this phone lets no other screen in front
        return false;
    }
}
