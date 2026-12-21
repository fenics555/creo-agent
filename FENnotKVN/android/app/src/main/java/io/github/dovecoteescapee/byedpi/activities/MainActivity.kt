package io.github.dovecoteescapee.byedpi.activities

import android.Manifest
import android.animation.ObjectAnimator
import android.annotation.SuppressLint
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.VpnService
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.view.Menu
import android.view.MenuItem
import android.widget.EditText
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import io.github.dovecoteescapee.byedpi.R
import io.github.dovecoteescapee.byedpi.diag.LineDiag
import io.github.dovecoteescapee.byedpi.core.XrayConfig
import io.github.dovecoteescapee.byedpi.data.*
import io.github.dovecoteescapee.byedpi.fragments.MainSettingsFragment
import io.github.dovecoteescapee.byedpi.databinding.ActivityMainBinding
import io.github.dovecoteescapee.byedpi.services.ServiceManager
import io.github.dovecoteescapee.byedpi.services.appStatus
// fennotkvn
import io.github.dovecoteescapee.byedpi.strategy.StrategyAutoSelector
import io.github.dovecoteescapee.byedpi.strategy.StrategyRepository
import org.json.JSONArray
import org.json.JSONObject
import io.github.dovecoteescapee.byedpi.utility.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.io.IOException
import android.util.Base64

class MainActivity : AppCompatActivity() {
    private lateinit var binding: ActivityMainBinding

    companion object {
        private val TAG: String = MainActivity::class.java.simpleName

        private fun collectLogs(): String? =
            try {
                Runtime.getRuntime()
                    .exec("logcat *:D -d")
                    .inputStream.bufferedReader()
                    .use { it.readText() }
            } catch (e: Exception) {
                Log.e(TAG, "Failed to collect logs", e)
                null
            }
    }

    private var vpnPrepareInFlight = false

    private val vpnRegister =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
            vpnPrepareInFlight = false
            if (it.resultCode == RESULT_OK) {
                ServiceManager.start(this, Mode.VPN)
            } else {
                Toast.makeText(this, R.string.vpn_permission_denied, Toast.LENGTH_SHORT).show()
                updateStatus()
            }
        }

    private val logsRegister =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
            if (it.resultCode != RESULT_OK) {
                Log.w(TAG, "logs result not OK: ${it.resultCode}")
                return@registerForActivityResult
            }
            val targetUri = it.data?.data
            if (targetUri == null) {
                Log.e(TAG, "No data in logs result")
                return@registerForActivityResult
            }
            lifecycleScope.launch(Dispatchers.IO) {
                val logs = collectLogs()

                if (logs == null) {
                    Toast.makeText(
                        this@MainActivity,
                        R.string.logs_failed,
                        Toast.LENGTH_SHORT
                    ).show()
                } else {
                    val uri = targetUri
                    contentResolver.openOutputStream(uri)?.use {
                        try {
                            it.write(logs.toByteArray())
                        } catch (e: IOException) {
                            Log.e(TAG, "Failed to save logs", e)
                        }
                    } ?: run {
                        Log.e(TAG, "Failed to open output stream")
                    }
                }
            }
        }

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            Log.d(TAG, "Received intent: ${intent?.action}")

            if (intent == null) {
                Log.w(TAG, "Received null intent")
                return
            }

            val senderOrd = intent.getIntExtra(SENDER, -1)
            val sender = Sender.entries.getOrNull(senderOrd)
            if (sender == null) {
                Log.w(TAG, "Received intent with unknown sender: $senderOrd")
                return
            }

            when (val action = intent.action) {
                STARTED_BROADCAST,
                STOPPED_BROADCAST -> updateStatus()

                FAILED_BROADCAST -> {
                    Toast.makeText(
                        context,
                        getString(R.string.failed_to_start, sender.name),
                        Toast.LENGTH_SHORT,
                    ).show()
                    updateStatus()
                }

                else -> Log.w(TAG, "Unknown action: $action")
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        val intentFilter = IntentFilter().apply {
            addAction(STARTED_BROADCAST)
            addAction(STOPPED_BROADCAST)
            addAction(FAILED_BROADCAST)
        }

        @SuppressLint("UnspecifiedRegisterReceiverFlag")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(receiver, intentFilter, RECEIVER_EXPORTED)
        } else {
            registerReceiver(receiver, intentFilter)
        }

        binding.statusButton.setOnClickListener {
            val (status, _) = appStatus
            when (status) {
                AppStatus.Halted -> start()
                AppStatus.Running -> stop()
            }
        }

        // fennotkvn
        binding.strategyCheckButton.setOnClickListener { checkStrategies() }
        // FEN_V2_LINE_DIAG_20261218 — тест линии и автовыбор режима под сеть оператора
        binding.lineDiagButton.setOnClickListener { runLineDiag() }
        renderProbesHint()

        val preferences = getPreferences()
        // APP_DARK_20261207 — светлая подпись переключателя на тёмном фоне
        binding.bypassRuSwitch.setTextColor(android.graphics.Color.parseColor("#E2E8F0"))
        binding.bypassRuSwitch.isChecked = preferences.getBoolean("bypass_ru", true)
        binding.bypassRuSwitch.setOnCheckedChangeListener { _, checked ->
            getPreferences().edit().putBoolean("bypass_ru", checked).apply()
        }

        binding.nodeImportButton.setOnClickListener {
            promptImport("node_key", R.string.node_import_label)
        }
        binding.t02ImportButton.setOnClickListener {
            promptImport("t02_key", R.string.t02_import_label)
        }
        binding.exportButton.setOnClickListener { exportNodeLink() }

        // LIBBOX_T01_ANDROID_20261207 — выбор режима: DPI (ciadpi) | T01 | T02 (встроенный sing-box)
        binding.profileGroup.check(
            when (getPreferences().getString("tunnel_profile", "dpi")) {
                "t01" -> R.id.profile_t01
                "t02" -> R.id.profile_t02
                else -> R.id.profile_dpi
            }
        )
        binding.profileGroup.setOnCheckedChangeListener { _, checkedId ->
            val value = when (checkedId) {
                R.id.profile_t01 -> "t01"
                R.id.profile_t02 -> "t02"
                else -> "dpi"
            }
            getPreferences().edit().putString("tunnel_profile", value).apply()
            updateStatus()
        }

        runCatching {
            if (StrategyRepository.load(this).isNotEmpty() &&
                appStatus.first == AppStatus.Running && appStatus.second == Mode.Proxy
            ) {
                checkStrategies()
            }
        }.onFailure { Log.e(TAG, "strategy init failed", it) }

        runCatching {
            val theme = getPreferences().getString("app_theme", null)
            MainSettingsFragment.setTheme(theme ?: "system")
        }.onFailure {
            Log.e(TAG, "theme init failed, fallback to system", it)
            runCatching { MainSettingsFragment.setTheme("system") }
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(
                this,
                Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
    }

    override fun onResume() {
        super.onResume()
        updateStatus()
    }

    override fun onDestroy() {
        stopPulse()
        stopPlanetLoop()
        planetBmp?.recycle()
        planetBmp = null
        super.onDestroy()
        try {
            unregisterReceiver(receiver)
        } catch (e: Throwable) {
            Log.w(TAG, "unregisterReceiver failed", e)
        }
    }

    override fun onCreateOptionsMenu(menu: Menu?): Boolean {
        menuInflater.inflate(R.menu.menu_main, menu)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        val (status, _) = appStatus

        return when (item.itemId) {
            R.id.action_settings -> {
                if (status == AppStatus.Halted) {
                    val intent = Intent(this, SettingsActivity::class.java)
                    startActivity(intent)
                } else {
                    Toast.makeText(this, R.string.settings_unavailable, Toast.LENGTH_SHORT)
                        .show()
                }
                true
            }

            R.id.action_save_logs -> {
                val intent =
                    Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "text/plain"
                        putExtra(Intent.EXTRA_TITLE, "byedpi.log")
                    }

                logsRegister.launch(intent)
                true
            }

            else -> super.onOptionsItemSelected(item)
        }
    }

    // fennotkvn
    private fun checkStrategies() {
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                val winner = StrategyAutoSelector.select(this@MainActivity)
                val text = getString(
                    R.string.strategy_result,
                    winner ?: getString(R.string.strategy_none)
                )
                runOnUiThread {
                    binding.statusText.text = text
                    binding.strategyText.text = text
                    Toast.makeText(this@MainActivity, text, Toast.LENGTH_SHORT).show()
                    renderProbesHint()
                }
            } catch (e: Throwable) {
                Log.e(TAG, "checkStrategies failed", e)
            }
        }
    }

    private fun runLineDiag() {
        Toast.makeText(this, R.string.line_diag_running, Toast.LENGTH_SHORT).show()
        lifecycleScope.launch {
            val res = LineDiag.run(this@MainActivity)
            showLineDiag(res)
        }
    }

    private fun showLineDiag(res: LineDiag.Result) {
        val mode = res.bestMode
        val profile = LineDiag.profileFor(mode)
        val text = buildString {
            appendLine("DNS: ${res.dns}")
            appendLine("TCP:443: ${res.tcp}")
            appendLine("TLS-SNI: ${res.tls}")
            appendLine("UDP:53: ${res.udp53}")
            appendLine("UDP:443 (QUIC): ${res.udp443}")
            appendLine("IPv6: ${res.ipv6}")
            if (res.vpnActive) appendLine("VPN активен: замер идёт через туннель — отключите VPN для честной проверки")
            append("Рекомендация: $mode")
        }
        MaterialAlertDialogBuilder(this)
            .setTitle(R.string.line_diag_title)
            .setMessage(text)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                if (res.vpnActive) {
                    Toast.makeText(this, "Отключите VPN для автоподбора режима", Toast.LENGTH_SHORT).show()
                } else {
                    applyRecommendedMode(mode, profile)
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun applyRecommendedMode(mode: String, profile: String) {
        // FEN_V2_ANDROID_BESTMODE_20261218 — Android: только ciadpi (M0x/C0x) и T01/T02
        if (profile == "dpi") {
            val strategy = StrategyRepository.load(this).find { it.id == mode }
            if (strategy != null) {
                getPreferences().edit()
                    .putString("byedpi_cmd_args", strategy.args.joinToString(" "))
                    .putBoolean("byedpi_enable_cmd_settings", true)
                    .apply()
            }
        }
        getPreferences().edit().putString("tunnel_profile", profile).apply()
        val radio = when (profile) {
            "t01" -> R.id.profile_t01
            "t02" -> R.id.profile_t02
            else -> R.id.profile_dpi
        }
        binding.profileGroup.check(radio)
        Toast.makeText(this, "Режим: $mode", Toast.LENGTH_SHORT).show()
    }

    private fun promptImport(prefKey: String, titleRes: Int) {
        val input = EditText(this)
        MaterialAlertDialogBuilder(this)
            .setTitle(titleRes)
            .setView(input)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                val value = input.text.toString().trim()
                if (validateNodeInput(value)) {
                    val prefs = getPreferences()
                    prefs.edit().putString(prefKey, value).apply()
                    // FEN_V2_ANDROID_XRAY_20261220 — VLESS XHTTP/SplitHTTP/WS -> native libv2ray config
                    if (XrayConfig.isXrayLink(value)) {
                        val cfg = XrayConfig.buildFromLink(value)
                        if (cfg != null) {
                            prefs.edit().putString("xray_config", cfg).putBoolean("xray_xhttp", true).apply()
                        }
                    } else {
                        prefs.edit().putBoolean("xray_xhttp", false).remove("xray_config").apply()
                    }
                } else {
                    Toast.makeText(this, R.string.node_import_invalid, Toast.LENGTH_SHORT).show()
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun profileLabel(preferences: android.content.SharedPreferences): String =
        when (preferences.getString("tunnel_profile", "dpi")) {
            "t01" -> "T01"
            "t02" -> "T02"
            else -> "DPI"
        }

    private fun activeStrategyLabel(preferences: android.content.SharedPreferences): String =
        preferences.getString("active_strategy", null)
            ?: getString(R.string.strategy_none)

    private fun start() {
        // ANIM_STATES_20261205 — ACTIVE_STD: при старте планета «дышит» (Подключение), затем ACTIVE
        setPlanetState("BUSY")
        when (getPreferences().mode()) {
            Mode.VPN -> {
                if (vpnPrepareInFlight) return
                val intentPrepare = VpnService.prepare(this)
                if (intentPrepare != null) {
                    vpnPrepareInFlight = true
                    vpnRegister.launch(intentPrepare)
                } else {
                    ServiceManager.start(this, Mode.VPN)
                }
            }

            Mode.Proxy -> ServiceManager.start(this, Mode.Proxy)
        }
    }

    private fun stop() {
        ServiceManager.stop(this)
    }

    // fennotkvn
    private fun validateNodeInput(input: String): Boolean {
        if (input.isEmpty()) return false
        if (input.startsWith("vless://") || input.startsWith("trojan://") ||
            input.startsWith("anytls://") || input.startsWith("hysteria2://") ||
            input.startsWith("hy2://") || input.startsWith("tuic://")) return true
        return try {
            Base64.decode(input, Base64.DEFAULT).size == 32
        } catch (e: Exception) {
            false
        }
    }

    private fun renderProbesHint() {
        lifecycleScope.launch(Dispatchers.IO) {
            val hint = try {
                val root = JSONObject(
                    assets.open("probes_top.json")
                        .bufferedReader()
                        .use { it.readText() }
                )
                val strategy = getPreferences().getString("active_strategy", null)
                val sb = StringBuilder(
                    getString(
                        R.string.probes_card_title,
                        strategy ?: getString(R.string.strategy_none)
                    )
                )
                for ((group, label) in listOf(
                    "social" to getString(R.string.probes_group_social),
                    "messengers" to getString(R.string.probes_group_messengers),
                )) {
                    val items = root.optJSONArray(group) ?: continue
                    val names = (0 until items.length())
                        .map { items.getJSONObject(it) }
                        .filter { service ->
                            val modes = service.optJSONArray("supported_modes") ?: JSONArray()
                            strategy != null &&
                                (0 until modes.length()).any { modes.getString(it) == strategy }
                        }
                        .map { it.getString("name") }
                    if (names.isNotEmpty()) {
                        sb.append('\n').append(label).append(": ").append(names.joinToString(", "))
                    }
                }
                sb.append('\n').append(getString(R.string.probes_hint_tunnel))
                sb.toString()
            } catch (e: Exception) {
                Log.e(TAG, "Failed to read probes_top.json", e)
                null
            }
            if (hint != null) {
                runOnUiThread {
                    if (::binding.isInitialized) {
                        binding.probesText.text = hint
                    }
                }
            }
        }
    }

    private fun updateStatus() {
        if (!::binding.isInitialized) return
        try {
            updateStatusInternal()
        } catch (e: Throwable) {
            Log.e(TAG, "updateStatus failed", e)
        }
    }

    private fun updateStatusInternal() {
        val (status, mode) = appStatus

        Log.i(TAG, "Updating status: $status, $mode")

        binding.statusText.setTextColor(
            if (status == AppStatus.Running) 0xFF1B5E20.toInt() else 0xFFB71C1C.toInt()
        )

        val preferences = getPreferences()
        val proxyIp = preferences.getStringNotNull("byedpi_proxy_ip", "127.0.0.1")
        val proxyPort = preferences.getStringNotNull("byedpi_proxy_port", "1080")
        binding.proxyAddress.text = getString(R.string.proxy_address, proxyIp, proxyPort)

        val modeLabel = profileLabel(preferences)
        val strategyLabel = activeStrategyLabel(preferences)
        binding.strategyText.text = getString(R.string.strategy_result, strategyLabel)

        when (status) {
            AppStatus.Halted -> {
                binding.statusText.setText(R.string.status_stopped)
                when (preferences.mode()) {
                    Mode.VPN -> binding.statusButton.setText(R.string.vpn_connect)
                    Mode.Proxy -> binding.statusButton.setText(R.string.proxy_start)
                }
                binding.statusButton.isEnabled = true
                stopPulse()
                setPlanetState("IDLE")
            }

            AppStatus.Running -> {
                binding.statusText.text = getString(R.string.status_protecting, modeLabel)
                when (mode) {
                    Mode.VPN -> binding.statusButton.setText(R.string.vpn_disconnect)
                    Mode.Proxy -> binding.statusButton.setText(R.string.proxy_stop)
                }
                binding.statusButton.isEnabled = true
                startPulse()
                setPlanetState("ACTIVE")
            }
        }
    }

    private var pulse: ObjectAnimator? = null

    private fun startPulse() {
        if (pulse != null) return
        pulse = ObjectAnimator.ofFloat(binding.statusButton, "alpha", 1f, 0.45f).apply {
            duration = 900
            repeatMode = ObjectAnimator.REVERSE
            repeatCount = ObjectAnimator.INFINITE
            start()
        }
    }

    private fun stopPulse() {
        pulse?.cancel()
        pulse = null
        if (::binding.isInitialized) {
            binding.statusButton.alpha = 1f
        }
    }

    // PLANET_FRAMES_20261205 — АБСОЛЮТНО та же анимация, что в Windows-окне (fennotkvn_gui.py):
    // те же отрендеренные кадры (assets/planet/*.webp, size=240, n_frames=180), те же цвета и скорость.
    // IDLE — кадр 0 (статично); BUSY (Подключение) — fade-кадры каждые 90 мс; ACTIVE (Активно) — 180 кадров каждые 110 мс.
    private val planetHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private var planetFrame = 0
    private var planetState = ""
    private var planetRunnable: Runnable? = null
    private var planetBmp: android.graphics.Bitmap? = null

    private fun planetFrameBitmap(name: String): android.graphics.Bitmap? = try {
        assets.open("planet/$name").use { android.graphics.BitmapFactory.decodeStream(it) }
            ?.takeIf { it.width >= 32 && it.height >= 32 }
    } catch (e: Exception) {
        Log.e(TAG, "planet frame missing: $name", e)
        null
    }

    private fun showPlanetFrame(name: String) {
        val bmp = planetFrameBitmap(name) ?: return
        if (::binding.isInitialized) {
            binding.planetImage.setImageBitmap(bmp)
        }
        val old = planetBmp
        planetBmp = bmp
        old?.recycle()
    }

    private fun setPlanetState(state: String) {
        if (planetState == state) return
        planetState = state
        planetFrame = 0
        when (state) {
            "BUSY" -> {
                // FEN_V2_PLANET_20261218 — держим полную планету, пока не появится валидный fade-кадр
                showPlanetFrame("f000.webp")
                startPlanetLoop()
            }
            "ACTIVE" -> startPlanetLoop()
            else -> {
                stopPlanetLoop()
                showPlanetFrame("f000.webp")
            }
        }
    }

    private fun startPlanetLoop() {
        if (planetRunnable != null) return
        val r = object : Runnable {
            override fun run() {
                when (planetState) {
                    "BUSY" -> {
                        planetFrame = (planetFrame + 1) % 15
                        showPlanetFrame("fade%02d.webp".format(planetFrame))
                        planetHandler.postDelayed(this, 90)
                    }

                    "ACTIVE" -> {
                        planetFrame = (planetFrame + 1) % 180
                        showPlanetFrame("f%03d.webp".format(planetFrame))
                        planetHandler.postDelayed(this, 110)
                    }

                    else -> Unit
                }
            }
        }
        planetRunnable = r
        planetHandler.post(r)
    }

    private fun stopPlanetLoop() {
        planetRunnable?.let { planetHandler.removeCallbacks(it) }
        planetRunnable = null
    }

    private fun exportNodeLink() {
        // EXPORT_LINK_20261205 — экспорт ключа T01 во внешний клиент (буфер + Intent)
        val key = getPreferences().getString("node_key", null)
        if (key.isNullOrBlank()) {
            Toast.makeText(this, R.string.export_none, Toast.LENGTH_SHORT).show()
            return
        }
        val clip = getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
        clip.setPrimaryClip(android.content.ClipData.newPlainText("T01", key))
        Toast.makeText(this, R.string.export_copied, Toast.LENGTH_SHORT).show()
        try {
            val intent = Intent(Intent.ACTION_VIEW, android.net.Uri.parse(key)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            startActivity(Intent.createChooser(intent, getString(R.string.export_open_hint)))
        } catch (e: Exception) {
            Log.i(TAG, "export: no external client for link")
        }
    }
}