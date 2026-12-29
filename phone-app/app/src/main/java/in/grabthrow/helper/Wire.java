package in.grabthrow.helper;
import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import javax.crypto.Cipher;
import javax.crypto.spec.*;

/** The private line to the laptop. Every message is sealed with a key that is used for one throw only, and numbered. */
final class Wire implements Closeable {
    static final int JSON = 0, CARD = 1, DATA = 2;
    private final Socket s; private final SecretKeySpec key; private DataInputStream in; private DataOutputStream out; private long sent, got;
    Wire(byte[] key) { this.key = new SecretKeySpec(key, "AES"); s = new Socket(); }
    /** A line that is open already. */
    Wire(byte[] key, Socket s, DataInputStream in) throws IOException { this.key = new SecretKeySpec(key, "AES"); this.s = s; this.in = in; out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream())); }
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
        s.connect(new InetSocketAddress(host, port), patience); s.setTcpNoDelay(true);
        in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 16)); out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream()));
    }
    private Cipher cipher(int mode, int side, long n) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(mode, key, new GCMParameterSpec(128, ByteBuffer.allocate(12).putInt(side).putLong(n).array())); return c;
    }
    void send(String json) throws Exception { send(JSON, json.getBytes("UTF-8")); }
    synchronized void send(int kind, byte[] b) throws Exception {
        byte[] p = new byte[b.length + 1]; p[0] = (byte) kind; System.arraycopy(b, 0, p, 1, b.length);
        byte[] c = cipher(Cipher.ENCRYPT_MODE, 1, sent++).doFinal(p); out.writeInt(c.length); out.write(c); out.flush();
    }
    /** First byte is the type. */
    byte[] read() throws Exception {
        int n = in.readInt(); if (n < 17 || n > 1 << 21) throw new IOException("bad size");
        byte[] c = new byte[n]; in.readFully(c); return cipher(Cipher.DECRYPT_MODE, 0, got++).doFinal(c);
    }
    @Override public void close() { try { s.close(); } catch (IOException e) { /* closed */ } }
}
