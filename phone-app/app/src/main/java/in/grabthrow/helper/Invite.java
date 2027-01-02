package in.grabthrow.helper;

import java.math.BigInteger;
import java.net.URLDecoder;
import java.net.URLEncoder;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import javax.crypto.Mac;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** What stands in the code one device shows and the other scans. It works once, for some minutes, and only while it is on the screen. */
final class Invite {
    final List<String> hosts = new ArrayList<>();
    int port;
    byte[] secret;
    String id = "", name = "";
    /** What shows it: "phone", "laptop", or "" from an older Athena and a TV. It stands before the addresses, where older ones skip it. */
    String kind = "";
    /** The same secret for typing, or "". */
    String letters = "";

    private static final String MARK = "ATHENA1";

    String text() {
        try {
            return String.join(" ", MARK, (kind.isEmpty() ? "" : kind + ",") + String.join(",", hosts), String.valueOf(port), Base64.getUrlEncoder().withoutPadding().encodeToString(secret), id, URLEncoder.encode(name, "UTF-8"));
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
            String first = a[1].split(",", 2)[0];
            if (first.equals("phone") || first.equals("laptop")) i.kind = first;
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

    /** What to say about a code that is none of these. Never the code itself. */
    static String wrong(String text) {
        String t = text == null ? "" : text.trim();
        if (t.startsWith("WIFI:")) return "That's a code for a Wi-Fi, not one of Athena's.";
        if (t.startsWith("http://") || t.startsWith("https://")) return "That's a web address, not a code from Athena. On the laptop, open Athena and choose \"Connect a device\".";
        if (t.matches("(?s)ATHENA\\d{1,4}\\b.*")) return t.startsWith(MARK + " ") ? "That code isn't whole. Take the one the other device shows now." : "That code is from a newer Athena. Update this one.";
        return "That isn't a code from Athena. On the other device, open Athena and choose \"Connect a device\".";
    }

    // the same code for typing

    private static final String LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";

    /** Makes the secret out of 24 letters that hold the first address, the port and 64 random bits. Guessing is made slow, as mates.py does on the laptop. Takes a moment. */
    void typed() {
        try {
            byte[] b = new byte[14];
            System.arraycopy(java.net.InetAddress.getByName(hosts.get(0)).getAddress(), 0, b, 0, 4);
            b[4] = (byte) (port >> 8);
            b[5] = (byte) port;
            byte[] some = new byte[8];
            do {   // it must not look like a laptop's
                new SecureRandom().nextBytes(some);
                System.arraycopy(some, 0, b, 6, 8);
            } while (check("athena phone code", b) == check("athena code", b));
            letters = letters(b);
            secret = stretched(letters);
        } catch (Exception e) {
            throw new IllegalStateException(e);   // every phone has these
        }
    }

    /** Address, port and secret, and behind them one byte that shows a mistake in typing. */
    static String letters(byte[] b) throws Exception {
        byte[] all = java.util.Arrays.copyOf(b, 15);
        all[14] = check("athena phone code", b);
        BigInteger n = new BigInteger(1, all);
        StringBuilder s = new StringBuilder();
        for (int i = 23; i >= 0; i--) s.append(LETTERS.charAt(n.shiftRight(5 * i).intValue() & 31));
        return s.toString();
    }

    static byte[] stretched(String letters) throws Exception {
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(new PBEKeySpec(letters.toCharArray(), "athena phone code".getBytes("UTF-8"), 100_000, 256)).getEncoded();
    }

    private static byte check(String what, byte[] b) throws Exception {
        MessageDigest d = MessageDigest.getInstance("SHA-256");
        d.update(what.getBytes("UTF-8"));
        return d.digest(b)[0];
    }

    /** In groups of four, as it is read out. */
    String shown() { return letters.replaceAll("(.{4})(?=.)", "$1-"); }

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
