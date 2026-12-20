package io.github.dovecoteescapee.byedpi.activities

import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.RelativeLayout
import android.widget.ScrollView
import io.github.dovecoteescapee.byedpi.R
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// FEN_V2_ANDROID_UI_TEST_20261220 — layout regressions (scroll, planet, buttons) without AVD
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], qualifiers = "w320dp-h480dp")
class MainLayoutRegressionTest {
    private fun dp(activity: android.app.Activity, value: Int): Int =
        (value * activity.resources.displayMetrics.density).toInt()

    @Test
    fun rootIsScrollViewAndPlanetIsFull() {
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        val content = activity.findViewById<ViewGroup>(android.R.id.content)
        val root = content.getChildAt(0)
        assertTrue("root must be ScrollView", root is ScrollView)
        assertTrue("fillViewport must be true", (root as ScrollView).isFillViewport)
        val inner = (root as ScrollView).getChildAt(0)
        assertTrue("inner must be RelativeLayout", inner is RelativeLayout)

        val planet = activity.findViewById<ImageView>(R.id.planet_image)
        assertEquals(ImageView.ScaleType.FIT_CENTER, planet.scaleType)
        assertEquals(dp(activity, 200), planet.layoutParams.height)

        assertNotNull(activity.findViewById<View>(R.id.line_diag_button))
        assertNotNull(activity.findViewById<View>(R.id.t02_import_button))
    }
}
