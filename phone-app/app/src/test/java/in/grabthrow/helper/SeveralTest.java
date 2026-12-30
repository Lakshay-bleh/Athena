package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.io.File;
import java.nio.file.Files;
import java.util.*;
import org.junit.*;
import org.junit.rules.TemporaryFolder;

public class SeveralTest {
    @Rule public TemporaryFolder box = new TemporaryFolder();
    private File root;

    @Before public void files() throws Exception {
        root = box.getRoot();
        for (String f : new String[]{"Download/Trip/plan.txt", "Download/Trip/Day 1/sea.jpg", "Download/Trip/Day 1/sun.jpg", "Download/bill.pdf", "Documents/Trip/plan.txt", "Documents/Work/a.txt"}) {
            File to = new File(root, f);
            to.getParentFile().mkdirs();
            Files.write(to.toPath(), f.getBytes());
        }
    }

    private Several find(List<String> ticked, String... names) {
        return find(ticked.size(), ticked, names);
    }

    private Several find(int count, List<String> ticked, String... names) {
        List<Set<String>> each = new ArrayList<>();
        for (String s : ticked) each.add(Set.of(s, "2 B 8:27 AM"));
        return Several.find("My Files", each, count, List.of(names), root, Long.MAX_VALUE);
    }

    private static String told(Several s) {
        StringBuilder b = new StringBuilder(s.folder).append(':');
        for (Several.One o : s.all) b.append(' ').append(o.in()).append('/').append(o.file().getName());
        return b.toString();
    }

    @Test public void openFolder() {
        assertEquals("Trip: Day 1/sea.jpg Day 1/sun.jpg /plan.txt", told(find(List.of(), "Trip", "Day 1", "plan.txt")));
    }

    @Test public void tickedOnes() {
        assertEquals(": /sea.jpg /sun.jpg", told(find(List.of("sea.jpg", "sun.jpg"), "2 selected", "sea.jpg", "sun.jpg")));
        assertEquals(": Day 1/sea.jpg Day 1/sun.jpg /plan.txt", told(find(List.of("Day 1", "plan.txt"), "Day 1", "plan.txt")));
    }

    @Test public void notCertain() {
        assertNull(find(List.of(), "Trip", "plan.txt"));             // two folders look like this
        assertNull(find(List.of("plan.txt"), "plan.txt"));
        assertNull(find(List.of(), "Download", "bill.pdf", "Trip"));   // never everything there is
        assertNull(find(List.of("gone.txt", "plan.txt"), "plan.txt", "gone.txt"));
        assertNull(find(List.of(), "Recent", "sea.jpg"));
        assertNull(find(5, List.of("sea.jpg", "sun.jpg"), "sea.jpg", "sun.jpg"));   // three more, out of sight
    }

    @Test public void staysInside() {
        assertEquals("Trip/Day 1", Several.inside("Trip", "Day 1"));
        assertEquals("Trip/_/_/etc", Several.inside("Trip", "../../etc"));
        assertEquals("a_b", Several.safe("a/b"));
    }

    @Test public void managers() {
        for (String s : new String[]{"com.sec.android.app.myfiles", "com.google.android.documentsui", "com.android.documentsui", "com.google.android.apps.nbu.files"}) assertTrue(s, Several.manager(s));
        for (String s : new String[]{"com.whatsapp", "com.android.chrome", "com.netflix.mediaclient"}) assertFalse(s, Several.manager(s));
    }

    @Test public void row() {
        assertTrue(Several.beside(bit(0, 100, 80, 180), bit(100, 110, 500, 150)));
        assertTrue(Several.beside(bit(0, 90, 1080, 200), bit(100, 110, 500, 150)));
        assertFalse(Several.beside(bit(0, 300, 80, 380), bit(100, 110, 500, 150)));
        assertFalse(Several.beside(bit(0, 0, 1080, 2000), bit(100, 110, 500, 150)));
    }

    @Test public void tile() {
        assertTrue(Several.beside(bit(64, 760, 528, 1360), bit(196, 1250, 268, 1295)));
        assertFalse(Several.beside(bit(64, 760, 528, 1360), bit(683, 1250, 777, 1295)));
        assertFalse(Several.beside(bit(604, 253, 696, 290), bit(63, 250, 203, 290)) && Several.beside(bit(64, 760, 528, 1360), bit(196, 250, 268, 295)));
    }

    @Test public void datesAreTickedToo() {
        List<Set<String>> loose = List.of(Set.of("sea.jpg"), Set.of("8:45 AM"), Set.of("sun.jpg"), Set.of("2 B"));
        assertEquals(2, Several.find("2 selected", loose, 2, List.of("sea.jpg", "sun.jpg"), root, Long.MAX_VALUE).all.size());
        assertNull(Several.find("My Files", loose, 0, List.of("sea.jpg", "sun.jpg"), root, Long.MAX_VALUE));
    }

    @Test public void howMany() {
        assertEquals(12, Several.count("12 selected"));
        assertEquals(3, Several.count("Ausgewählt: 3"));
        assertEquals(0, Several.count("Trip"));
        assertEquals(0, Several.count("2 B 8:27 AM"));
    }

    private static Page.Bit bit(int l, int t, int r, int b) {
        Page.Bit x = new Page.Bit();
        x.l = l;
        x.t = t;
        x.r = r;
        x.b = b;
        return x;
    }
}
