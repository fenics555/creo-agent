package io.github.dovecoteescapee.byedpi.core

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

// FEN_V2_ANDROID_XRAY_TEST_20261220 — Android XHTTP config generation (no AVD)
@RunWith(RobolectricTestRunner::class)
class XrayConfigTest {
    private val uuid = "123e4567-e89b-12d3-a456-426614174000"
    private val xhttp = "vless://$uuid@1.2.3.4:443/?type=xhttp&security=tls&sni=a.example&path=/x&host=a.example&fp=chrome"
    private val tcp = "vless://$uuid@1.2.3.4:443/?type=tcp&security=reality&sni=a.example&pbk=PUB&sid=ab"

    @Test
    fun detectsXrayTransport() {
        assertTrue(XrayConfig.isXrayLink(xhttp))
        assertFalse(XrayConfig.isXrayLink(tcp))
        assertEquals("xhttp", XrayConfig.transportOf(xhttp))
    }

    @Test
    fun buildsNativeXhttpConfig() {
        val cfg = XrayConfig.buildFromLink(xhttp)
        assertNotNull(cfg)
        val root = JSONObject(cfg!!)
        val inbound = root.getJSONArray("inbounds").getJSONObject(0)
        assertEquals(1081, inbound.getInt("port"))
        assertEquals("socks", inbound.getString("protocol"))
        val outbound = root.getJSONArray("outbounds").getJSONObject(0)
        assertEquals("vless", outbound.getString("protocol"))
        val vnext = outbound.getJSONObject("settings").getJSONArray("vnext").getJSONObject(0)
        assertEquals("1.2.3.4", vnext.getString("address"))
        assertEquals(443, vnext.getInt("port"))
        assertEquals(uuid, vnext.getJSONArray("users").getJSONObject(0).getString("id"))
        assertEquals("xhttp", outbound.getJSONObject("streamSettings").getString("network"))
        assertEquals("/x", outbound.getJSONObject("streamSettings").getJSONObject("xhttpSettings").getString("path"))
    }

    @Test
    fun rejectsNonXhttpLinks() {
        assertNull(XrayConfig.buildFromLink(tcp))
        assertNull(XrayConfig.buildFromLink("trojan://pw@1.2.3.4:443?sni=a"))
    }
}
