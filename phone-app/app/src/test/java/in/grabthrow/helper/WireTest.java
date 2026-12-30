package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.io.DataInputStream;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.List;
import org.json.JSONObject;
import org.junit.Test;

public class WireTest {
    /** The laptop may send 30 000 characters, and writes each Hindi letter as six. */
    @Test public void aLongCopyFitsInTheFirstMessage() throws Exception {
        byte[] key = new byte[32], other = new byte[32];
        other[0] = 1;
        String text = "\\u0928".repeat(30_000);
        try (ServerSocket door = new ServerSocket(0); Wire out = new Wire(key)) {
            out.open("127.0.0.1", door.getLocalPort(), 2000);
            Thread t = new Thread(() -> { try { out.send("{\"text\":\"" + text + "\"}"); } catch (Exception e) { /* the other end says it */ } });
            t.start();
            Socket s = door.accept();
            s.setSoTimeout(5000);
            try (Wire in = Wire.first(List.of(other, key), s, new DataInputStream(s.getInputStream()), 0)) {
                assertEquals(1, in.which);
                JSONObject j = in.hear();
                assertEquals("\u0928".repeat(30_000), j.getString("text"));
            }
            t.join();
        }
    }
}
