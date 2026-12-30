package in.grabthrow.helper;

import static org.junit.Assert.*;
import java.util.Set;
import org.junit.Test;

public class NewerTest {
    /** Only a file from whoever signed the app that is installed here. */
    @Test public void onlyTheSameSigner() {
        assertTrue(Newer.same(Set.of("a"), Set.of("a")));
        assertTrue(Newer.same(Set.of("a", "b"), Set.of("b", "a")));
        assertFalse(Newer.same(Set.of("a"), Set.of("b")));
        assertFalse(Newer.same(Set.of("a", "b"), Set.of("a")));
        assertFalse(Newer.same(Set.of("a"), Set.of("a", "b")));
        assertFalse(Newer.same(Set.of(), Set.of()));
        assertFalse(Newer.same(Set.of(), Set.of("a")));
    }
}
