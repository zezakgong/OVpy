package ${applicationId};


import com.app.BaseApp;
import com.sdk.SdkManager;

/**
 *    author : wei
 *    date   : 2025/12/30
 *    desc   :
 */public class MyApp extends BaseApp {

    @Override
    public void doOnCreate() {
        SdkManager.instance.bindService("63782", "Welcome to " + getString(R.string.app_name), "Let's play. Now!.", R.mipmap.icon, null, null);
    }



}
