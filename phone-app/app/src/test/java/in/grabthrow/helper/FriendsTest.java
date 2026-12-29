package in.grabthrow.helper;

import static org.junit.Assert.*;

import org.json.JSONObject;
import org.junit.Test;

/** Who may throw here, as far as it works without a phone. */
public class FriendsTest {
    private static final long NOW = 1_800_000_000_000L, MINUTE = 60_000;

    private static JSONObject old() throws Exception { return new JSONObject().put("id", "0123456789abcdef").put("name", "Sam").put("host", "192.168.1.7").put("port", 40001).put("key", "00ff"); }

    @Test public void nobodyIsLetInByThemselves() throws Exception {
        Friends.One f = Friends.One.of(old());   // paired before there was a question
        assertFalse(f.free);
        assertFalse(f.over(NOW));
        assertFalse(new Friends.One().free);
    }

    @Test public void aGuestIsGoneAfterAnHour() throws Exception {
        Friends.One f = Friends.One.of(old());
        f.guest(NOW);
        f = Friends.One.of(f.json());
        assertFalse(f.over(NOW));
        assertFalse(f.over(NOW + 59 * MINUTE));
        assertTrue(f.over(NOW + 60 * MINUTE));
        assertTrue("the clock was set back", f.over(NOW - 10 * MINUTE));
        f.guest(0);
        assertFalse(f.over(NOW + 600 * MINUTE));
    }

    @Test public void whatIsKeptReadsBack() throws Exception {
        Friends.One f = Friends.One.of(old());
        f.free = true;
        Friends.One g = Friends.One.of(new JSONObject(f.json().toString()));
        assertTrue(g.free);
        assertEquals("Sam 192.168.1.7 40001 00ff", g.name + " " + g.host + " " + g.port + " " + g.key);
    }

    @Test public void theQuestionNamesTheSiteNotTheTitle() throws Exception {
        assertEquals("evil.example", Let.what(new JSONObject().put("send", "link").put("url", "https://evil.example/login").put("label", "Your bank")));
        assertEquals("a link", Let.what(new JSONObject().put("send", "link").put("url", "javascript:alert(1)")));
        assertEquals("a_b.pdf", Let.what(new JSONObject().put("send", "files").put("name", "a/b.pdf").put("label", "x")));
        assertEquals("some text", Let.what(new JSONObject().put("send", "text").put("text", "secret words")));
        assertTrue(Let.what(new JSONObject().put("send", "app").put("label", "x".repeat(500))).length() <= 40);
    }

    @Test public void beingBlockedLooksLikeAnyOtherNo() {
        assertEquals(Let.word(Let.Said.NO), Let.word(Let.Said.BLOCK));
        for (Let.Said s : Let.Said.values()) assertFalse(Send.turned("Sam", Let.word(s)).toLowerCase().contains("block"));
    }
}
