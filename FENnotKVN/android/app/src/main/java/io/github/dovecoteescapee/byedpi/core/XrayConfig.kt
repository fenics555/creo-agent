package io.github.dovecoteescapee.byedpi.core

// FEN_V2_ANDROID_XRAY_CONFIG_20261220 — native xray-core config for VLESS XHTTP / SplitHTTP / WS.
// Variant A canon: libbox owns TUN, libv2ray runs as local SOCKS5 on 127.0.0.1:1081 (tunFd = 0).
import org.json.JSONArray
import org.json.JSONObject

object XrayConfig {
    const val SOCKS_PORT = 1081
    private val XRAY_TRANSPORTS = setOf("xhttp", "splithttp", "ws", "grpc")

    fun transportOf(link: String): String {
        val params = query(link)
        val t = params["type"] ?: "tcp"
        return if (t == "splithttp") "xhttp" else t
    }

    fun isXrayLink(link: String): Boolean =
        link.startsWith("vless://") && XRAY_TRANSPORTS.contains(transportOf(link))

    fun buildFromLink(link: String): String? {
        if (!link.startsWith("vless://")) return null
        val body = link.substringAfter("://")
        val head = body.substringBefore("#")
        val beforeQuery = head.substringBefore("?")
        val at = beforeQuery.lastIndexOf('@')
        if (at < 0) return null
        val uuid = beforeQuery.substring(0, at)
        val hostport = beforeQuery.substring(at + 1)
        val idx = hostport.lastIndexOf(':')
        val host = if (idx >= 0) hostport.substring(0, idx) else hostport
        val port = if (idx >= 0) hostport.substring(idx + 1).toIntOrNull() ?: 443 else 443
        val p = query(link)
        val net = (p["type"] ?: "tcp").let { if (it == "splithttp") "xhttp" else it }
        if (!XRAY_TRANSPORTS.contains(net)) return null
        val sni = p["sni"] ?: host
        val path = p["path"] ?: "/"
        val hostHeader = p["host"] ?: sni
        val fp = p["fp"] ?: p["fingerprint"] ?: "chrome"

        val tls = JSONObject()
            .put("serverName", sni)
            .put("verifyPeerCertByName", sni)
            .put("fingerprint", fp)
        val stream = JSONObject()
            .put("network", net)
            .put("security", "tls")
            .put("tlsSettings", tls)
        when (net) {
            "xhttp" -> stream.put("xhttpSettings", JSONObject().put("path", path).put("host", hostHeader))
            "ws" -> stream.put("wsSettings", JSONObject().put("path", path)
                .put("headers", JSONObject().put("Host", hostHeader)))
            "grpc" -> stream.put("grpcSettings", JSONObject().put("serviceName", path.trimStart('/')))
        }
        val user = JSONObject().put("id", uuid).put("encryption", "none")
        val outbound = JSONObject()
            .put("tag", "proxy")
            .put("protocol", "vless")
            .put("settings", JSONObject().put("vnext", JSONArray().put(
                JSONObject().put("address", host).put("port", port).put("users", JSONArray().put(user))
            )))
            .put("streamSettings", stream)
        val direct = JSONObject().put("tag", "direct").put("protocol", "freedom")
        val rule = JSONObject()
            .put("type", "field")
            .put("ip", JSONArray().put("geoip:private"))
            .put("outboundTag", "direct")
        val inbound = JSONObject()
            .put("tag", "socks-in")
            .put("listen", "127.0.0.1")
            .put("port", SOCKS_PORT)
            .put("protocol", "socks")
            .put("settings", JSONObject().put("auth", "noauth").put("udp", true))
            .put("sniffing", JSONObject().put("enabled", true)
                .put("destOverride", JSONArray().put("http").put("tls").put("quic")))
        val root = JSONObject()
            .put("log", JSONObject().put("loglevel", "warning"))
            .put("dns", JSONObject()
                .put("servers", JSONArray().put("https+local://1.1.1.1/dns-query").put("localhost"))
                .put("queryStrategy", "UseIPv4"))
            .put("inbounds", JSONArray().put(inbound))
            .put("outbounds", JSONArray().put(outbound).put(direct))
            .put("routing", JSONObject()
                .put("domainStrategy", "IPIfNonMatch")
                .put("rules", JSONArray().put(rule)))
        return root.toString()
    }

    private fun query(link: String): Map<String, String> {
        val head = link.substringAfter("://").substringBefore("#")
        val q = head.substringAfter("?", "")
        val out = HashMap<String, String>()
        if (q.isEmpty()) return out
        for (kv in q.split("&")) {
            val k = kv.substringBefore("=")
            val v = kv.substringAfter("=", "")
            if (k.isNotEmpty()) out[k] = v
        }
        return out
    }
}
