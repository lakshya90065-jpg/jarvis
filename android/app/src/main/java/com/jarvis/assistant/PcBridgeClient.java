package com.jarvis.assistant;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.util.Base64;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

public class PcBridgeClient {
    private final Prefs prefs;

    public PcBridgeClient(Prefs prefs) {
        this.prefs = prefs;
    }

    private String requireBaseUrl() throws Exception {
        String base = prefs.getPcBridgeUrl();
        if (base.isEmpty()) {
            throw new Exception("Enter your PC Bridge URL (from JARVIS-v2.exe -> Phone Link tab).");
        }
        if (!base.startsWith("http://") && !base.startsWith("https://")) {
            base = "http://" + base;
        }
        return base;
    }

    private JSONObject getJson(String path) throws Exception {
        String url = requireBaseUrl() + path;
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setRequestMethod("GET");
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(20000);
        conn.setRequestProperty("X-Jarvis-Token", prefs.getPcBridgeToken());
        int code = conn.getResponseCode();
        String body = readStream(code >= 400 ? conn.getErrorStream() : conn.getInputStream());
        if (code >= 400) {
            throw new Exception("HTTP " + code + ": " + body);
        }
        return new JSONObject(body);
    }

    private JSONObject postJson(String path, JSONObject payload, int readTimeoutMs) throws Exception {
        String url = requireBaseUrl() + path;
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(readTimeoutMs);
        conn.setRequestProperty("X-Jarvis-Token", prefs.getPcBridgeToken());
        conn.setRequestProperty("Content-Type", "application/json");
        try (OutputStream os = conn.getOutputStream()) {
            os.write(payload.toString().getBytes(StandardCharsets.UTF_8));
        }
        int code = conn.getResponseCode();
        String body = readStream(code >= 400 ? conn.getErrorStream() : conn.getInputStream());
        if (code >= 400) {
            throw new Exception("HTTP " + code + ": " + body);
        }
        return new JSONObject(body);
    }

    public String checkStatus() throws Exception {
        JSONObject st = getJson("/api/status");
        return "Connected to PC!\nOS: " + st.optString("os")
                + "\nProviders: " + st.optJSONArray("providers")
                + "\nSkills: " + st.optInt("skills_count")
                + " | Facts: " + st.optInt("facts_count");
    }

    public String runOnPc(String message, boolean includeScreen) throws Exception {
        JSONObject payload = new JSONObject();
        payload.put("message", message);
        payload.put("include_screen", includeScreen);
        JSONObject res = postJson("/api/chat", payload, 120000);
        return res.optString("reply", "(done)");
    }

    public String runAutofixOnPc(String command) throws Exception {
        JSONObject payload = new JSONObject();
        payload.put("command", command);
        JSONObject res = postJson("/api/autofix", payload, 180000);
        if (res.optBoolean("ok", false)) {
            return "Auto-Fix SUCCEEDED on attempt " + res.optInt("attempts") + "!\n" + res.optString("stdout");
        }
        return "Auto-Fix stopped: " + res.optString("error");
    }

    public Bitmap fetchPcScreen() throws Exception {
        JSONObject res = getJson("/api/screen");
        String b64 = res.optString("image_base64", "");
        if (b64.isEmpty()) throw new Exception("PC returned empty screenshot.");
        byte[] bytes = Base64.decode(b64, Base64.DEFAULT);
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
    }

    public String syncMemory(MemoryDb db) throws Exception {
        JSONObject local = db.exportSyncPayload();
        JSONObject remote = postJson("/api/sync", local, 20000);
        int merged = db.mergeSyncPayload(remote);
        return "Memory synced with PC! (" + merged + " skills/facts updated)";
    }

    private static String readStream(InputStream is) throws Exception {
        if (is == null) return "";
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
        }
        return sb.toString();
    }
}
