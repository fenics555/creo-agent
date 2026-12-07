import SwiftUI

// ANIM_STATES_20261205 — три состояния единого стандарта: Выключено / Подключение / Активно
enum TunnelState: Equatable { case idle, connecting, active }

struct ContentView: View {
    @State private var state: TunnelState = .idle
    @State private var bypassRu: Bool = true
    @State private var mode: String = "C02"
    @State private var step: String = "—"
    @State private var nodeKey: String = ""
    @State private var statusLine: String = "Выключено"

    private let modes = ["C02", "C03", "T01"]

    var body: some View {
        ZStack {
            // APP_DARK_20261207 — то же тёмно-синее окно, что в Windows (#050D1E)
            Color(red: 5.0 / 255.0, green: 13.0 / 255.0, blue: 30.0 / 255.0).ignoresSafeArea()
            VStack(spacing: 16) {
            Text("FENnotKVN").font(.largeTitle).bold()

            PlanetView(state: state)
                .frame(width: 240, height: 240)

            Text(statusLine).font(.headline)

            HStack {
                Picker("Режим", selection: $mode) {
                    ForEach(modes, id: \.self) { Text($0) }
                }.pickerStyle(.segmented).frame(maxWidth: 280)
            }

            Button(action: toggle) {
                Text(buttonTitle).font(.title2).padding(.horizontal, 24).padding(.vertical, 8)
            }.buttonStyle(.borderedProminent)

            Toggle("Обход РФ и локальной сети: ВКЛ (по умолчанию) / ВЫКЛ", isOn: $bypassRu)
                .padding(.horizontal)

            HStack {
                Button("Импорт ключа T01") { importKey() }
                Button("Экспорт ссылки") { exportKey() }
            }

            Text("Для Instagram/Facebook/Threads/LinkedIn нужен T01 (туннель). Вставьте vless:// / trojan:// / .conf.")
                .font(.footnote).multilineTextAlignment(.center).padding(.horizontal)

            Spacer()
            }.padding()
        }
        .foregroundColor(Color(red: 0.89, green: 0.91, blue: 0.94))
    }

    private var buttonTitle: String {
        switch state {
        case .idle: return "ПОДКЛЮЧИТЬ"
        case .connecting: return "ОТМЕНА"
        case .active: return "ОТКЛЮЧИТЬ"
        }
    }

    private func toggle() {
        switch state {
        case .idle:
            state = .connecting
            statusLine = "Подключение: старт туннеля…"
            step = "старт"
            TunnelManager.shared.start(mode: mode, bypassRu: bypassRu, nodeKey: nodeKey) { ok, msg in
                DispatchQueue.main.async {
                    if ok { state = .active; statusLine = "РЕЖИМ: " + mode }
                    else { state = .idle; statusLine = "Выключено" }
                    if let m = msg { step = m }
                }
            }
        case .connecting:
            TunnelManager.shared.stop()
            state = .idle; statusLine = "Выключено"
        case .active:
            TunnelManager.shared.stop()
            state = .idle; statusLine = "Выключено"
        }
    }

    private func importKey() {
        // Импорт ключа T01 (vless:// / trojan:// / .conf) — заглушка под полноценный диалог
        if let clip = UIPasteboard.general.string, !clip.isEmpty {
            nodeKey = clip
            statusLine = "Ключ T01 принят"
        }
    }

    private func exportKey() {
        guard !nodeKey.isEmpty else { statusLine = "Нет ключа T01 для экспорта"; return }
        UIPasteboard.general.string = nodeKey
        if let url = URL(string: nodeKey), UIApplication.shared.canOpenURL(url) {
            UIApplication.shared.open(url)
        } else {
            statusLine = "Ссылка T01 скопирована в буфер"
        }
    }
}

#Preview { ContentView() }
