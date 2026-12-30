package in.grabthrow.helper;

/** Laptops from before Athena brought everything herself called and sent through KDE Connect. Athena needs nothing of it now, but where it is still installed its notifications are left alone:
 * they are the laptop's own, and an old laptop's call is a code that no other device should see. */
final class OldWay {
    private OldWay() { }

    static boolean its(String app) { return "org.kde.kdeconnect_tp".equals(app); }
}
