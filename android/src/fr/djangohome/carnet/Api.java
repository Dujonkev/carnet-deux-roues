package fr.djangohome.carnet;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/** Actions de l'intégration Carnet deux-roues, par l'API REST de Home Assistant. */
final class Api {

    /** Erreur déjà expliquée en français. */
    static final class Problem extends Exception {
        Problem(String message) { super(message); }
    }

    private static final String DATA = "data";
    private static final int MAX_BYTES = 4_000_000;

    private Api() { }

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("carnet", Context.MODE_PRIVATE); }

    static String url(Context c) {
        String u = prefs(c).getString("url", "").trim();
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        return u;
    }

    static String token(Context c) { return SecureStore.getString(prefs(c), "token").trim(); }

    static boolean configured(Context c) {
        return url(c).startsWith("https://") && !prefs(c).getString("token", "").isEmpty();
    }

    static JSONObject action(Context c, String name, JSONObject body, boolean answer) throws Exception {
        if (!configured(c)) throw new Problem("Renseigne d'abord Home Assistant dans les réglages.");
        HttpURLConnection h = (HttpURLConnection) new URL(url(c) + "/api/services/carnet_deux_roues/" + name
                + (answer ? "?return_response" : "")).openConnection();
        try {
            h.setRequestMethod("POST");
            h.setConnectTimeout(10_000);
            h.setReadTimeout(20_000);
            // Le jeton ne suit pas une redirection vers un autre site.
            h.setInstanceFollowRedirects(false);
            h.setRequestProperty("Authorization", "Bearer " + token(c));
            h.setRequestProperty("Content-Type", "application/json");
            h.setDoOutput(true);
            try (OutputStream os = h.getOutputStream()) { os.write(body.toString().getBytes(StandardCharsets.UTF_8)); }
            int code = h.getResponseCode();
            String text = read(code >= 400 ? h.getErrorStream() : h.getInputStream());
            if (code == 401) throw new Problem("Jeton refusé par Home Assistant. Vérifie-le dans les réglages.");
            if (code == 400 && !text.contains("message")) {
                throw new Problem("Action refusée. Il faut l'intégration Carnet deux-roues 1.3.0 ou plus récente.");
            }
            if (code >= 300) {
                String message = "";
                try { message = new JSONObject(text).optString("message"); } catch (Exception ignored) { }
                throw new Problem(message.isEmpty() ? "Home Assistant répond : erreur " + code : message);
            }
            return answer ? new JSONObject(text).getJSONObject("service_response") : null;
        } finally { h.disconnect(); }
    }

    private static String read(InputStream in) throws Exception {
        if (in == null) return "";
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
            if (out.size() > MAX_BYTES) throw new Problem("Réponse trop longue de Home Assistant.");
        }
        in.close();
        return out.toString("UTF-8");
    }

    /** Relit tous les deux-roues et garde une copie chiffrée, pour les widgets et sans réseau. */
    static JSONObject refresh(Context c) throws Exception {
        JSONObject data = action(c, "get_vehicles", new JSONObject(), true);
        data.put("at", System.currentTimeMillis());
        SecureStore.putString(prefs(c), DATA, data.toString());
        return data;
    }

    static JSONObject saved(Context c) {
        try { return new JSONObject(SecureStore.getString(prefs(c), DATA)); } catch (Exception e) { return null; }
    }

    static void forget(Context c) { prefs(c).edit().remove(DATA).apply(); }

    /** Le deux-roues demandé, ou le premier. */
    static JSONObject vehicle(JSONObject data, String id) {
        JSONArray all = data == null ? null : data.optJSONArray("vehicles");
        if (all == null || all.length() == 0) return null;
        for (int i = 0; i < all.length(); i++) {
            JSONObject v = all.optJSONObject(i);
            if (v != null && v.optString("device_id").equals(id)) return v;
        }
        return all.optJSONObject(0);
    }
}
