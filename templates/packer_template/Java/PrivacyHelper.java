package ${applicationId};

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Outline;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.TextPaint;
import android.text.TextUtils;
import android.text.method.LinkMovementMethod;
import android.text.style.ClickableSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.appcompat.content.res.AppCompatResources;
import androidx.appcompat.widget.AppCompatTextView;
import androidx.browser.customtabs.CustomTabsIntent;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.widget.TextViewCompat;

/**
 * First-launch privacy notice. Ad SDK init is independent of this consent.
 */
public final class PrivacyHelper {

    public static final String PRIVACY_URL = "";

    private static final String PREFS_SUFFIX = "_privacy";
    private static final String KEY_CONSENTED = "privacy_consented";

    private static final String DEFAULT_INTRO =
            "Welcome to %1$s.\n"
                    + "To provide and improve the game, information such as your device's IP address, "
                    + "operating system, and app usage may be collected.";
    private static final String DEFAULT_NOTICE =
            "Please read our %1$s to understand how information is collected, used, and shared "
                    + "with service providers. By choosing Agree and continue, you consent to the "
                    + "processing described in the policy.";
    private static final String DEFAULT_POLICY_LINK = "Privacy Policy";
    private static final String DEFAULT_AGREE = "Agree and continue";
    private static final String DEFAULT_DECLINE = "Decline";

    private static final int COLOR_BACKGROUND = 0xFF000000;
    private static final int COLOR_TITLE = 0xFFFFFFFF;
    private static final int COLOR_BODY = 0xFFEAEAEA;
    private static final int COLOR_LINK = 0xFF3E6ED8;
    private static final int COLOR_DECLINE_BG = 0xFF1C1C1E;
    private static final int COLOR_DECLINE_RIPPLE = 0xFF323236;
    private static final int COLOR_DECLINE_TEXT = 0xFFE06D6D;
    private static final int COLOR_AGREE_BG = 0xFFEFEFEF;
    private static final int COLOR_AGREE_RIPPLE = 0xFFCFCFCF;
    private static final int COLOR_AGREE_TEXT = 0xFF256D34;

    private PrivacyHelper() {
    }

    public static boolean hasConsented(Context context) {
        return prefs(context).getBoolean(KEY_CONSENTED, false);
    }

    public static void setConsented(Context context, boolean consented) {
        prefs(context).edit().putBoolean(KEY_CONSENTED, consented).apply();
    }

    public static void openPrivacyPolicy(Context context) {
        openPrivacyPolicy(context, resolvePrivacyUrl(context, null));
    }

    public static void openPrivacyPolicy(Context context, @Nullable String privacyUrl) {
        String url = resolvePrivacyUrl(context, privacyUrl);
        if (TextUtils.isEmpty(url)) {
            return;
        }
        Uri uri = Uri.parse(url);
        try {
            CustomTabsIntent intent = new CustomTabsIntent.Builder().build();
            intent.launchUrl(context, uri);
        } catch (Exception e) {
            try {
                Intent fallback = new Intent(Intent.ACTION_VIEW, uri);
                fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(fallback);
            } catch (Exception ignored) {
            }
        }
    }

    /**
     * Show the full-screen privacy consent page once. The game starts only after the user agrees.
     */
    public static void ensureConsent(Activity activity, Runnable onReady) {
        ensureConsent(activity, null, onReady);
    }

    /**
     * Show the full-screen privacy consent page once using an optional explicit privacy policy URL.
     */
    public static void ensureConsent(Activity activity, @Nullable String privacyUrl, Runnable onReady) {
        if (hasConsented(activity)) {
            if (onReady != null) {
                onReady.run();
            }
            return;
        }
        if (activity == null || activity.isFinishing() || activity.isDestroyed()) {
            return;
        }
        showConsentDialog(activity, resolvePrivacyUrl(activity, privacyUrl), onReady);
    }

    private static void showConsentDialog(Activity activity, String privacyUrl, @Nullable Runnable onReady) {
        Dialog dialog = new Dialog(activity, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setCancelable(false);
        dialog.setCanceledOnTouchOutside(false);

        View contentView = buildConsentView(activity, dialog, privacyUrl, onReady);
        dialog.setContentView(contentView);

        Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            window.setBackgroundDrawable(new ColorDrawable(COLOR_BACKGROUND));
            window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
            window.setStatusBarColor(COLOR_BACKGROUND);
            window.setNavigationBarColor(COLOR_BACKGROUND);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                WindowManager.LayoutParams lp = window.getAttributes();
                lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
                window.setAttributes(lp);
            }
        }

        dialog.show();
        ViewCompat.requestApplyInsets(contentView);
    }

    private static View buildConsentView(
            Activity activity,
            Dialog dialog,
            String privacyUrl,
            @Nullable Runnable onReady) {
        boolean isLandscape = activity.getResources().getConfiguration().orientation
                == Configuration.ORIENTATION_LANDSCAPE;
        int screenWidthPx = activity.getResources().getDisplayMetrics().widthPixels;
        int maxColumnWidthPx = dp(activity, 460);
        int columnWidthPx = screenWidthPx <= maxColumnWidthPx
                ? ViewGroup.LayoutParams.MATCH_PARENT
                : maxColumnWidthPx;

        FrameLayout root = new FrameLayout(activity);
        root.setBackgroundColor(COLOR_BACKGROUND);

        LinearLayout container = new LinearLayout(activity);
        container.setOrientation(LinearLayout.VERTICAL);
        root.addView(container, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        ViewCompat.setOnApplyWindowInsetsListener(root, (v, insets) -> {
            Insets safe = insets.getInsets(
                    WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            container.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            return insets;
        });

        ScrollView scrollView = new ScrollView(activity);
        scrollView.setFillViewport(true);
        scrollView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        scrollView.setVerticalScrollBarEnabled(false);

        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        container.addView(scrollView, scrollLp);

        FrameLayout scrollWrapper = new FrameLayout(activity);
        scrollView.addView(scrollWrapper, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout bodyColumn = new LinearLayout(activity);
        bodyColumn.setOrientation(LinearLayout.VERTICAL);
        bodyColumn.setGravity(Gravity.CENTER_HORIZONTAL);
        int horizontalPadding = dp(activity, 28);
        bodyColumn.setPadding(horizontalPadding, 0, horizontalPadding, dp(activity, 24));
        FrameLayout.LayoutParams bodyColumnLp = new FrameLayout.LayoutParams(
                columnWidthPx, ViewGroup.LayoutParams.WRAP_CONTENT);
        bodyColumnLp.gravity = Gravity.CENTER_HORIZONTAL;
        scrollWrapper.addView(bodyColumn, bodyColumnLp);

        // App icon
        ImageView iconView = new ImageView(activity);
        iconView.setScaleType(ImageView.ScaleType.CENTER_CROP);
        Drawable appIcon = loadAppIcon(activity);
        if (appIcon != null) {
            iconView.setImageDrawable(appIcon);
        }
        final int iconCornerRadius = dp(activity, 16);
        iconView.setOutlineProvider(new ViewOutlineProvider() {
            @Override
            public void getOutline(View view, Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), iconCornerRadius);
            }
        });
        iconView.setClipToOutline(true);
        int iconSize = dp(activity, isLandscape ? 64 : 74);
        LinearLayout.LayoutParams iconLp = new LinearLayout.LayoutParams(iconSize, iconSize);
        iconLp.topMargin = dp(activity, isLandscape ? 20 : 52);
        bodyColumn.addView(iconView, iconLp);

        // App title
        String appName = getAppName(activity);
        TextView titleView = new TextView(activity);
        titleView.setText(appName);
        titleView.setTextColor(COLOR_TITLE);
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f);
        titleView.setTypeface(Typeface.DEFAULT_BOLD);
        titleView.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout.LayoutParams titleLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        titleLp.topMargin = dp(activity, isLandscape ? 12 : 20);
        bodyColumn.addView(titleView, titleLp);

        // Paragraph 1: Welcome & data collection summary
        String introTemplate = getStringOrDefault(activity, "privacy_intro", DEFAULT_INTRO);
        String introText = formatTemplate(introTemplate, appName);
        TextView introView = createBodyTextView(activity);
        introView.setText(introText);
        LinearLayout.LayoutParams introLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        introLp.topMargin = dp(activity, isLandscape ? 16 : 34);
        bodyColumn.addView(introView, introLp);

        // Paragraph 2: Privacy Policy link & consent statement
        String linkLabel = getStringOrDefault(activity, "privacy_policy_link", DEFAULT_POLICY_LINK);
        String noticeTemplate = getStringOrDefault(activity, "privacy_notice", DEFAULT_NOTICE);
        String noticeText = formatTemplate(noticeTemplate, linkLabel);
        SpannableString noticeSpannable = new SpannableString(noticeText);
        int linkStart = noticeText.indexOf(linkLabel);
        if (linkStart >= 0) {
            noticeSpannable.setSpan(new ClickableSpan() {
                @Override
                public void onClick(@NonNull View widget) {
                    openPrivacyPolicy(activity, privacyUrl);
                }

                @Override
                public void updateDrawState(@NonNull TextPaint ds) {
                    ds.setColor(COLOR_LINK);
                    ds.setUnderlineText(false);
                }
            }, linkStart, linkStart + linkLabel.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        }

        TextView noticeView = createBodyTextView(activity);
        noticeView.setText(noticeSpannable);
        noticeView.setMovementMethod(LinkMovementMethod.getInstance());
        noticeView.setHighlightColor(Color.TRANSPARENT);
        LinearLayout.LayoutParams noticeLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        noticeLp.topMargin = dp(activity, isLandscape ? 12 : 20);
        bodyColumn.addView(noticeView, noticeLp);

        // Bottom pill action bar
        LinearLayout buttonBar = new LinearLayout(activity);
        buttonBar.setOrientation(LinearLayout.HORIZONTAL);
        buttonBar.setGravity(Gravity.CENTER_VERTICAL);
        buttonBar.setPadding(dp(activity, 16), dp(activity, 12), dp(activity, 16), dp(activity, 20));
        LinearLayout.LayoutParams buttonBarLp = new LinearLayout.LayoutParams(
                columnWidthPx, ViewGroup.LayoutParams.WRAP_CONTENT);
        buttonBarLp.gravity = Gravity.CENTER_HORIZONTAL;
        container.addView(buttonBar, buttonBarLp);

        String declineLabel = getStringOrDefault(activity, "privacy_decline", DEFAULT_DECLINE);
        View declineBtn = createPillButton(
                activity, declineLabel, COLOR_DECLINE_TEXT, COLOR_DECLINE_BG, COLOR_DECLINE_RIPPLE);
        declineBtn.setOnClickListener(v -> {
            dialog.dismiss();
            activity.finishAffinity();
        });
        LinearLayout.LayoutParams declineLp = new LinearLayout.LayoutParams(0, dp(activity, 48), 0.9f);
        declineLp.setMarginEnd(dp(activity, 10));
        buttonBar.addView(declineBtn, declineLp);

        String agreeLabel = getStringOrDefault(activity, "privacy_agree", DEFAULT_AGREE);
        View agreeBtn = createPillButton(
                activity, agreeLabel, COLOR_AGREE_TEXT, COLOR_AGREE_BG, COLOR_AGREE_RIPPLE);
        agreeBtn.setOnClickListener(v -> {
            setConsented(activity, true);
            dialog.dismiss();
            if (onReady != null) {
                onReady.run();
            }
        });
        LinearLayout.LayoutParams agreeLp = new LinearLayout.LayoutParams(0, dp(activity, 48), 1.1f);
        buttonBar.addView(agreeBtn, agreeLp);

        return root;
    }

    private static TextView createBodyTextView(Context context) {
        TextView tv = new TextView(context);
        tv.setTextColor(COLOR_BODY);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15.5f);
        tv.setTypeface(createWeightedTypeface(550));
        tv.setLineSpacing(0f, 1.35f);
        tv.setGravity(Gravity.START);
        return tv;
    }

    private static View createPillButton(
            Context context,
            String text,
            int textColor,
            int bgColor,
            int rippleColor) {
        AppCompatTextView btn = new AppCompatTextView(context);
        btn.setText(text);
        btn.setTextColor(textColor);
        btn.setAllCaps(false);
        btn.setMaxLines(1);
        btn.setHorizontallyScrolling(false);
        btn.setEllipsize(TextUtils.TruncateAt.END);
        btn.setIncludeFontPadding(false);
        btn.setGravity(Gravity.CENTER);
        btn.setClickable(true);
        btn.setFocusable(true);
        btn.setPadding(dp(context, 10), 0, dp(context, 10), 0);
        btn.setTypeface(createWeightedTypeface(550));

        int minPx = dp(context, 8);
        int maxPx = Math.max(minPx + 1, Math.min(sp(context, 15f), dp(context, 18)));
        TextViewCompat.setAutoSizeTextTypeUniformWithConfiguration(
                btn, minPx, maxPx, 1, TypedValue.COMPLEX_UNIT_PX);

        GradientDrawable shape = new GradientDrawable();
        shape.setShape(GradientDrawable.RECTANGLE);
        shape.setCornerRadius(dp(context, 24));
        shape.setColor(bgColor);
        btn.setBackground(new RippleDrawable(ColorStateList.valueOf(rippleColor), shape, null));
        return btn;
    }

    private static Typeface createWeightedTypeface(int weight) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            return Typeface.create(Typeface.DEFAULT, weight, false);
        }
        return Typeface.create("sans-serif-medium", Typeface.NORMAL);
    }

    private static String resolvePrivacyUrl(Context context, @Nullable String explicitUrl) {
        if (!TextUtils.isEmpty(explicitUrl)) {
            return explicitUrl;
        }
        return getStringOrDefault(context, "privacy_policy_url", PRIVACY_URL);
    }

    private static String getAppName(Context context) {
        PackageManager pm = context.getPackageManager();
        ApplicationInfo info = context.getApplicationInfo();
        CharSequence label = info.loadLabel(pm);
        if (!TextUtils.isEmpty(label)) {
            return label.toString();
        }
        return getStringOrDefault(context, "app_name", "this game");
    }

    @Nullable
    private static Drawable loadAppIcon(Context context) {
        PackageManager pm = context.getPackageManager();
        ApplicationInfo info = context.getApplicationInfo();
        Drawable icon = info.loadIcon(pm);
        if (icon != null) {
            return icon;
        }
        int resId = context.getResources().getIdentifier("icon", "mipmap", context.getPackageName());
        if (resId == 0) {
            resId = context.getResources().getIdentifier("ic_launcher", "mipmap", context.getPackageName());
        }
        return resId != 0 ? AppCompatResources.getDrawable(context, resId) : null;
    }

    private static String getStringOrDefault(Context context, String resName, String fallback) {
        int resId = context.getResources().getIdentifier(resName, "string", context.getPackageName());
        if (resId != 0) {
            String value = context.getString(resId);
            if (!TextUtils.isEmpty(value)) {
                return value;
            }
        }
        return fallback;
    }

    private static String formatTemplate(String template, String arg) {
        if (template.contains("%1$s") || template.contains("%s")) {
            return String.format(template, arg);
        }
        return template;
    }

    private static int dp(Context context, int dp) {
        return Math.round(dp * context.getResources().getDisplayMetrics().density);
    }

    private static int sp(Context context, float sp) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_SP, sp, context.getResources().getDisplayMetrics()));
    }

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext()
                .getSharedPreferences(context.getPackageName() + PREFS_SUFFIX, Context.MODE_PRIVATE);
    }
}
