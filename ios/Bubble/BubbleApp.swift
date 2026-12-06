import SwiftUI
import AVFoundation

@main
struct BubbleApp: App {
    init() {
        // La musique continue écran verrouillé.
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .default)
        try? AVAudioSession.sharedInstance().setActive(true)
    }

    var body: some Scene {
        WindowGroup { RootView() }
    }
}

struct RootView: View {
    enum Mode { case web, reglages }
    @State private var mode: Mode = Reglages.complet ? .web : .reglages
    @State private var erreur: String?
    @State private var recharge = 0

    var body: some View {
        Group {
            if mode == .web {
                BubbleWeb(surErreur: { erreur = $0 }, ouvrirReglages: { mode = .reglages })
                    .id(recharge)
            } else {
                ReglagesView(fini: { mode = .web; recharge += 1 })
            }
        }
        .alert("Bubble", isPresented: Binding(get: { erreur != nil }, set: { if !$0 { erreur = nil } })) {
            Button("Réessayer") { erreur = nil; recharge += 1 }
            Button("Réglages") { erreur = nil; mode = .reglages }
        } message: {
            Text(erreur ?? "")
        }
    }
}
