package fr.djangohome.carnet;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * Trame Bluetooth d'un capteur de pression « TPMSII » : fabricant 0x0100, 16 octets.
 * Format documenté par l'intégration TPMS_BLE de bkbilly (https://github.com/bkbilly/tpms_ble).
 */
final class Tpms {

    static final int COMPANY = 0x0100;

    final String address;
    final double bar, celsius;
    final int battery;

    private Tpms(String address, double bar, double celsius, int battery) {
        this.address = address;
        this.bar = bar;
        this.celsius = celsius;
        this.battery = battery;
    }

    /** Une mesure, ou null si la trame vient d'un autre appareil ou n'est pas plausible. */
    static Tpms parse(String address, byte[] data) {
        if (data == null || data.length != 16) return null;
        ByteBuffer b = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN);
        double bar = b.getInt(6) / 100_000.0, celsius = b.getInt(10) / 100.0;
        int battery = b.get(14);
        if (bar < 0 || bar > 15 || celsius < -50 || celsius > 150 || battery < 0 || battery > 100) return null;
        return new Tpms(address, Math.round(bar * 100) / 100.0, Math.round(celsius * 10) / 10.0, battery);
    }

    /** Même nom que dans Home Assistant : les quatre derniers caractères de l'adresse. */
    static String name(String address) {
        String a = address.replace(":", "");
        return "TPMS " + a.substring(Math.max(0, a.length() - 4)).toUpperCase(java.util.Locale.ROOT);
    }
}
