package in.grabthrow.helper;
import java.util.*;

/** The printed text of a page, from the pieces a text reader finds. No Android in here, so it can be tested on a computer. */
final class Paper {
    /** One paragraph: its lines, and where it stands on the picture. */
    static final class Part { final List<String> lines; final int l, t, r, b; boolean on = true; Part(List<String> lines, int l, int t, int r, int b) { this.lines = lines; this.l = l; this.t = t; this.r = r; this.b = b; } }

    /** In the order a person reads. The page is cut along its white gaps: a gap from top to bottom parts two columns, a gap from side to side parts what stands above and below. */
    static List<Part> order(List<Part> all) {
        if (all.size() < 2) return new ArrayList<>(all);
        List<Part> x = new ArrayList<>(all), out = new ArrayList<>(); x.sort(Comparator.comparingInt(p -> p.l)); int n = gap(x, true);
        if (n == 0) {
            x.sort(Comparator.comparingInt(p -> p.t)); int first = gap(x, false); if (first == 0) return x;
            for (int k = x.size() - 1; k > 0 && n == 0; k--) if (parted(x, k, false)) { List<Part> top = new ArrayList<>(x.subList(0, k)); top.sort(Comparator.comparingInt(p -> p.l)); if (gap(top, true) > 0) n = k; }   // columns stay whole down to the next wide piece
            if (n == 0) n = first;
        }
        out.addAll(order(x.subList(0, n))); out.addAll(order(x.subList(n, x.size()))); return out;
    }
    /** How many stand before the first gap, 0 without one. A photo is never quite straight, so boxes may touch a little. */
    private static int gap(List<Part> x, boolean columns) { for (int k = 1; k < x.size(); k++) if (parted(x, k, columns)) return k; return 0; }
    private static boolean parted(List<Part> x, int k, boolean columns) {
        float end = -1e9f, start = 1e9f; for (int i = 0; i < x.size(); i++) { Part p = x.get(i); float slack = (columns ? p.r - p.l : Math.min(p.b - p.t, (p.b - p.t) / (float) Math.max(1, p.lines.size()))) * (columns ? .06f : .3f); if (i < k) end = Math.max(end, (columns ? p.r : p.b) - slack); else start = Math.min(start, (columns ? p.l : p.t) + slack); }
        return start >= end;
    }

    /** Lines become paragraphs again, and a word cut at the end of a line is joined. */
    static String text(List<Part> parts, boolean chosen) {
        StringBuilder s = new StringBuilder();
        for (Part p : order(parts)) {
            if (chosen && !p.on) continue; if (s.length() > 0) s.append("\n\n"); String before = "";
            for (String l : p.lines) {
                l = l.trim(); if (l.isEmpty()) continue;
                if (!before.isEmpty()) {
                    int n = s.length();
                    if (before.length() > 2 && before.endsWith("-") && Character.isLetter(before.charAt(before.length() - 2)) && Character.isLowerCase(l.charAt(0))) s.setLength(n - 1);
                    else s.append(item(l) ? '\n' : ' ');
                }
                s.append(l); before = l;
            }
        }
        return s.toString();
    }
    /** A line of a list keeps its own line. */
    private static boolean item(String l) { return l.matches("([\u2022\u25cf\u25aa\u2013*-]|\\(?(\\d{1,3}|[a-zA-Z]|[ivx]{1,4})[.)])\\s.*"); }
}
