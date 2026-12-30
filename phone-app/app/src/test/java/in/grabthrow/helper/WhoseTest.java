package in.grabthrow.helper;
import static org.junit.Assert.*;
import com.google.mediapipe.tasks.components.containers.*;
import java.util.*;
import org.junit.Test;

/** The numbers the laptop tells hands apart by. The same hands go through whose.py in test_judge.py. */
public class WhoseTest {
    private static List<Landmark> hand(double k) {
        List<Landmark> w = new ArrayList<>();
        for (int i = 0; i < 21; i++) { int f = (i - 1) / 4, j = (i - 1) % 4; w.add(i == 0 ? Landmark.create(0, 0, 0) : Landmark.create((float) (k * (f - 2) * .02), (float) (k * (.08 + j * .03)), 0)); }
        return w;
    }

    @Test public void lengthsOnlyFromAnOpenHandAndNearOrFarAlike() {
        double[] a = Whose.look(hand(1), true, null, null, null), b = Whose.look(hand(2), true, null, null, null), shut = Whose.look(hand(1), false, null, null, null);
        for (int i = 0; i < 5; i++) { assertEquals(a[i], b[i], 1e-5); assertTrue(Double.isNaN(shut[i])); }
        assertTrue(Double.isNaN(a[5]));
    }

    @Test public void twiceTheLightIsTheSameColour() {
        float[] hand = {90, 60, 50}, sleeve = {30, 40, 80}, room = {70, 70, 70};
        double[] a = Whose.look(hand(1), false, hand, sleeve, room), b = Whose.look(hand(1), false, new float[]{180, 120, 100}, new float[]{60, 80, 160}, new float[]{140, 140, 140});
        for (int i = 5; i < 10; i++) assertEquals(a[i], b[i], .12);
        assertTrue(Double.isNaN(Whose.look(hand(1), false, new float[]{9, 9, 9}, sleeve, room)[5]));   // too dark
    }

    /** A dot in the camera's own picture, turned upright and mirrored like the finder's picture, is found again. */
    @Test public void theSamePlaceInThePictureOfTheCamera() {
        for (int turned : new int[]{0, 90, 180, 270}) {
            float a = .2f, b = .7f, u = a, v = b;
            for (int i = 0; i < turned / 90; i++) { float old = u; u = 1 - v; v = old; }   // a quarter to the right
            float[] back = Whose.raw(1 - u, v, turned);
            assertEquals(turned + "", a, back[0], 1e-6);
            assertEquals(turned + "", b, back[1], 1e-6);
        }
    }
}
