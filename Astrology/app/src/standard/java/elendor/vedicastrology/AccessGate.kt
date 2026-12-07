package elendor.vedicastrology

import android.app.Activity

/** Standard edition: free, no login or payment. */
object AccessGate {
    fun enforce(activity: Activity): Boolean = true
    fun revalidate(activity: Activity) {}
}
