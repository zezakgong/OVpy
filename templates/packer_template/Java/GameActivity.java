package ${applicationId};

import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowManager;
import ${applicationId}.PrivacyHelper;
import com.sdk.SdkManager;

import org.apache.cordova.CordovaActivity;

/**
 * author : wei
 * date   : 2025/12/29
 * desc   :
 */
public class GameActivity extends CordovaActivity {

    public static Activity activity;

    @Override
    public void onCreate(Bundle savedInstanceState)
    {
        super.onCreate(savedInstanceState);
        activity = this;

        getWindow().setFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN, WindowManager.LayoutParams.FLAG_FULLSCREEN); //show the activity in full screen
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_TRANSLUCENT_STATUS);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_TRANSLUCENT_NAVIGATION);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            getWindow().getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        }

        //sdk初始化
        SdkManager.getImpl().enterLauncherActivity(this);
        SdkManager.instance.startService(GameActivity.this);

        // enable Cordova apps to be started in the background
        Bundle extras = getIntent().getExtras();
        if (extras != null && extras.getBoolean("cdvStartInBackground", false)) {
            moveTaskToBack(true);
        }

        // Set by <content src="index.html" /> in config.xml
//         loadUrl(launchUrl);

        //#IFDEFINE_FEATURE honor
        PrivacyHelper.ensureConsent(this, this::startGameAfterConsent);
        //#ELSEDEFINE_FEATURE
        startGameAfterConsent();
        //#ENDDEFINE_FEATURE
    }


        private void startGameAfterConsent() {
            // Set by <content src="index.html" /> in config.xml
            loadUrl(launchUrl);
    }



    @Override
    public void init() {
        super.init();
        if (this.appView != null && this.appView.getPluginManager() != null) {
            try {
                String adPluginClazzName = AdPlugin.class.getName();
                this.appView.getPluginManager().addService("AdPlugin", adPluginClazzName, false);

                String consolePluginClazzName = ConsolePlugin.class.getName();
                this.appView.getPluginManager().addService("ConsolePlugin", consolePluginClazzName, false);
            } catch (Exception e) {
            }
        }
    }


}




