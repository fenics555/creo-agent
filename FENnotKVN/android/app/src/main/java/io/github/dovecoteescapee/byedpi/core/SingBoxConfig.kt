package io.github.dovecoteescapee.byedpi.core

import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLDecoder

// LIBBOX_T01_ANDROID_20261207 — порт windows\warp_gen.build_singbox на Kotlin для встроенного sing-box (libbox).
// Маркеры перенесены: OUTBOUND_TYPE_GUARD_20261204, REMOTE_DOH_DNS_20261204,
// TUNNEL_ONLY_IP_BLOCKED_20261205, DNS_NOLEAK_20261207.
object SingBoxConfig {
    private val RU_DOMAIN_SUFFIXES = listOf(
        ".ru", ".рф", ".su", "yandex.ru", "vk.com", "gosuslugi.ru",
        "sberbank.ru", "tbank.ru", "ozon.ru", "wildberries.ru",
    )
    private val OUTBOUND_TYPES = setOf("wireguard", "vless", "trojan", "shadowsocks", "anytls", "hysteria2", "tuic")

    class Node {
        var kind: String = "wireguard"
        var host: String = ""
        var port: Int = 443
        var uuid: String = ""
        var password: String = ""
        var security: String = "tls"
        var sni: String = ""
        var pbk: String = ""
        var sid: String = ""
        var flow: String = ""
        var fingerprint: String = ""
        var privateKey: String = ""
        var peerPublicKey: String = ""
        var localAddress: List<String> = emptyList()
        var allowedIps: List<String> = listOf("0.0.0.0/0", "::/0")
        var obfs: String = ""
        var obfsPassword: String = ""
        var insecure: Boolean = false
        var upMbps: Int = 0
        var downMbps: Int = 0
        var congestion: String = "bbr"
    }

    // OUTBOUND_TYPE_GUARD_20261204 — защита от sing-box 'unknown outbound type:'
    private fun validateOutboundType(kind: String): String {
        if (kind !in OUTBOUND_TYPES) throw IllegalArgumentException("unknown outbound type: $kind")
        return kind
    }

    fun parse(nodeKey: String): Node {
        val url = nodeKey.trim()
        return when {
            url.startsWith("vless://") -> parseVless(url)
            url.startsWith("trojan://") -> parseTrojan(url)
            url.startsWith("anytls://") -> parseAnytls(url)
            url.startsWith("hysteria2://") || url.startsWith("hy2://") -> parseHy2(url)
            url.startsWith("tuic://") -> parseTuic(url)
            url.contains("PrivateKey", ignoreCase = true) ||
                url.contains("[Interface]", ignoreCase = true) -> parseWgConf(url)
            else -> throw IllegalArgumentException("link: vless:// or trojan:// or .conf expected")
        }
    }

    fun parseWgConf(text: String): Node {
        val node = Node().apply { kind = "wireguard" }
        var section = ""
        for (raw in text.split("\n")) {
            val line = raw.trim()
            if (line.isEmpty() || line.startsWith("#")) continue
            if (line.startsWith("[")) {
                section = line.trim('[', ']').lowercase()
                continue
            }
            val eq = line.indexOf('=')
            if (eq < 0) continue
            val key = line.substring(0, eq).trim().lowercase()
            val value = line.substring(eq + 1).trim()
            when {
                section == "interface" && key == "privatekey" -> node.privateKey = value
                section == "interface" && key == "address" ->
                    node.localAddress = value.split(",").map { it.trim() }.filter { it.isNotEmpty() }
                section == "peer" && key == "publickey" -> node.peerPublicKey = value
                section == "peer" && key == "endpoint" -> {
                    val idx = value.lastIndexOf(':')
                    if (idx >= 0) {
                        node.host = value.substring(0, idx)
                        node.port = value.substring(idx + 1).toIntOrNull() ?: 51820
                    } else {
                        node.host = value
                        node.port = 51820
                    }
                }
                section == "peer" && key == "allowedips" ->
                    node.allowedIps = value.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            }
        }
        if (node.privateKey.isEmpty() || node.peerPublicKey.isEmpty()) {
            throw IllegalArgumentException("conf: missing PrivateKey/PublicKey")
        }
        return node
    }

    private fun queryParams(head: String): Map<String, String> {
        val query = head.substringAfter("?", "")
        if (query.isEmpty()) return emptyMap()
        val params = HashMap<String, String>()
        for (part in query.split("&")) {
            val eq = part.indexOf('=')
            if (eq > 0) {
                val key = part.substring(0, eq)
                val value = URLDecoder.decode(part.substring(eq + 1), "UTF-8")
                params[key] = value
            }
        }
        return params
    }

    private fun parseVless(url: String): Node {
        val body = url.substringAfter("://")
        val head = body.substringBefore("#")
        val beforeQuery = head.substringBefore("?")
        var userinfo: String
        var hostport: String
        val at = beforeQuery.lastIndexOf('@')
        if (at >= 0) {
            userinfo = beforeQuery.substring(0, at)
            hostport = beforeQuery.substring(at + 1)
        } else {
            val colon = beforeQuery.indexOf(':')
            userinfo = if (colon >= 0) beforeQuery.substring(0, colon) else beforeQuery
            hostport = if (colon >= 0) beforeQuery.substring(colon + 1) else ""
        }
        val params = queryParams(head)
        val idx = hostport.lastIndexOf(':')
        val host = if (idx >= 0) hostport.substring(0, idx) else hostport
        val port = if (idx >= 0) hostport.substring(idx + 1).toIntOrNull() ?: 443 else 443
        if (userinfo.isEmpty() || host.isEmpty()) throw IllegalArgumentException("vless: missing uuid/host")
        return Node().apply {
            kind = "vless"
            this.uuid = userinfo
            this.host = host
            this.port = port
            security = params["security"] ?: "tls"
            sni = params["sni"] ?: ""
            pbk = params["pbk"] ?: ""
            sid = params["sid"] ?: ""
            flow = params["flow"] ?: ""
            fingerprint = params["fp"] ?: params["fingerprint"] ?: ""
        }
    }

    private fun parseTrojan(url: String): Node {
        val body = url.substringAfter("://")
        val head = body.substringBefore("#")
        val beforeQuery = head.substringBefore("?")
        val at = beforeQuery.indexOf('@')
        val password = if (at >= 0) beforeQuery.substring(0, at) else ""
        val hostport = if (at >= 0) beforeQuery.substring(at + 1) else ""
        val params = queryParams(head)
        val idx = hostport.lastIndexOf(':')
        val host = if (idx >= 0) hostport.substring(0, idx) else hostport
        val port = if (idx >= 0) hostport.substring(idx + 1).toIntOrNull() ?: 443 else 443
        if (password.isEmpty() || host.isEmpty()) throw IllegalArgumentException("trojan: missing password/host")
        return Node().apply {
            kind = "trojan"
            this.password = password
            this.host = host
            this.port = port
            security = params["security"] ?: "tls"
            sni = params["sni"] ?: ""
            fingerprint = params["fp"] ?: params["fingerprint"] ?: ""
        }
    }

    // FEN_V2_ANDROID_MULTIPROTO_20261218 — anytls / hysteria2 / tuic links
    private fun parseAnytls(url: String): Node {
        val body = url.substringAfter("://")
        val head = body.substringBefore("#")
        val beforeQuery = head.substringBefore("?")
        val at = beforeQuery.lastIndexOf('@')
        val password = if (at >= 0) beforeQuery.substring(0, at) else ""
        val hostport = if (at >= 0) beforeQuery.substring(at + 1) else beforeQuery
        val params = queryParams(head)
        val idx = hostport.lastIndexOf(':')
        val host = if (idx >= 0) hostport.substring(0, idx) else hostport
        val port = if (idx >= 0) hostport.substring(idx + 1).toIntOrNull() ?: 443 else 443
        if (password.isEmpty() || host.isEmpty()) throw IllegalArgumentException("anytls: missing password/host")
        return Node().apply {
            kind = "anytls"
            this.password = password
            this.host = host
            this.port = port
            sni = params["sni"] ?: ""
            fingerprint = params["fp"] ?: params["fingerprint"] ?: ""
        }
    }

    private fun parseHy2(url: String): Node {
        val body = url.substringAfter("://")
        val head = body.substringBefore("#")
        val beforeQuery = head.substringBefore("?")
        val at = beforeQuery.lastIndexOf('@')
        val auth = if (at >= 0) beforeQuery.substring(0, at) else ""
        val hostport = if (at >= 0) beforeQuery.substring(at + 1) else beforeQuery
        val params = queryParams(head)
        val idx = hostport.lastIndexOf(':')
        val host = if (idx >= 0) hostport.substring(0, idx) else hostport
        val port = if (idx >= 0) hostport.substring(idx + 1).toIntOrNull() ?: 443 else 443
        if (auth.isEmpty() || host.isEmpty()) throw IllegalArgumentException("hysteria2: missing auth/host")
        return Node().apply {
            kind = "hysteria2"
            this.password = auth
            this.host = host
            this.port = port
            sni = params["sni"] ?: ""
            insecure = (params["insecure"] ?: "") in setOf("1", "true")
            obfs = params["obfs"] ?: ""
            obfsPassword = params["obfs-password"] ?: params["obfs_password"] ?: ""
            upMbps = (params["upmbps"] ?: params["up_mbps"] ?: "0").toIntOrNull() ?: 0
            downMbps = (params["downmbps"] ?: params["down_mbps"] ?: "0").toIntOrNull() ?: 0
        }
    }

    private fun parseTuic(url: String): Node {
        val body = url.substringAfter("://")
        val head = body.substringBefore("#")
        val beforeQuery = head.substringBefore("?")
        val at = beforeQuery.lastIndexOf('@')
        val userinfo = if (at >= 0) beforeQuery.substring(0, at) else ""
        val hostport = if (at >= 0) beforeQuery.substring(at + 1) else beforeQuery
        val params = queryParams(head)
        val uuid = userinfo.substringBefore(":")
        val password = userinfo.substringAfter(":", "")
        val idx = hostport.lastIndexOf(':')
        val host = if (idx >= 0) hostport.substring(0, idx) else hostport
        val port = if (idx >= 0) hostport.substring(idx + 1).toIntOrNull() ?: 443 else 443
        if (uuid.isEmpty() || host.isEmpty()) throw IllegalArgumentException("tuic: missing uuid/host")
        return Node().apply {
            kind = "tuic"
            this.uuid = uuid
            this.password = password
            this.host = host
            this.port = port
            sni = params["sni"] ?: ""
            congestion = params["congestion_control"] ?: params["congestion"] ?: "bbr"
        }
    }

    private fun keyB64(key: String): String {
        val isHex = key.length == 64 && key.all { it in "0123456789abcdefABCDEF" }
        if (!isHex) return key
        val bytes = ByteArray(32) { key.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
        return Base64.encodeToString(bytes, Base64.NO_WRAP)
    }

    // REMOTE_DOH_DNS_20261204 - remote DoH через туннель; RU/local суффиксы -> local
    private fun buildDns(): JSONObject {
        val servers = JSONArray()
            .put(
                JSONObject()
                    .put("type", "https").put("tag", "remote")
                    .put("server", "1.1.1.1").put("detour", "warp")
            )
            .put(JSONObject().put("type", "local").put("tag", "local"))
        val rules = JSONArray().put(
            JSONObject().put("domain_suffix", JSONArray(RU_DOMAIN_SUFFIXES)).put("server", "local")
        )
        return JSONObject()
            .put("servers", servers)
            .put("rules", rules)
            .put("final", "remote")
            .put("strategy", "ipv4_only")
    }

    fun build(
        nodeKey: String,
        tunnelOnly: Boolean,
        bypassRu: Boolean,
        port: Int,
        t01Domains: List<String>,
        dnsRemote: Boolean,
    ): String {
        val node = parse(nodeKey)
        val kind = validateOutboundType(node.kind)

        // DNS_NOLEAK_20261207 — default_domain_resolver: remote (DoH через туннель) у T02; local у T01
        val route = JSONObject()
            .put("final", if (tunnelOnly) "direct" else "warp")
            .put("default_domain_resolver", JSONObject().put("server", if (dnsRemote) "remote" else "local"))
        val rules = JSONArray()
        if (tunnelOnly) {
            rules.put(JSONObject().put("domain_suffix", JSONArray(t01Domains)).put("outbound", "warp"))
        }
        if (bypassRu) {
            rules.put(JSONObject().put("action", "bypass").put("domain_suffix", JSONArray(RU_DOMAIN_SUFFIXES)))
            rules.put(JSONObject().put("action", "bypass").put("ip_is_private", true))
        }
        if (rules.length() > 0) route.put("rules", rules)

        val inbounds = JSONArray().put(
            JSONObject().put("type", "mixed").put("listen", "127.0.0.1").put("listen_port", port)
        )

        val root = JSONObject()
            .put("log", JSONObject().put("level", "warning"))
            .put("inbounds", inbounds)
            .put("dns", buildDns())
            .put("route", route)

        if (kind == "wireguard") {
            var address = node.localAddress
            if (address.isEmpty()) address = listOf("172.16.0.2/32", "fd02:db0c:20d0:719a:7aa8:1a40:c2a5:3093/128")
            val peer = JSONObject()
                .put("address", node.host)
                .put("port", node.port)
                .put("public_key", keyB64(node.peerPublicKey))
                .put("allowed_ips", JSONArray(node.allowedIps))
            val endpoint = JSONObject()
                .put("type", "wireguard")
                .put("tag", "warp")
                .put("mtu", 1280)
                .put("address", JSONArray(address))
                .put("private_key", keyB64(node.privateKey))
                .put("peers", JSONArray().put(peer))
            root.put("endpoints", JSONArray().put(endpoint))
            if (tunnelOnly) root.put("outbounds", JSONArray().put(JSONObject().put("type", "direct").put("tag", "direct")))
            return root.toString()
        }

        val tls = JSONObject()
            .put("enabled", true)
            .put("server_name", if (node.sni.isNotEmpty()) node.sni else node.host)
        if (node.fingerprint.isNotEmpty()) {
            tls.put("utls", JSONObject().put("enabled", true).put("fingerprint", node.fingerprint))
        }
        val outbound = JSONObject()
            .put("type", kind)
            .put("tag", "warp")
            .put("server", node.host)
            .put("server_port", node.port)
            .put("tls", tls)
        if (kind == "vless") {
            outbound.put("uuid", node.uuid)
            if (node.flow.isNotEmpty()) outbound.put("flow", node.flow)
            if (node.security == "reality") {
                tls.put(
                    "reality",
                    JSONObject().put("public_key", node.pbk).put("short_id", node.sid)
                )
            }
        } else if (kind == "trojan") {
            outbound.put("password", node.password)
        } else if (kind == "anytls") {
            outbound.put("password", node.password)
        } else if (kind == "hysteria2") {
            outbound.put("password", node.password)
            if (node.obfs.isNotEmpty()) {
                outbound.put("obfs", JSONObject().put("type", node.obfs).put("password", node.obfsPassword))
            }
            if (node.upMbps > 0) outbound.put("up_mbps", node.upMbps)
            if (node.downMbps > 0) outbound.put("down_mbps", node.downMbps)
            tls.put("alpn", JSONArray().put("h3"))
            tls.put("insecure", node.insecure)
        } else if (kind == "tuic") {
            outbound.put("uuid", node.uuid)
            outbound.put("password", node.password)
            outbound.put("congestion_control", node.congestion)
            tls.put("alpn", JSONArray().put("h3"))
        }
        val outs = JSONArray().put(outbound)
        if (tunnelOnly) outs.put(JSONObject().put("type", "direct").put("tag", "direct"))
        root.put("outbounds", outs)
        return root.toString()
    }
}
