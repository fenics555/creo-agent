package io.github.dovecoteescapee.byedpi.core

import android.os.Process
import android.util.Log
import io.nekohasekai.libbox.InterfaceUpdateListener
import io.nekohasekai.libbox.LocalDNSTransport
import io.nekohasekai.libbox.NetworkInterface
import io.nekohasekai.libbox.NetworkInterfaceIterator
import io.nekohasekai.libbox.Notification
import io.nekohasekai.libbox.PlatformInterface
import io.nekohasekai.libbox.StringIterator
import io.nekohasekai.libbox.TunOptions
import io.nekohasekai.libbox.WIFIState

// LIBBOX_T01_ANDROID_20261207 — минимальная реализация PlatformInterface.
// TUN-инбаунд НЕ используется (его роль выполняет существующий tun2socks hev-socks5-tunnel,
// который направляет трафик в SOCKS5/mixed-инбаунд sing-box на 127.0.0.1:port), поэтому openTun не вызывается.
class BoxPlatformInterface(private val packageName: String) : PlatformInterface {

    override fun writeLog(message: String) {
        Log.d(TAG, message)
    }

    override fun useProcFS(): Boolean = true

    override fun usePlatformAutoDetectInterfaceControl(): Boolean = false

    override fun autoDetectInterfaceControl(fd: Int) {}

    override fun openTun(options: TunOptions): Int =
        throw UnsupportedOperationException("tun inbound is unused; tun2socks provides the TUN")

    override fun findConnectionOwner(
        ipProtocol: Int,
        sourceAddress: String,
        sourcePort: Int,
        destinationAddress: String,
        destinationPort: Int,
    ): Int = throw UnsupportedOperationException("findConnectionOwner is not supported")

    override fun includeAllNetworks(): Boolean = false

    override fun underNetworkExtension(): Boolean = false

    override fun clearDNSCache() {}

    override fun packageNameByUid(uid: Int): String = packageName

    override fun uidByPackageName(packageName: String): Int = Process.myUid()

    override fun getInterfaces(): NetworkInterfaceIterator = object : NetworkInterfaceIterator {
        override fun hasNext(): Boolean = false
        override fun next(): NetworkInterface = throw NoSuchElementException()
    }

    override fun systemCertificates(): StringIterator = object : StringIterator {
        override fun hasNext(): Boolean = false
        override fun len(): Int = 0
        override fun next(): String = throw NoSuchElementException()
    }

    override fun readWIFIState(): WIFIState? = null

    override fun localDNSTransport(): LocalDNSTransport? = null

    override fun startDefaultInterfaceMonitor(listener: InterfaceUpdateListener) {}

    override fun closeDefaultInterfaceMonitor(listener: InterfaceUpdateListener) {}

    override fun sendNotification(notification: Notification) {}

    companion object {
        private const val TAG = "libbox"
    }
}
