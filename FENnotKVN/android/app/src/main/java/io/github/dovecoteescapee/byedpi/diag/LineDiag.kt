package io.github.dovecoteescapee.byedpi.diag

// FEN_V2_ANDROID_LINE_DIAG_20261218 — Android port of windows\line_diag.py.
// Non-destructive, no root. Parallel probes with a hard overall timeout (UI never blocks).
import android.content.Context
import android.net.ConnectivityManager
import java.io.IOException
import java.net.ConnectException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.Socket
import java.net.SocketException
import java.net.SocketTimeoutException
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLException
import javax.net.ssl.SSLSocket
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

object LineDiag {
    private const val PROBE_MS = 900
    private const val TOTAL_MS = 3500L
    private const val CLOUDFLARE_IP = "104.16.133.229"
    private const val SNI_HOST = "www.google.com"
    private val DNS_QUERY = byteArrayOf(
        0xAB.toByte(), 0xCD.toByte(), 0x01, 0x00, 0x00, 0x01, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x03, 0x77, 0x77, 0x77, 0x06, 0x67, 0x6F, 0x6F,
        0x67, 0x6C, 0x65, 0x03, 0x63, 0x6F, 0x6D, 0x00, 0x00, 0x01, 0x00, 0x01,
    )

    enum class Dns { OK, FAIL, NO_NETWORK, UNKNOWN }
    enum class Tcp { OPEN, TIMEOUT, REFUSED, ERROR }
    enum class Tls { OK, DROP, RST, ERROR }
    enum class Udp { REPLY, TIMEOUT, UNREACHABLE, ERROR }

    data class Result(
        val dns: Dns,
        val tcp: Tcp,
        val tls: Tls,
        val udp53: Udp,
        val udp443: Udp,
        val ipv6: Boolean,
        val bestMode: String,
        // FEN_V2_LINEDIAG_VPN_20261221 — probes through an active VPN reflect the tunnel, not the line
        val vpnActive: Boolean = false,
    )

    fun bestMode(r: Result): String = when {
        r.dns == Dns.FAIL -> "T01"
        r.tcp == Tcp.TIMEOUT -> "T01"
        r.tls == Tls.DROP || r.tls == Tls.RST -> "M01"
        r.tls == Tls.OK -> "C02"
        else -> "C02"
    }

    fun profileFor(mode: String): String = if (mode == "T01" || mode == "T02") "t01" else "dpi"

    suspend fun run(context: Context): Result = withTimeoutOrNull(TOTAL_MS) {
        coroutineScope {
            val dns = async(Dispatchers.IO) { probeDns(context) }
            val tcp = async(Dispatchers.IO) { probeTcp() }
            val tls = async(Dispatchers.IO) { probeTls() }
            val udp53 = async(Dispatchers.IO) { probeUdp(53) }
            val udp443 = async(Dispatchers.IO) { probeUdp(443) }
            val v6 = async(Dispatchers.IO) { hasGlobalIpv6() }
            val vpn = async(Dispatchers.IO) { isVpnActive(context) }
            val base = Result(dns.await(), tcp.await(), tls.await(), udp53.await(), udp443.await(), v6.await(), "C02", vpn.await())
            base.copy(bestMode = bestMode(base))
        }
    } ?: Result(Dns.UNKNOWN, Tcp.TIMEOUT, Tls.DROP, Udp.TIMEOUT, Udp.TIMEOUT, false, "T01")

    private suspend fun probeDns(context: Context): Dns = withContext(Dispatchers.IO) {
        try {
            val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
            val network = cm.activeNetwork ?: return@withContext Dns.NO_NETWORK
            val addr = network.getByName(SNI_HOST)
            if (addr.hostAddress != null) Dns.OK else Dns.FAIL
        } catch (e: Exception) {
            Dns.FAIL
        }
    }

    private suspend fun probeTcp(): Tcp = withContext(Dispatchers.IO) {
        try {
            Socket().use { sock ->
                sock.soTimeout = PROBE_MS
                sock.connect(InetSocketAddress(CLOUDFLARE_IP, 443), PROBE_MS)
            }
            Tcp.OPEN
        } catch (e: SocketTimeoutException) {
            Tcp.TIMEOUT
        } catch (e: ConnectException) {
            if (e.message?.contains("ECONNREFUSED", true) == true) Tcp.REFUSED else Tcp.ERROR
        } catch (e: IOException) {
            Tcp.ERROR
        }
    }

    private suspend fun probeTls(): Tls = withContext(Dispatchers.IO) {
        try {
            val ctx = SSLContext.getInstance("TLS")
            ctx.init(null, null, null)
            val sock = ctx.socketFactory.createSocket() as SSLSocket
            sock.soTimeout = PROBE_MS
            sock.connect(InetSocketAddress(CLOUDFLARE_IP, 443), PROBE_MS)
            val params = sock.sslParameters
            params.serverNames = listOf(SNIHostName(SNI_HOST))
            sock.sslParameters = params
            sock.startHandshake()
            sock.close()
            Tls.OK
        } catch (e: SocketTimeoutException) {
            Tls.DROP
        } catch (e: SSLException) {
            val cause = e.cause
            if (cause is SocketException && cause.message?.contains("reset", true) == true) Tls.RST else Tls.ERROR
        } catch (e: SocketException) {
            Tls.RST
        } catch (e: Exception) {
            Tls.ERROR
        }
    }

    private suspend fun probeUdp(port: Int): Udp = withContext(Dispatchers.IO) {
        val sock = DatagramSocket()
        try {
            sock.soTimeout = PROBE_MS
            val payload = if (port == 53) DNS_QUERY else byteArrayOf(0xC0.toByte())
            val packet = DatagramPacket(payload, payload.size, InetAddress.getByName("1.1.1.1"), port)
            sock.send(packet)
            val reply = DatagramPacket(ByteArray(512), 512)
            sock.receive(reply)
            Udp.REPLY
        } catch (e: SocketTimeoutException) {
            Udp.TIMEOUT
        } catch (e: Exception) {
            if (e::class.simpleName == "PortUnreachableException") Udp.UNREACHABLE else Udp.ERROR
        } finally {
            sock.close()
        }
    }

    private suspend fun isVpnActive(context: Context): Boolean = withContext(Dispatchers.IO) {
        try {
            val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
            cm.allNetworks.any { n ->
                cm.getNetworkCapabilities(n)
                    ?.hasTransport(android.net.NetworkCapabilities.TRANSPORT_VPN) == true
            }
        } catch (e: Exception) {
            false
        }
    }

    private suspend fun hasGlobalIpv6(): Boolean = withContext(Dispatchers.IO) {        try {
            val ifaces = NetworkInterface.getNetworkInterfaces() ?: return@withContext false
            for (iface in ifaces) {
                if (!iface.isUp || iface.isLoopback) continue
                for (addr in iface.inetAddresses) {
                    if (addr is java.net.Inet6Address && !addr.isLinkLocalAddress && !addr.isSiteLocalAddress) {
                        return@withContext true
                    }
                }
            }
            false
        } catch (e: SocketException) {
            false
        }
    }
}
