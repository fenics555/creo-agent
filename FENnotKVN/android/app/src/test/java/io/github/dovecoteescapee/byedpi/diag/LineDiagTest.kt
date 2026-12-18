package io.github.dovecoteescapee.byedpi.diag

import io.github.dovecoteescapee.byedpi.core.VpnTuning
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

// FEN_V2_ANDROID_LINE_DIAG_TEST_20261218 — JVM-тесты без AVD (bestMode/profileFor/MTU)
class LineDiagTest {
    private fun r(
        dns: LineDiag.Dns = LineDiag.Dns.OK,
        tcp: LineDiag.Tcp = LineDiag.Tcp.OPEN,
        tls: LineDiag.Tls = LineDiag.Tls.OK,
        udp53: LineDiag.Udp = LineDiag.Udp.REPLY,
        udp443: LineDiag.Udp = LineDiag.Udp.TIMEOUT,
        ipv6: Boolean = false,
    ) = LineDiag.Result(dns, tcp, tls, udp53, udp443, ipv6, "C02")

    @Test
    fun dnsFailRecommendsTunnel() {
        assertEquals("T01", LineDiag.bestMode(r(dns = LineDiag.Dns.FAIL)))
    }

    @Test
    fun tcpTimeoutRecommendsTunnel() {
        assertEquals("T01", LineDiag.bestMode(r(tcp = LineDiag.Tcp.TIMEOUT)))
    }

    @Test
    fun tlsDropRecommendsLocalDpi() {
        assertEquals("M01", LineDiag.bestMode(r(tls = LineDiag.Tls.DROP)))
    }

    @Test
    fun tlsRstRecommendsLocalDpi() {
        assertEquals("M01", LineDiag.bestMode(r(tls = LineDiag.Tls.RST)))
    }

    @Test
    fun tlsOkRecommendsStableDpiProfile() {
        assertEquals("C02", LineDiag.bestMode(r(tls = LineDiag.Tls.OK)))
    }

    @Test
    fun profileMappingMatchesAndroidCapabilities() {
        assertEquals("t01", LineDiag.profileFor("T01"))
        assertEquals("t01", LineDiag.profileFor("T02"))
        assertEquals("dpi", LineDiag.profileFor("M01"))
        assertEquals("dpi", LineDiag.profileFor("C02"))
    }

    @Test
    fun tunMtuIsMobileSafe() {
        assertEquals(1400, VpnTuning.TUN_MTU)
        assertEquals(1280, VpnTuning.FALLBACK_MTU)
        assertTrue(VpnTuning.TUN_MTU < 1500)
    }
}
