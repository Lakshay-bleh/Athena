package in.grabthrow.helper;
import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import javax.crypto.Cipher;
import javax.crypto.spec.*;
import org.json.JSONObject;

/** The private line to the laptop. Every message is sealed with a key that is used for one throw only, and numbered. */
final class Wire implements Closeable {
    static final int JSON = 0, CARD = 1, DATA = 2;
    private final Socket s; private final SecretKeySpec key; private DataInputStream in; private DataOutputStream out; private long sent, got; private final int side; private byte[] early;
    Wire(byte[] key) { this.key = new SecretKeySpec(key, "AES"); s = new Socket(); side = 1; }
    /** A line that is open already. */
    Wire(byte[] key, Socket s, DataInputStream in) throws IOException { this(key, s, in, 1); }
    /** side: 1 for the phone that is asked, 0 for whoever asks. Both count their own messages. */
    Wire(byte[] key, Socket s, DataInputStream in, int side) throws IOException { this.side = side; this.key = new SecretKeySpec(key, "AES"); this.s = s; this.in = in; out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream())); }
    /** Wi-Fi can drop for a moment just as the phone calls. The laptop waits, so it is called again for five seconds. */
    static Wire reach(byte[] key, String host, int port, java.util.function.BooleanSupplier over) throws IOException {
        for (long end = System.nanoTime() + 5_000_000_000L; ; ) {
            Wire w = new Wire(key);
            try { w.open(host, port, (int) Math.max(500, Math.min(2500, (end - System.nanoTime()) / 1_000_000))); return w; }
            catch (IOException e) { w.close(); if (over.getAsBoolean() || System.nanoTime() > end) throw e; }
            try { Thread.sleep(150); } catch (InterruptedException e) { throw new InterruptedIOException(); }
        }
    }
    void open(String host, int port, int patience) throws IOException {
        InetAddress a = InetAddress.getByName(host); Around.lead(s, a); s.connect(new InetSocketAddress(a, port), patience); s.setTcpNoDelay(true);
        in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 16)); out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream()));
    }
    private Cipher cipher(int mode, int side, long n) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(mode, key, new GCMParameterSpec(128, ByteBuffer.allocate(12).putInt(side).putLong(n).array())); return c;
    }
    void send(String json) throws Exception { send(JSON, json.getBytes("UTF-8")); }
    synchronized void send(int kind, byte[] b) throws Exception {
        byte[] p = new byte[b.length + 1]; p[0] = (byte) kind; System.arraycopy(b, 0, p, 1, b.length);
        byte[] c = cipher(Cipher.ENCRYPT_MODE, side, sent++).doFinal(p); out.writeInt(c.length); out.write(c); out.flush();
    }
    /** First byte is the type. */
    byte[] read() throws Exception {
        if (early != null) { byte[] b = early; early = null; return b; }
        int n = in.readInt(); if (n < 17 || n > 1 << 21) throw new IOException("bad size");
        byte[] c = new byte[n]; in.readFully(c); return cipher(Cipher.DECRYPT_MODE, 1 - side, got++).doFinal(c);
    }
    int which;
    /** Several may call. The first message shows whose key it is; which says the place in the list. Throws when it is nobody's. */
    static Wire first(java.util.List<byte[]> keys, Socket s, DataInputStream in, int side) throws Exception {
        int n = in.readInt(); if (n < 17 || n > 1 << 19) throw new IOException("bad size");
        byte[] c = new byte[n]; in.readFully(c);
        for (int i = 0; i < keys.size(); i++) {
            Wire w = new Wire(keys.get(i), s, in, side);
            try { w.early = w.cipher(Cipher.DECRYPT_MODE, 1 - side, 0).doFinal(c); w.got = 1; w.which = i; return w; } catch (javax.crypto.AEADBadTagException e) { /* somebody else's */ }
        }
        throw new IOException("a stranger");
    }
    void patience(int ms) throws IOException { s.setSoTimeout(ms); }
    JSONObject hear() throws Exception { byte[] b = read(); return new JSONObject(new String(b, 1, b.length - 1, "UTF-8")); }
    @Override public void close() { try { s.close(); } catch (IOException e) { /* closed */ } }
}
