package in.grabthrow.helper;
import static org.junit.Assert.*;
import com.google.mediapipe.tasks.components.containers.*;
import java.util.*;
import org.junit.Test;

/** Which hand the phone follows. That shown() gives the same numbers as the laptop's is tested in test_judge.py. */
public class HandTest {
    private static Hand hand(float x, float size, float show) { Hand h = new Hand(Hand.OPEN, x, .5f, size, 1); h.show = show; return h; }

    @Test public void theOneHeldUpBeforeABiggerOneThatRests() {
        List<Hand> two = List.of(hand(.2f, .4f, .1f), hand(.7f, .2f, .9f));
        assertEquals(1, Hand.pick(two, .5f, .5f, false, false));
        assertEquals(1, Hand.pick(two, .2f, .5f, true, false));   // also when the resting one was followed until now
        assertEquals(0, Hand.pick(List.of(hand(.2f, .4f, .9f), hand(.7f, .2f, .9f)), .5f, .5f, false, false));   // both held up: the nearer one
    }

    @Test public void whatIsHeldStaysWithItsHand() {
        assertEquals(0, Hand.pick(List.of(hand(.3f, .1f, .2f), hand(.8f, .4f, 1)), .32f, .5f, true, true));
        assertEquals(-1, Hand.pick(List.of(hand(.9f, .4f, .2f)), .2f, .5f, true, true));   // its hand is out of sight for a moment, and only a resting one is there
        assertEquals(0, Hand.pick(List.of(hand(.9f, .4f, .9f)), .2f, .5f, true, true));
        assertEquals(-1, Hand.pick(List.of(), .2f, .5f, false, false));
    }

    @Test public void aHandThatHangsScoresLow() {
        List<Landmark> flat = new ArrayList<>(); List<NormalizedLandmark> up = new ArrayList<>(), down = new ArrayList<>();
        for (int i = 0; i < 21; i++) {
            float x = i == 5 ? .03f : i == 17 ? -.03f : 0, y = i == 0 ? 0 : -.08f;
            flat.add(Landmark.create(x, y, 0)); up.add(NormalizedLandmark.create(.5f + x, .5f + y, 0)); down.add(NormalizedLandmark.create(.5f + x, .5f - y, 0));
        }
        assertEquals(1, Hand.shown(flat, up, 1.33f), 1e-6); assertEquals(0, Hand.shown(flat, down, 1.33f), 1e-6);
    }

    @Test public void theOutlineOfAHand() {
        float[] h = Sight.hull(new float[]{0, 0, 4, 0, 4, 4, 0, 4, 2, 2, 1, 3, 2, 0});
        assertEquals(8, h.length);
        float all = 0;
        for (int i = 0; i < 8; i += 2) all += h[i] * h[(i + 3) % 8] - h[(i + 2) % 8] * h[i + 1];
        assertEquals(16, Math.abs(all) / 2, .001);
    }

    /** Palm of length 1 upwards; each tip so far from its knuckle. */
    private static List<Landmark> fist(float tips) {
        List<Landmark> w = new ArrayList<>();
        for (int i = 0; i < 21; i++) w.add(Landmark.create(0, i == 0 ? 0 : 1, 0));
        for (int i : new int[]{8, 12, 16, 20}) w.set(i, Landmark.create(tips, 1, 0));
        return w;
    }

    @Test public void aHandAroundAMugIsNoRealFist() {
        assertTrue(Hand.tucked(fist(.3f)));
        assertTrue(Hand.tucked(fist(.49f)));
        assertFalse(Hand.tucked(fist(.52f)));
        assertFalse(Hand.tucked(fist(.9f)));
    }
}
