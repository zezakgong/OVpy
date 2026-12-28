package ${applicationId};

import android.util.Log;

import org.apache.cordova.CallbackContext;
import org.apache.cordova.CordovaPlugin;
import org.json.JSONArray;
import org.json.JSONException;

public class ConsolePlugin extends CordovaPlugin {
    private static final String TAG = "JS-Console";

    @Override
    public boolean execute(String action, JSONArray args, CallbackContext callbackContext) throws JSONException {
        if (action.equals("log")) {
            try {
                String level = args.getString(0);
                String message = args.getString(1);
                
                switch (level) {
                    case "log":
                        Log.d(TAG, message);
                        break;
                    case "error":
                        Log.e(TAG, message);
                        break;
                    case "warn":
                        Log.w(TAG, message);
                        break;
                    case "info":
                        Log.i(TAG, message);
                        break;
                    case "debug":
                        Log.d(TAG, message);
                        break;
                    default:
                        Log.d(TAG, message);
                        break;
                }
                
                callbackContext.success();
                return true;
            } catch (JSONException e) {
                Log.e(TAG, "Error parsing log arguments", e);
                callbackContext.error("Error parsing log arguments");
                return false;
            }
        }
        return false;
    }
}