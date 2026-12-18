package com.androidharness.app.browser

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import org.json.JSONObject
import java.io.BufferedWriter
import java.io.File
import java.io.FileWriter
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.URL
import java.util.UUID
import java.util.concurrent.atomic.AtomicInteger

/**
 * FeatherLite: one browser subsystem for Harness.
 *
 * Design rules:
 *  - Max 3 live WebViews.
 *  - Closed tabs are destroyed immediately.
 *  - Agent headless browsing and manual tabs share the same pool.
 *  - No page HTML is retained after scraping; results go to JSONL on disk.
 */
class FeatherLiteBrowser(private val context: Context) {

    data class Tab(
        val id: String = UUID.randomUUID().toString(),
        var title: String = "New tab",
        var url: String = "about:blank",
        var isLoading: Boolean = false
    )

    private val _tabs = mutableStateListOf<Tab>()
    val tabs: List<Tab> get() = _tabs

    var activeTabId by mutableStateOf<String?>(null)
        private set

    private val webViews = mutableMapOf<String, WebView>()

    val activeWebView: WebView?
        get() = activeTabId?.let { webViews[it] }

    fun newTab(url: String = "about:blank"): Tab {
        require(_tabs.size < MAX_TABS) { "Close a tab first. Max $MAX_TABS live WebViews." }
        val tab = Tab(url = url)
        _tabs.add(tab)
        activeTabId = tab.id
        return tab
    }

    fun selectTab(id: String) {
        if (_tabs.any { it.id == id }) activeTabId = id
    }

    fun closeTab(id: String) {
        destroyWebView(id)
        _tabs.removeAll { it.id == id }
        if (activeTabId == id) activeTabId = _tabs.lastOrNull()?.id
    }

    private fun destroyWebView(id: String) {
        webViews.remove(id)?.let { wv ->
            (wv.parent as? android.view.ViewGroup)?.removeView(wv)
            wv.stopLoading()
            wv.loadUrl("about:blank")
            wv.clearHistory()
            wv.removeAllViews()
            wv.destroy()
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    fun webViewFor(tab: Tab): WebView {
        webViews[tab.id]?.let { return it }

        val wv = WebView(context).apply {
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = false
                allowFileAccess = false
                allowContentAccess = false
                mediaPlaybackRequiresUserGesture = true
                builtInZoomControls = true
                displayZoomControls = false
                loadWithOverviewMode = true
                useWideViewPort = true
                cacheMode = android.webkit.WebSettings.LOAD_DEFAULT
            }
            webViewClient = object : WebViewClient() {
                override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) {
                    tab.url = url ?: tab.url
                    tab.isLoading = true
                }

                override fun onPageFinished(view: WebView?, url: String?) {
                    tab.url = url ?: tab.url
                    tab.title = view?.title?.takeIf { it.isNotBlank() } ?: tab.url
                    tab.isLoading = false
                }

                override fun shouldOverrideUrlLoading(
                    view: WebView?,
                    request: WebResourceRequest?
                ): Boolean = false // keep navigation inside this tab
            }
            loadUrl(tab.url)
        }
        webViews[tab.id] = wv
        return wv
    }

    fun destroyAll() {
        webViews.keys.toList().forEach { destroyWebView(it) }
        webViews.clear()
        _tabs.clear()
        activeTabId = null
    }

    companion object {
        const val MAX_TABS = 3
    }
}

@Composable
fun FeatherBrowserSheet(
    browser: FeatherLiteBrowser,
    modifier: Modifier = Modifier,
    onClose: () -> Unit
) {
    LaunchedEffect(Unit) {
        if (browser.tabs.isEmpty()) browser.newTab("https://www.google.com")
    }

    Column(modifier.fillMaxSize()) {
        Row(
            Modifier
                .fillMaxWidth()
                .background(MaterialTheme.colorScheme.surfaceVariant)
                .padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                Modifier
                    .weight(1f)
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                browser.tabs.forEach { tab ->
                    val selected = tab.id == browser.activeTabId
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = if (selected) MaterialTheme.colorScheme.primaryContainer
                        else MaterialTheme.colorScheme.surface,
                        modifier = Modifier
                            .widthIn(max = 180.dp)
                            .clickable { browser.selectTab(tab.id) }
                    ) {
                        Row(
                            Modifier.padding(horizontal = 8.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = if (tab.isLoading) "â¦ ${tab.title}" else tab.title,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                style = MaterialTheme.typography.labelMedium,
                                modifier = Modifier.weight(1f, fill = false)
                            )
                            Spacer(Modifier.width(6.dp))
                            Text(
                                "Ã",
                                modifier = Modifier.clickable { browser.closeTab(tab.id) },
                                style = MaterialTheme.typography.titleMedium
                            )
                        }
                    }
                }
            }

            TextButton(
                onClick = { if (browser.tabs.size < FeatherLiteBrowser.MAX_TABS) browser.newTab() }
            ) { Text("+") }

            TextButton(onClick = onClose) { Text("Close") }
        }

        val active = browser.tabs.firstOrNull { it.id == browser.activeTabId }
        if (active == null) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text("No tab open")
            }
        } else {
            AndroidView(
                modifier = Modifier.fillMaxSize(),
                factory = { browser.webViewFor(active) },
                update = { wv ->
                    if (wv.url != active.url && active.url != "about:blank") {
                        wv.loadUrl(active.url)
                    }
                }
            )
        }
    }
}

/**
 * Scrape many URLs without keeping page bodies in memory.
 *
 * - 4 concurrent requests by default.
 * - 250 ms delay between request starts.
 * - Each response is capped at 512 KB.
 * - Only title + a short text snippet is written to JSONL.
 * - The full HTML is never stored in a list.
 * - Optional proxy rotation: pass ProxySpec list (or loadProxies(file)) and
 *   each request takes the next entry round-robin, so egress IP is the proxy.
 *   The app cannot fabricate an IP; only the proxy/VPN endpoint changes it.
 */
object BatchScraper {

    data class Item(
        val url: String,
        val status: Int,
        val title: String?,
        val snippet: String?,
        val error: String? = null
    )

    suspend fun scrapeToJsonl(
        urls: List<String>,
        outFile: File,
        concurrency: Int = 4,
        delayMs: Long = 250L,
        maxBytes: Int = 512 * 1024,
        snippetChars: Int = 2_000,
        proxies: List<ProxySpec> = emptyList()
    ): Int = coroutineScope {
        val gate = Semaphore(concurrency)
        val done = AtomicInteger(0)
        val writer = BufferedWriter(FileWriter(outFile, false))
        val rotator = ProxyRotator(proxies)

        try {
            urls.map { url ->
                async(Dispatchers.IO) {
                    gate.withPermit {
                        if (delayMs > 0) delay(delayMs)
                        val item = fetchOne(url, maxBytes, snippetChars, rotator.next())
                        synchronized(writer) {
                            writer.write(JSONObject().apply {
                                put("url", item.url)
                                put("status", item.status)
                                put("title", item.title ?: JSONObject.NULL)
                                put("snippet", item.snippet ?: JSONObject.NULL)
                                put("error", item.error ?: JSONObject.NULL)
                            }.toString())
                            writer.newLine()
                            writer.flush()
                        }
                        done.incrementAndGet()
                    }
                }
            }.awaitAll()
        } finally {
            writer.close()
        }
        done.get()
    }


    /** One egress proxy. An app cannot invent an IP: a proxy or VPN is what changes it. */
    data class ProxySpec(
        val host: String,
        val port: Int,
        val user: String? = null,
        val pass: String? = null,
        val socks: Boolean = false,
    ) {
        fun toProxy(): Proxy =
            Proxy(if (socks) Proxy.Type.SOCKS else Proxy.Type.HTTP,
                InetSocketAddress.createUnresolved(host, port))

        override fun toString(): String {
            val creds = if (user != null) user + ":" + (pass ?: "") + "@" else ""
            return (if (socks) "socks5://" else "http://") + creds + host + ":" + port
        }
    }

    /** Round-robin over the supplied proxies; an empty list means a direct connection. */
    private class ProxyRotator(private val proxies: List<ProxySpec>) {
        private val next = java.util.concurrent.atomic.AtomicInteger(0)
        fun next(): ProxySpec? {
            if (proxies.isEmpty()) return null
            return proxies[next.getAndIncrement() % proxies.size]
        }
    }

    /** Parses one proxy per line: host:port | http://u:p@host:port | socks5://host:port */
    fun parseProxies(text: String): List<ProxySpec> {
        val out = ArrayList<ProxySpec>()
        for (rawLine in text.lineSequence()) {
            val line = rawLine.trim()
            if (line.isEmpty() || line.startsWith("#")) continue
            val socks = line.startsWith("socks5://") || line.startsWith("socks://")
            val http = line.startsWith("http://") || line.startsWith("https://")
            val raw = if (socks || http) line.substringAfter("://") else line
            val at = raw.lastIndexOf('@')
            val creds = if (at >= 0) raw.substring(0, at) else null
            val hostPort = if (at >= 0) raw.substring(at + 1) else raw
            val pair = hostPort.lastIndexOf(':')
            if (pair <= 0 || pair == hostPort.length - 1) continue
            val port = hostPort.substring(pair + 1).toIntOrNull() ?: continue
            val user = creds?.substringBefore(':')
            val pass = creds?.substringAfter(':', "") ?: ""
            out.add(ProxySpec(hostPort, port, user, pass, socks))
        }
        return out.distinctBy { it.toString() }
    }

    /** Read proxies.txt from app storage (one proxy per line). */
    fun loadProxies(file: File): List<ProxySpec> =
        if (file.exists()) parseProxies(file.readText()) else emptyList()

    private fun fetchOne(
        url: String,
        maxBytes: Int,
        snippetChars: Int,
        proxy: ProxySpec? = null
    ): Item {
        var conn: HttpURLConnection? = null
        return try {
            conn = if (proxy != null) {
                (URL(url).openConnection(proxy.toProxy()) as HttpURLConnection)
            } else {
                (URL(url).openConnection() as HttpURLConnection)
            }.apply {
                connectTimeout = 15_000
                readTimeout = 20_000
                instanceFollowRedirects = true
                requestMethod = "GET"
                setRequestProperty(
                    "User-Agent",
                    "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 " +
                        "(KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
                )
                setRequestProperty("Accept", "text/html,application/xhtml+xml")
            }

            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val body = stream?.bufferedReader()?.use { reader ->
                val buffer = CharArray(8 * 1024)
                val sb = StringBuilder()
                var total = 0
                while (total < maxBytes) {
                    val n = reader.read(buffer)
                    if (n <= 0) break
                    sb.append(buffer, 0, n)
                    total += n
                }
                sb.toString()
            } ?: ""

            val title = Regex(
                "<title[^>]*>(.*?)</title>",
                kotlin.text.RegexOption.IGNORE_CASE or kotlin.text.RegexOption.DOT_MATCHES_ALL
            ).find(body)?.groupValues?.getOrNull(1)
                ?.replace(Regex("\\s+"), " ")
                ?.trim()

            val text = body
                .replace(Regex("(?is)<script.*?</script>"), " ")
                .replace(Regex("(?is)<style.*?</style>"), " ")
                .replace(Regex("(?s)<[^>]+>"), " ")
                .replace(Regex("&nbsp;"), " ")
                .replace(Regex("&amp;"), "&")
                .replace(Regex("\\s+"), " ")
                .trim()
                .take(snippetChars)

            Item(url, code, title, text.ifBlank { null })
        } catch (e: Exception) {
            Item(url, -1, null, null, e.message)
        } finally {
            conn?.disconnect()
        }
    }

    /** Simple politeness check: only http/https, no localhost or private ranges by default. */
    fun isSafePublicUrl(raw: String): Boolean = try {
        val u = URL(raw)
        val host = u.host.lowercase()
        u.protocol in listOf("http", "https") &&
            host != "localhost" &&
            !host.startsWith("127.") &&
            !host.startsWith("10.") &&
            !host.startsWith("192.168.") &&
            !Regex("^172\\.(1[6-9]|2\\d|3[01])\\.").containsMatchIn(host)
    } catch (_: Exception) {
        false
    }
}
