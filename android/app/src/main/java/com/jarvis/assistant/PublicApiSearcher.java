package com.jarvis.assistant;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

public class PublicApiSearcher {
    private static final String README_URL =
            "https://raw.githubusercontent.com/public-apis/public-apis/master/README.md";
    private static List<String> cachedLines = new ArrayList<>();

    public static String search(String query, int limit) throws Exception {
        if (cachedLines.isEmpty()) {
            HttpURLConnection conn = (HttpURLConnection) new URL(README_URL).openConnection();
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(20000);
            String category = "General";
            try (BufferedReader br = new BufferedReader(
                    new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) {
                    String t = line.trim();
                    if (t.startsWith("### ")) {
                        category = t.substring(4).trim();
                    } else if (t.startsWith("| [")) {
                        cachedLines.add("[" + category + "] " + t);
                    }
                }
            }
        }

        String q = query.trim().toLowerCase();
        StringBuilder sb = new StringBuilder();
        int count = 0;
        for (String entry : cachedLines) {
            if (q.isEmpty() || entry.toLowerCase().contains(q)) {
                sb.append(entry).append("\n\n");
                if (++count >= limit) break;
            }
        }
        return count == 0 ? "No matching APIs found." : sb.toString();
    }
}
