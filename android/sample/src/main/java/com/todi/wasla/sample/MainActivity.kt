package com.todi.wasla.sample

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.os.Bundle
import android.util.Log
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.todi.wasla.core.Wasla
import com.todi.wasla.core.WaslaListener
import com.todi.wasla.core.WaslaMessage
import com.todi.wasla.core.WaslaRegistration

class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var log: TextView
    private var registrationJson: String? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        buildUi()

        Wasla.setListener(object : WaslaListener {
            override fun onToken(registration: WaslaRegistration) = show(registration)
            override fun onMessage(message: WaslaMessage) = append("message: ${message.title} ${message.data}")
            override fun onOpened(message: WaslaMessage) = append("opened: ${message.data}")
        })
        Wasla.initialMessage(this)?.let { append("launched from: ${it.data}") }
        Wasla.requestPermission(this)

        append("provider: ${Wasla.detectProvider(this).wire}")
        Wasla.init(this) { registration, error ->
            when {
                error != null -> append("error: ${error.message}")
                registration == null -> status.text = "No push channel on this device (provider: none)"
                else -> show(registration)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        Wasla.handleNewIntent(intent)
    }

    private fun show(registration: WaslaRegistration) {
        registrationJson = registration.toJson()
        status.text = registrationJson
        Log.i(TAG, "registration: $registrationJson")
    }

    private fun append(line: String) {
        Log.i(TAG, line)
        log.append(line + "\n")
    }

    private fun buildUi() {
        val pad = (16 * resources.displayMetrics.density).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad * 3, pad, pad)
        }
        root.addView(TextView(this).apply {
            text = "Wasla · واصلة (native)"
            textSize = 22f
        })
        status = TextView(this).apply {
            text = "Getting token…"
            setTextIsSelectable(true)
            setPadding(0, pad, 0, pad)
        }
        root.addView(status)
        root.addView(Button(this).apply {
            text = "Copy registration"
            setOnClickListener {
                val json = registrationJson ?: return@setOnClickListener
                getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("wasla", json))
            }
        })
        log = TextView(this).apply { setPadding(0, pad, 0, 0) }
        root.addView(log)
        setContentView(ScrollView(this).apply { addView(root, MATCH_PARENT, MATCH_PARENT) })
    }

    private companion object {
        const val TAG = "WaslaSample"
    }
}
