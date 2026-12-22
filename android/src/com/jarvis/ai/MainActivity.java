package com.jarvis.ai;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Log;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** JARVIS AI — aplikasi Android mandiri berbasis WebView + jembatan native.
 *
 * UI (HTML/CSS/JS) disalin ke assets/www. Jembatan "JarvisNative" menyediakan
 * HTTP, mikrofon, text-to-speech, baterai, info perangkat, getaran, dan
 * penyimpanan berkas. Kontrak JavaScript ada di app/js/api.js & voice.js.
 */
public class MainActivity extends Activity {
    private static final String TAG = "JARVIS";
    private static final String BERANDA = "file:///android_asset/www/index.html";
    private static final String NAMA_BRIDGE = "JarvisNative";
    private static final Charset UTF8 = Charset.forName("UTF-8");
    private static final int MAKS_RESPONS = 8 * 1024 * 1024;

    private static final int MINTA_IZIN = 70;
    private static final int MINTA_MIKROFON = 71;

    private WebView web;
    private long terakhirKembali = 0;

    private SpeechRecognizer pengenal;
    private boolean mulaiSetelahIzin = false;

    private TextToSpeech tts;
    private boolean ttsSiap = false;
    private boolean ttsGagal = false;
    private String ttsTertunda = null;

    private final Handler ulang = new Handler(Looper.getMainLooper());

    /* ------------------------------------------------------------- utilitas */

    private boolean adaIzin(String izin) {
        if (Build.VERSION.SDK_INT < 23) return true;
        return checkSelfPermission(izin) == PackageManager.PERMISSION_GRANTED;
    }

    private void panggilJs(final String js) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                if (web == null) return;
                try {
                    web.evaluateJavascript(js, null);
                } catch (Exception e) {
                    Log.w(TAG, "evaluateJavascript gagal: " + e.getMessage());
                }
            }
        });
    }

    private void suaraHasil(String teks, boolean final_) {
        if (teks == null) return;
        panggilJs("window.JarvisVoice && JarvisVoice.onResult && JarvisVoice.onResult("
                + JSONObject.quote(teks) + "," + (final_ ? "true" : "false") + ")");
    }

    private void suaraStatus(String status) {
        panggilJs("window.JarvisVoice && JarvisVoice.onStatus && JarvisVoice.onStatus("
                + JSONObject.quote(status) + ")");
    }

    private void suaraGalat(String pesan) {
        panggilJs("window.JarvisVoice && JarvisVoice.onError && JarvisVoice.onError("
                + JSONObject.quote(pesan) + ")");
    }

    private void selesaiBicara() {
        panggilJs("window.JarvisVoice && JarvisVoice.onDoneSpeaking && JarvisVoice.onDoneSpeaking()");
    }

    /* ---------------------------------------------------------------- suara */

    private void mintaIzinMikrofon() {
        if (Build.VERSION.SDK_INT < 23) {
            mulaiDengarNative();
            return;
        }
        if (adaIzin(Manifest.permission.RECORD_AUDIO)) {
            mulaiDengarNative();
            return;
        }
        mulaiSetelahIzin = true;
        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MINTA_MIKROFON);
    }

    private void mulaiDengarNative() {
        if (!adaIzin(Manifest.permission.RECORD_AUDIO)) {
            mintaIzinMikrofon();
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            suaraStatus("tidak-tersedia");
            Toast.makeText(this,
                    "Pengenal suara Android tidak tersedia. Pasang layanan pengenalan suara Google.",
                    Toast.LENGTH_LONG).show();
            return;
        }
        try {
            if (pengenal == null) {
                pengenal = SpeechRecognizer.createSpeechRecognizer(this);
                pengenal.setRecognitionListener(new PendengarSuara());
            }
            Intent niat = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            niat.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            niat.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "id-ID");
            niat.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "id-ID");
            niat.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            niat.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            niat.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1400L);
            niat.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1400L);
            pengenal.startListening(niat);
            suaraStatus("mendengar");
        } catch (Exception e) {
            suaraGalat("Mikrofon gagal dimulai: " + e.getMessage());
        }
    }

    private void hentikanDengarNative() {
        mulaiSetelahIzin = false;
        try {
            if (pengenal != null) pengenal.stopListening();
        } catch (Exception ignored) { }
    }

    private class PendengarSuara implements RecognitionListener {
        @Override public void onReadyForSpeech(Bundle params) { }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float rmsdB) { }
        @Override public void onBufferReceived(byte[] buffer) { }
        @Override public void onEndOfSpeech() { }
        @Override public void onEvent(int eventType, Bundle params) { }

        @Override public void onPartialResults(Bundle hasil) {
            suaraHasil(ambilHasil(hasil), false);
        }

        @Override public void onResults(Bundle hasil) {
            String teks = ambilHasil(hasil);
            if (teks != null && teks.trim().length() > 0) {
                suaraHasil(teks.trim(), true);
            } else {
                suaraStatus("berhenti");
            }
        }

        @Override public void onError(int kode) {
            switch (kode) {
                case SpeechRecognizer.ERROR_NO_MATCH:
                case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                case SpeechRecognizer.ERROR_CLIENT:
                case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                    // Bukan kesalahan fatal; JS akan mengulang bila mode bangun aktif.
                    suaraStatus("berhenti");
                    break;
                case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                    suaraStatus("izin-ditolak");
                    break;
                case SpeechRecognizer.ERROR_NETWORK:
                case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
                    suaraGalat("Pengenalan suara butuh koneksi atau layanan suara Google.");
                    break;
                default:
                    suaraGalat("Pengenalan suara gagal (kode " + kode + ").");
                    break;
            }
        }

        private String ambilHasil(Bundle hasil) {
            if (hasil == null) return null;
            ArrayList<String> daftar = hasil.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (daftar == null || daftar.isEmpty()) return null;
            return daftar.get(0);
        }
    }

    /* ------------------------------------------------------------------ TTS */

    private void siapkanTts() {
        if (tts != null || ttsGagal) return;
        tts = new TextToSpeech(getApplicationContext(), new TextToSpeech.OnInitListener() {
            @Override public void onInit(int status) {
                if (status != TextToSpeech.SUCCESS) {
                    ttsGagal = true;
                    ttsSiap = false;
                    selesaiBicara();
                    return;
                }
                try {
                    int hasil = tts.setLanguage(new Locale("id", "ID"));
                    if (hasil == TextToSpeech.LANG_MISSING_DATA || hasil == TextToSpeech.LANG_NOT_SUPPORTED) {
                        tts.setLanguage(Locale.getDefault());
                    }
                    tts.setSpeechRate(1.0f);
                    tts.setPitch(0.92f);
                } catch (Exception ignored) { }
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String id) { }
                    @Override public void onDone(String id) { selesaiBicara(); }
                    @Override public void onError(String id) { selesaiBicara(); }
                });
                ttsSiap = true;
                if (ttsTertunda != null) {
                    String teks = ttsTertunda;
                    ttsTertunda = null;
                    ucapkanNative(teks);
                }
            }
        });
    }

    private void ucapkanNative(String teks) {
        if (teks == null || teks.trim().length() == 0) return;
        if (ttsGagal) {
            selesaiBicara();
            return;
        }
        if (!ttsSiap || tts == null) {
            ttsTertunda = teks;
            siapkanTts();
            return;
        }
        try {
            tts.speak(teks, TextToSpeech.QUEUE_FLUSH, null, "jarvis-" + System.currentTimeMillis());
        } catch (Exception e) {
            selesaiBicara();
        }
    }

    private void berhentiBicaraNative() {
        ttsTertunda = null;
        try {
            if (tts != null) tts.stop();
        } catch (Exception ignored) { }
    }

    /* -------------------------------------------------------------- lifecycle */

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        web = new WebView(this);
        setContentView(web);
        web.setBackgroundColor(Color.parseColor("#03070C"));
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);

        // targetSdk 35 memakai edge-to-edge; beri ruang status/navigation bar.
        web.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override public WindowInsets onApplyWindowInsets(View v, WindowInsets insets) {
                v.setPadding(0, insets.getSystemWindowInsetTop(), 0, insets.getSystemWindowInsetBottom());
                return insets;
            }
        });

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(final PermissionRequest permintaan) {
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        try {
                            String[] sumber = permintaan.getResources();
                            boolean butuhKamera = false;
                            boolean butuhMikrofon = false;
                            for (String r : sumber) {
                                if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) butuhKamera = true;
                                if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) butuhMikrofon = true;
                            }
                            boolean boleh = (!butuhKamera || adaIzin(Manifest.permission.CAMERA))
                                    && (!butuhMikrofon || adaIzin(Manifest.permission.RECORD_AUDIO));
                            if (boleh) {
                                permintaan.grant(sumber);
                            } else {
                                permintaan.deny();
                                mintaIzinPerangkat();
                            }
                        } catch (Exception e) {
                            try { permintaan.deny(); } catch (Exception ignored) { }
                        }
                    }
                });
            }

            @Override public boolean onConsoleMessage(ConsoleMessage pesan) {
                Log.d(TAG, "JS " + pesan.message() + " (" + pesan.lineNumber() + ")");
                return true;
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView tampilan, String url) {
                if (url == null) return true;
                if (url.startsWith("file://")) return false;
                if (url.startsWith("http://") || url.startsWith("https://")
                        || url.startsWith("tel:") || url.startsWith("mailto:")) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "Tautan tidak bisa dibuka.", Toast.LENGTH_SHORT).show();
                    }
                    return true;
                }
                return true;
            }
        });

        web.addJavascriptInterface(new Jembatan(), NAMA_BRIDGE);
        web.loadUrl(BERANDA);

        mintaIzinPerangkat();
    }

    private void mintaIzinPerangkat() {
        if (Build.VERSION.SDK_INT < 23) return;
        List<String> perlu = new ArrayList<String>();
        if (!adaIzin(Manifest.permission.CAMERA)) perlu.add(Manifest.permission.CAMERA);
        if (!adaIzin(Manifest.permission.RECORD_AUDIO)) perlu.add(Manifest.permission.RECORD_AUDIO);
        if (!perlu.isEmpty()) {
            requestPermissions(perlu.toArray(new String[perlu.size()]), MINTA_IZIN);
        }
    }

    @Override
    public void onRequestPermissionsResult(int kode, String[] izin, int[] hasil) {
        super.onRequestPermissionsResult(kode, izin, hasil);
        if (kode != MINTA_IZIN && kode != MINTA_MIKROFON) return;

        boolean mikrofon = adaIzin(Manifest.permission.RECORD_AUDIO);
        if (mulaiSetelahIzin) {
            mulaiSetelahIzin = false;
            if (mikrofon) {
                mulaiDengarNative();
            } else {
                suaraStatus("izin-ditolak");
                Toast.makeText(this, "Izin mikrofon ditolak. Buka pengaturan aplikasi untuk mengizinkan.",
                        Toast.LENGTH_LONG).show();
            }
        }
    }

    @Override
    protected void onDestroy() {
        ulang.removeCallbacksAndMessages(null);
        try {
            if (pengenal != null) {
                pengenal.cancel();
                pengenal.destroy();
                pengenal = null;
            }
        } catch (Exception ignored) { }
        try {
            if (tts != null) {
                tts.stop();
                tts.shutdown();
                tts = null;
            }
        } catch (Exception ignored) { }
        if (web != null) {
            try {
                web.removeJavascriptInterface(NAMA_BRIDGE);
                web.destroy();
            } catch (Exception ignored) { }
            web = null;
        }
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        long sekarang = System.currentTimeMillis();
        if (web != null && web.canGoBack() && !BERANDA.equals(web.getUrl())) {
            web.goBack();
            return;
        }
        if (sekarang - terakhirKembali < 2000) {
            super.onBackPressed();
        } else {
            terakhirKembali = sekarang;
            Toast.makeText(this, "Tekan sekali lagi untuk keluar", Toast.LENGTH_SHORT).show();
        }
    }

    /* --------------------------------------------------------------- bridge */

    private File folderBerkas() {
        File dasar = getExternalFilesDir(null);
        if (dasar == null) dasar = getFilesDir();
        File folder = new File(dasar, "JARVIS");
        if (!folder.exists() && !folder.mkdirs()) return dasar;
        return folder;
    }

    private String namaAman(String nama) {
        if (nama == null || nama.trim().length() == 0) return "jarvis-" + System.currentTimeMillis() + ".json";
        String bersih = nama.replaceAll("[^a-zA-Z0-9._-]", "_");
        if (bersih.length() > 120) bersih = bersih.substring(bersih.length() - 120);
        return bersih;
    }

    private String bacaStream(InputStream masuk, int maks) throws Exception {
        if (masuk == null) return "";
        ByteArrayOutputStream keluar = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int dibaca;
        while ((dibaca = masuk.read(buffer)) != -1) {
            total += dibaca;
            if (total > maks) throw new Exception("Respons terlalu besar");
            keluar.write(buffer, 0, dibaca);
        }
        return new String(keluar.toByteArray(), UTF8);
    }

    private void httpFetchNative(final String id, final String method, final String url,
                                 final String headersJson, final String body) {
        new Thread(new Runnable() {
            @Override public void run() {
                HttpURLConnection koneksi = null;
                int status = 0;
                String isi;
                try {
                    if (url == null || !(url.startsWith("http://") || url.startsWith("https://"))) {
                        throw new Exception("URL tidak didukung: " + url);
                    }
                    URL alamat = new URL(url);
                    koneksi = (HttpURLConnection) alamat.openConnection();
                    String metode = (method == null ? "GET" : method).toUpperCase(Locale.US);
                    koneksi.setRequestMethod(metode);
                    koneksi.setConnectTimeout(15000);
                    koneksi.setReadTimeout(70000);
                    koneksi.setInstanceFollowRedirects(true);
                    koneksi.setRequestProperty("Accept", "application/json");
                    koneksi.setRequestProperty("User-Agent", "JARVIS-AI-Android/1.0");

                    if (headersJson != null && headersJson.trim().length() > 0) {
                        try {
                            JSONObject header = new JSONObject(headersJson);
                            java.util.Iterator<String> kunci = header.keys();
                            while (kunci.hasNext()) {
                                String nama = kunci.next();
                                if (nama == null || nama.length() == 0) continue;
                                koneksi.setRequestProperty(nama, header.optString(nama, ""));
                            }
                        } catch (Exception ignored) { }
                    }

                    boolean adaBody = body != null && body.length() > 0;
                    if (adaBody) {
                        byte[] data = body.getBytes(UTF8);
                        koneksi.setDoOutput(true);
                        koneksi.setFixedLengthStreamingMode(data.length);
                        if (koneksi.getRequestProperty("Content-Type") == null) {
                            koneksi.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                        }
                        OutputStream keluar = koneksi.getOutputStream();
                        keluar.write(data);
                        keluar.flush();
                        keluar.close();
                    }

                    status = koneksi.getResponseCode();
                    InputStream masuk;
                    if (status >= 400) {
                        masuk = koneksi.getErrorStream();
                    } else {
                        masuk = koneksi.getInputStream();
                    }
                    isi = bacaStream(masuk, MAKS_RESPONS);
                    if (masuk != null) masuk.close();
                } catch (Exception e) {
                    status = 0;
                    try {
                        JSONObject galat = new JSONObject();
                        galat.put("ok", false);
                        galat.put("error", "Koneksi gagal: " + (e.getMessage() == null ? e.toString() : e.getMessage()));
                        isi = galat.toString();
                    } catch (Exception ignored) {
                        isi = "{\"ok\":false,\"error\":\"Koneksi gagal\"}";
                    }
                } finally {
                    if (koneksi != null) koneksi.disconnect();
                }

                final int kode = status;
                final String teks = isi == null ? "" : isi;
                panggilJs("window.JarvisNativeBridge && JarvisNativeBridge.onHttp("
                        + JSONObject.quote(id == null ? "" : id) + "," + kode + ","
                        + JSONObject.quote(teks) + ")");
            }
        }, "jarvis-http").start();
    }

    /** Metode yang dipanggil dari JavaScript (window.JarvisNative). */
    public class Jembatan {
        @JavascriptInterface
        public void httpFetch(String id, String method, String url, String headersJson, String body) {
            httpFetchNative(id, method, url, headersJson, body);
        }

        @JavascriptInterface
        public void startListening() {
            runOnUiThread(new Runnable() {
                @Override public void run() { mintaIzinMikrofon(); }
            });
        }

        @JavascriptInterface
        public void stopListening() {
            runOnUiThread(new Runnable() {
                @Override public void run() { hentikanDengarNative(); }
            });
        }

        @JavascriptInterface
        public void tts(final String teks) {
            runOnUiThread(new Runnable() {
                @Override public void run() { ucapkanNative(teks); }
            });
        }

        @JavascriptInterface
        public void stopTts() {
            runOnUiThread(new Runnable() {
                @Override public void run() { berhentiBicaraNative(); }
            });
        }

        @JavascriptInterface
        public void vibrate(int milidetik) {
            try {
                android.os.Vibrator v = (android.os.Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v != null && v.hasVibrator()) v.vibrate(Math.max(10, Math.min(1000, milidetik)));
            } catch (Exception ignored) { }
        }

        @JavascriptInterface
        public String battery() {
            try {
                IntentFilter filter = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
                Intent niat = registerReceiver(null, filter);
                JSONObject hasil = new JSONObject();
                int level = -1;
                int skala = 100;
                int status = -1;
                int suhu = 0;
                int plugged = 0;
                if (niat != null) {
                    level = niat.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                    skala = niat.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                    status = niat.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                    suhu = niat.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0);
                    plugged = niat.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
                }
                if (level < 0 && Build.VERSION.SDK_INT >= 21) {
                    BatteryManager bm = (BatteryManager) getSystemService(Context.BATTERY_SERVICE);
                    if (bm != null) level = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                }
                int persen = level < 0 || skala <= 0 ? -1 : Math.round(level * 100f / skala);
                boolean mengisi = status == BatteryManager.BATTERY_STATUS_CHARGING
                        || status == BatteryManager.BATTERY_STATUS_FULL || plugged != 0;
                hasil.put("percent", persen);
                hasil.put("charging", mengisi);
                hasil.put("status", mengisi ? "CHARGING" : "DISCHARGING");
                hasil.put("temperature", suhu == 0 ? JSONObject.NULL : suhu / 10.0);
                hasil.put("source", "android");
                return hasil.toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public String deviceInfo() {
            try {
                JSONObject hasil = new JSONObject();
                hasil.put("manufacturer", Build.MANUFACTURER == null ? "" : Build.MANUFACTURER);
                hasil.put("brand", Build.BRAND == null ? "" : Build.BRAND);
                hasil.put("model", Build.MODEL == null ? "" : Build.MODEL);
                hasil.put("device", Build.DEVICE == null ? "" : Build.DEVICE);
                hasil.put("android", Build.VERSION.RELEASE == null ? "" : Build.VERSION.RELEASE);
                hasil.put("sdk", Build.VERSION.SDK_INT);
                hasil.put("package", getPackageName());
                hasil.put("native", "android");
                return hasil.toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public String simpanBerkas(String nama, String isi) {
            try {
                File target = new File(folderBerkas(), namaAman(nama));
                FileOutputStream keluar = new FileOutputStream(target, false);
                keluar.write((isi == null ? "" : isi).getBytes(UTF8));
                keluar.flush();
                keluar.close();
                return target.getAbsolutePath();
            } catch (Exception e) {
                return "";
            }
        }

        @JavascriptInterface
        public void bukaTautan(String url) {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception ignored) { }
        }

        @JavascriptInterface
        public String versi() {
            return "JARVIS AI 1.0.0 (Android)";
        }
    }
}
