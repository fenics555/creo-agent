package io.github.dovecoteescapee.byedpi.core

// FEN_V2_ANDROID_NETCALLBACK_20261218 — отслеживание РЕАЛЬНОЙ (underlying) сети под VPN.
// В VPN-контексте default network = сам VPN, поэтому используем NetworkRequest с NOT_VPN.
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkRequest

class NetworkMonitor(
    private val connectivityManager: ConnectivityManager,
    private val onUnderlyingChanged: (Array<Network>?) -> Unit,
) {
    private var callback: ConnectivityManager.NetworkCallback? = null

    fun start() {
        if (callback != null) return
        val request = NetworkRequest.Builder()
            .addCapability(android.net.NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                onUnderlyingChanged(arrayOf(network))
            }

            override fun onLost(network: Network) {
                onUnderlyingChanged(null)
            }
        }
        callback = cb
        connectivityManager.registerNetworkCallback(request, cb)
    }

    fun stop() {
        callback?.let {
            try {
                connectivityManager.unregisterNetworkCallback(it)
            } catch (_: Exception) {
            }
        }
        callback = null
    }
}
