package elendor.vedicastrology

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.GetCredentialResponse
import androidx.credentials.exceptions.GetCredentialException
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import java.text.DateFormat
import java.util.Date

/** Step 1: sign in with Google. Step 2: pay for a 2-year or 3-year plan. Then the app opens. */
class PaywallActivity : AppCompatActivity() {

    private lateinit var billing: PlayBilling
    private lateinit var status: TextView
    private lateinit var account: TextView
    private lateinit var btnSignIn: Button
    private lateinit var btnSignOut: Button
    private lateinit var btn2: Button
    private lateinit var btn3: Button
    private lateinit var btnRestore: Button
    private var prices = mapOf<Int, String>()
    private var billingReady = false

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun button(text: String, onClick: () -> Unit) = Button(this).apply {
        this.text = text
        isAllCaps = false
        textSize = 17f
        setOnClickListener { onClick() }
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) }
    }

    private fun label(text: String, sp: Float, bold: Boolean = false, color: Int = Color.parseColor("#1B1B1B")) = TextView(this).apply {
        this.text = text
        textSize = sp
        setTextColor(color)
        if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = Lang.t("Kundli Astrology")

        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(24), dp(20), dp(24))
            gravity = Gravity.CENTER_HORIZONTAL
        }
        col.addView(label("Kundli Astrology Premium", 26f, true, Color.parseColor("#5B2A86")))
        col.addView(label("Sign in and choose a plan to unlock detailed Vedic kundli reports, forecasts and PDF export.", 17f))
        account = label("", 16f)
        btnSignIn = button("Sign in with Google") { signIn() }
        btnSignOut = button("Sign out") { Entitlement.signOut(this); refreshUi() }
        btn2 = button("2 years") { billing.buy(this, 2) }
        btn3 = button("3 years") { billing.buy(this, 3) }
        btnRestore = button("Restore purchase") { restore() }
        status = label("", 15f, false, Color.parseColor("#8A1C1C"))
        listOf(account, btnSignIn, btnSignOut, label("Plans (one-time payment, no auto-renewal)", 18f, true), btn2, btn3, btnRestore, status)
            .forEach { col.addView(it) }
        col.addView(label("Access lasts from the day of purchase for the plan length. Payments are handled by Google Play.", 13f, false, Color.parseColor("#555555")))

        setContentView(ScrollView(this).apply { setBackgroundColor(Color.parseColor("#FFFDF8")); addView(col) })
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(android.R.id.content)) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            insets
        }

        billing = PlayBilling(applicationContext) { msg ->
            if (msg != null) status.text = msg
            checkAccess()
        }
        refreshUi()
        billing.connect(
            onReady = {
                billingReady = true
                billing.loadPlans { p -> prices = p; refreshUi() }
                restore()
            },
            onError = { status.text = it; refreshUi() }
        )
    }

    private fun restore() {
        if (!billingReady) return
        billing.sync { checkAccess() }
    }

    private fun checkAccess() {
        if (Entitlement.active(this)) {
            startActivity(Intent(this, MainActivity::class.java))
            finish()
        } else refreshUi()
    }

    private fun signIn() {
        status.text = ""
        val option = GetGoogleIdOption.Builder()
            .setFilterByAuthorizedAccounts(false)
            .setServerClientId(BuildConfig.GOOGLE_WEB_CLIENT_ID)
            .build()
        val request = GetCredentialRequest.Builder().addCredentialOption(option).build()
        CredentialManager.create(this).getCredentialAsync(
            this, request, null, ContextCompat.getMainExecutor(this),
            object : androidx.credentials.CredentialManagerCallback<GetCredentialResponse, GetCredentialException> {
                override fun onResult(result: GetCredentialResponse) {
                    val cred = result.credential
                    if (cred is CustomCredential && cred.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) {
                        val g = GoogleIdTokenCredential.createFrom(cred.data)
                        Entitlement.signIn(this@PaywallActivity, g.id, g.displayName)
                        restore()
                        refreshUi()
                    } else status.text = "Unsupported sign-in type."
                }

                override fun onError(e: GetCredentialException) {
                    status.text = "Sign-in failed: ${e.message ?: e.type}"
                }
            }
        )
    }

    private fun refreshUi() {
        val email = Entitlement.email(this)
        val signedIn = email != null
        account.text = if (signedIn) "Signed in as $email" else "You are not signed in."
        btnSignIn.visibility = if (signedIn) View.GONE else View.VISIBLE
        btnSignOut.visibility = if (signedIn) View.VISIBLE else View.GONE
        val exp = Entitlement.expiresAt(this)
        if (signedIn && exp in 1..System.currentTimeMillis()) {
            status.text = "Your plan expired on ${DateFormat.getDateInstance().format(Date(exp))}. Please renew."
        }
        fun plan(b: Button, years: Int) {
            val price = prices[years]
            b.text = if (price.isNullOrEmpty()) "$years years" else "$years years – $price"
            b.isEnabled = signedIn && billingReady && price != null
        }
        plan(btn2, 2)
        plan(btn3, 3)
        btnRestore.isEnabled = signedIn && billingReady
    }

    override fun onDestroy() {
        billing.end()
        super.onDestroy()
    }
}
