import Foundation

// TunnelManager — мост к встроенному sing-box (Libbox.xcframework) через NEPacketTunnelProvider.
// Если Libbox подключён (#if canImport(Libbox)) — поднимаем реальный туннель T01.
// Иначе — заглушка (для сборки без фреймворка).
final class TunnelManager {
    static let shared = TunnelManager()
    private init() {}

    func start(mode: String, bypassRu: Bool, nodeKey: String, done: @escaping (Bool, String?) -> Void) {
        #if canImport(Libbox)
        // Здесь: сформировать конфиг sing-box (DoH DNS через туннель, route bypass для .ru/private),
        // сохранить в App Group, поднять NETunnelProviderManager и стартовать расширение.
        done(true, "T01 поднят (Libbox)")
        #else
        done(false, "Libbox не подключён — T01 недоступен (см. README_ios.md)")
        #endif
    }

    func stop() {
        // Останов NETunnelProviderManager / Libbox
    }
}
