package com.jarvis.assistant;

import android.content.Context;
import android.content.SharedPreferences;

public class Prefs {
    private static final String PREF_NAME = "jarvis_prefs";
    private final SharedPreferences sp;

    public Prefs(Context ctx) {
        this.sp = ctx.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE);
    }

    public static String cleanKey(String raw) {
        if (raw == null) return "";
        String s = raw.trim();
        if (s.length() >= 2 && s.charAt(0) == s.charAt(s.length() - 1)
                && (s.charAt(0) == '"' || s.charAt(0) == '\'')) {
            s = s.substring(1, s.length() - 1).trim();
        }
        if (s.toLowerCase().startsWith("bearer ")) {
            s = s.substring(7).trim();
        }
        return s;
    }

    public String getKey(String provider) {
        return cleanKey(sp.getString("key_" + provider, ""));
    }

    public void setKey(String provider, String value) {
        sp.edit().putString("key_" + provider, cleanKey(value)).apply();
    }

    public String getActiveProvider() {
        return sp.getString("active_provider", "groq");
    }

    public void setActiveProvider(String provider) {
        sp.edit().putString("active_provider", provider).apply();
    }

    public String getModel(String provider) {
        String def;
        switch (provider) {
            case "openai": def = "gpt-4o"; break;
            case "grok": def = "grok-3"; break;
            case "gemini": def = "gemini-3.5-flash-lite"; break;
            default: def = "openai/gpt-oss-120b"; break;
        }
        String m = sp.getString("model_" + provider, def);
        if ("gemini-2.5-flash".equals(m)) return "gemini-3.5-flash-lite";
        if ("llama-3.3-70b-versatile".equals(m)) return "openai/gpt-oss-120b";
        return m;
    }

    public void setModel(String provider, String model) {
        sp.edit().putString("model_" + provider, model).apply();
    }

    public boolean isVoiceEnabled() {
        return sp.getBoolean("voice_enabled", true);
    }

    public void setVoiceEnabled(boolean enabled) {
        sp.edit().putBoolean("voice_enabled", enabled).apply();
    }

    public String getCountryCode() {
        return sp.getString("country_code", "+91");
    }

    public void setCountryCode(String cc) {
        sp.edit().putString("country_code", cc.trim()).apply();
    }

    public String getPocketTtsUrl() {
        return sp.getString("pocket_tts_url", "").trim();
    }

    public void setPocketTtsUrl(String url) {
        sp.edit().putString("pocket_tts_url", url.trim()).apply();
    }

    public String getYoutubeApiKey() {
        return cleanKey(sp.getString("youtube_api_key", ""));
    }

    public void setYoutubeApiKey(String key) {
        sp.edit().putString("youtube_api_key", cleanKey(key)).apply();
    }

    public String getYoutubeChannelId() {
        return sp.getString("youtube_channel_id", "").trim();
    }

    public void setYoutubeChannelId(String id) {
        sp.edit().putString("youtube_channel_id", id.trim()).apply();
    }

    public String getYoutubeAccessToken() {
        return cleanKey(sp.getString("youtube_access_token", ""));
    }

    public void setYoutubeAccessToken(String token) {
        sp.edit().putString("youtube_access_token", cleanKey(token)).apply();
    }

    public String getPcBridgeUrl() {
        String u = sp.getString("pc_bridge_url", "").trim();
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        return u;
    }

    public void setPcBridgeUrl(String url) {
        String u = url == null ? "" : url.trim();
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        sp.edit().putString("pc_bridge_url", u).apply();
    }

    public String getPcBridgeToken() {
        return sp.getString("pc_bridge_token", "").trim();
    }

    public void setPcBridgeToken(String token) {
        sp.edit().putString("pc_bridge_token", token == null ? "" : token.trim()).apply();
    }
}
