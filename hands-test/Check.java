package in.grabthrow.helper;
import com.google.mediapipe.tasks.components.containers.*;
import java.util.*;

/** Gives the phone's answers for the example hands, one line for each. test_judge.py asks it and compares them with the laptop's. */
class Check {
    static final Scanner in = new Scanner(System.in).useLocale(Locale.ROOT);
    static float f() { return in.nextFloat(); }
    public static void main(String[] none) {
        var sx = new Hand.Smooth(); var fx = new Hand.Follow(.5f); var real = new Hand.Real();
        while (in.hasNext()) switch (in.next()) {
            case "hand" -> {
                List<Landmark> world = new ArrayList<>(); List<NormalizedLandmark> image = new ArrayList<>();
                for (int i = 0; i < 21; i++) world.add(new Landmark(f(), f(), f())); for (int i = 0; i < 21; i++) image.add(new NormalizedLandmark(f(), f()));
                Hand h = Hand.of(List.of(world), List.of(image), 640, 480, false), z = Hand.of(List.of(world), List.of(image), 640, 480, true); System.out.printf(Locale.ROOT, "%d %d %.5f %.5f %.5f %.5f%n", h.shape, z.shape, h.x, h.y, h.size, h.score(f()));
            }
            case "whose" -> {
                List<Landmark> world = new ArrayList<>(); List<NormalizedLandmark> image = new ArrayList<>();
                for (int i = 0; i < 21; i++) world.add(new Landmark(f(), f(), f())); for (int i = 0; i < 21; i++) image.add(new NormalizedLandmark(f(), f()));
                boolean open = f() > 0; float[][] c = new float[3][]; for (int i = 0; i < 3; i++) { c[i] = new float[]{f(), f(), f()}; if (c[i][0] < 0) c[i] = null; }
                var line = new StringJoiner(" "); for (double v : Whose.look(world, open, c[0], c[1], c[2])) line.add(Double.isNaN(v) ? "99" : String.format(Locale.ROOT, "%.5f", v));
                for (float[] at : Whose.places(image)) for (float v : at) line.add(String.format(Locale.ROOT, "%.5f", v)); System.out.println(line);
            }
            case "face" -> System.out.printf(Locale.ROOT, "%.5f%n", Hand.face(f(), f(), f(), f(), f(), f()));
            case "path" -> { long ms = in.nextLong(); float x = f(), y = f(); System.out.printf(Locale.ROOT, "%d %.5f%n", real.is(new Hand(Hand.OPEN, x, y, 1, 1), ms) ? 1 : 0, fx.to(sx.add(x, ms, .045f))); }
        }
    }
}
