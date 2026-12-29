package com.jarvis.assistant;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;

public class YouTubeController {
    private static final String API_BASE = "https://www.googleapis.com/youtube/v3/";
    private final Prefs prefs;

    public YouTubeController(Prefs prefs) {
        this.prefs = prefs;
    }

    private String getJson(String pathAndQuery) throws Exception {
        String sep = pathAndQuery.contains("?") ? "&" : "?";
        String token = prefs.getYoutubeAccessToken();
        String apiKey = prefs.getYoutubeApiKey();
        String urlStr = API_BASE + pathAndQuery;
        if (token.isEmpty()) {
            if (apiKey.isEmpty()) {
                throw new Exception("Set your YouTube Data API v3 Key (or OAuth Token) in Settings.");
            }
            urlStr += sep + "key=" + URLEncoder.encode(apiKey, StandardCharsets.UTF_8.name());
        }

        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setRequestMethod("GET");
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(20000);
        if (!token.isEmpty()) {
            conn.setRequestProperty("Authorization", "Bearer " + token);
        }
        int code = conn.getResponseCode();
        if (code >= 400) {
            throw new Exception("HTTP " + code + ": " + readStream(conn.getErrorStream()));
        }
        return readStream(conn.getInputStream());
    }

    private String sendJson(String method, String pathAndQuery, JSONObject body) throws Exception {
        String token = prefs.getYoutubeAccessToken();
        if (token.isEmpty()) {
            throw new Exception("This action requires a YouTube OAuth Access Token in Settings.");
        }
        HttpURLConnection conn = (HttpURLConnection) new URL(API_BASE + pathAndQuery).openConnection();
        conn.setRequestMethod(method);
        conn.setDoOutput(true);
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(20000);
        conn.setRequestProperty("Authorization", "Bearer " + token);
        conn.setRequestProperty("Content-Type", "application/json");
        try (OutputStream os = conn.getOutputStream()) {
            os.write(body.toString().getBytes(StandardCharsets.UTF_8));
        }
        int code = conn.getResponseCode();
        if (code >= 400) {
            throw new Exception("HTTP " + code + ": " + readStream(conn.getErrorStream()));
        }
        return readStream(conn.getInputStream());
    }

    public JSONObject fetchChannelObject() throws Exception {
        String target = prefs.getYoutubeChannelId();
        String query;
        if (target.startsWith("@")) {
            query = "channels?part=snippet,statistics,contentDetails&forHandle="
                    + URLEncoder.encode(target, StandardCharsets.UTF_8.name());
        } else if (!target.isEmpty()) {
            query = "channels?part=snippet,statistics,contentDetails&id="
                    + URLEncoder.encode(target, StandardCharsets.UTF_8.name());
        } else if (!prefs.getYoutubeAccessToken().isEmpty()) {
            query = "channels?part=snippet,statistics,contentDetails&mine=true";
        } else {
            throw new Exception("Enter your YouTube Channel ID (UC...) or @handle in Settings.");
        }
        JSONObject root = new JSONObject(getJson(query));
        JSONArray items = root.optJSONArray("items");
        if (items == null || items.length() == 0) {
            throw new Exception("No YouTube channel found for '" + target + "'.");
        }
        return items.getJSONObject(0);
    }

    public String getChannelSummary() throws Exception {
        JSONObject ch = fetchChannelObject();
        JSONObject snip = ch.getJSONObject("snippet");
        JSONObject stats = ch.getJSONObject("statistics");
        return "Channel: " + snip.optString("title") + " (" + snip.optString("customUrl") + ")\n"
                + "ID: " + ch.optString("id") + "\n"
                + "Subscribers: " + stats.optString("subscriberCount", "0") + "\n"
                + "Total Views: " + stats.optString("viewCount", "0") + "\n"
                + "Videos: " + stats.optString("videoCount", "0") + "\n\n"
                + snip.optString("description", "");
    }

    public String listRecentVideos(int maxResults) throws Exception {
        JSONObject ch = fetchChannelObject();
        String uploads = ch.getJSONObject("contentDetails")
                .getJSONObject("relatedPlaylists")
                .optString("uploads", "");
        if (uploads.isEmpty()) throw new Exception("No uploads playlist found.");
        String q = "playlistItems?part=snippet,contentDetails&maxResults=" + maxResults
                + "&playlistId=" + URLEncoder.encode(uploads, StandardCharsets.UTF_8.name());
        JSONObject res = new JSONObject(getJson(q));
        JSONArray items = res.optJSONArray("items");
        if (items == null || items.length() == 0) return "No videos found.";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.getJSONObject(i);
            String vid = item.getJSONObject("contentDetails").optString("videoId");
            String title = item.getJSONObject("snippet").optString("title");
            String pub = item.getJSONObject("snippet").optString("publishedAt");
            sb.append("• ").append(title).append("\n  ID: ").append(vid)
              .append("  |  ").append(pub)
              .append("\n  https://youtu.be/").append(vid).append("\n\n");
        }
        return sb.toString();
    }

    public String listComments(String videoId, int maxResults) throws Exception {
        String q = "commentThreads?part=snippet&order=time&maxResults=" + maxResults
                + "&videoId=" + URLEncoder.encode(videoId.trim(), StandardCharsets.UTF_8.name());
        JSONObject res = new JSONObject(getJson(q));
        JSONArray items = res.optJSONArray("items");
        if (items == null || items.length() == 0) return "No comments found.";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < items.length(); i++) {
            JSONObject snip = items.getJSONObject(i)
                    .getJSONObject("snippet")
                    .getJSONObject("topLevelComment")
                    .getJSONObject("snippet");
            sb.append("• ").append(snip.optString("authorDisplayName")).append(": ")
              .append(snip.optString("textOriginal")).append("\n\n");
        }
        return sb.toString();
    }

    public String postComment(String videoId, String text) throws Exception {
        JSONObject top = new JSONObject();
        top.put("snippet", new JSONObject().put("textOriginal", text.trim()));
        JSONObject snip = new JSONObject();
        snip.put("videoId", videoId.trim());
        snip.put("topLevelComment", top);
        JSONObject body = new JSONObject().put("snippet", snip);
        sendJson("POST", "commentThreads?part=snippet", body);
        return "Comment posted on video " + videoId + "!";
    }

    public String updateVideoTitle(String videoId, String newTitle) throws Exception {
        JSONObject res = new JSONObject(getJson("videos?part=snippet,status&id="
                + URLEncoder.encode(videoId.trim(), StandardCharsets.UTF_8.name())));
        JSONArray items = res.optJSONArray("items");
        if (items == null || items.length() == 0) {
            throw new Exception("Video not found: " + videoId);
        }
        JSONObject snip = items.getJSONObject(0).getJSONObject("snippet");
        JSONObject status = items.getJSONObject(0).getJSONObject("status");
        JSONObject newSnip = new JSONObject();
        newSnip.put("title", newTitle.trim());
        newSnip.put("description", snip.optString("description", ""));
        newSnip.put("categoryId", snip.optString("categoryId", "22"));
        if (snip.has("tags")) newSnip.put("tags", snip.getJSONArray("tags"));
        JSONObject body = new JSONObject();
        body.put("id", videoId.trim());
        body.put("snippet", newSnip);
        body.put("status", new JSONObject().put("privacyStatus", status.optString("privacyStatus", "private")));
        sendJson("PUT", "videos?part=snippet,status", body);
        return "Updated title for video " + videoId + "!";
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
