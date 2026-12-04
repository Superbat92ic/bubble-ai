import SwiftUI

struct ReglagesView: View {
    var fini: () -> Void
    @State private var adresse = Reglages.adresse
    @State private var identifiant = Reglages.identifiant
    @State private var mdp = Reglages.motDePasse
    @State private var etat = ""
    @State private var occupe = false
    @State private var empreinteVue = ""
    @State private var confirmer = false

    var body: some View {
        Form {
            Section(header: Text("Bubble"),
                    footer: Text("Lance d'abord Bubble sur ton PC. Dans Bubble, le bouton d'accès Wi-Fi donne l'adresse, l'identifiant et le mot de passe.")) {
                TextField("Adresse (ex. 192.168.1.20:8443)", text: $adresse)
                    .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                TextField("Identifiant", text: $identifiant)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                SecureField("Mot de passe", text: $mdp)
            }
            Section {
                Button(occupe ? "Connexion…" : "Se connecter") { Task { await connecter() } }
                    .disabled(occupe)
                if !etat.isEmpty { Text(etat).foregroundColor(.secondary) }
            }
        }
        .confirmationDialog("Faire confiance à ce Bubble ?", isPresented: $confirmer, titleVisibility: .visible) {
            Button("Oui, faire confiance") { enregistrer() }
            Button("Annuler", role: .cancel) { }
        } message: {
            Text("Empreinte de son certificat :\n\(String(empreinteVue.prefix(23)))…\nCette appli ne fera confiance qu'à ce certificat.")
        }
    }

    private func connecter() async {
        let a = Pin.normaliser(adresse)
        let u = identifiant.trimmingCharacters(in: .whitespaces)
        if a.isEmpty || u.isEmpty || mdp.isEmpty { etat = "Remplis les trois champs."; return }
        occupe = true
        etat = "Connexion…"
        defer { occupe = false }
        do {
            let r = try await Sonde.tester(adresse: a, id: u, mdp: mdp)
            if r.code == 401 || r.code == 403 { etat = "Identifiant ou mot de passe refusé."; return }
            if r.code >= 400 { etat = "Bubble a répondu une erreur (\(r.code))."; return }
            adresse = a
            empreinteVue = r.empreinte
            etat = ""
            confirmer = true
        } catch {
            etat = "Impossible de joindre Bubble. Il est lancé sur le PC ? Même Wi-Fi ?"
        }
    }

    private func enregistrer() {
        Reglages.adresse = Pin.normaliser(adresse)
        Reglages.identifiant = identifiant.trimmingCharacters(in: .whitespaces)
        Reglages.motDePasse = mdp
        Reglages.empreinte = empreinteVue
        fini()
    }
}
