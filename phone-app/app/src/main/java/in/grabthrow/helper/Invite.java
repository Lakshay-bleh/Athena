package in.grabthrow.helper;

import java.net.URLDecoder;
import java.net.URLEncoder;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** What stands in the code one phone shows and the other scans. It works once, and only while it is on the screen. */
final class Invite {
    final List<String> hosts = new ArrayList<>();
    int port;
    byte[] secret;
    String id = "", name = "";

    private static final String MARK = "ATHENA1";

    String text() {
        try {
            return String.join(" ", MARK, String.join(",", hosts), String.valueOf(port), Base64.getUrlEncoder().withoutPadding().encodeToString(secret), id, URLEncoder.encode(name, "UTF-8"));
        } catch (java.io.UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Null when this is some other code. */
    static Invite read(String text) {
        String[] a = text == null ? new String[0] : text.trim().split(" ");
        if (a.length != 6 || !a[0].equals(MARK)) return null;
        try {
            Invite i = new Invite();
            for (String h : a[1].split(",")) if (address(h) && i.hosts.size() < 6) i.hosts.add(h);
            i.port = Integer.parseInt(a[2]);
            i.secret = Base64.getUrlDecoder().decode(a[3]);
            i.id = a[4];
            i.name = name(URLDecoder.decode(a[5], "UTF-8"));
            return i.hosts.isEmpty() || !port(i.port) || i.secret.length != 32 || !id(i.id) ? null : i;
        } catch (IllegalArgumentException | java.io.UnsupportedEncodingException e) {
            return null;
        }
    }

    /** The key both phones keep. The one in the picture is used only for this one meeting. */
    byte[] lasting(String scanner) { return mac(secret, "athena phones", id.getBytes(), scanner.getBytes()); }

    static byte[] mac(byte[] key, String what, byte[]... parts) {
        try {
            Mac m = Mac.getInstance("HmacSHA256");
            m.init(new SecretKeySpec(key, "HmacSHA256"));
            m.update(what.getBytes("UTF-8"));
            for (byte[] p : parts) m.update(p);
            return m.doFinal();
        } catch (Exception e) {
            throw new IllegalStateException(e);   // every phone has this
        }
    }

    static boolean id(String s) { return s.matches("[0-9a-f]{16}"); }

    static boolean port(int p) { return p > 1023 && p < 65536; }

    /** Only numbers and only at home: 10.x, 172.16 to 172.31, 192.168.x and what phones give themselves without a router. */
    static boolean address(String h) {
        if (!h.matches("\\d{1,3}(\\.\\d{1,3}){3}")) return false;
        String[] p = h.split("\\.");
        for (String n : p) if (Integer.parseInt(n) > 255) return false;
        int b = Integer.parseInt(p[1]);
        return p[0].equals("10") || p[0].equals("172") && b > 15 && b < 32 || h.startsWith("192.168.") || h.startsWith("169.254.");
    }

    static String name(String s) {
        String n = s.replaceAll("[\\p{Cntrl}\\p{Cf}]", "").trim();
        return n.isEmpty() ? "Another phone" : n.length() > 40 ? n.substring(0, 40).trim() : n;
    }
}
