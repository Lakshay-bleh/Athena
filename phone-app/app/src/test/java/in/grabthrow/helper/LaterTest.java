package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.util.List;
import org.json.JSONObject;
import org.junit.Test;

public class LaterTest {
    @Test public void forgottenAfterADay() throws Exception {
        long now = 1_000_000_000L, hour = 3_600_000L;
        JSONObject young = new JSONObject().put("at", now - 23 * hour), old = new JSONObject().put("at", now - 25 * hour);
        assertEquals(List.of(old), Later.old(List.of(young, old), now));
        assertTrue(Later.old(List.of(), now).isEmpty());
    }
}
