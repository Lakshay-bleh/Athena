package in.grabthrow.helper;
import java.util.*;

/** Checks the order and the joining of the text of a page. Run it with: java -cp (built classes) in.grabthrow.helper.PaperTest */
class PaperTest {
    static int bad; static Paper.Part p(int l, int t, int r, int b, String... x) { return new Paper.Part(List.of(x), l, t, r, b); }
    static void is(String name, String want, Paper.Part... x) { List<Paper.Part> all = new ArrayList<>(List.of(x)); for (int i = 0; i < 6; i++) { String got = Paper.text(all, true); if (!got.equals(want)) { bad++; System.out.println(name + "\n  want " + want.replace("\n", "|") + "\n  got  " + got.replace("\n", "|")); return; } Collections.shuffle(all, new Random(i)); } }
    public static void main(String[] a) {
        is("words cut at the end of a line", "An example of joined words, well-known ones too", p(0, 0, 100, 40, "An exam-", "ple of joined words, well-known", "ones too"));
        is("a list keeps its lines", "To buy\n1. milk\n2. bread\n- tea", p(0, 0, 100, 40, "To buy", "1. milk", "2. bread", "- tea"));
        is("top to bottom", "A\n\nB\n\nC", p(0, 0, 100, 20, "A"), p(0, 30, 100, 50, "B"), p(0, 60, 95, 80, "C"));
        is("two columns", "L1\n\nL2\n\nR1\n\nR2", p(0, 0, 100, 50, "L1"), p(0, 60, 100, 110, "L2"), p(120, 0, 220, 40, "R1"), p(120, 50, 220, 110, "R2"));
        is("the right column starts a little higher", "L1\n\nL2\n\nR1", p(0, 5, 100, 50, "L1"), p(0, 60, 100, 110, "L2"), p(120, 0, 220, 40, "R1"));
        is("a heading over two columns", "Title\n\nL1\n\nL2\n\nR1\n\nR2", p(0, 0, 220, 20, "Title"), p(0, 30, 100, 80, "L1"), p(0, 90, 100, 140, "L2"), p(120, 30, 220, 80, "R1"), p(120, 90, 220, 140, "R2"));
        is("a wide line between two rows of columns", "L1\n\nR1\n\nWide\n\nL2\n\nR2", p(0, 0, 100, 40, "L1"), p(120, 0, 220, 40, "R1"), p(0, 50, 220, 70, "Wide"), p(0, 80, 100, 120, "L2"), p(120, 80, 220, 120, "R2"));
        is("columns of several paragraphs over a wide line", "L1\n\nL2\n\nR1\n\nR2\n\nWide", p(0, 0, 100, 40, "L1"), p(0, 50, 100, 90, "L2"), p(120, 0, 220, 40, "R1"), p(120, 50, 220, 90, "R2"), p(0, 100, 220, 120, "Wide"));
        Paper.Part off = p(0, 30, 100, 50, "B"); off.on = false; is("left out", "A", p(0, 0, 100, 20, "A"), off); is("nothing", "", p(0, 0, 9, 9, " "));
        int[] c = new int[90 * 120]; for (int y = 0; y < 120; y++) for (int x = 0; x < 90; x++) c[y * 90 + x] = y > 20 && y < 100 && x > 15 + y / 20 && x < 75 ? 0xF0F0EA : 0x604A38; float[] q = Paper.corners(c, 90, 120);
        if (q == null || Math.abs(q[0] - 17) > 2 || Math.abs(q[1] - 21) > 2 || Math.abs(q[4] - 75) > 2 || Math.abs(q[5] - 100) > 2) { bad++; System.out.println("sheet: " + Arrays.toString(q)); }
        if (Paper.corners(new int[90 * 120], 90, 120) != null) { bad++; System.out.println("a sheet in the dark"); }
        System.out.println(bad == 0 ? "pages: all well" : bad + " wrong"); if (bad > 0) System.exit(1);
    }
}
