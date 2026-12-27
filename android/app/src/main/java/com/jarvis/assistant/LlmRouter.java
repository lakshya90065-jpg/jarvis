package com.jarvis.assistant;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class LlmRouter {
    private final Prefs prefs;

    public LlmRouter(Prefs prefs) {
        this.prefs = prefs;
    }

    private static String endpoint(String provider) {
        switch (provider) {
            case "openai": return "https://api.openai.com/v1/chat/completions";
            case "grok": return "https://api.x.ai/v1/chat/completions";
            case "gemini": return "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions";
            default: return "https://api.groq.com/openai/v1/chat/completions";
        }
    }

    private static String modelsEndpoint(String provider) {
        switch (provider) {
            case "openai": return "https://api.openai.com/v1/models";
            case "grok": return "https://api.x.ai/v1/models";
            case "gemini": return "https://generativelanguage.googleapis.com/v1beta/openai/models";
            default: return "https://api.groq.com/openai/v1/models";
        }
    }

    public static String detectKeyMismatch(String provider, String key) {
        if (!"openai".equals(provider) && key.startsWith("sk-")) {
            return "Looks like an OpenAI key in the '" + provider + "' box. Move it to OpenAI.";
        }
        if (!"grok".equals(provider) && key.startsWith("xai-")) {
            return "Looks like a Grok/xAI key in the '" + provider + "' box. Move it to Grok.";
        }
        if (!"gemini".equals(provider) && key.startsWith("AIza")) {
            return "Looks like a Gemini key in the '" + provider + "' box. Move it to Gemini.";
        }
        if (!"groq".equals(provider) && key.startsWith("gsk_")) {
            return "Looks like a Groq key in the '" + provider + "' box. Move it to Groq.";
        }
        return null;
    }

    public String chat(String systemPrompt, String userMessage, String base64Jpeg) throws Exception {
        List<String> order = new ArrayList<>();
        order.add(prefs.getActiveProvider());
        for (String p : Arrays.asList("groq", "gemini", "openai", "grok")) {
            if (!order.contains(p)) order.add(p);
        }

        List<String> errors = new ArrayList<>();
        boolean anyKey = false;

        for (String prov : order) {
            String key = prefs.getKey(prov);
            if (key.isEmpty()) continue;
            anyKey = true;
            try {
                String model = prefs.getModel(prov);
                return callProvider(prov, model, key, systemPrompt, userMessage, base64Jpeg, false);
            } catch (Exception e) {
                String msg = e.getMessage();
                String hint = detectKeyMismatch(prov, key);
                if (hint != null) msg += "\nHint: " + hint;
                errors.add("[" + prov + "] " + msg);
            }
        }

        if (!anyKey) {
            throw new Exception("No API keys set. Open the Settings tab and add Groq, Gemini, OpenAI, or Grok key.");
        }
        StringBuilder sb = new StringBuilder("All configured providers failed:\n");
        for (String err : errors) sb.append("- ").append(err).append("\n");
        throw new Exception(sb.toString());
    }

    public String testProvider(String prov) {
        String key = prefs.getKey(prov);
        if (key.isEmpty()) return "(not set)";
        String hint = detectKeyMismatch(prov, key);
        if (hint != null) return "FAIL — " + hint;
        try {
            String model = prefs.getModel(prov);
            callProvider(prov, model, key, "You are a test.", "Reply OK", null, false);
            return "OK (" + prefs.getModel(prov) + ")";
        } catch (Exception e) {
            return "FAIL — " + e.getMessage();
        }
    }

    private String discoverModel(String prov, String key, String failedModel) {
        try {
            HttpURLConnection conn = (HttpURLConnection) new URL(modelsEndpoint(prov)).openConnection();
            conn.setRequestMethod("GET");
            conn.setRequestProperty("Authorization", "Bearer " + key);
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(15000);
            if (conn.getResponseCode() >= 400) return null;
            String body = readStream(conn.getInputStream());
            JSONArray data = new JSONObject(body).optJSONArray("data");
            if (data == null) return null;

            String[] skip = {"whisper", "tts", "orpheus", "embed", "guard", "imagen", "veo", "audio", "realtime", "dall-e", "sora"};
            List<String> ids = new ArrayList<>();
            for (int i = 0; i < data.length(); i++) {
                String id = data.getJSONObject(i).optString("id", "").replaceFirst("^models/", "");
                if (id.isEmpty() || id.equals(failedModel)) continue;
                String low = id.toLowerCase();
                boolean bad = false;
                for (String s : skip) if (low.contains(s)) { bad = true; break; }
                if (!bad) ids.add(id);
            }
            if (ids.isEmpty()) return null;
            String[] prefsList;
            if ("gemini".equals(prov)) prefsList = new String[]{"gemini-3.5-flash-lite", "flash-lite", "flash"};
            else if ("groq".equals(prov)) prefsList = new String[]{"gpt-oss-120b", "qwen3.8", "gpt-oss", "qwen", "llama"};
            else if ("openai".equals(prov)) prefsList = new String[]{"gpt-4o", "gpt-4.1", "gpt-5"};
            else prefsList = new String[]{"grok-3", "grok-4", "grok"};

            for (String kw : prefsList) {
                for (String id : ids) if (id.toLowerCase().contains(kw)) return id;
            }
            return ids.get(0);
        } catch (Exception ignored) {
            return null;
        }
    }

    private String callProvider(
            String prov, String model, String key,
            String systemPrompt, String userMessage, String base64Jpeg, boolean retried
    ) throws Exception {
        JSONObject payload = new JSONObject();
        payload.put("model", model);
        payload.put("temperature", 0.3);

        JSONArray msgs = new JSONArray();
        JSONObject sys = new JSONObject();
        sys.put("role", "system");
        sys.put("content", systemPrompt);
        msgs.put(sys);

        JSONObject usr = new JSONObject();
        usr.put("role", "user");
        if (base64Jpeg != null && !base64Jpeg.isEmpty()) {
            JSONArray parts = new JSONArray();
            JSONObject t = new JSONObject();
            t.put("type", "text");
            t.put("text", userMessage);
            parts.put(t);
            JSONObject img = new JSONObject();
            img.put("type", "image_url");
            JSONObject imgUrl = new JSONObject();
            imgUrl.put("url", "data:image/jpeg;base64," + base64Jpeg);
            img.put("image_url", imgUrl);
            parts.put(img);
            usr.put("content", parts);
        } else {
            usr.put("content", userMessage);
        }
        msgs.put(usr);
        payload.put("messages", msgs);

        HttpURLConnection conn = (HttpURLConnection) new URL(endpoint(prov)).openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(20000);
        conn.setReadTimeout(60000);
        conn.setRequestProperty("Authorization", "Bearer " + key);
        conn.setRequestProperty("Content-Type", "application/json");

        try (OutputStream os = conn.getOutputStream()) {
            os.write(payload.toString().getBytes(StandardCharsets.UTF_8));
        }

        int code = conn.getResponseCode();
        if (code == 404 && !retried) {
            String replacement = discoverModel(prov, key, model);
            if (replacement != null) {
                prefs.setModel(prov, replacement);
                return callProvider(prov, replacement, key, systemPrompt, userMessage, base64Jpeg, true);
            }
        }
        if (code >= 400) {
            String errBody = readStream(conn.getErrorStream());
            if (errBody.length() > 350) errBody = errBody.substring(0, 350);
            throw new Exception("[" + model + "] HTTP " + code + ": " + errBody);
        }

        String body = readStream(conn.getInputStream());
        JSONObject json = new JSONObject(body);
        return json.getJSONArray("choices").getJSONObject(0)
                .getJSONObject("message").optString("content", "(empty reply)");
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
