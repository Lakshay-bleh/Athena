package in.grabthrow.helper;

import android.app.AppOpsManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Process;
import android.provider.Settings;
import android.util.Log;
import java.util.List;
import java.util.Locale;

/**
 * What each phone maker adds to Android that can keep Athena from working, and where its switch is.
 * None of these pages is promised by anyone, and they move between versions. So there are several for each, tried in order,
 * and Android's own page about the app comes last: that one every phone has.
 */
enum Brand {
    XIAOMI("Xiaomi"), OPPO("Oppo"), ONEPLUS("OnePlus"), REALME("Realme"), VIVO("Vivo"), HUAWEI("Huawei"), HONOR("Honor"), TRANSSION("This phone"), ASUS("Asus"), SAMSUNG("Samsung"), OTHER("This phone");

    /** As people call it. */
    final String name;

    Brand(String name) {
        this.name = name;
    }

    static Brand of(Context c) {
        String fake = fake(c), maker = (fake.isEmpty() ? Build.MANUFACTURER + " " + Build.BRAND : fake).toLowerCase(Locale.ROOT);
        Brand b = named(maker);
        // Another Android on the same phone, such as LineageOS, has none of this
        if (b == XIAOMI && fake.isEmpty() && !has(c, "com.miui.securitycenter")) return OTHER;
        return b;
    }

    private static Brand named(String maker) {
        for (String m : maker.split("[^a-z]+")) switch (m) {
            case "xiaomi", "redmi", "poco", "blackshark" -> { return XIAOMI; }
            case "oneplus" -> { return ONEPLUS; }
            case "realme" -> { return REALME; }
            case "oppo" -> { return OPPO; }
            case "vivo", "iqoo" -> { return VIVO; }
            case "huawei" -> { return HUAWEI; }
            case "honor", "hihonor" -> { return HONOR; }
            case "tecno", "infinix", "itel" -> { return TRANSSION; }
            case "asus" -> { return ASUS; }
            case "samsung" -> { return SAMSUNG; }
            default -> { }
        }
        return OTHER;
    }

    /** Test builds can play another phone: adb shell settings put global athena_brand xiaomi */
    private static String fake(Context c) {
        String s = BuildConfig.DEBUG ? Settings.Global.getString(c.getContentResolver(), "athena_brand") : null;
        return s == null ? "" : s;
    }

    private static boolean has(Context c, String app) {
        try {
            c.getPackageManager().getPackageInfo(app, 0);
            return true;
        } catch (android.content.pm.PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    /** Whether apps have to be allowed to start on their own here. */
    boolean starts() {
        return switch (this) {
            case SAMSUNG, OTHER -> false;
            default -> true;
        };
    }

    /** Whether opening a screen from the background needs a permission of the maker's own, on top of Android's. */
    boolean jumps() {
        return this == XIAOMI || this == VIVO;
    }

    /** Whether an app that isn't exempt from saving battery is stopped sooner than Android itself would. */
    boolean strict() {
        return this != OTHER;
    }

    /** Whether "clear all" among the recent apps also stops an app that still has work to do. */
    boolean clears() {
        return starts() && this != ASUS;
    }

    // What the switch says. Null when the phone doesn't tell.

    Boolean mayJump(Context c) {
        if (this == XIAOMI) return miui(c, 10021);
        if (this != VIVO) return null;
        try (Cursor q = c.getContentResolver().query(Uri.parse("content://com.vivo.permissionmanager.provider.permission/start_bg_activity"), null, "pkgname = ?", new String[]{c.getPackageName()}, null)) {
            int at = q == null || !q.moveToFirst() ? -1 : q.getColumnIndex("currentstate");
            return at < 0 ? null : (Boolean) (q.getInt(at) == 0);
        } catch (RuntimeException e) {
            Log.i(Catch.TAG, "vivo doesn't say: " + e.getClass().getSimpleName());
            return null;
        }
    }

    Boolean mayStart(Context c) {
        return this == XIAOMI ? miui(c, 10008) : null;
    }

    /** Xiaomi keeps its own permissions behind Android's, under numbers that Android doesn't know. */
    private static Boolean miui(Context c, int number) {
        try {
            Object mode = AppOpsManager.class.getMethod("checkOpNoThrow", int.class, int.class, String.class).invoke(c.getSystemService(AppOpsManager.class), number, Process.myUid(), c.getPackageName());
            return (int) mode == AppOpsManager.MODE_ALLOWED;
        } catch (ReflectiveOperationException | RuntimeException e) {
            Log.i(Catch.TAG, "op " + number + " unknown here");
            return null;
        }
    }

    // Where the switch is

    List<Intent> jumpPages(Context c) {
        String me = c.getPackageName();
        if (this == XIAOMI) {
            Intent any = new Intent("miui.intent.action.APP_PERM_EDITOR").putExtra("extra_pkgname", me).putExtra("extra_package_uid", Process.myUid());
            return List.of(new Intent(any).setClassName("com.miui.securitycenter", "com.miui.permcenter.permissions.PermissionsEditorActivity"), any);
        }
        if (this == VIVO) return List.of(
            new Intent("secure.intent.action.softPermissionDetail").setClassName("com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.SoftPermissionDetailActivity").putExtra("packagename", me),
            page("com.vivo.permissionmanager", ".activity.PurviewTabActivity").putExtra("packagename", me).putExtra("tabId", "1"));
        return List.of();
    }

    List<Intent> startPages() {
        return switch (this) {
            case XIAOMI -> List.of(page("com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"));
            case OPPO, REALME, ONEPLUS -> List.of(
                page("com.oplus.battery", "com.oplus.startupapp.view.StartupAppListActivity"),
                page("com.oplus.safecenter", ".startupapp.StartupAppListActivity"),
                page("com.coloros.safecenter", ".permission.startup.StartupAppListActivity"),
                page("com.coloros.safecenter", ".startupapp.StartupAppListActivity"),
                page("com.oppo.safe", ".permission.startup.StartupAppListActivity"),
                page("com.oneplus.security", ".chainlaunch.view.ChainLaunchAppListActivity"));
            case VIVO -> List.of(
                page("com.vivo.permissionmanager", ".activity.BgStartUpManagerActivity"),
                page("com.iqoo.secure", ".ui.phoneoptimize.BgStartUpManager"),
                page("com.iqoo.secure", ".ui.phoneoptimize.AddWhiteListActivity"));
            case HONOR, HUAWEI -> List.of(
                page("com.hihonor.systemmanager", ".startupmgr.ui.StartupNormalAppListActivity"),
                page("com.huawei.systemmanager", ".startupmgr.ui.StartupNormalAppListActivity"),
                page("com.huawei.systemmanager", ".optimize.process.ProtectActivity"));
            case ASUS -> List.of(page("com.asus.mobilemanager", ".autostart.AutoStartActivity"), page("com.asus.mobilemanager", ".powersaver.PowerSaverSettings"));
            default -> List.of();
        };
    }

    private static Intent page(String app, String screen) {
        return new Intent().setComponent(new ComponentName(app, screen.startsWith(".") ? app + screen : screen));
    }

    // The words that are on the phone next to the switch

    /** The heading under which the accessibility page lists the apps that didn't come with the phone. */
    String apps() {
        return switch (this) {
            case SAMSUNG, HUAWEI, HONOR -> "Installed apps, then Athena, then on";
            case XIAOMI, OPPO, REALME, ONEPLUS, VIVO -> "Downloaded apps, then Athena, then on";
            default -> "Tap Athena, then on";
        };
    }

    String jumpSwitch() {
        return this == VIVO ? "Allow \"Background pop-ups\"" : "Allow \"Open new windows while running in the background\", also called \"Display pop-up windows\"";
    }

    String startSwitch() {
        return switch (this) {
            case XIAOMI -> "Switch Athena on under Autostart";
            case OPPO, REALME, ONEPLUS -> "Switch Athena on under Auto launch";
            case HUAWEI, HONOR -> "Athena: not automatically, then all three on";
            default -> "Switch Athena on";
        };
    }

    String lockSwitch() {
        return switch (this) {
            case VIVO -> "Pull Athena's card down, then the lock";
            case XIAOMI, ONEPLUS -> "Hold Athena's card, then the lock";
            case HUAWEI, HONOR -> "Pull Athena's card down until the lock closes";
            default -> "Tap the dots on Athena's card, then Lock";
        };
    }
}
