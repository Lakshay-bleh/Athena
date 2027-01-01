package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.nio.ByteBuffer;
import org.junit.Test;

public class PaceTest {
    @Test public void theQuickestTheCameraCan() {
        int[][] can = {{15, 15}, {15, 30}, {30, 30}, {7, 60}, {30, 60}, {60, 60}, {120, 120}};
        assertArrayEquals(new int[]{60, 60}, Pace.speed(can, 16_666_666, 60));
        assertArrayEquals(new int[]{30, 30}, Pace.speed(can, 33_333_333, 60));   // this size is slower
        assertArrayEquals(new int[]{30, 30}, Pace.speed(can, 16_666_666, 30));   // for a dark room
        assertArrayEquals(new int[]{15, 60}, Pace.speed(new int[][]{{7, 30}, {15, 60}, {7, 60}}, 16_666_666, 60));
        assertNull(Pace.speed(new int[0][], 0, 60));
    }

    @Test public void beginsWithAWholePicture() {
        Pace p = new Pace();
        assertFalse(p.may(false));
        assertTrue(p.wants());
        assertFalse("asked for once only", p.wants());
        assertTrue(p.may(true));
        assertTrue(p.may(false));
        assertFalse(p.wants());
    }

    /** A slow Wi-Fi: nothing waits in a line. After the gap it goes on with a whole picture, less fine than before. */
    @Test public void dropsWhatWouldBeLate() {
        Pace p = new Pace();
        assertTrue(p.may(true));
        for (int i = 1; i < Pace.MOST; i++) assertTrue(p.may(false));
        assertFalse(p.may(false));
        assertFalse("not even a whole one while so many are on their way", p.may(true));
        assertFalse("no room yet", p.wants());
        assertEquals(Pace.BEST * 2 / 3, p.change());
        assertEquals(0, p.change());
        while (p.waiting() > 0) p.arrived();
        assertFalse(p.may(false));
        assertTrue(p.wants());
        assertTrue(p.may(true));
        assertTrue(p.may(false));
    }

    @Test public void theRateStaysInItsLimitsAndComesBack() {
        Pace p = new Pace();
        for (int n = 0; n < 20; n++) {
            p.may(true);
            for (int i = 0; i < Pace.MOST; i++) p.may(false);
            while (p.waiting() > 0) p.arrived();
        }
        assertEquals(Pace.LEAST, p.change());
        assertTrue(p.may(true));
        p.arrived();
        for (int i = 0; i < 5000; i++) { assertTrue(p.may(false)); p.arrived(); }
        assertEquals(Pace.BEST, p.change());
    }

    @Test public void standsUpright() {
        assertEquals(90, Pace.upright(90, 0, false));    // upright in the hand, back camera
        assertEquals(0, Pace.upright(90, 270, false));   // on its left side, the way films are taken
        assertEquals(180, Pace.upright(90, 90, false));
        assertEquals(270, Pace.upright(270, 0, true));
        assertEquals(0, Pace.upright(270, 270, true));
    }

    @Test public void aTiltedPhoneDoesNotFlicker() {
        assertEquals(0, Pace.quarter(50, 0));
        assertEquals(90, Pace.quarter(70, 0));
        assertEquals(90, Pace.quarter(40, 90));
        assertEquals(270, Pace.quarter(-1, 270));
        assertEquals(0, Pace.quarter(350, 270));
        assertEquals(0, Pace.quarter(355, 0));
    }

    @Test public void aFittingSize() {
        assertArrayEquals(new int[]{1280, 720}, Pace.size(new int[][]{{4000, 3000}, {1920, 1080}, {1280, 960}, {1280, 720}, {640, 480}}));
        assertArrayEquals(new int[]{960, 540}, Pace.size(new int[][]{{1280, 960}, {960, 540}}));
        assertArrayEquals(new int[]{640, 480}, Pace.size(new int[][]{{4000, 3000}, {640, 480}, {320, 240}}));
    }

    @Test public void aWholePictureBringsItsHead() {
        assertArrayEquals(new byte[]{1, 7, 8, 9}, Pace.pack(true, new byte[]{7, 8}, ByteBuffer.wrap(new byte[]{9})));
        assertArrayEquals(new byte[]{0, 9}, Pace.pack(false, new byte[]{7, 8}, ByteBuffer.wrap(new byte[]{9})));
    }
}
