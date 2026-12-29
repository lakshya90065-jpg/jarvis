package com.jarvis.assistant;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;

public class MemoryDb extends SQLiteOpenHelper {
    private static final String DB_NAME = "jarvis_memory.db";
    private static final int DB_VERSION = 1;

    public MemoryDb(Context ctx) {
        super(ctx, DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE IF NOT EXISTS skills (name TEXT PRIMARY KEY, instructions TEXT NOT NULL)");
        db.execSQL("CREATE TABLE IF NOT EXISTS facts (key_name TEXT PRIMARY KEY, value_text TEXT NOT NULL)");
        db.execSQL("CREATE TABLE IF NOT EXISTS activities (id INTEGER PRIMARY KEY AUTOINCREMENT, goal TEXT, outcome TEXT, ts INTEGER)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        onCreate(db);
    }

    public void teachSkill(String name, String instructions) {
        ContentValues cv = new ContentValues();
        cv.put("name", name.trim().toLowerCase().replace(" ", "_"));
        cv.put("instructions", instructions.trim());
        getWritableDatabase().insertWithOnConflict("skills", null, cv, SQLiteDatabase.CONFLICT_REPLACE);
    }

    public void learnFact(String key, String value) {
        ContentValues cv = new ContentValues();
        cv.put("key_name", key.trim());
        cv.put("value_text", value.trim());
        getWritableDatabase().insertWithOnConflict("facts", null, cv, SQLiteDatabase.CONFLICT_REPLACE);
    }

    public void logActivity(String goal, String outcome) {
        ContentValues cv = new ContentValues();
        cv.put("goal", goal.length() > 300 ? goal.substring(0, 300) : goal);
        cv.put("outcome", outcome.length() > 500 ? outcome.substring(0, 500) : outcome);
        cv.put("ts", System.currentTimeMillis());
        getWritableDatabase().insert("activities", null, cv);
    }

    public List<String> listSkillsFormatted() {
        List<String> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT name, instructions FROM skills ORDER BY name", null)) {
            while (c.moveToNext()) {
                out.add("• " + c.getString(0) + ": " + c.getString(1));
            }
        }
        try (Cursor c = getReadableDatabase().rawQuery("SELECT key_name, value_text FROM facts ORDER BY key_name", null)) {
            while (c.moveToNext()) {
                out.add("[Fact] " + c.getString(0) + " = " + c.getString(1));
            }
        }
        return out;
    }

    public String buildContextPrompt() {
        StringBuilder sb = new StringBuilder();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT name, instructions FROM skills", null)) {
            while (c.moveToNext()) {
                sb.append("- Skill `").append(c.getString(0)).append("`: ").append(c.getString(1)).append("\n");
            }
        }
        try (Cursor c = getReadableDatabase().rawQuery("SELECT key_name, value_text FROM facts", null)) {
            while (c.moveToNext()) {
                sb.append("- Fact ").append(c.getString(0)).append(": ").append(c.getString(1)).append("\n");
            }
        }
        try (Cursor c = getReadableDatabase().rawQuery("SELECT goal, outcome FROM activities ORDER BY id DESC LIMIT 5", null)) {
            while (c.moveToNext()) {
                sb.append("- Past: ").append(c.getString(0)).append(" -> ").append(c.getString(1)).append("\n");
            }
        }
        return sb.toString().trim();
    }

    public org.json.JSONObject exportSyncPayload() throws org.json.JSONException {
        org.json.JSONArray skills = new org.json.JSONArray();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT name, instructions FROM skills", null)) {
            while (c.moveToNext()) {
                org.json.JSONObject obj = new org.json.JSONObject();
                obj.put("name", c.getString(0));
                obj.put("instructions", c.getString(1));
                skills.put(obj);
            }
        }
        org.json.JSONArray facts = new org.json.JSONArray();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT key_name, value_text FROM facts", null)) {
            while (c.moveToNext()) {
                org.json.JSONObject obj = new org.json.JSONObject();
                obj.put("key", c.getString(0));
                obj.put("value", c.getString(1));
                facts.put(obj);
            }
        }
        org.json.JSONObject root = new org.json.JSONObject();
        root.put("skills", skills);
        root.put("facts", facts);
        return root;
    }

    public int mergeSyncPayload(org.json.JSONObject root) {
        int count = 0;
        org.json.JSONArray skills = root.optJSONArray("skills");
        if (skills != null) {
            for (int i = 0; i < skills.length(); i++) {
                org.json.JSONObject s = skills.optJSONObject(i);
                if (s != null) {
                    String n = s.optString("name", "").trim();
                    String inst = s.optString("instructions", "").trim();
                    if (!n.isEmpty() && !inst.isEmpty()) {
                        teachSkill(n, inst);
                        count++;
                    }
                }
            }
        }
        org.json.JSONArray facts = root.optJSONArray("facts");
        if (facts != null) {
            for (int i = 0; i < facts.length(); i++) {
                org.json.JSONObject f = facts.optJSONObject(i);
                if (f != null) {
                    String k = f.optString("key", "").trim();
                    String v = f.optString("value", "").trim();
                    if (!k.isEmpty() && !v.isEmpty()) {
                        learnFact(k, v);
                        count++;
                    }
                }
            }
        }
        return count;
    }
}
