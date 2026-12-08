package io.github.dovecoteescapee.byedpi.core

import android.util.Log
import io.nekohasekai.libbox.BoxService
import io.nekohasekai.libbox.Libbox
import io.nekohasekai.libbox.SetupOptions

// LIBBOX_T01_ANDROID_20261207 — запуск встроенного sing-box (libbox) с mixed-инбаундом на 127.0.0.1:port.
// BoxService.start() блокирующий — крутится в отдельном потоке; остановка через close().
object LibboxEngine {
    private const val TAG = "LibboxEngine"
    private const val PACKAGE_NAME = "io.github.dovecoteescapee.byedpi"

    @Volatile private var setupDone = false
    @Volatile private var service: BoxService? = null

    fun isRunning(): Boolean = service != null

    @Synchronized
    fun start(configJson: String, basePath: String, tempPath: String, onLog: (String) -> Unit) {
        stop()
        ensureSetup(basePath, tempPath)
        Libbox.checkConfig(configJson)
        val svc = Libbox.newService(configJson, BoxPlatformInterface(PACKAGE_NAME))
        service = svc
        Thread({
            try {
                svc.start()
                onLog("libbox service exited")
            } catch (e: Throwable) {
                Log.e(TAG, "libbox service failed", e)
                onLog("libbox error: ${e.message}")
            }
        }, "libbox").start()
    }

    @Synchronized
    fun stop() {
        val svc = service ?: return
        service = null
        try {
            svc.close()
        } catch (e: Throwable) {
            Log.e(TAG, "close failed", e)
        }
    }

    private fun ensureSetup(basePath: String, tempPath: String) {
        if (setupDone) return
        Libbox.setup(SetupOptions().apply {
            this.basePath = basePath
            this.workingPath = basePath
            this.tempPath = tempPath
            this.isTVOS = false
            this.fixAndroidStack = true
        })
        Libbox.setMemoryLimit(true)
        setupDone = true
    }
}
