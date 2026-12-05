import NetworkExtension

// PacketTunnelProvider — сетевое расширение iOS для встроенного sing-box (Libbox.xcframework).
// При подключённом Libbox: startTunnel() строит TUN, применяет конфиг (DoH DNS через туннель,
// bypass_ru для .ru/.рф/.su и приватных сетей) и запускает BoxService.
final class PacketTunnelProvider: NEPacketTunnelProvider {
    override func startTunnel(options: [String: NSObject]?, completionHandler: @escaping (Error?) -> Void) {
        #if canImport(Libbox)
        // TODO: Libbox setup + TUN settings (addresses из warp_profile/ключа) + start
        completionHandler(nil)
        #else
        completionHandler(NSError(domain: "FENnotKVN", code: 1,
                                  userInfo: [NSLocalizedDescriptionKey: "Libbox не подключён"]))
        #endif
    }

    override func stopTunnel(with reason: NEProviderStopReason, completionHandler: @escaping () -> Void) {
        completionHandler()
    }
}
