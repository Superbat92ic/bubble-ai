import SwiftUI
import WebKit
import UIKit

/// La page de Bubble en plein écran, sans barre d'adresse.
struct BubbleWeb: UIViewRepresentable {
    var surErreur: (String) -> Void
    var ouvrirReglages: () -> Void

    func makeCoordinator() -> Coordinateur { Coordinateur(self) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.allowsBackForwardNavigationGestures = true

        // Réglages : appui de trois doigts pendant une seconde.
        let geste = UILongPressGestureRecognizer(target: context.coordinator, action: #selector(Coordinateur.appuiLong(_:)))
        geste.numberOfTouchesRequired = 3
        geste.minimumPressDuration = 1.0
        geste.cancelsTouchesInView = false
        web.addGestureRecognizer(geste)

        if let url = URL(string: Reglages.adresse + "/") { web.load(URLRequest(url: url)) }
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) { }

    final class Coordinateur: NSObject, WKNavigationDelegate, WKUIDelegate {
        let parent: BubbleWeb
        private var erreurSignalee = false

        init(_ parent: BubbleWeb) { self.parent = parent }

        @objc func appuiLong(_ g: UILongPressGestureRecognizer) {
            if g.state == .began { parent.ouvrirReglages() }
        }

        private func signaler(_ message: String) {
            if erreurSignalee { return }
            erreurSignalee = true
            DispatchQueue.main.async { self.parent.surErreur(message) }
        }

        func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                     completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            let espace = challenge.protectionSpace
            switch espace.authenticationMethod {
            case NSURLAuthenticationMethodServerTrust:
                if let trust = espace.serverTrust, Pin.empreinte(trust) == Reglages.empreinte {
                    completionHandler(.useCredential, URLCredential(trust: trust))
                } else {
                    completionHandler(.cancelAuthenticationChallenge, nil)
                    signaler("Le certificat de Bubble a changé. Reconnecte-toi dans les réglages.")
                }
            case NSURLAuthenticationMethodHTTPBasic:
                if espace.host == Reglages.hote && challenge.previousFailureCount < 2 {
                    completionHandler(.useCredential,
                                      URLCredential(user: Reglages.identifiant, password: Reglages.motDePasse, persistence: .forSession))
                } else {
                    completionHandler(.cancelAuthenticationChallenge, nil)
                    signaler("Identifiant ou mot de passe refusé.")
                }
            default:
                completionHandler(.performDefaultHandling, nil)
            }
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { decisionHandler(.allow); return }
            let interne = url.host == Reglages.hote && (url.port ?? 443) == Reglages.port
            if !interne && (url.scheme == "http" || url.scheme == "https" || url.scheme == "mailto") {
                UIApplication.shared.open(url)
                decisionHandler(.cancel)
            } else if action.targetFrame == nil {
                webView.load(action.request)      // liens target="_blank" internes : même fenêtre
                decisionHandler(.cancel)
            } else {
                decisionHandler(.allow)
            }
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            if (error as NSError).code == NSURLErrorCancelled { return }
            signaler("Impossible de joindre Bubble. Il est lancé sur le PC ?")
        }

        @available(iOS 15.0, *)
        func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                     initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                     decisionHandler: @escaping (WKPermissionDecision) -> Void) {
            decisionHandler(origin.host == Reglages.hote && type == .microphone ? .grant : .deny)
        }
    }
}
