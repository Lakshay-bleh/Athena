package in.grabthrow.helper;
import android.app.Activity;
import android.app.KeyguardManager;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;

/** Asks Android whether it is really the owner: finger, face or the code of the lock screen. Athena only hears yes or no, never what was shown to the phone. */
final class Sure {
    interface Said { void is(boolean yes, String why); }

    private final Activity on;
    private final Said said;
    private final CancellationSignal stop = new CancellationSignal();
    private boolean over;

    Sure(Activity on, Said said) { this.on = on; this.said = said; }

    @SuppressWarnings("deprecation") void ask() {
        if (!on.getSystemService(KeyguardManager.class).isDeviceSecure()) { tell(false, "The phone has no screen lock"); return; }
        BiometricPrompt.Builder b = new BiometricPrompt.Builder(on).setTitle("Is it you?").setSubtitle("Then it opens on this phone").setConfirmationRequired(false);
        if (Build.VERSION.SDK_INT >= 30) b.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG | BiometricManager.Authenticators.DEVICE_CREDENTIAL);
        else b.setDeviceCredentialAllowed(true);
        try {
            b.build().authenticate(stop, on.getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
                @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) { tell(true, ""); }
                @Override public void onAuthenticationError(int code, CharSequence words) { tell(false, ""); }   // also when it was put away: a no is a no
            });
        } catch (RuntimeException e) { android.util.Log.w(Catch.TAG, "sure", e); tell(false, "The phone couldn't ask"); }
    }

    /** Nobody waits for the answer any more. */
    void stop() { over = true; stop.cancel(); }

    private void tell(boolean yes, String why) { if (!over) { over = true; said.is(yes, why); } }
}
