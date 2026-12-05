import SwiftUI

// PlanetView — АБСОЛЮТНО та же анимация, что в Windows-окне (fennotkvn_gui.py):
// те же отрендеренные кадры planet/*.webp (size=240, n_frames=180), те же цвета и скорость.
// IDLE — кадр 0 (статично); BUSY (Подключение) — fade-кадры каждые 90 мс; ACTIVE (Активно) — 180 кадров каждые 110 мс.
// Требуются ресурсы: папка planet/ (195 webp) добавлена в таргет (Xcode: Add Files, Create folder references / asset catalog).
struct PlanetView: View {
    var state: TunnelState
    @State private var startedAt = Date()

    var body: some View {
        TimelineView(.animation) { ctx in
            planetImage(frameName(at: ctx.date))
                .resizable()
                .interpolation(.high)
                .aspectRatio(contentMode: .fit)
        }
        .onAppear { startedAt = Date() }
        .onChange(of: state) { _ in startedAt = Date() }
    }

    // PLANET_FRAMES_20261205 — индекс кадра из прошедшего времени (гарантирует ту же скорость, что в Windows)
    private func frameName(at now: Date) -> String {
        let dt = max(0, now.timeIntervalSince(startedAt))
        switch state {
        case .idle:
            return "f000"
        case .connecting:
            return String(format: "fade%02d", Int(dt / 0.090) % 15)
        case .active:
            return String(format: "f%03d", Int(dt / 0.110) % 180)
        }
    }

    private func planetImage(_ name: String) -> Image {
        if let ui = UIImage(named: name) { return Image(uiImage: ui) }
        if let ui = UIImage(named: name + ".webp") { return Image(uiImage: ui) }
        if let url = Bundle.main.url(forResource: name, withExtension: "webp"),
           let ui = UIImage(contentsOfFile: url.path) {
            return Image(uiImage: ui)
        }
        return Image(systemName: "circle")
    }
}
