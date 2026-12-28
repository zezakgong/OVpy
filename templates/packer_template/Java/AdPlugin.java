package ${applicationId};

import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.widget.Toast;

import com.sdk.SdkManager;

import org.apache.cordova.CallbackContext;
import org.apache.cordova.CordovaArgs;
import org.apache.cordova.CordovaPlugin;
import org.json.JSONException;


public class AdPlugin extends CordovaPlugin {
    private Handler mainHandler;
    
    public static final String TAG = "adPlugin";
    
    @Override
    public void pluginInitialize() {
        super.pluginInitialize();
        mainHandler = new Handler(Looper.getMainLooper());

    }
    
    @Override
    public boolean execute(String action, CordovaArgs args, CallbackContext callbackContext) throws JSONException {

        if ("showRewardAd".equals(action)) {
            showRewardAd(callbackContext);
            return true;
        } else if ("showInterstitialAd".equals(action)) {
            showInterstitialAd(callbackContext);
            return true;
        }else if ("log".equals(action)) {
            return true;
        }
        
        return false;
    }
    
    private void showRewardAd(final CallbackContext callbackContext) {
        mainHandler.post(new Runnable() {
            @Override
            public void run() {
                try {
//					callbackContext.success("success");
                    // 广告SDK
                    SdkManager.getImpl().showAd(GameActivity.activity, true,
                            () -> callbackContext.success("success"),
                            () -> {
                                Toast.makeText(GameActivity.activity, "No ads right now. Try later.", Toast.LENGTH_SHORT).show();
                                callbackContext.error("Failed to show reward");
                            },
                            null, null);
                } catch (Exception e) {
                    Log.d(TAG,  "fail", e);
                    callbackContext.error("Failed to show reward ad: " + e.getMessage());
                }
            }
        });
    }
    
    private void showInterstitialAd(final CallbackContext callbackContext) {

        mainHandler.post(new Runnable() {
            @Override
            public void run() {
                try {
                    // 广告SDK
                    callbackContext.success("success");
                } catch (Exception e) {
                    Log.d(TAG,  "fail", e);
                    callbackContext.error("Failed to show interstitial ad: " + e.getMessage());
                }
            }
        });
    }
}