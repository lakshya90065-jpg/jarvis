package com.jarvis.assistant;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final int REQ_MIC = 1001;
    private static final int REQ_IMAGE = 1002;

    private static final int BG_DARK = Color.parseColor("#0B1120");
    private static final int BG_CARD = Color.parseColor("#1E293B");
    private static final int ACCENT = Color.parseColor("#38BDF8");
    private static final int TEXT_MAIN = Color.parseColor("#F1F5F9");
    private static final int TEXT_MUTED = Color.parseColor("#94A3B8");

    private Prefs prefs;
    private MemoryDb memoryDb;
    private LlmRouter router;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private final ExecutorService executor = Executors.newCachedThreadPool();

    private TextView statusBar;
    private TextView chatLog;
    private ScrollView chatScroll;
    private EditText chatInput;
    private String pendingImageB64 = null;

    private FrameLayout contentContainer;
    private final List<View> tabPages = new ArrayList<>();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = new Prefs(this);
        memoryDb = new MemoryDb(this);
        router = new LlmRouter(prefs);

        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                int res = tts.setLanguage(Locale.US);
                ttsReady = res != TextToSpeech.LANG_MISSING_DATA && res != TextToSpeech.LANG_NOT_SUPPORTED;
            }
        });

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG_DARK);

        // Header
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setBackgroundColor(BG_CARD);
        header.setPadding(24, 24, 24, 20);
        header.setGravity(Gravity.CENTER_VERTICAL);

        TextView title = new TextView(this);
        title.setText(BuildConfig.IS_V2 ? "J.A.R.V.I.S. v2" : "J.A.R.V.I.S.");
        title.setTextColor(ACCENT);
        title.setTextSize(20);
        title.setTypeface(null, Typeface.BOLD);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        header.addView(title, tlp);

        CheckBox voiceChk = new CheckBox(this);
        voiceChk.setText("Voice");
        voiceChk.setTextColor(TEXT_MAIN);
        voiceChk.setChecked(prefs.isVoiceEnabled());
        voiceChk.setOnCheckedChangeListener((b, checked) -> prefs.setVoiceEnabled(checked));
        header.addView(voiceChk);

        Spinner provSpin = new Spinner(this);
        String[] provs = {"groq", "gemini", "openai", "grok"};
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, provs);
        provSpin.setAdapter(adapter);
        for (int i = 0; i < provs.length; i++) {
            if (provs[i].equals(prefs.getActiveProvider())) provSpin.setSelection(i);
        }
        provSpin.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, View view, int pos, long id) {
                prefs.setActiveProvider(provs[pos]);
                setStatus("Active LLM: " + provs[pos]);
            }
            @Override public void onNothingSelected(AdapterView<?> parent) {}
        });
        header.addView(provSpin);
        root.addView(header);

        // Tab strip
        HorizontalScrollView tabScroll = new HorizontalScrollView(this);
        tabScroll.setBackgroundColor(Color.parseColor("#0F172A"));
        LinearLayout tabRow = new LinearLayout(this);
        tabRow.setOrientation(LinearLayout.HORIZONTAL);
        tabRow.setPadding(12, 8, 12, 8);
        tabScroll.addView(tabRow);
        root.addView(tabScroll);

        // Content container
        contentContainer = new FrameLayout(this);
        root.addView(contentContainer, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        // Build tabs
        addTab(tabRow, "Chat", buildChatTab());
        if (BuildConfig.IS_V2) {
            addTab(tabRow, "Auto-Fix", buildAutoFixTab());
            addTab(tabRow, "Apps", buildAppsTab());
            addTab(tabRow, "YouTube", buildYouTubeTab());
            addTab(tabRow, "PC Link", buildPcLinkTab());
        }
        addTab(tabRow, "Teach", buildTeachTab());
        addTab(tabRow, "APIs", buildApisTab());
        addTab(tabRow, "Settings", buildSettingsTab());

        showTab(0);

        // Status bar
        statusBar = new TextView(this);
        statusBar.setText("Ready" + (BuildConfig.IS_V2 ? " — v2" : ""));
        statusBar.setTextColor(TEXT_MUTED);
        statusBar.setBackgroundColor(BG_CARD);
        statusBar.setPadding(24, 12, 24, 12);
        statusBar.setTextSize(12);
        root.addView(statusBar);

        setContentView(root);
    }

    private void addTab(LinearLayout row, String label, View page) {
        int idx = tabPages.size();
        tabPages.add(page);
        contentContainer.addView(page);

        Button btn = new Button(this);
        btn.setText(label);
        btn.setAllCaps(false);
        btn.setTextColor(TEXT_MAIN);
        btn.setBackgroundColor(BG_CARD);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(6, 0, 6, 0);
        btn.setOnClickListener(v -> showTab(idx));
        row.addView(btn, lp);
    }

    private void showTab(int index) {
        for (int i = 0; i < tabPages.size(); i++) {
            tabPages.get(i).setVisibility(i == index ? View.VISIBLE : View.GONE);
        }
    }

    private View buildChatTab() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);

        chatScroll = new ScrollView(this);
        chatLog = new TextView(this);
        chatLog.setTextColor(TEXT_MAIN);
        chatLog.setTextSize(14);
        chatLog.setPadding(24, 20, 24, 20);
        chatLog.setText("[JARVIS" + (BuildConfig.IS_V2 ? " v2" : "") + "]\nOnline! Configure your API keys in Settings (Groq, Gemini, OpenAI, or Grok). Use Mic for voice, Img to share a screenshot, or /teach name: instructions.\n");
        chatScroll.addView(chatLog);
        col.addView(chatScroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(BG_CARD);
        bar.setPadding(12, 12, 12, 12);

        Button imgBtn = makeSmallBtn("Img", v -> pickImage());
        Button micBtn = makeSmallBtn("Mic", v -> startMic());
        chatInput = new EditText(this);
        chatInput.setHint("Ask JARVIS anything...");
        chatInput.setTextColor(TEXT_MAIN);
        chatInput.setHintTextColor(TEXT_MUTED);
        Button sendBtn = makeSmallBtn("Send", v -> sendChat());

        bar.addView(imgBtn);
        bar.addView(micBtn);
        bar.addView(chatInput, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        bar.addView(sendBtn);
        col.addView(bar);
        return col;
    }

    private View buildAutoFixTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        TextView lbl = makeTitle("Self-Healing Code Error Fixer");
        col.addView(lbl);

        EditText codeIn = makeMultiInput("Paste your buggy code here...");
        EditText errIn = makeMultiInput("Paste the error / traceback here...");
        TextView out = new TextView(this);
        out.setTextColor(TEXT_MAIN);
        out.setTypeface(Typeface.MONOSPACE);
        out.setTextSize(12);
        out.setTextIsSelectable(true);
        out.setPadding(12, 16, 12, 16);

        Button fixBtn = makePrimaryBtn("Analyze & Fix Code", v -> {
            String code = codeIn.getText().toString().trim();
            String err = errIn.getText().toString().trim();
            if (code.isEmpty() && err.isEmpty()) {
                toast("Paste code or an error message first.");
                return;
            }
            setStatus("Fixing code...");
            out.setText("Analyzing...");
            executor.execute(() -> {
                try {
                    String sys = "You are JARVIS v2 AutoCodeFixer. Diagnose the exact root cause and output: (1) Brief Explanation, (2) Full Fixed Code.";
                    String msg = "ERROR:\n" + err + "\n\nCODE:\n" + code;
                    String reply = router.chat(sys, msg, null);
                    memoryDb.logActivity("Auto-Fix Code", reply);
                    runOnUiThread(() -> {
                        out.setText(reply);
                        setStatus("Code fix ready");
                        speak("I have fixed your code.");
                    });
                } catch (Exception e) {
                    runOnUiThread(() -> {
                        out.setText("Error: " + e.getMessage());
                        setStatus("Auto-fix failed");
                    });
                }
            });
        });

        col.addView(codeIn);
        col.addView(errIn);
        col.addView(fixBtn);
        col.addView(out);
        sv.addView(col);
        return sv;
    }

    private View buildAppsTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        col.addView(makeTitle("WhatsApp"));
        EditText waPhone = makeSingleInput("Phone (e.g. +919876543210)");
        EditText waMsg = makeSingleInput("WhatsApp message");
        Button waBtn = makePrimaryBtn("Send on WhatsApp", v -> openWhatsApp(waPhone.getText().toString(), waMsg.getText().toString()));
        col.addView(waPhone);
        col.addView(waMsg);
        col.addView(waBtn);

        col.addView(makeTitle("Gmail"));
        EditText gmTo = makeSingleInput("To email");
        EditText gmSubj = makeSingleInput("Subject");
        EditText gmBody = makeSingleInput("Body");
        Button gmBtn = makePrimaryBtn("Compose Gmail", v -> openGmail(gmTo.getText().toString(), gmSubj.getText().toString(), gmBody.getText().toString()));
        col.addView(gmTo);
        col.addView(gmSubj);
        col.addView(gmBody);
        col.addView(gmBtn);

        col.addView(makeTitle("Instagram & Social"));
        EditText igUser = makeSingleInput("Instagram @username");
        EditText igMsg = makeSingleInput("DM text (copied to clipboard)");
        Button igProfile = makePrimaryBtn("Open Instagram Profile", v -> openUrl("https://www.instagram.com/" + igUser.getText().toString().trim().replace("@", "") + "/"));
        Button igDm = makePrimaryBtn("Prepare DM & Open Direct", v -> {
            copyToClipboard(igMsg.getText().toString());
            toast("Message copied! Paste it in Instagram Direct.");
            openUrl("https://www.instagram.com/direct/inbox/");
        });
        col.addView(igUser);
        col.addView(igMsg);
        col.addView(igProfile);
        col.addView(igDm);

        LinearLayout quick = new LinearLayout(this);
        quick.setOrientation(LinearLayout.HORIZONTAL);
        quick.addView(makeSmallBtn("Telegram", v -> openUrl("https://web.telegram.org/")));
        quick.addView(makeSmallBtn("Discord", v -> openUrl("https://discord.com/app")));
        quick.addView(makeSmallBtn("YouTube", v -> openUrl("https://www.youtube.com/")));
        quick.addView(makeSmallBtn("GitHub", v -> openUrl("https://github.com/")));
        col.addView(quick);

        sv.addView(col);
        return sv;
    }

    private View buildTeachTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        col.addView(makeTitle("Teach JARVIS"));
        EditText nameIn = makeSingleInput("Skill name (e.g. morning_briefing)");
        EditText instIn = makeMultiInput("Instructions JARVIS should always remember");
        TextView listView = new TextView(this);
        listView.setTextColor(TEXT_MAIN);
        listView.setPadding(8, 16, 8, 8);

        Runnable refresh = () -> {
            StringBuilder sb = new StringBuilder();
            for (String s : memoryDb.listSkillsFormatted()) sb.append(s).append("\n\n");
            listView.setText(sb.length() == 0 ? "No taught skills yet." : sb.toString());
        };
        refresh.run();

        Button saveBtn = makePrimaryBtn("Teach Skill", v -> {
            String n = nameIn.getText().toString().trim();
            String i = instIn.getText().toString().trim();
            if (!n.isEmpty() && !i.isEmpty()) {
                memoryDb.teachSkill(n, i);
                nameIn.setText("");
                instIn.setText("");
                refresh.run();
                toast("Taught: " + n);
            }
        });

        col.addView(nameIn);
        col.addView(instIn);
        col.addView(saveBtn);
        col.addView(listView);
        sv.addView(col);
        return sv;
    }

    private View buildApisTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        col.addView(makeTitle("Public APIs (github.com/public-apis)"));
        EditText qIn = makeSingleInput("Search APIs (weather, crypto, news, finance...)");
        TextView out = new TextView(this);
        out.setTextColor(TEXT_MAIN);
        out.setTextSize(12);
        out.setTextIsSelectable(true);
        out.setPadding(8, 16, 8, 8);

        Button searchBtn = makePrimaryBtn("Search Public APIs", v -> {
            setStatus("Searching public-apis...");
            out.setText("Loading...");
            String q = qIn.getText().toString();
            executor.execute(() -> {
                try {
                    String res = PublicApiSearcher.search(q, 20);
                    runOnUiThread(() -> {
                        out.setText(res);
                        setStatus("Ready");
                    });
                } catch (Exception e) {
                    runOnUiThread(() -> {
                        out.setText("Error: " + e.getMessage());
                        setStatus("Search failed");
                    });
                }
            });
        });

        col.addView(qIn);
        col.addView(searchBtn);
        col.addView(out);
        sv.addView(col);
        return sv;
    }

    private View buildYouTubeTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        YouTubeController yt = new YouTubeController(prefs);
        col.addView(makeTitle("YouTube Channel Control"));

        TextView out = new TextView(this);
        out.setTextColor(TEXT_MAIN);
        out.setTextSize(13);
        out.setTextIsSelectable(true);
        out.setPadding(8, 12, 8, 16);

        LinearLayout row1 = new LinearLayout(this);
        row1.setOrientation(LinearLayout.HORIZONTAL);
        row1.addView(makeSmallBtn("Stats", v -> {
            setStatus("Loading channel stats...");
            out.setText("Loading...");
            executor.execute(() -> {
                try {
                    String s = yt.getChannelSummary();
                    runOnUiThread(() -> { out.setText(s); setStatus("YouTube stats loaded"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("YouTube error"); });
                }
            });
        }));
        row1.addView(makeSmallBtn("Videos", v -> {
            setStatus("Loading recent videos...");
            out.setText("Loading...");
            executor.execute(() -> {
                try {
                    String s = yt.listRecentVideos(10);
                    runOnUiThread(() -> { out.setText(s); setStatus("Videos loaded"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("YouTube error"); });
                }
            });
        }));
        row1.addView(makeSmallBtn("Studio", v -> openUrl("https://studio.youtube.com/")));
        row1.addView(makeSmallBtn("Upload", v -> openUrl("https://www.youtube.com/upload")));
        col.addView(row1);

        EditText vidIn = makeSingleInput("Video ID (for comments or title edit)");
        EditText txtIn = makeSingleInput("New title OR comment text");
        col.addView(vidIn);
        col.addView(txtIn);

        col.addView(makePrimaryBtn("Read Comments", v -> {
            String vid = vidIn.getText().toString().trim();
            if (vid.isEmpty()) { toast("Enter a Video ID"); return; }
            setStatus("Loading comments...");
            executor.execute(() -> {
                try {
                    String s = yt.listComments(vid, 15);
                    runOnUiThread(() -> { out.setText(s); setStatus("Comments loaded"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("YouTube error"); });
                }
            });
        }));

        col.addView(makePrimaryBtn("Post Comment (OAuth Token)", v -> {
            String vid = vidIn.getText().toString().trim();
            String txt = txtIn.getText().toString().trim();
            if (vid.isEmpty() || txt.isEmpty()) { toast("Enter Video ID and comment text"); return; }
            setStatus("Posting comment...");
            executor.execute(() -> {
                try {
                    String s = yt.postComment(vid, txt);
                    runOnUiThread(() -> { out.setText(s); toast(s); setStatus("Comment posted"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("YouTube error"); });
                }
            });
        }));

        col.addView(makePrimaryBtn("Update Video Title (OAuth Token)", v -> {
            String vid = vidIn.getText().toString().trim();
            String txt = txtIn.getText().toString().trim();
            if (vid.isEmpty() || txt.isEmpty()) { toast("Enter Video ID and new title"); return; }
            setStatus("Updating video title...");
            executor.execute(() -> {
                try {
                    String s = yt.updateVideoTitle(vid, txt);
                    runOnUiThread(() -> { out.setText(s); toast(s); setStatus("Title updated"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("YouTube error"); });
                }
            });
        }));

        col.addView(out);
        sv.addView(col);
        return sv;
    }

    private View buildPcLinkTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        PcBridgeClient bridge = new PcBridgeClient(prefs);
        col.addView(makeTitle("PC <-> Phone Bridge (JARVIS-v2.exe)"));

        EditText urlIn = makeSingleInput("PC URL (e.g. http://192.168.1.5:8765)");
        urlIn.setText(prefs.getPcBridgeUrl());
        EditText tokIn = makePasswordInput("Pairing Token (from PC 'Phone Link' tab)", prefs.getPcBridgeToken());
        col.addView(urlIn);
        col.addView(tokIn);

        TextView out = new TextView(this);
        out.setTextColor(TEXT_MAIN);
        out.setTextSize(13);
        out.setTextIsSelectable(true);
        out.setPadding(8, 12, 8, 12);

        ImageView screenView = new ImageView(this);
        screenView.setAdjustViewBounds(true);
        screenView.setPadding(0, 8, 0, 12);

        Runnable saveBridge = () -> {
            prefs.setPcBridgeUrl(urlIn.getText().toString());
            prefs.setPcBridgeToken(tokIn.getText().toString());
        };

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.addView(makeSmallBtn("Connect", v -> {
            saveBridge.run();
            setStatus("Connecting to PC...");
            out.setText("Checking PC bridge...");
            executor.execute(() -> {
                try {
                    String s = bridge.checkStatus();
                    runOnUiThread(() -> { out.setText(s); setStatus("PC connected!"); toast("Connected!"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("PC link failed"); });
                }
            });
        }));
        row.addView(makeSmallBtn("PC Screen", v -> {
            saveBridge.run();
            setStatus("Fetching PC screen...");
            executor.execute(() -> {
                try {
                    Bitmap bmp = bridge.fetchPcScreen();
                    runOnUiThread(() -> {
                        screenView.setImageBitmap(bmp);
                        out.setText("Live PC screenshot updated.");
                        setStatus("PC screen loaded");
                    });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("Screen failed"); });
                }
            });
        }));
        row.addView(makeSmallBtn("Sync", v -> {
            saveBridge.run();
            setStatus("Syncing memory...");
            executor.execute(() -> {
                try {
                    String s = bridge.syncMemory(memoryDb);
                    runOnUiThread(() -> { out.setText(s); toast(s); setStatus("Synced!"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("Sync failed"); });
                }
            });
        }));
        col.addView(row);

        EditText cmdIn = makeSingleInput("Command to run on PC (e.g. open Chrome, check Gmail, upload video...)");
        col.addView(cmdIn);

        col.addView(makePrimaryBtn("Run Command on PC", v -> {
            saveBridge.run();
            String msg = cmdIn.getText().toString().trim();
            if (msg.isEmpty()) { toast("Enter a command first."); return; }
            setStatus("Running on PC...");
            out.setText("Waiting for PC...");
            executor.execute(() -> {
                try {
                    String reply = bridge.runOnPc(msg, false);
                    runOnUiThread(() -> {
                        out.setText(reply);
                        setStatus("PC replied");
                        speak(reply);
                    });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("PC command failed"); });
                }
            });
        }));

        col.addView(makePrimaryBtn("Run Auto-Fix Command on PC", v -> {
            saveBridge.run();
            String cmd = cmdIn.getText().toString().trim();
            if (cmd.isEmpty()) { toast("Enter command (e.g. python app.py)"); return; }
            setStatus("Auto-fixing on PC...");
            out.setText("Running Auto-Fix on PC...");
            executor.execute(() -> {
                try {
                    String reply = bridge.runAutofixOnPc(cmd);
                    runOnUiThread(() -> { out.setText(reply); setStatus("Auto-Fix finished"); });
                } catch (Exception e) {
                    runOnUiThread(() -> { out.setText("Error: " + e.getMessage()); setStatus("Auto-Fix failed"); });
                }
            });
        }));

        col.addView(out);
        col.addView(screenView);
        sv.addView(col);
        return sv;
    }

    private View buildSettingsTab() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(24, 20, 24, 20);

        col.addView(makeTitle("API Keys & Voice"));
        EditText groqIn = makePasswordInput("Groq API Key (gsk_... — console.groq.com)", prefs.getKey("groq"));
        EditText geminiIn = makePasswordInput("Gemini API Key (AIza... — aistudio.google.com)", prefs.getKey("gemini"));
        EditText openaiIn = makePasswordInput("OpenAI API Key (sk-... — platform.openai.com)", prefs.getKey("openai"));
        EditText grokIn = makePasswordInput("Grok / xAI API Key (xai-... — console.x.ai)", prefs.getKey("grok"));
        EditText ccIn = makeSingleInput("Default country code (e.g. +91)");
        ccIn.setText(prefs.getCountryCode());
        EditText ttsUrlIn = makeSingleInput("Optional Pocket-TTS server URL (blank = Android TTS)");
        ttsUrlIn.setText(prefs.getPocketTtsUrl());

        EditText ytChIn = makeSingleInput("YouTube Channel ID (UC...) or @handle");
        ytChIn.setText(prefs.getYoutubeChannelId());
        EditText ytKeyIn = makePasswordInput("YouTube Data API v3 Key (read stats/videos/comments)", prefs.getYoutubeApiKey());
        EditText ytTokIn = makePasswordInput("YouTube OAuth Token (optional: post comments/edit titles)", prefs.getYoutubeAccessToken());

        Runnable save = () -> {
            prefs.setKey("groq", groqIn.getText().toString());
            prefs.setKey("gemini", geminiIn.getText().toString());
            prefs.setKey("openai", openaiIn.getText().toString());
            prefs.setKey("grok", grokIn.getText().toString());
            prefs.setCountryCode(ccIn.getText().toString());
            prefs.setPocketTtsUrl(ttsUrlIn.getText().toString());
            prefs.setYoutubeChannelId(ytChIn.getText().toString());
            prefs.setYoutubeApiKey(ytKeyIn.getText().toString());
            prefs.setYoutubeAccessToken(ytTokIn.getText().toString());
        };

        Button saveBtn = makePrimaryBtn("Save Settings", v -> {
            save.run();
            toast("Settings saved!");
            setStatus("Settings saved");
        });
        Button testBtn = makePrimaryBtn("Test API Keys", v -> {
            save.run();
            setStatus("Testing API keys...");
            executor.execute(() -> {
                String res = "GROQ: " + router.testProvider("groq")
                        + "\nGEMINI: " + router.testProvider("gemini")
                        + "\nOPENAI: " + router.testProvider("openai")
                        + "\nGROK: " + router.testProvider("grok");
                runOnUiThread(() -> {
                    setStatus("API key test done");
                    new AlertDialog.Builder(this)
                            .setTitle("API Key Test Results")
                            .setMessage(res)
                            .setPositiveButton("OK", null)
                            .show();
                });
            });
        });

        col.addView(groqIn);
        col.addView(geminiIn);
        col.addView(openaiIn);
        col.addView(grokIn);
        col.addView(ccIn);
        col.addView(ttsUrlIn);
        col.addView(ytChIn);
        col.addView(ytKeyIn);
        col.addView(ytTokIn);
        col.addView(saveBtn);
        col.addView(testBtn);
        sv.addView(col);
        return sv;
    }

    private void sendChat() {
        String text = chatInput.getText().toString().trim();
        if (text.isEmpty()) return;
        chatInput.setText("");
        appendChat("YOU", text);

        if (text.toLowerCase().startsWith("/teach ")) {
            String body = text.substring(7).trim();
            int colon = body.indexOf(':');
            if (colon > 0) {
                String n = body.substring(0, colon).trim();
                String i = body.substring(colon + 1).trim();
                memoryDb.teachSkill(n, i);
                String reply = "Learned skill `" + n + "`.";
                appendChat("JARVIS", reply);
                speak(reply);
            } else {
                memoryDb.learnFact("note_" + System.currentTimeMillis(), body);
                String reply = "Remembered: " + body;
                appendChat("JARVIS", reply);
                speak(reply);
            }
            return;
        }

        String img = pendingImageB64;
        pendingImageB64 = null;
        setStatus("Thinking...");
        executor.execute(() -> {
            try {
                String mem = memoryDb.buildContextPrompt();
                String sys = "You are JARVIS" + (BuildConfig.IS_V2 ? " v2" : "")
                        + ", a concise, helpful AI assistant running on Android."
                        + (mem.isEmpty() ? "" : "\n\nLearned memory:\n" + mem);
                String reply = router.chat(sys, text, img);
                memoryDb.logActivity(text, reply);
                runOnUiThread(() -> {
                    appendChat("JARVIS", reply);
                    setStatus("Ready");
                    speak(reply);
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    appendChat("ERROR", e.getMessage());
                    setStatus("Error");
                });
            }
        });
    }

    private void appendChat(String who, String msg) {
        chatLog.append("\n[" + who + "]\n" + msg + "\n");
        chatScroll.post(() -> chatScroll.fullScroll(View.FOCUS_DOWN));
    }

    private void speak(String text) {
        if (!prefs.isVoiceEnabled() || !ttsReady || text == null || text.isEmpty()) return;
        String clean = text.replaceAll("```[\\s\\S]*?```", " code block ")
                .replaceAll("[`*_#>\\[\\]]", "")
                .replaceAll("\\s+", " ").trim();
        if (clean.length() > 400) clean = clean.substring(0, 400);
        tts.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "jarvis_" + System.currentTimeMillis());
    }

    private void startMic() {
        try {
            Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to JARVIS...");
            startActivityForResult(intent, REQ_MIC);
        } catch (Exception e) {
            toast("Speech recognition not available: " + e.getMessage());
        }
    }

    private void pickImage() {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
        intent.setType("image/*");
        startActivityForResult(Intent.createChooser(intent, "Select screenshot/image"), REQ_IMAGE);
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (res != RESULT_OK || data == null) return;
        if (req == REQ_MIC) {
            ArrayList<String> matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (matches != null && !matches.isEmpty()) {
                chatInput.setText(matches.get(0));
                sendChat();
            }
        } else if (req == REQ_IMAGE && data.getData() != null) {
            try (InputStream is = getContentResolver().openInputStream(data.getData())) {
                Bitmap bmp = BitmapFactory.decodeStream(is);
                if (bmp != null) {
                    int maxW = 1024;
                    if (bmp.getWidth() > maxW) {
                        int h = Math.max(1, (int) (bmp.getHeight() * (maxW / (float) bmp.getWidth())));
                        bmp = Bitmap.createScaledBitmap(bmp, maxW, h, true);
                    }
                    ByteArrayOutputStream baos = new ByteArrayOutputStream();
                    bmp.compress(Bitmap.CompressFormat.JPEG, 80, baos);
                    pendingImageB64 = Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP);
                    toast("Image attached! Send your question.");
                    setStatus("Image attached");
                }
            } catch (Exception e) {
                toast("Failed to load image: " + e.getMessage());
            }
        }
    }

    private void openWhatsApp(String rawPhone, String message) {
        String digits = rawPhone.replaceAll("[^\\d]", "");
        if (!rawPhone.trim().startsWith("+") && digits.length() == 10) {
            digits = prefs.getCountryCode().replaceAll("[^\\d]", "") + digits;
        }
        try {
            String enc = URLEncoder.encode(message, StandardCharsets.UTF_8.name());
            openUrl("https://api.whatsapp.com/send?phone=" + digits + "&text=" + enc);
        } catch (Exception e) {
            toast("Error: " + e.getMessage());
        }
    }

    private void openGmail(String to, String subject, String body) {
        Intent intent = new Intent(Intent.ACTION_SENDTO);
        intent.setData(Uri.parse("mailto:" + Uri.encode(to.trim())));
        intent.putExtra(Intent.EXTRA_SUBJECT, subject);
        intent.putExtra(Intent.EXTRA_TEXT, body);
        try {
            startActivity(intent);
        } catch (Exception e) {
            toast("No email app found.");
        }
    }

    private void openUrl(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception e) {
            toast("Cannot open: " + url);
        }
    }

    private void copyToClipboard(String text) {
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("JARVIS", text));
    }

    private void setStatus(String s) {
        statusBar.setText(s);
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
    }

    private TextView makeTitle(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(ACCENT);
        tv.setTextSize(16);
        tv.setTypeface(null, Typeface.BOLD);
        tv.setPadding(0, 18, 0, 8);
        return tv;
    }

    private EditText makeSingleInput(String hint) {
        EditText et = new EditText(this);
        et.setHint(hint);
        et.setTextColor(TEXT_MAIN);
        et.setHintTextColor(TEXT_MUTED);
        return et;
    }

    private EditText makePasswordInput(String hint, String value) {
        EditText et = makeSingleInput(hint);
        et.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        et.setText(value);
        return et;
    }

    private EditText makeMultiInput(String hint) {
        EditText et = makeSingleInput(hint);
        et.setMinLines(4);
        et.setGravity(Gravity.TOP);
        return et;
    }

    private Button makePrimaryBtn(String text, View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(Color.parseColor("#0284C7"));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, 8, 0, 8);
        b.setLayoutParams(lp);
        b.setOnClickListener(l);
        return b;
    }

    private Button makeSmallBtn(String text, View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(TEXT_MAIN);
        b.setBackgroundColor(Color.parseColor("#334155"));
        b.setOnClickListener(l);
        return b;
    }

    @Override
    protected void onDestroy() {
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        executor.shutdownNow();
        super.onDestroy();
    }
}
