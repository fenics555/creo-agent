package io.github.dovecoteescapee.byedpi.strategy

// fennotkvn

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

object StrategyRepository {
    private const val ASSET_NAME = "strategies.json"

    fun load(context: Context): List<Strategy> =
        try {
            parse(
                context.assets.open(ASSET_NAME)
                    .bufferedReader()
                    .use { it.readText() }
            )
        } catch (e: Exception) {
            emptyList()
        }

    fun parse(text: String): List<Strategy> =
        try {
            val profiles = JSONObject(text).getJSONArray("profiles")
            (0 until profiles.length())
                .map { profiles.getJSONObject(it) }
                .filter { it.optString("engine", "").lowercase() == "ciadpi" }
                .map { profile ->
                    val argsArray = profile.optJSONArray("args") ?: JSONArray()
                    Strategy(
                        id = profile.getString("id"),
                        engine = profile.getString("engine"),
                        priority = profile.optInt("priority", 100),
                        args = (0 until argsArray.length()).map { argsArray.getString(it) },
                    )
                }
                .sortedBy { it.priority }
        } catch (e: Exception) {
            emptyList()
        }
}
