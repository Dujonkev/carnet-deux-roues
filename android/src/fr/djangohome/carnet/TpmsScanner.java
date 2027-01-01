package fr.djangohome.carnet;

import android.Manifest;
import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

/** Écoute les capteurs de pression pendant une minute, sans jamais s'y connecter. */
final class TpmsScanner {

    interface Listener {
        void found(Tpms reading);
        /** Fin de l'écoute, avec un message si elle n'a pas pu se faire. */
        void ended(String problem);
    }

    static final long DURATION = 60_000;

    private final Context context;
    private final Listener listener;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable timeout = () -> stop(null);
    private BluetoothLeScanner scanner;

    private final ScanCallback callback = new ScanCallback() {
        @Override
        public void onScanResult(int type, ScanResult result) {
            ScanRecord record = result.getScanRecord();
            Tpms t = record == null ? null : Tpms.parse(result.getDevice().getAddress(), record.getManufacturerSpecificData(Tpms.COMPANY));
            if (t == null) return;
            ui.post(() -> { if (scanner != null) listener.found(t); });
        }

        @Override
        public void onScanFailed(int code) {
            ui.post(() -> stop("Le Bluetooth n'a pas répondu (erreur " + code + "). Coupe-le puis rallume-le."));
        }
    };

    TpmsScanner(Context context, Listener listener) {
        this.context = context;
        this.listener = listener;
    }

    static String[] permissions() {
        return Build.VERSION.SDK_INT >= 31 ? new String[]{Manifest.permission.BLUETOOTH_SCAN}
                : new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION};
    }

    static boolean allowed(Context c) { return c.checkSelfPermission(permissions()[0]) == PackageManager.PERMISSION_GRANTED; }

    boolean running() { return scanner != null; }

    @SuppressLint("MissingPermission")
    void start() {
        if (running()) return;
        BluetoothManager m = context.getSystemService(BluetoothManager.class);
        BluetoothAdapter a = m == null ? null : m.getAdapter();
        if (a == null) { listener.ended("Ce téléphone n'a pas de Bluetooth."); return; }
        scanner = a.isEnabled() ? a.getBluetoothLeScanner() : null;
        if (scanner == null) { listener.ended("Allume le Bluetooth du téléphone, puis recommence."); return; }
        try {
            scanner.startScan(null, new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), callback);
            ui.postDelayed(timeout, DURATION);
        } catch (SecurityException e) {
            scanner = null;
            listener.ended("L'autorisation Bluetooth manque.");
        }
    }

    @SuppressLint("MissingPermission")
    void stop(String problem) {
        if (scanner == null) return;
        ui.removeCallbacks(timeout);
        try { scanner.stopScan(callback); } catch (Exception ignored) { }
        scanner = null;
        listener.ended(problem);
    }
}
