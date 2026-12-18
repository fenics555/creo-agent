package io.github.dovecoteescapee.byedpi.core

// FEN_V2_ANDROID_VPN_TUNING_20261218 — единые параметры TUN (тестируются на ПК без AVD)
object VpnTuning {
    const val TUN_MTU = 1400
    const val FALLBACK_MTU = 1280
    const val DEFAULT_DNS = "1.1.1.1"
    const val TUN_IPV4_ADDRESS = "10.10.10.10"
    const val TUN_IPV4_PREFIX = 32
    const val TUN_IPV6_ADDRESS = "fd00::1"
    const val TUN_IPV6_PREFIX = 128
}
