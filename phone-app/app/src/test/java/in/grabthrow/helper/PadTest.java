package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;

public class PadTest {
    private final List<String> said = new ArrayList<>();
    private final Pad pad = new Pad(1, said::add);

    @Test public void taps() {
        pad.down(1, 50, 50, 1000);
        pad.move(52, 51);
        pad.up(0, 52, 51, 1080);
        pad.down(1, 50, 50, 3000);
        pad.down(2, 50, 50, 3020);
        pad.up(1, 50, 50, 3080);
        pad.up(0, 50, 50, 3090);
        assertEquals(List.of("{\"button\":\"left\",\"is\":\"tap\"}", "{\"button\":\"right\",\"is\":\"tap\"}"), said);
    }

    @Test public void aLongPressIsNoTap() {
        pad.down(1, 50, 50, 1000);
        pad.up(0, 50, 50, 1900);
        assertEquals(List.of(), said);
    }

    @Test public void movesAndScrolls() {
        pad.down(1, 0, 0, 1000);
        pad.move(20, 0);
        pad.move(30, 0);
        pad.up(0, 30, 0, 1100);
        assertEquals(1, said.size());
        assertTrue(said.get(0), said.get(0).startsWith("{\"move\":[1") || said.get(0).startsWith("{\"move\":[2"));
        said.clear();
        pad.down(1, 0, 0, 2000);
        pad.down(2, 0, 0, 2010);
        pad.move(0, 20);
        pad.move(0, 30);
        pad.up(1, 0, 30, 2100);
        pad.up(0, 0, 30, 2110);
        assertEquals(List.of("{\"scroll\":[-0.0,-16.0]}"), said);
    }

    @Test public void aDragAlwaysLetsGo() {
        pad.down(1, 0, 0, 1000);
        pad.up(0, 0, 0, 1050);
        pad.down(1, 0, 0, 1150);
        pad.move(20, 0);
        pad.move(25, 0);
        pad.cancel();
        assertEquals("{\"button\":\"left\",\"is\":\"down\"}", said.get(1));
        assertEquals("{\"button\":\"left\",\"is\":\"up\"}", said.get(said.size() - 1));
    }
}
