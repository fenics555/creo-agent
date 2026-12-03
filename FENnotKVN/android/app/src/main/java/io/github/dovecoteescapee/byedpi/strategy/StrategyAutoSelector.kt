package io.github.dovecoteescapee.byedpi.strategy

// fennotkvn

import android.content.Context
import android.content.SharedPreferences
import io.github.dovecoteescapee.byedpi.data.AppStatus
import io.github.dovecoteescapee.byedpi.data.Mode
import io.github.dovecoteescapee.byedpi.services.ServiceManager
import io.github.dovecoteescapee.byedpi.services.appStatus
import io.github.dovecoteescapee.byedpi.utility.getPreferences

object StrategyAutoSelector {
    private const val ACTIVE_STRATEGY_KEY = "active_strategy"
    private const val STOP_SETTLE_MS = 1500L
    private const val START_SETTLE_MS = 2000L

    fun select(context: Context): String? {
        val preferences = context.getPreferences()
        val strategies = StrategyRepository.load(context)
        if (strategies.isEmpty()) {
            return null
        }

        val saved = preferences.getString(ACTIVE_STRATEGY_KEY, null)
        if (saved != null) {
            val winner = strategies.find { it.id == saved }
            if (winner != null) {
                applyArgs(preferences, winner)
                return winner.id
            }
        }

        val (status, mode) = appStatus
        if (status != AppStatus.Running || mode != Mode.Proxy) {
            applyArgs(preferences, strategies.first())
            return null
        }

        for (strategy in strategies) {
            applyArgs(preferences, strategy)
            ServiceManager.stop(context)
            Thread.sleep(STOP_SETTLE_MS)
            ServiceManager.start(context, Mode.Proxy)
            Thread.sleep(START_SETTLE_MS)

            if (StrategyTester.probe(context)) {
                preferences.edit()
                    .putString(ACTIVE_STRATEGY_KEY, strategy.id)
                    .apply()
                return strategy.id
            }
        }

        applyArgs(preferences, strategies.first())
        return null
    }

    private fun applyArgs(preferences: SharedPreferences, strategy: Strategy) {
        preferences.edit()
            .putString("byedpi_cmd_args", strategy.args.joinToString(" "))
            .putBoolean("byedpi_enable_cmd_settings", true)
            .apply()
    }
}
