package elendor.vedicastrology

import android.app.Activity
import android.content.Context
import com.android.billingclient.api.AcknowledgePurchaseParams
import com.android.billingclient.api.BillingClient
import com.android.billingclient.api.BillingClientStateListener
import com.android.billingclient.api.BillingFlowParams
import com.android.billingclient.api.BillingResult
import com.android.billingclient.api.ConsumeParams
import com.android.billingclient.api.PendingPurchasesParams
import com.android.billingclient.api.ProductDetails
import com.android.billingclient.api.Purchase
import com.android.billingclient.api.QueryProductDetailsParams
import com.android.billingclient.api.QueryPurchasesParams
import java.util.Calendar

/**
 * Google Play Billing wrapper. The two plans are one-time products (not subscriptions) whose
 * access window is purchase time + 2 or 3 years; an expired purchase is consumed so the plan can be bought again.
 */
class PlayBilling(private val ctx: Context, private val onChanged: (message: String?) -> Unit) {

    private val years = mapOf(BuildConfig.PRODUCT_2Y to 2, BuildConfig.PRODUCT_3Y to 3)
    private val details = mutableMapOf<Int, ProductDetails>()

    private val client: BillingClient = BillingClient.newBuilder(ctx)
        .setListener { result, purchases ->
            when (result.responseCode) {
                BillingClient.BillingResponseCode.OK -> process(purchases.orEmpty()) { onChanged(null) }
                BillingClient.BillingResponseCode.USER_CANCELED -> onChanged("Payment cancelled.")
                BillingClient.BillingResponseCode.ITEM_ALREADY_OWNED -> sync { onChanged(null) }
                else -> onChanged("Payment failed: ${result.debugMessage}")
            }
        }
        .enablePendingPurchases(PendingPurchasesParams.newBuilder().enableOneTimeProducts().build())
        .build()

    fun connect(onReady: () -> Unit, onError: (String) -> Unit) {
        if (client.isReady) { onReady(); return }
        client.startConnection(object : BillingClientStateListener {
            override fun onBillingSetupFinished(r: BillingResult) {
                if (r.responseCode == BillingClient.BillingResponseCode.OK) onReady()
                else onError("Google Play Billing is unavailable (${r.debugMessage}).")
            }
            override fun onBillingServiceDisconnected() {}
        })
    }

    fun loadPlans(done: (Map<Int, String>) -> Unit) {
        val products = years.keys.map {
            QueryProductDetailsParams.Product.newBuilder().setProductId(it).setProductType(BillingClient.ProductType.INAPP).build()
        }
        client.queryProductDetailsAsync(QueryProductDetailsParams.newBuilder().setProductList(products).build()) { r, list ->
            details.clear()
            if (r.responseCode == BillingClient.BillingResponseCode.OK) {
                list.forEach { pd -> years[pd.productId]?.let { details[it] = pd } }
            }
            done(details.mapValues { it.value.oneTimePurchaseOfferDetails?.formattedPrice.orEmpty() })
        }
    }

    fun buy(activity: Activity, plan: Int) {
        val pd = details[plan] ?: return onChanged("This plan is not available yet.")
        val params = BillingFlowParams.newBuilder()
            .setProductDetailsParamsList(listOf(BillingFlowParams.ProductDetailsParams.newBuilder().setProductDetails(pd).build()))
            .build()
        val r = client.launchBillingFlow(activity, params)
        if (r.responseCode != BillingClient.BillingResponseCode.OK) onChanged("Could not start payment: ${r.debugMessage}")
    }

    /** Re-reads the user's purchases from Play and updates the local entitlement. Offline keeps the local state. */
    fun sync(done: (active: Boolean) -> Unit) {
        client.queryPurchasesAsync(QueryPurchasesParams.newBuilder().setProductType(BillingClient.ProductType.INAPP).build()) { r, list ->
            if (r.responseCode == BillingClient.BillingResponseCode.OK) process(list, done)
            else done(Entitlement.active(ctx))
        }
    }

    private fun process(purchases: List<Purchase>, done: (Boolean) -> Unit) {
        val now = System.currentTimeMillis()
        var bestExpiry = 0L
        var bestYears = 0
        for (p in purchases) {
            if (p.purchaseState != Purchase.PurchaseState.PURCHASED) continue
            val y = p.products.firstNotNullOfOrNull { years[it] } ?: continue
            val expiry = Calendar.getInstance().apply { timeInMillis = p.purchaseTime; add(Calendar.YEAR, y) }.timeInMillis
            if (expiry <= now) {
                client.consumeAsync(ConsumeParams.newBuilder().setPurchaseToken(p.purchaseToken).build()) { _, _ -> }
                continue
            }
            if (!p.isAcknowledged) {
                client.acknowledgePurchase(AcknowledgePurchaseParams.newBuilder().setPurchaseToken(p.purchaseToken).build()) {}
            }
            if (expiry > bestExpiry) { bestExpiry = expiry; bestYears = y; Entitlement.grant(ctx, p.purchaseTime, y) }
        }
        if (bestExpiry == 0L) Entitlement.revoke(ctx)
        done(Entitlement.active(ctx))
    }

    fun end() = client.endConnection()
}
