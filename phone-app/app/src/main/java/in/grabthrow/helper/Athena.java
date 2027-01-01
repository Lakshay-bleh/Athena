package in.grabthrow.helper;

import android.app.Application;
import android.content.Context;

/** The app itself, for what needs to know the phone's networks far away from any screen. */
public class Athena extends Application {
    /** Null in a test. */
    static volatile Context on;

    @Override public void onCreate() {
        super.onCreate();
        on = this;
        Headset.clear(this);
    }
}
