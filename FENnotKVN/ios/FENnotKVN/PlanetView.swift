import SwiftUI

// PlanetView — планета с 3 золотыми орбитами и спутниками.
// IDLE: статично (кадр 0). CONNECTING: плавный fade in/out. ACTIVE: вращение планеты и спутников.
struct PlanetView: View {
    var state: TunnelState
    @State private var angle: Double = 0
    @State private var pulse: Double = 1.0
    // STATE_NO_RESET_20261205 — не перезапускать анимацию, если состояние не менялось
    @State private var appliedState: TunnelState? = nil

    var body: some View {
        GeometryReader { geo in
            let s = min(geo.size.width, geo.size.height)
            let cx = s / 2, cy = s / 2
            ZStack {
                Circle()
                    .fill(RadialGradient(colors: [Color(red: 0.10, green: 0.22, blue: 0.45),
                                                  Color(red: 0.05, green: 0.13, blue: 0.30)],
                                         center: .init(x: 0.35, y: 0.3), startRadius: 2, endRadius: s * 0.22))
                    .frame(width: s * 0.34, height: s * 0.34)
                    .overlay(Circle().stroke(Color(red: 0.49, green: 0.83, blue: 0.99).opacity(0.7), lineWidth: 2))

                ForEach(0..<3, id: \.self) { i in
                    let rx = s * (0.42 - Double(i) * 0.04)
                    let ry = s * (0.15 + Double(i) * 0.02)
                    let tilt = Double(i * 48 - 24)
                    Ellipse()
                        .stroke(Color(red: 0.96, green: 0.66, blue: 0.16).opacity(0.8), lineWidth: 1.5)
                        .frame(width: rx * 2, height: ry * 2)
                        .rotationEffect(.degrees(tilt))
                    Circle()
                        .fill(Color(red: 1.0, green: 0.96, blue: 0.84))
                        .frame(width: 8, height: 8)
                        .offset(x: rx * cos(angle + Double(i)), y: ry * sin(angle + Double(i)))
                        .rotationEffect(.degrees(tilt))
                }
            }
            .frame(width: s, height: s)
        }
        .opacity(state == .connecting ? pulse : 1.0)
        .onAppear { animate() }
        .onChange(of: state) { _ in animate() }
    }

    private func animate() {
        // STATE_NO_RESET_20261205 — (пере)запуск только при смене состояния (аналог фикса Windows)
        if appliedState == state { return }
        appliedState = state
        angle = 0
        pulse = 1.0
        switch state {
        case .idle:
            break
        case .connecting:
            withAnimation(.easeInOut(duration: 0.9).repeatForever(autoreverses: true)) { pulse = 0.35 }
        case .active:
            withAnimation(.linear(duration: 12).repeatForever(autoreverses: false)) { angle = 2 * .pi }
        }
    }
}
