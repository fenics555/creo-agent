package io.github.dovecoteescapee.byedpi.core

object TProxyService {
    init {
        System.loadLibrary("hev-socks5-tunnel")
    }

    @JvmStatic
    // NATIVE_SIG_FIX_20261205 — нативная libhev-socks5-tunnel.so регистрирует
    // TProxyStartService(Ljava/lang/String;I)Z (boolean); без возврата JNI RegisterNatives падает (SIGABRT).
    external fun TProxyStartService(configPath: String, fd: Int): Boolean

    @JvmStatic
    // NATIVE_SIG_FIX_20261205 — натив регистрирует TProxyStopService()Z (boolean).
    external fun TProxyStopService(): Boolean

    @JvmStatic
    @Suppress("unused")
    external fun TProxyGetStats(): LongArray

    @JvmStatic
    // NATIVE_SIG_FIX_20261205 — натив регистрирует TProxyIsRunning()Z (вызывается из JNI).
    @Suppress("unused")
    external fun TProxyIsRunning(): Boolean
}
