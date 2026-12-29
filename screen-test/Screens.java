package in.grabthrow.helper;
import java.nio.file.*;
import java.util.*;

/** Reads the example screens, one file each, and says what Page makes of them: file, title, search, link, address. test_screens.py compares. "-v": also what each piece was. */
class Screens {
    public static void main(String[] files) throws Exception {
        for (String f : files) {
            Page p = null;
            for (String line : Files.readAllLines(Path.of(f))) { String[] a = line.split("\t", -1);
                if (a[0].equals("SCREEN")) { p = new Page(); p.label = a[2]; p.window = a[3]; int[] at = Arrays.stream(a[4].split(",")).mapToInt(Integer::parseInt).toArray(); p.l = at[0]; p.t = at[1]; p.r = at[2]; p.b = at[3]; p.dp = Float.parseFloat(a[5]); p.login = a[6].equals("true"); p.typing = a[7].equals("true"); }
                else if (p != null && a.length == 6) { Page.Bit x = new Page.Bit(); x.text = a[0]; x.id = a[1]; x.hint = a[2]; int[] at = Arrays.stream(a[3].split(",")).mapToInt(Integer::parseInt).toArray(); x.l = at[0]; x.t = at[1]; x.r = at[2]; x.b = at[3]; String k = a[4];
                    x.heading = k.contains("h"); x.tap = k.contains("t"); x.field = k.contains("f"); x.spoken = k.contains("s"); x.picked = k.contains("p"); x.box = k.contains("x"); x.button = k.contains("b"); x.system = k.contains("a"); x.web = k.contains("w"); x.size = Float.parseFloat(a[5]); p.bits.add(x); } }
            p.judge(x -> 0); System.out.println(String.join("\t", Path.of(f).getFileName().toString(), String.valueOf(p.title), String.valueOf(p.search), String.valueOf(p.link), String.valueOf(p.address())));
        }
    }
}
