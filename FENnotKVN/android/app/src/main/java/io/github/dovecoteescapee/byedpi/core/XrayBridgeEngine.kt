package io.github.dovecoteescapee.byedpi.core

// FEN_V2_ANDROID_XRAY_BRIDGE_20261220 — AndroidLibXrayLite (libv2ray.aar) wrapper.
// Canon Variant A: startSocks() runs libv2ray with tunFd = 0 on 127.0.0.1:1081,
// while libbox owns the VpnService TUN slot and routes XHTTP traffic to this SOCKS.
// startTun() is a fallback where libv2ray itself owns the TUN fd.
import android.content.Context
import android.util.Log
import libv2ray.CoreCallbackHandler
import libv2ray.CoreController
import libv2ray.Libv2ray

object XrayBridgeEngine {
    private const val TAG = "XrayBridgeEngine"

    private var controller: CoreController? = null
    private var running = false

    fun isRunning(): Boolean = running

    fun startSocks(context: Context, configJson: String): Boolean =
        start(context, configJson, 0)

    fun startTun(context: Context, configJson: String, tunFd: Int): Boolean =
        start(context, configJson, tunFd)

    private fun start(context: Context, configJson: String, tunFd: Int): Boolean {
        if (running) return true
        try {
            Libv2ray.initCoreEnv(context.filesDir.absolutePath, "")
            val handler = object : CoreCallbackHandler {
                override fun startup(): Long = 0L
                override fun shutdown(): Long = 0L
                override fun onEmitStatus(code: Long, message: String): Long {
                    Log.d(TAG, "xray status $code: $message")
                    return 0L
                }
            }
            val c = Libv2ray.newCoreController(handler)
            c.startLoop(configJson, tunFd)
            controller = c
            running = true
            Log.i(TAG, "xray started (tunFd=$tunFd)")
            return true
        } catch (e: Exception) {
            Log.e(TAG, "xray start failed", e)
            controller = null
            running = false
            return false
        }
    }

    fun stop() {
        if (!running) return
        try {
            controller?.stopLoop()
        } catch (e: Exception) {
            Log.w(TAG, "xray stop failed", e)
        }
        controller = null
        running = false
        Log.i(TAG, "xray stopped")
    }
}
