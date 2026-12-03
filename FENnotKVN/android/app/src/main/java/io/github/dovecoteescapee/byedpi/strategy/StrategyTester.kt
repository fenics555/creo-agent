package io.github.dovecoteescapee.byedpi.strategy

// fennotkvn

import android.content.Context
import io.github.dovecoteescapee.byedpi.data.Mode
import io.github.dovecoteescapee.byedpi.utility.getPreferences
import io.github.dovecoteescapee.byedpi.utility.getStringNotNull
import io.github.dovecoteescapee.byedpi.utility.mode
import java.io.IOException
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.URL

object StrategyTester {
    private const val PROBE_URL = "https://i.ytimg.com"
    private const val TIMEOUT_MS = 5000

    fun probe(context: Context): Boolean = probeInternal(context, PROBE_URL)

    internal fun probeInternal(context: Context, url: String): Boolean {
        val preferences = context.getPreferences()
        val proxy = when (preferences.mode()) {
            Mode.Proxy -> {
                val ip = preferences.getStringNotNull("byedpi_proxy_ip", "127.0.0.1")
                val port = preferences.getStringNotNull("byedpi_proxy_port", "1080")
                    .toIntOrNull() ?: 1080
                Proxy(Proxy.Type.HTTP, InetSocketAddress(ip, port))
            }

            Mode.VPN -> Proxy.NO_PROXY
        }

        return try {
            val connection = URL(url).openConnection(proxy) as HttpURLConnection
            connection.connectTimeout = TIMEOUT_MS
            connection.readTimeout = TIMEOUT_MS
            connection.requestMethod = "GET"
            val code = connection.responseCode
            connection.disconnect()
            code > 0
        } catch (e: IOException) {
            false
        } catch (e: Exception) {
            false
        }
    }
}
