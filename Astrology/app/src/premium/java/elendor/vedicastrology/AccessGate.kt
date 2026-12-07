package elendor.vedicastrology

import android.app.Activity
import android.content.Intent

/** Premium edition: only a signed-in user with an unexpired paid plan gets past this gate. */
object AccessGate {
    private var revalidated = false

    fun enforce(activity: Activity): Boolean {
        if (Entitlement.active(activity)) return true
        toPaywall(activity)
        return false
    }

    /** Once per process, re-checks Play so a refunded or expired purchase stops working. */
    fun revalidate(activity: Activity) {
        if (revalidated) return
        revalidated = true
        val billing = PlayBilling(activity.applicationContext) {}
        billing.connect(
            onReady = {
                billing.sync { active ->
                    billing.end()
                    if (!active && !activity.isFinishing) toPaywall(activity)
                }
            },
            onError = { }
        )
    }

    private fun toPaywall(activity: Activity) {
        activity.startActivity(Intent(activity, PaywallActivity::class.java))
        activity.finish()
    }
}
