package io.github.dovecoteescapee.byedpi.services

import android.app.Notification
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.IpPrefix
import android.os.Build
import android.os.ParcelFileDescriptor
import android.util.Log
import androidx.lifecycle.lifecycleScope
import io.github.dovecoteescapee.byedpi.R
import io.github.dovecoteescapee.byedpi.activities.MainActivity
import io.github.dovecoteescapee.byedpi.core.ByeDpiProxy
import io.github.dovecoteescapee.byedpi.core.ByeDpiProxyPreferences
import io.github.dovecoteescapee.byedpi.core.LibboxEngine
import io.github.dovecoteescapee.byedpi.core.NetworkMonitor
import io.github.dovecoteescapee.byedpi.core.SingBoxConfig
import io.github.dovecoteescapee.byedpi.core.TProxyService
import io.github.dovecoteescapee.byedpi.core.VpnTuning
import io.github.dovecoteescapee.byedpi.core.XrayBridgeEngine
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import io.github.dovecoteescapee.byedpi.data.*
import org.json.JSONObject
import io.github.dovecoteescapee.byedpi.utility.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.net.InetAddress

class ByeDpiVpnService : LifecycleVpnService() {
    private val byeDpiProxy = ByeDpiProxy()
    private var proxyJob: Job? = null
    private var tunFd: ParcelFileDescriptor? = null
    private val mutex = Mutex()
    private var stopping: Boolean = false
    private var starting: Boolean = false
    private var useSingBox: Boolean = false
    private var useXray: Boolean = false
    private var networkMonitor: NetworkMonitor? = null

    companion object {
        private val TAG: String = ByeDpiVpnService::class.java.simpleName
        private const val FOREGROUND_SERVICE_ID: Int = 1
        private const val NOTIFICATION_CHANNEL_ID: String = "ByeDPIVpn"

        private var status: ServiceStatus = ServiceStatus.Disconnected
    }

    override fun onCreate() {
        super.onCreate()
        registerNotificationChannel(
            this,
            NOTIFICATION_CHANNEL_ID,
            R.string.vpn_channel_name,
        )
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        // FEN_V2_FGS_20261218 — startForegroundService() contract: promote immediately on main,
        // before engine/TUN init, otherwise ForegroundServiceDidNotStartInTimeException.
        startForeground()
        return when (val action = intent?.action) {
            START_ACTION -> {
                lifecycleScope.launch { start() }
                START_STICKY
            }

            STOP_ACTION -> {
                lifecycleScope.launch { stop() }
                START_NOT_STICKY
            }

            else -> {
                Log.w(TAG, "Unknown action: $action")
                stopSelf()
                START_NOT_STICKY
            }
        }
    }

    override fun onRevoke() {
        Log.i(TAG, "VPN revoked")
        lifecycleScope.launch { stop() }
    }

    private suspend fun start() {
        Log.i(TAG, "Starting")

        if (status == ServiceStatus.Connected || starting) {
            Log.w(TAG, "VPN already connected/starting")
            return
        }
        starting = true

        try {
            mutex.withLock {
                startEngine()
                startTun2Socks()
            }
            updateStatus(ServiceStatus.Connected)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to start VPN", e)
            updateStatus(ServiceStatus.Failed)
            stop()
        } finally {
            starting = false
        }
    }

    private fun startForeground() {
        val notification: Notification = createNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                FOREGROUND_SERVICE_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE,
            )
        } else {
            startForeground(FOREGROUND_SERVICE_ID, notification)
        }
    }

    private suspend fun stop() {
        Log.i(TAG, "Stopping")

        mutex.withLock {
            stopping = true
            try {
                stopTun2Socks()
                if (useSingBox) {
                    LibboxEngine.stop()
                    useSingBox = false
                } else {
                    stopProxy()
                }
            } catch (e: Exception) {
                Log.e(TAG, "Failed to stop VPN", e)
            } finally {
                stopping = false
            }
        }

        updateStatus(ServiceStatus.Disconnected)
        // FEN_V2_FGS_20261218 — remove notification before stopSelf
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            stopForeground(STOP_FOREGROUND_REMOVE)
        } else {
            @Suppress("DEPRECATION")
            stopForeground(true)
        }
        stopSelf()
    }

    // LIBBOX_T01_ANDROID_20261207 — выбор движка: dpi (ciadpi) | t01 (неттуннель-онли) | t02 (полный туннель).
    private suspend fun startEngine() {
        when (getPreferences().getString("tunnel_profile", "dpi")) {
            "t01" -> startSingBox(tunnelOnly = true, keyPref = "node_key", dnsRemote = false)
            "t02" -> startSingBox(tunnelOnly = false, keyPref = "t02_key", dnsRemote = true)
            else -> startProxy()
        }
    }

    private suspend fun startSingBox(tunnelOnly: Boolean, keyPref: String, dnsRemote: Boolean) {
        val nodeKey = getPreferences().getString(keyPref, null)
        if (nodeKey.isNullOrBlank()) {
            throw IllegalStateException("no node key for $keyPref")
        }
        val port = getPreferences().getString("byedpi_proxy_port", null)?.toIntOrNull() ?: 1080
        val bypassRu = getPreferences().getBoolean("bypass_ru", true)
        val domains = if (tunnelOnly) loadT01Domains() else emptyList()
        val config = SingBoxConfig.build(nodeKey, tunnelOnly, bypassRu, port, domains, dnsRemote)
        withContext(Dispatchers.IO) {
            LibboxEngine.start(config, filesDir.absolutePath, cacheDir.absolutePath) { msg ->
                Log.i(TAG, msg)
            }
        }
        useSingBox = true
        Log.i(TAG, "sing-box started (tunnelOnly=$tunnelOnly)")
    }

    // TUNNEL_ONLY_IP_BLOCKED_20261205 — домены сервисов класса T01 из assets/probes_top.json
    private fun loadT01Domains(): List<String> {
        return try {
            val text = assets.open("probes_top.json").bufferedReader().use { it.readText() }
            val root = JSONObject(text)
            val out = mutableListOf<String>()
            for (cat in listOf("social", "messengers")) {
                val items = root.optJSONArray(cat) ?: continue
                for (i in 0 until items.length()) {
                    val svc = items.getJSONObject(i)
                    val modes = svc.optJSONArray("supported_modes") ?: continue
                    val onlyT01 = modes.length() == 1 && modes.getString(0) == "T01"
                    if (!onlyT01) continue
                    val domains = svc.optJSONArray("domains") ?: continue
                    for (j in 0 until domains.length()) {
                        val d = domains.getString(j)
                        if (d.isNotEmpty()) out.add(d)
                    }
                }
            }
            out
        } catch (e: Exception) {
            Log.e(TAG, "Failed to load T01 domains", e)
            emptyList()
        }
    }

    private suspend fun startProxy() {
        Log.i(TAG, "Starting proxy")

        if (proxyJob != null) {
            Log.w(TAG, "Proxy fields not null")
            throw IllegalStateException("Proxy fields not null")
        }

        val preferences = getByeDpiPreferences()

        proxyJob = lifecycleScope.launch(Dispatchers.IO) {
            val code = byeDpiProxy.startProxy(preferences)

            withContext(Dispatchers.Main) {
                if (code != 0) {
                    Log.e(TAG, "Proxy stopped with code $code")
                    updateStatus(ServiceStatus.Failed)
                } else {
                    if (!stopping) {
                        stop()
                        updateStatus(ServiceStatus.Disconnected)
                    }
                }
            }
        }

        Log.i(TAG, "Proxy started")
    }

    private suspend fun stopProxy() {
        Log.i(TAG, "Stopping proxy")

        if (status == ServiceStatus.Disconnected) {
            Log.w(TAG, "Proxy already disconnected")
            return
        }

        byeDpiProxy.stopProxy()
        proxyJob?.join() ?: throw IllegalStateException("ProxyJob field null")
        proxyJob = null

        Log.i(TAG, "Proxy stopped")
    }

    private fun startTun2Socks() {
        Log.i(TAG, "Starting tun2socks")

        if (tunFd != null) {
            throw IllegalStateException("VPN field not null")
        }

        val sharedPreferences = getPreferences()
        val port = sharedPreferences.getString("byedpi_proxy_port", null)?.toInt() ?: 1080
        val dns = sharedPreferences.getStringNotNull("dns_ip", "1.1.1.1")
        val ipv6 = sharedPreferences.getBoolean("ipv6_enable", false)
        val bypassRu = sharedPreferences.getBoolean("bypass_ru", true)

        val tun2socksConfig = """
        | misc:
        |   task-stack-size: 81920
        | socks5:
        |   mtu: 8500
        |   address: 127.0.0.1
        |   port: $port
        |   udp: udp
        """.trimMargin("| ")

        val configPath = try {
            File.createTempFile("config", "tmp", cacheDir).apply {
                writeText(tun2socksConfig)
            }
        } catch (e: Exception) {
            Log.e(TAG, "Failed to create config file", e)
            throw e
        }

        val fd = createBuilder(dns, ipv6, bypassRu).establish()
            ?: throw IllegalStateException("VPN connection failed")

        this.tunFd = fd

        // FEN_V2_ANDROID_XRAY_20261220 — if a VLESS XHTTP node is imported, libv2ray owns the TUN
        // (functional path); canonical Variant A (libbox TUN + libv2ray SOCKS) uses XrayBridgeEngine.startSocks.
        val xrayCfg = sharedPreferences.getString("xray_config", null)
        if (xrayCfg != null && sharedPreferences.getBoolean("xray_xhttp", false)) {
            useXray = true
            if (!XrayBridgeEngine.startTun(this, xrayCfg, fd.fd)) {
                throw IllegalStateException("Xray start failed")
            }
        } else {
            TProxyService.TProxyStartService(configPath.absolutePath, fd.fd)
        }
        startNetworkMonitor()

        Log.i(TAG, "Tun2Socks started")
    }

    private fun stopTun2Socks() {
        Log.i(TAG, "Stopping tun2socks")

        TProxyService.TProxyStopService()
        if (useXray) {
            XrayBridgeEngine.stop()
            useXray = false
        }
        stopNetworkMonitor()

        try {
            File(cacheDir, "config.tmp").delete()
        } catch (e: SecurityException) {
            Log.e(TAG, "Failed to delete config file", e)
        }

        tunFd?.close() ?: Log.w(TAG, "VPN not running")
        tunFd = null

        Log.i(TAG, "Tun2socks stopped")
    }

    private fun getByeDpiPreferences(): ByeDpiProxyPreferences =
        ByeDpiProxyPreferences.fromSharedPreferences(getPreferences())

    private fun updateStatus(newStatus: ServiceStatus) {
        Log.d(TAG, "VPN status changed from $status to $newStatus")

        status = newStatus

        setStatus(
            when (newStatus) {
                ServiceStatus.Connected -> AppStatus.Running

                ServiceStatus.Disconnected,
                ServiceStatus.Failed -> {
                    proxyJob = null
                    AppStatus.Halted
                }
            },
            Mode.VPN
        )

        val intent = Intent(
            when (newStatus) {
                ServiceStatus.Connected -> STARTED_BROADCAST
                ServiceStatus.Disconnected -> STOPPED_BROADCAST
                ServiceStatus.Failed -> FAILED_BROADCAST
            }
        )
        intent.putExtra(SENDER, Sender.VPN.ordinal)
        sendBroadcast(intent)
    }

    private fun createNotification(): Notification =
        createConnectionNotification(
            this,
            NOTIFICATION_CHANNEL_ID,
            R.string.notification_title,
            R.string.vpn_notification_content,
            ByeDpiVpnService::class.java,
        )

    private fun startNetworkMonitor() {
        // FEN_V2_ANDROID_NETCALLBACK_20261218 — Wi-Fi <-> LTE: обновляем underlying network
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) return
        if (networkMonitor != null) return
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        networkMonitor = NetworkMonitor(cm) { networks ->
            try {
                setUnderlyingNetworks(networks)
            } catch (e: Exception) {
                Log.w(TAG, "setUnderlyingNetworks failed", e)
            }
        }.also { it.start() }
    }

    private fun stopNetworkMonitor() {
        networkMonitor?.stop()
        networkMonitor = null
    }

    private fun createBuilder(dns: String, ipv6: Boolean, bypassRu: Boolean): Builder {
        Log.d(TAG, "DNS: $dns")
        val builder = Builder()
        builder.setSession("ByeDPI")
        // FEN_V2_ANDROID_MTU_20261218 — явный MTU для LTE/5G (избегаем PMTUD black-hole)
        builder.setMtu(VpnTuning.TUN_MTU)
        builder.setConfigureIntent(
            PendingIntent.getActivity(
                this,
                0,
                Intent(this, MainActivity::class.java),
                PendingIntent.FLAG_IMMUTABLE,
            )
        )

        builder.addAddress("10.10.10.10", 32)
            .addRoute("0.0.0.0", 0)

        if (bypassRu && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            builder
                .excludeRoute(IpPrefix(InetAddress.getByAddress(byteArrayOf(10, 0, 0, 0)), 8))
                .excludeRoute(IpPrefix(InetAddress.getByAddress(byteArrayOf(172.toByte(), 16, 0, 0)), 12))
                .excludeRoute(IpPrefix(InetAddress.getByAddress(byteArrayOf(192.toByte(), 168.toByte(), 0, 0)), 16))
        }

        if (ipv6) {
            builder.addAddress("fd00::1", 128)
                .addRoute("::", 0)
        }

        if (dns.isNotBlank()) {
            builder.addDnsServer(dns)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            builder.setMetered(false)
        }

        builder.addDisallowedApplication(applicationContext.packageName)

        return builder
    }
}
