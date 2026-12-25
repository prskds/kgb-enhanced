package io.github.prskds;

import android.content.Intent;
import android.net.Uri;

import org.kivy.android.PythonActivity;

/**
 * Keeps the folder chosen in Android's folder picker until the game asks for it (kgb/phone.py).
 *
 * The picker's answer comes while the app is still paused. SDL then holds the game's thread inside
 * pygame.event.get(), and with it Python's lock: an answer handed straight to Python would wait for
 * that lock, and the app for the answer, forever.
 */
public class ChosenFolder implements PythonActivity.ActivityResultListener {
    private static final int REQUEST = 1992;
    private static ChosenFolder listener;
    private static volatile Uri folder;

    /** Opens the picker. */
    public static void ask() {
        final PythonActivity activity = PythonActivity.mActivity;
        if (listener == null) {
            listener = new ChosenFolder();
            activity.registerActivityResultListener(listener);
        }
        activity.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), REQUEST);
    }

    /** The folder chosen since the last call, or null. */
    public static Uri take() {
        Uri chosen = folder;
        folder = null;
        return chosen;
    }

    @Override
    public void onActivityResult(int request, int result, Intent data) {
        if (request == REQUEST && result == android.app.Activity.RESULT_OK && data != null) {
            folder = data.getData();
        }
    }
}
