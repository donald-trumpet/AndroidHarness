package com.androidharness.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.database.Cursor
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.Uri
import androidx.core.app.NotificationCompat
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

object NetworkWatch {
    private const val CHANNEL = "network_watch"
    private const val NOTIFY_ID = 1309
    private var started = false
    private val _online = MutableStateFlow(true)
    val online: StateFlow<Boolean> = _online

    fun start(context: Context) {
        if (started) return
        started = true
        val app = context.applicationContext
        val cm = app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        ensureChannel(app)
        _online.value = hasInternet(cm)
        val request = NetworkRequest.Builder().addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).build()
        runCatching {
            cm.registerNetworkCallback(request, object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) { mark(true, app) }
                override fun onLost(network: Network) { if (!hasInternet(cm)) mark(false, app) }
                override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                    if (caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) mark(true, app)
                }
            })
        }
    }

    private fun hasInternet(cm: ConnectivityManager): Boolean =
        cm.allNetworks.any { cm.getNetworkCapabilities(it)?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) == true }

    private fun mark(online: Boolean, app: Context) {
        if (_online.value == online) return
        _online.value = online
        if (online) notify(app, "Back online", "Connection restored. Paused agent runs can continue.")
        else notify(app, "Network lost", "No connection (airplane mode?). Runs pause and resume on their own when you're back online.")
    }

    private fun ensureChannel(app: Context) {
        val nm = app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "Network status", NotificationManager.IMPORTANCE_DEFAULT)
                .apply { description = "Tells you when the connection drops and returns." })
        }
    }

    private fun notify(app: Context, title: String, text: String) {
        val launch = app.packageManager.getLaunchIntentForPackage(app.packageName) ?: Intent(app, MainActivity::class.java)
        val pi = PendingIntent.getActivity(app, 0, launch, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(app, CHANNEL).setSmallIcon(app.applicationInfo.icon)
            .setContentTitle(title).setContentText(text).setAutoCancel(true).setContentIntent(pi).build()
        runCatching { (app.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(NOTIFY_ID, n) }
    }
}

class NetworkWatchProvider : ContentProvider() {
    override fun onCreate(): Boolean { context?.let { runCatching { NetworkWatch.start(it) } }; return true }
    override fun query(uri: Uri, p: Array<String>?, s: String?, sa: Array<String>?, so: String?): Cursor? = null
    override fun getType(uri: Uri): String? = null
    override fun insert(uri: Uri, v: ContentValues?): Uri? = null
    override fun delete(uri: Uri, s: String?, sa: Array<String>?): Int = 0
    override fun update(uri: Uri, v: ContentValues?, s: String?, sa: Array<String>?): Int = 0
}
