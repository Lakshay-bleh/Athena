package in.grabthrow.helper;
import android.content.*;
import java.io.*;
import java.net.*;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.*;

/** The way to the laptop without its shortcut. The laptop tells the key and the port during a throw, over the private line. Every visit makes a new key out of it. */
final class Door {
    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("door", Context.MODE_PRIVATE); }
    static void learn(Context c, JSONObject hello, String host) {
        JSONObject d = hello.optJSONObject("door"); if (d == null || !d.optString("key").matches("[0-9a-f]{64}") || d.optInt("port") < 1) return;
        notes(c).edit().putString("key", d.optString("key")).putInt("port", d.optInt("port")).putString("name", d.optString("name")).putString("host", host).apply();
    }
    /** The laptop has just spoken to this phone with its key, so this is where it is now. */
    static void met(Context c, String host) { if (known(c) && Invite.address(host) && !host.equals(notes(c).getString("host", ""))) notes(c).edit().putString("host", host).apply(); }
    static String key(Context c) { return notes(c).getString("key", ""); }
    /** Shows a laptop that this phone has its key already, without telling the key. */
    static byte[] again(Context c, byte[] secret) { return Invite.mac(bytes(key(c)), "athena again", secret); }
    static boolean known(Context c) { return notes(c).contains("key"); }

    /** What the laptop calls itself. */
    static String name(Context c) { String s = notes(c).getString("name", "").replaceFirst("\\.local$", ""); return s.isBlank() ? "your laptop" : s; }

    interface Early { JSONObject say() throws Exception; } interface Picture { byte[] make() throws Exception; }
    /** Brings one page. Returns null when the laptop has it, else what went wrong, for a person. plane: said first, so that the plane can come out on the laptop at the right moment; a laptop that doesn't know it skips it. */
    static String bring(Context c, Early plane, JSONObject about, Picture picture) throws Exception {
        SharedPreferences n = notes(c); Exception last = null; byte[] jpeg = null;
        for (String host : Around.laptop(c)) {   // the address may have changed since the last throw
            InetAddress a; try { a = InetAddress.getByName(host); } catch (IOException e) { last = last == null ? e : last; continue; }
            try (Socket s = Around.socket(a)) {
                s.connect(new InetSocketAddress(a, n.getInt("port", 0)), 2500); s.setSoTimeout(25_000); s.setTcpNoDelay(true);
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream())); byte[] theirs = new byte[16], mine = new byte[16]; in.readFully(theirs); new SecureRandom().nextBytes(mine);
                Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(bytes(n.getString("key", "")), "HmacSHA256")); m.update("athena door".getBytes("UTF-8")); m.update(theirs); m.update(mine);
                s.getOutputStream().write(mine); Wire w = new Wire(m.doFinal(), s, in); if (plane != null) w.send(plane.say().put("t", "plane").toString());
                if (jpeg == null) jpeg = picture.make(); w.send(about.put("t", "sheet").toString()); w.send(Wire.CARD, jpeg);
                byte[] r = w.read(); JSONObject j = new JSONObject(new String(r, 1, r.length - 1, "UTF-8"));
                if (!j.optString("t").equals("kept")) return j.optString("why", "The laptop could not keep this page.");
                n.edit().putString("host", a.getHostAddress()).apply(); return null;
            } catch (Exception e) { last = e; android.util.Log.w(Catch.TAG, "door " + e.getClass().getSimpleName()); }
        }
        return last instanceof javax.crypto.AEADBadTagException || last instanceof EOFException ? "The laptop doesn't know this phone any more. Scan its code again in the Athena app, then send again." : "The laptop didn't answer. It must be on and on the same Wi-Fi.";
    }
    /** A line to the laptop, or null when it isn't there. */
    static Wire open(Context c, int patience) { SharedPreferences n = notes(c); return open(Around.laptop(c), n.getInt("port", 0), n.getString("key", ""), patience); }
    /** The same to one of several. Only the one in use is looked for all around; another one is where it was last, or answers to its name. */
    static Wire open(Context c, Laptops.One o, int patience) { return o.key().equals(key(c)) ? open(c, patience) : open(java.util.List.of(o.host(), o.name()), o.port(), o.key(), patience); }
    private static Wire open(Iterable<String> hosts, int port, String key, int patience) {
        for (String host : hosts) {
            Socket s = null;
            try {
                InetAddress a = InetAddress.getByName(host); s = Around.socket(a); s.connect(new InetSocketAddress(a, port), 2500); s.setSoTimeout(patience); s.setTcpNoDelay(true);
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream())); byte[] theirs = new byte[16], mine = new byte[16]; in.readFully(theirs); new SecureRandom().nextBytes(mine);
                Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(bytes(key), "HmacSHA256")); m.update("athena door".getBytes("UTF-8")); m.update(theirs); m.update(mine);
                s.getOutputStream().write(mine); return new Wire(m.doFinal(), s, in);
            } catch (Exception e) { try { if (s != null) s.close(); } catch (IOException x) { /* closed */ } }
        }
        return null;
    }
    /** Whether the laptop hangs up on this phone's key: it was set up anew. Asked twice, because a line may also break. */
    static boolean stranger(Context c) {
        for (int n = 0; n < 2; n++) {
            Wire w = open(c, 3000); if (w == null) return false;
            try { w.send("{\"t\":\"switches\"}"); w.hear(); return false; }
            catch (EOFException | java.net.SocketException e) { /* it hung up */ }
            catch (Exception e) { return false; }
            finally { w.close(); }
        }
        return true;
    }
    static final String AWAY = "The laptop didn't answer. It must be on and on the same Wi-Fi.";
    /** Asks for a throw. Returns null when it began, else what went wrong, for a person. */
    static String begin(Context c) {
        JSONObject[] said = {null};
        if (!ask(c, "throw", 6_000, s -> said[0] = s) || said[0] == null) return AWAY;
        return said[0].optBoolean("ok") ? null : said[0].optString("why", "The laptop couldn't begin.");
    }
    /** Lets the laptop write a notebook again. Returns null when it began. */
    static String cute(Context c, String book) throws RuntimeException {
        JSONObject[] said = {null};
        try { fetch(c, new JSONObject().put("t", "cute").put("book", book), null, (s, p) -> said[0] = s); } catch (JSONException e) { /* cannot be */ }
        return said[0] == null ? "Your laptop didn't answer. It writes the cute notes." : said[0].optBoolean("ok") ? null : said[0].optString("why");
    }
    interface Got { void one(JSONObject said, byte[] picture) throws Exception; }
    /** One question with many answers, some of them pictures. False when the laptop wasn't reached or went away. */
    static boolean fetch(Context c, JSONObject question, byte[] picture, Got got) { return bring(c, question, picture == null ? java.util.List.of() : java.util.List.of(picture), got); }
    static boolean bring(Context c, JSONObject question, java.util.List<byte[]> pictures, Got got) {
        SharedPreferences n = notes(c);
        for (String host : Around.laptop(c)) {
            boolean began = false; InetAddress a; try { a = InetAddress.getByName(host); } catch (IOException e) { continue; }
            try (Socket s = Around.socket(a)) {
                s.connect(new InetSocketAddress(a, n.getInt("port", 0)), 2500); s.setSoTimeout(15_000 + 2_000 * pictures.size()); s.setTcpNoDelay(true);
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 16)); byte[] theirs = new byte[16], mine = new byte[16]; in.readFully(theirs); new SecureRandom().nextBytes(mine);
                Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(bytes(n.getString("key", "")), "HmacSHA256")); m.update("athena door".getBytes("UTF-8")); m.update(theirs); m.update(mine);
                s.getOutputStream().write(mine); Wire w = new Wire(m.doFinal(), s, in); w.send(question.toString()); for (byte[] p : pictures) w.send(Wire.CARD, p);
                while (true) {
                    byte[] r = w.read(); began = true;
                    if (r[0] != Wire.JSON) { got.one(new JSONObject(), r); continue; }
                    JSONObject j = new JSONObject(new String(r, 1, r.length - 1, "UTF-8")); String t = j.optString("t");
                    if (!t.equals("done")) got.one(j, null);
                    if (t.equals("done") || t.equals("begun")) { n.edit().putString("host", a.getHostAddress()).apply(); return true; }
                }
            } catch (Exception e) { android.util.Log.w(Catch.TAG, "fetch " + e.getClass().getSimpleName()); if (began) return false; }
        }
        return false;
    }
    interface Heard { void step(JSONObject s); }
    /** Lets the laptop look at itself and all devices, and hears each thing as it is found. False when the laptop wasn't reached. */
    static boolean check(Context c, Heard heard) { return ask(c, "check", 100_000, heard); }   // a jammed camera takes its time
    private static boolean ask(Context c, String what, int patience, Heard heard) {
        SharedPreferences n = notes(c); boolean began = false;
        for (String host : Around.laptop(c)) {
            if (began) break;
            InetAddress a; try { a = InetAddress.getByName(host); } catch (IOException e) { continue; }
            try (Socket s = Around.socket(a)) {
                s.connect(new InetSocketAddress(a, n.getInt("port", 0)), 2500); s.setSoTimeout(patience); s.setTcpNoDelay(true);
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream())); byte[] theirs = new byte[16], mine = new byte[16]; in.readFully(theirs); new SecureRandom().nextBytes(mine);
                Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(bytes(n.getString("key", "")), "HmacSHA256")); m.update("athena door".getBytes("UTF-8")); m.update(theirs); m.update(mine);
                s.getOutputStream().write(mine); Wire w = new Wire(m.doFinal(), s, in); w.send(new JSONObject().put("t", what).toString());
                while (true) {
                    byte[] r = w.read(); JSONObject j = new JSONObject(new String(r, 1, r.length - 1, "UTF-8")); began = true;
                    if (j.optString("t").equals("begun")) { n.edit().putString("host", a.getHostAddress()).apply(); heard.step(j); return true; }
                    if (j.optString("t").equals("done")) { n.edit().putString("host", a.getHostAddress()).apply(); if (!j.optBoolean("whole", true)) heard.step(new JSONObject().put("state", "tip").put("text", "Stopped, because a throw began")); return true; }
                    heard.step(j);
                }
            } catch (Exception e) { android.util.Log.w(Catch.TAG, "check " + e.getClass().getSimpleName()); }
        }
        return began;
    }
    static byte[] bytes(String hex) { byte[] b = new byte[hex.length() / 2]; for (int i = 0; i < b.length; i++) b[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16); return b; }
}
