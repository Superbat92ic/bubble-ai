package fr.bubble.app;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.net.http.SslCertificate;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.HttpAuthHandler;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.net.URL;
import java.security.MessageDigest;
import java.security.cert.X509Certificate;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/**
 * Bubble pour Android : une simple fenêtre plein écran (sans barre d'adresse) vers ton Bubble.
 * Aucune IA ici : Bubble doit tourner sur un PC du même réseau.
 */
public class MainActivity extends Activity {
    private static final int REQ_FICHIER = 1;
    private static final int REQ_MICRO = 2;

    private SharedPreferences prefs;
    private WebView web;
    private ValueCallback<Uri[]> retourFichier;
    private PermissionRequest demandeMicro;
    private int defisAuth = 0;
    private boolean erreurAffichee = false;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("bubble", MODE_PRIVATE);
        demarrer(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        demarrer(intent);
    }

    private void demarrer(Intent intent) {
        boolean reglages = intent != null && "fr.bubble.app.REGLAGES".equals(intent.getAction());
        if (reglages || prefs.getString("adresse", "").isEmpty() || prefs.getString("empreinte", "").isEmpty()) {
            afficherReglages("");
        } else {
            afficherWeb();
        }
    }

    // ------------------------------------------------------------------ réglages

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private void afficherReglages(String message) {
        if (web != null) {
            web.destroy();
            web = null;
        }
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(24), dp(48), dp(24), dp(24));

        TextView titre = new TextView(this);
        titre.setText("Bubble");
        titre.setTextSize(28);
        col.addView(titre);

        TextView aide = new TextView(this);
        aide.setText("Lance d'abord Bubble sur ton PC. Puis, dans Bubble, ouvre le bouton d'accès Wi-Fi : "
                + "tu y trouveras l'adresse, l'identifiant et le mot de passe.");
        aide.setPadding(0, dp(8), 0, dp(16));
        col.addView(aide);

        final EditText adresse = champ(col, "Adresse (ex. 192.168.1.20:8443)", false);
        final EditText identifiant = champ(col, "Identifiant", false);
        final EditText mdp = champ(col, "Mot de passe", true);
        adresse.setText(prefs.getString("adresse", ""));
        identifiant.setText(prefs.getString("identifiant", "bubble"));
        try {
            String chiffre = prefs.getString("mdp", "");
            if (!chiffre.isEmpty()) mdp.setText(Secret.dechiffrer(chiffre));
        } catch (Exception ignore) { }

        final TextView etat = new TextView(this);
        etat.setText(message);
        etat.setPadding(0, dp(12), 0, dp(4));
        final Button ok = new Button(this);
        ok.setText("Se connecter");
        col.addView(ok);
        col.addView(etat);

        ok.setOnClickListener(v -> {
            String a = normaliser(adresse.getText().toString());
            String u = identifiant.getText().toString().trim();
            String p = mdp.getText().toString();
            if (a.isEmpty() || u.isEmpty() || p.isEmpty()) {
                etat.setText("Remplis les trois champs.");
                return;
            }
            ok.setEnabled(false);
            etat.setText("Connexion…");
            new Thread(() -> tester(a, u, p, etat, ok)).start();
        });

        ScrollView sv = new ScrollView(this);
        sv.addView(col, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(sv);
    }

    private EditText champ(LinearLayout parent, String indice, boolean secret) {
        EditText e = new EditText(this);
        e.setHint(indice);
        e.setSingleLine(true);
        e.setInputType(secret
                ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
                : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        parent.addView(e);
        return e;
    }

    private static String normaliser(String saisie) {
        String a = saisie.trim();
        if (a.isEmpty()) return "";
        if (!a.startsWith("https://") && !a.startsWith("http://")) a = "https://" + a;
        a = a.replaceAll("/+$", "");
        if (!a.matches("https?://[^/:]+:\\d+")) {
            if (a.matches("https?://[^/:]+")) a = a + ":8443";
        }
        return a;
    }

    /** Se connecte une première fois, relève l'empreinte du certificat de Bubble et vérifie les identifiants. */
    private void tester(final String adresse, final String id, final String mdp,
                        final TextView etat, final Button ok) {
        final X509Certificate[] vu = new X509Certificate[1];
        try {
            TrustManager capteur = new X509TrustManager() {
                public void checkClientTrusted(X509Certificate[] c, String t) { }
                public void checkServerTrusted(X509Certificate[] c, String t) { vu[0] = c[0]; }
                public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            };
            SSLContext ctx = SSLContext.getInstance("TLS");
            ctx.init(null, new TrustManager[]{capteur}, null);
            HttpsURLConnection cx = (HttpsURLConnection) new URL(adresse + "/").openConnection();
            cx.setSSLSocketFactory(ctx.getSocketFactory());
            cx.setHostnameVerifier((h, s) -> true);   // vérifié ensuite par empreinte, validée par toi
            cx.setConnectTimeout(6000);
            cx.setReadTimeout(6000);
            String jeton = android.util.Base64.encodeToString((id + ":" + mdp).getBytes("UTF-8"),
                    android.util.Base64.NO_WRAP);
            cx.setRequestProperty("Authorization", "Basic " + jeton);
            final int code = cx.getResponseCode();
            cx.disconnect();
            if (vu[0] == null) throw new Exception("pas de certificat");
            final String empreinte = hex(MessageDigest.getInstance("SHA-256").digest(vu[0].getEncoded()));
            runOnUiThread(() -> {
                ok.setEnabled(true);
                if (code == 401 || code == 403) {
                    etat.setText("Identifiant ou mot de passe refusé.");
                } else if (code >= 400) {
                    etat.setText("Bubble a répondu une erreur (" + code + ").");
                } else {
                    confirmer(adresse, id, mdp, empreinte);
                }
            });
        } catch (final Exception e) {
            runOnUiThread(() -> {
                ok.setEnabled(true);
                etat.setText("Impossible de joindre Bubble. Il est lancé sur le PC ? Même Wi-Fi ? (" + e.getMessage() + ")");
            });
        }
    }

    private void confirmer(final String adresse, final String id, final String mdp, final String empreinte) {
        String ancien = prefs.getString("empreinte", "");
        String msg = "Premier contact avec ce Bubble. Empreinte de son certificat :\n\n"
                + empreinte.substring(0, 23) + "…\n\n"
                + "Cette application ne fera confiance qu'à CE certificat. Continuer ?";
        if (!ancien.isEmpty() && !ancien.equals(empreinte)) {
            msg = "Le certificat a changé (adresse du PC modifiée, ou autre appareil ?). Faire confiance au nouveau ?\n\n"
                    + empreinte.substring(0, 23) + "…";
        }
        new AlertDialog.Builder(this)
                .setTitle("Faire confiance à ce Bubble ?")
                .setMessage(msg)
                .setNegativeButton("Annuler", null)
                .setPositiveButton("Oui", (d, w) -> {
                    try {
                        prefs.edit()
                                .putString("adresse", adresse)
                                .putString("identifiant", id)
                                .putString("mdp", Secret.chiffrer(mdp))
                                .putString("empreinte", empreinte)
                                .apply();
                        afficherWeb();
                    } catch (Exception e) {
                        new AlertDialog.Builder(this).setMessage("Impossible d'enregistrer : " + e.getMessage())
                                .setPositiveButton("OK", null).show();
                    }
                })
                .show();
    }

    // ------------------------------------------------------------------ page Bubble

    private void afficherWeb() {
        erreurAffichee = false;
        defisAuth = 0;
        web = new WebView(this);
        setContentView(web);
        final String base = prefs.getString("adresse", "");
        final Uri baseUri = Uri.parse(base);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSaveFormData(false);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {
                String vue = empreinte(e.getCertificate());
                if (vue != null && vue.equals(prefs.getString("empreinte", ""))) {
                    h.proceed();
                } else {
                    h.cancel();
                    erreur("Le certificat de Bubble a changé. Reconnecte-toi dans les réglages.");
                }
            }

            @Override
            public void onReceivedHttpAuthRequest(WebView v, HttpAuthHandler h, String hote, String royaume) {
                if (defisAuth++ > 6) {
                    h.cancel();
                    erreur("Identifiant ou mot de passe refusé.");
                    return;
                }
                try {
                    h.proceed(prefs.getString("identifiant", ""), Secret.dechiffrer(prefs.getString("mdp", "")));
                } catch (Exception e) {
                    h.cancel();
                    erreur("Mot de passe illisible : reconnecte-toi.");
                }
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                defisAuth = 0;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) {
                    erreur("Impossible de joindre Bubble (" + e.getDescription() + "). Il est lancé sur le PC ?");
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                boolean interne = u.getHost() != null && u.getHost().equals(baseUri.getHost())
                        && u.getPort() == baseUri.getPort();
                if (interne) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignore) { }
                return true;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (retourFichier != null) retourFichier.onReceiveValue(null);
                retourFichier = cb;
                try {
                    startActivityForResult(p.createIntent(), REQ_FICHIER);
                } catch (Exception e) {
                    retourFichier = null;
                    return false;
                }
                return true;
            }

            @Override
            public void onPermissionRequest(final PermissionRequest req) {
                runOnUiThread(() -> {
                    boolean micro = false;
                    for (String r : req.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) micro = true;
                    }
                    if (!micro || !req.getOrigin().getHost().equals(baseUri.getHost())) {
                        req.deny();
                        return;
                    }
                    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                        req.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                    } else {
                        demandeMicro = req;
                        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MICRO);
                    }
                });
            }
        });

        web.loadUrl(base + "/");
    }

    private void erreur(final String message) {
        runOnUiThread(() -> {
            if (erreurAffichee || isFinishing()) return;
            erreurAffichee = true;
            new AlertDialog.Builder(this)
                    .setTitle("Bubble")
                    .setMessage(message)
                    .setCancelable(false)
                    .setPositiveButton("Réessayer", (d, w) -> afficherWeb())
                    .setNegativeButton("Réglages", (d, w) -> afficherReglages(""))
                    .show();
        });
    }

    // ------------------------------------------------------------------ retours système

    @Override
    protected void onActivityResult(int requete, int resultat, Intent data) {
        super.onActivityResult(requete, resultat, data);
        if (requete == REQ_FICHIER && retourFichier != null) {
            retourFichier.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultat, data));
            retourFichier = null;
        }
    }

    @Override
    public void onRequestPermissionsResult(int requete, String[] perms, int[] res) {
        super.onRequestPermissionsResult(requete, perms, res);
        if (requete == REQ_MICRO && demandeMicro != null) {
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) {
                demandeMicro.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            } else {
                demandeMicro.deny();
            }
            demandeMicro = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        super.onDestroy();
    }

    // ------------------------------------------------------------------ empreinte

    private static String empreinte(SslCertificate c) {
        try {
            byte[] der = null;
            if (Build.VERSION.SDK_INT >= 29) {
                X509Certificate x = c.getX509Certificate();
                if (x != null) der = x.getEncoded();
            }
            if (der == null) {
                Bundle b = SslCertificate.saveState(c);
                der = b.getByteArray("x509-certificate");
            }
            return der == null ? null : hex(MessageDigest.getInstance("SHA-256").digest(der));
        } catch (Exception e) {
            return null;
        }
    }

    private static String hex(byte[] o) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < o.length; i++) {
            if (i > 0) sb.append(':');
            sb.append(String.format("%02X", o[i]));
        }
        return sb.toString();
    }
}
