package elendor.vedicastrology

import android.content.Context
import java.util.Calendar

/** Local record of who is signed in and until when their paid plan is valid. */
object Entitlement {
    private const val PREFS = "entitlement"

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun email(ctx: Context): String? = prefs(ctx).getString("email", null)
    fun name(ctx: Context): String? = prefs(ctx).getString("name", null)
    fun expiresAt(ctx: Context): Long = prefs(ctx).getLong("expiresAt", 0L)
    fun years(ctx: Context): Int = prefs(ctx).getInt("years", 0)

    fun signIn(ctx: Context, email: String, name: String?) {
        prefs(ctx).edit().putString("email", email).putString("name", name).apply()
    }

    fun signOut(ctx: Context) {
        prefs(ctx).edit().clear().apply()
    }

    fun grant(ctx: Context, purchaseTimeMs: Long, years: Int) {
        val cal = Calendar.getInstance().apply { timeInMillis = purchaseTimeMs; add(Calendar.YEAR, years) }
        prefs(ctx).edit().putLong("expiresAt", cal.timeInMillis).putInt("years", years).apply()
    }

    fun revoke(ctx: Context) {
        prefs(ctx).edit().remove("expiresAt").remove("years").apply()
    }

    fun active(ctx: Context): Boolean =
        email(ctx) != null && expiresAt(ctx) > System.currentTimeMillis()
}
