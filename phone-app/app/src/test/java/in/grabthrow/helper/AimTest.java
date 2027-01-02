package in.grabthrow.helper;

import static org.junit.Assert.*;

import java.util.List;
import org.junit.Test;

/** Aiming at a device whose camera can't see the hand. */
public class AimTest {
    private double t = 100;

    private int move(Aim a, double from, double to, double secs) {
        int changes = 0;
        for (int i = 1; i <= secs * 30; i++) if (a.hand(from + (to - from) * i / (secs * 30), t += 1 / 30.)) changes++;
        return changes;
    }

    private static Aim row(String last) {
        Aim a = new Aim();
        a.add(Aim.LAPTOP, "Laptop", last);
        a.add("tv", "TV", last);
        return a;
    }

    @Test public void withoutSuchADeviceThereIsNoRow() {
        Aim a = new Aim();
        assertEquals(0, move(a, .2, .9, 3));
        assertNull(a.chosen());
    }

    @Test public void aQuickThrowNeverMeetsIt() {
        Aim a = row("");
        assertEquals(0, move(a, .2, .8, .4));
        assertNull(a.chosen());
    }

    @Test public void leftAndRight() {
        Aim a = row("");
        assertEquals(1, move(a, .5, .5, 1));
        assertEquals("", a.chosen());
        move(a, .5, .65, .3);
        assertEquals(Aim.LAPTOP, a.chosen());
        move(a, .65, .95, .5);
        assertEquals("tv", a.chosen());
        move(a, .95, .82, .3);   // from the end it goes back at once
        assertEquals(Aim.LAPTOP, a.chosen());
    }

    @Test public void theLastChoiceIsMarked() {
        Aim a = row("tv");
        move(a, .5, .5, 1);
        assertEquals("tv", a.chosen());
        a.fresh();
        assertNull(a.chosen());
    }

    private static Friends.One phone(String id, boolean tv) {
        Friends.One f = new Friends.One();
        f.id = id;
        f.tv = tv;
        return f;
    }

    @Test public void theVolumeButtonsNeedNoList() {
        Friends.One a = phone("a", false), b = phone("b", false), tv = phone("tv", true);
        List<Friends.One> all = List.of(a, tv, b);
        assertNull(Start.aimed(all, "", true));
        assertNull(Start.aimed(all, Aim.LAPTOP, true));
        assertSame(b, Start.aimed(all, "b", true));
        assertSame(a, Start.aimed(all, "", false));
        assertSame(a, Start.aimed(all, "tv", true));   // a TV sees no hand, so a phone leads and the TV is marked
        assertSame(tv, Start.aimed(List.of(tv), "tv", true));
    }

    @Test public void aPhoneThatCantSeeIsMeantAtOnce() {
        Aim a = row("");
        a.mark("tv");
        move(a, .5, .5, 1);
        assertEquals("tv", a.chosen());
    }
}
