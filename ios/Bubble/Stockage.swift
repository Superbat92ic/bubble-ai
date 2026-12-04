import Foundation
import Security
import CryptoKit

/// Réglages : adresse, identifiant et empreinte du certificat en préférences ; mot de passe dans le Trousseau (Keychain).
enum Reglages {
    private static let d = UserDefaults.standard

    static var adresse: String { get { d.string(forKey: "adresse") ?? "" } set { d.set(newValue, forKey: "adresse") } }
    static var identifiant: String { get { d.string(forKey: "identifiant") ?? "bubble" } set { d.set(newValue, forKey: "identifiant") } }
    static var empreinte: String { get { d.string(forKey: "empreinte") ?? "" } set { d.set(newValue, forKey: "empreinte") } }

    static var motDePasse: String {
        get {
            let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                    kSecAttrService as String: "bubble",
                                    kSecAttrAccount as String: "mdp",
                                    kSecReturnData as String: true]
            var r: CFTypeRef?
            guard SecItemCopyMatching(q as CFDictionary, &r) == errSecSuccess, let data = r as? Data else { return "" }
            return String(data: data, encoding: .utf8) ?? ""
        }
        set {
            let base: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                       kSecAttrService as String: "bubble",
                                       kSecAttrAccount as String: "mdp"]
            SecItemDelete(base as CFDictionary)
            var ajout = base
            ajout[kSecValueData as String] = Data(newValue.utf8)
            ajout[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            SecItemAdd(ajout as CFDictionary, nil)
        }
    }

    static var complet: Bool { !adresse.isEmpty && !empreinte.isEmpty && !motDePasse.isEmpty }

    static var hote: String { URL(string: adresse)?.host ?? "" }
    static var port: Int { URL(string: adresse)?.port ?? 443 }
}

enum Pin {
    /// Empreinte SHA-256 du certificat du serveur (même format que l'appli Android).
    static func empreinte(_ trust: SecTrust) -> String? {
        guard let chaine = SecTrustCopyCertificateChain(trust) as? [SecCertificate], let cert = chaine.first else { return nil }
        let der = SecCertificateCopyData(cert) as Data
        return SHA256.hash(data: der).map { String(format: "%02X", $0) }.joined(separator: ":")
    }

    static func normaliser(_ saisie: String) -> String {
        var a = saisie.trimmingCharacters(in: .whitespacesAndNewlines)
        if a.isEmpty { return "" }
        if !a.hasPrefix("https://") && !a.hasPrefix("http://") { a = "https://" + a }
        while a.hasSuffix("/") { a.removeLast() }
        if let u = URL(string: a), u.port == nil, u.path.isEmpty { a += ":8443" }
        return a
    }
}

/// Première connexion : relève le certificat de Bubble et vérifie les identifiants.
final class Sonde: NSObject, URLSessionDelegate {
    var empreinte: String?

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        if challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
           let trust = challenge.protectionSpace.serverTrust {
            empreinte = Pin.empreinte(trust)
            completionHandler(.useCredential, URLCredential(trust: trust))
        } else {
            completionHandler(.performDefaultHandling, nil)
        }
    }

    static func tester(adresse: String, id: String, mdp: String) async throws -> (code: Int, empreinte: String) {
        guard let url = URL(string: adresse + "/") else { throw URLError(.badURL) }
        let sonde = Sonde()
        let session = URLSession(configuration: .ephemeral, delegate: sonde, delegateQueue: nil)
        var requete = URLRequest(url: url, timeoutInterval: 6)
        let jeton = Data("\(id):\(mdp)".utf8).base64EncodedString()
        requete.setValue("Basic \(jeton)", forHTTPHeaderField: "Authorization")
        let (_, reponse) = try await session.data(for: requete)
        guard let http = reponse as? HTTPURLResponse, let e = sonde.empreinte else { throw URLError(.secureConnectionFailed) }
        return (http.statusCode, e)
    }
}
