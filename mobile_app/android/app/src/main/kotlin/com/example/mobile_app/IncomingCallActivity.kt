package com.example.mobile_app

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.database.Cursor
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.AudioManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.ContactsContract
import android.telecom.Call
import android.telecom.VideoProfile
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.Window
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import kotlin.math.roundToInt
import android.util.Log


class IncomingCallActivity : Activity() {

    // ============================================================
    // CALL
    // ============================================================

    companion object {

        @Volatile
        private var currentCall: Call? = null

        @Volatile
        private var currentActivity: IncomingCallActivity? = null

        // Called by EchoCallService with the most relevant live call.
        fun setCall(call: Call) {
            val switched = currentCall !== call
            currentCall = call

            currentActivity?.runOnUiThread {
                val activity = currentActivity ?: return@runOnUiThread
                if (switched) {
                    activity.stopTimer()
                }
                activity.refreshFromCall()
                activity.handleCallState(call.state)
            }
        }

        fun updateCallState(state: Int) {
            currentActivity?.runOnUiThread {
                currentActivity?.handleCallState(state)
            }
        }

        fun clearCall() {
            currentCall = null

            currentActivity?.runOnUiThread {
                currentActivity?.finish()
            }

            currentActivity = null
        }
    }


    // ============================================================
    // COLORS
    // ============================================================

    private val backgroundColor =
        Color.rgb(7, 10, 17)

    private val surface =
        Color.rgb(16, 22, 33)

    private val surfaceLight =
        Color.rgb(24, 31, 44)

    private val borderColor =
        Color.rgb(38, 48, 64)

    private val primary =
        Color.rgb(248, 250, 252)

    private val secondary =
        Color.rgb(148, 163, 184)

    private val muted =
        Color.rgb(100, 116, 139)

    private val purple =
        Color.rgb(99, 102, 241)

    private val purpleLight =
        Color.rgb(139, 92, 246)

    private val cyan =
        Color.rgb(34, 211, 238)

    private val cyanSoft =
        Color.rgb(10, 40, 49)

    private val green =
        Color.rgb(34, 197, 94)

    private val red =
        Color.rgb(239, 68, 68)

    private val yellow =
        Color.rgb(251, 191, 36)


    // ============================================================
    // VIEWS
    // ============================================================

    private lateinit var root: LinearLayout

    private lateinit var statusLabel: TextView
    private lateinit var nameLabel: TextView
    private lateinit var numberLabel: TextView
    private lateinit var timerLabel: TextView
    private lateinit var avatar: TextView

    private lateinit var incomingActions: LinearLayout
    private lateinit var activeActions: LinearLayout
    private lateinit var endCallButton: TextView


    // ============================================================
    // HANDLER
    // ============================================================

    private val handler =
        Handler(Looper.getMainLooper())


    // ============================================================
    // TIMER
    // ============================================================

    private var timerRunning = false
    private var callStartTime = 0L

    private val timerRunnable =
        object : Runnable {

            override fun run() {

                if (!timerRunning) {
                    return
                }

                val elapsed =
                    System.currentTimeMillis() - callStartTime

                val totalSeconds =
                    elapsed / 1000

                val minutes =
                    totalSeconds / 60

                val seconds =
                    totalSeconds % 60

                if (::timerLabel.isInitialized) {

                    timerLabel.text =
                        String.format(
                            "%02d:%02d",
                            minutes,
                            seconds
                        )
                }

                handler.postDelayed(
                    this,
                    1000
                )
            }
        }


    // ============================================================
    // PULSE
    // ============================================================

    private var pulseRunning = false

    private val pulseRunnable =
        object : Runnable {

            private var expanded = false

            override fun run() {

                if (!pulseRunning) {
                    return
                }

                if (!::incomingActions.isInitialized) {
                    return
                }

                expanded = !expanded

                val scale =
                    if (expanded) {
                        1.035f
                    } else {
                        1.0f
                    }

                incomingActions.animate()
                    .scaleX(scale)
                    .scaleY(scale)
                    .setDuration(650)
                    .start()

                handler.postDelayed(
                    this,
                    800
                )
            }
        }


    // ============================================================
    // ON CREATE
    // ============================================================

    override fun onCreate(
        savedInstanceState: Bundle?
    ) {

        super.onCreate(
            savedInstanceState
        )

        currentActivity = this

        configureWindow()

        var phoneNumber = ""
        var contactName: String? = null

        val call =
            currentCall

        if (call != null) {

            val handle =
                call.details?.handle

            if (handle != null) {

                phoneNumber =
                    decodeNumber(
                        handle.schemeSpecificPart
                    )

                contactName =
                    findContactName(
                        phoneNumber
                    )
            }
        }

        buildEchoAgentUI(
            contactName,
            phoneNumber
        )

        if (call != null) {

            handleCallState(
                call.state
            )

        } else {

            Log.e(
        "ECHO_CALL",
        "IncomingCallActivity opened WITHOUT a Call"
            )

            finish()
        }
    }

    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        refreshFromCall()
    }

    override fun onResume() {
        super.onResume()
        currentCall?.let { handleCallState(it.state) }
    }


    // ============================================================
    // WINDOW
    // ============================================================

    private fun configureWindow() {

        requestWindowFeature(
            Window.FEATURE_NO_TITLE
        )

        window.statusBarColor =
            backgroundColor

        window.navigationBarColor =
            backgroundColor

        window.decorView.systemUiVisibility =
            View.SYSTEM_UI_FLAG_LAYOUT_STABLE
    }


    // ============================================================
    // MAIN UI
    // ============================================================

    private fun buildEchoAgentUI(
        contactName: String?,
        phoneNumber: String
    ) {

        // --------------------------------------------------------
        // ROOT
        // --------------------------------------------------------

        root =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.VERTICAL

                setBackgroundColor(
                    backgroundColor
                )

                setPadding(
                    dp(20),
                    dp(24),
                    dp(20),
                    dp(28)
                )
            }


        // --------------------------------------------------------
        // SCROLL
        // --------------------------------------------------------

        val scrollView =
            ScrollView(this).apply {

                setBackgroundColor(
                    backgroundColor
                )

                isFillViewport =
                    true

                overScrollMode =
                    View.OVER_SCROLL_NEVER
            }

        scrollView.addView(
            root,
            android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.WRAP_CONTENT
            )
        )


        // ========================================================
        // HEADER
        // ========================================================

        val header =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.HORIZONTAL

                gravity =
                    Gravity.CENTER_VERTICAL
            }


        // --------------------------------------------------------
        // ECHO ICON
        // --------------------------------------------------------

        val echoIcon =
            TextView(this).apply {

                text = "✦"

                textSize = 25f

                gravity =
                    Gravity.CENTER

                setTextColor(
                    Color.WHITE
                )

                background =
                    GradientDrawable(
                        GradientDrawable
                            .Orientation
                            .TL_BR,
                        intArrayOf(
                            purple,
                            purpleLight
                        )
                    ).apply {

                        cornerRadius =
                            dp(16).toFloat()
                    }

                elevation =
                    dp(5).toFloat()
            }

        header.addView(
            echoIcon,
            LinearLayout.LayoutParams(
                dp(52),
                dp(52)
            )
        )


        // --------------------------------------------------------
        // TITLE
        // --------------------------------------------------------

        val titleBox =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.VERTICAL

                setPadding(
                    dp(13),
                    0,
                    0,
                    0
                )
            }


        val echoName =
            TextView(this).apply {

                text =
                    "EchoAgent"

                textSize =
                    21f

                setTextColor(
                    primary
                )

                typeface =
                    Typeface.DEFAULT_BOLD
            }

        titleBox.addView(
            echoName,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )


        val subtitle =
            TextView(this).apply {

                text =
                    "AI Call Assistant"

                textSize =
                    12f

                setTextColor(
                    muted
                )

                setPadding(
                    0,
                    dp(2),
                    0,
                    0
                )
            }

        titleBox.addView(
            subtitle,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )


        header.addView(
            titleBox,
            LinearLayout.LayoutParams(
                0,
                LinearLayout.LayoutParams.WRAP_CONTENT,
                1f
            )
        )


        // --------------------------------------------------------
        // LIVE
        // --------------------------------------------------------

        val live =
            TextView(this).apply {

                text =
                    "● LIVE"

                textSize =
                    10f

                letterSpacing =
                    0.08f

                gravity =
                    Gravity.CENTER

                setTextColor(
                    cyan
                )

                typeface =
                    Typeface.DEFAULT_BOLD

                background =
                    roundedBackground(
                        cyanSoft,
                        14f
                    )

                setPadding(
                    dp(12),
                    dp(8),
                    dp(12),
                    dp(8)
                )
            }

        header.addView(
            live,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )


        root.addView(
            header,
            matchWrap()
        )


        // ========================================================
        // STATUS
        // ========================================================

        root.addView(
            spacer(28),
            matchWrap()
        )


        statusLabel =
            TextView(this).apply {

                text =
                    "INCOMING CALL"

                textSize =
                    12f

                letterSpacing =
                    0.17f

                setTextColor(
                    cyan
                )

                typeface =
                    Typeface.DEFAULT_BOLD

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(6),
                    0,
                    dp(6)
                )
            }

        root.addView(
            statusLabel,
            matchWrap()
        )


        // ========================================================
        // CALLER CARD
        // ========================================================

        root.addView(
            spacer(18),
            matchWrap()
        )


        val callerCard =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.VERTICAL

                gravity =
                    Gravity.CENTER_HORIZONTAL

                setPadding(
                    dp(16),
                    dp(22),
                    dp(16),
                    dp(20)
                )

                background =
                    roundedBorder(
                        surface,
                        borderColor,
                        28f
                    )

                elevation =
                    dp(3).toFloat()
            }


        // --------------------------------------------------------
        // AVATAR
        // --------------------------------------------------------

        avatar =
            TextView(this).apply {

                text =
                    getInitial(
                        contactName
                    )

                textSize =
                    38f

                gravity =
                    Gravity.CENTER

                setTextColor(
                    Color.WHITE
                )

                typeface =
                    Typeface.DEFAULT_BOLD

                background =
                    GradientDrawable(
                        GradientDrawable
                            .Orientation
                            .TL_BR,
                        intArrayOf(
                            purple,
                            purpleLight
                        )
                    ).apply {

                        shape =
                            GradientDrawable.OVAL
                    }

                elevation =
                    dp(10).toFloat()
            }

        callerCard.addView(
            avatar,
            LinearLayout.LayoutParams(
                dp(108),
                dp(108)
            ).apply {

                bottomMargin =
                    dp(18)
            }
        )


        // --------------------------------------------------------
        // NAME
        // --------------------------------------------------------

        nameLabel =
            TextView(this).apply {

                text =
                    contactName
                        ?: "Unknown Caller"

                textSize =
                    27f

                setTextColor(
                    primary
                )

                typeface =
                    Typeface.DEFAULT_BOLD

                gravity =
                    Gravity.CENTER

                maxLines =
                    1
            }

        callerCard.addView(
            nameLabel,
            matchWrap()
        )


        // --------------------------------------------------------
        // NUMBER
        // --------------------------------------------------------

        numberLabel =
            TextView(this).apply {

                text =
                    if (phoneNumber.isNotBlank()) {
                        phoneNumber
                    } else {
                        "Unknown number"
                    }

                textSize =
                    15f

                setTextColor(
                    secondary
                )

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(6),
                    0,
                    0
                )
            }

        callerCard.addView(
            numberLabel,
            matchWrap()
        )


        // --------------------------------------------------------
        // MOBILE
        // --------------------------------------------------------

        val mobile =
            TextView(this).apply {

                text =
                    "Mobile"

                textSize =
                    12f

                setTextColor(
                    muted
                )

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(4),
                    0,
                    0
                )
            }

        callerCard.addView(
            mobile,
            matchWrap()
        )


        // --------------------------------------------------------
        // AI MESSAGE
        // --------------------------------------------------------

        val aiStatus =
            TextView(this).apply {

                text =
                    "✦  EchoAgent is ready to assist"

                textSize =
                    12f

                setTextColor(
                    cyan
                )

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(15),
                    0,
                    0
                )
            }

        callerCard.addView(
            aiStatus,
            matchWrap()
        )


        // --------------------------------------------------------
        // TIMER
        // --------------------------------------------------------

        timerLabel =
            TextView(this).apply {

                text =
                    "00:00"

                textSize =
                    16f

                setTextColor(
                    green
                )

                typeface =
                    Typeface.DEFAULT_BOLD

                gravity =
                    Gravity.CENTER

                visibility =
                    View.GONE

                setPadding(
                    0,
                    dp(10),
                    0,
                    0
                )
            }

        callerCard.addView(
            timerLabel,
            matchWrap()
        )


        root.addView(
            callerCard,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )


        // ========================================================
        // INCOMING BUTTONS
        // ========================================================

        incomingActions =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.HORIZONTAL

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(28),
                    0,
                    dp(10)
                )
            }


        // --------------------------------------------------------
        // DECLINE
        // --------------------------------------------------------

        val decline =
            createCallButton(
                "Decline",
                red,
                false
            )

        decline.setOnClickListener {
            disconnectCall()
        }

        incomingActions.addView(
            decline,
            actionParams()
        )


        // --------------------------------------------------------
        // ANSWER
        // --------------------------------------------------------

        val answer =
            createCallButton(
                "Answer",
                green,
                true
            )

        answer.setOnClickListener {
            answerCall()
        }

        incomingActions.addView(
            answer,
            actionParams(18)
        )


        root.addView(
            incomingActions,
            matchWrap()
        )


        // ========================================================
        // ACTIVE ACTIONS
        // ========================================================

        activeActions =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.HORIZONTAL

                gravity =
                    Gravity.CENTER

                visibility =
                    View.GONE

                setPadding(
                    0,
                    dp(20),
                    0,
                    0
                )
            }


        // --------------------------------------------------------
        // MUTE
        // --------------------------------------------------------

        val mute =
            createSecondaryAction(
                "🎙",
                "Mute"
            )

        mute.setOnClickListener {
            toggleMute(mute)
        }

        activeActions.addView(
            mute,
            smallParams()
        )


        // --------------------------------------------------------
        // SPEAKER
        // --------------------------------------------------------

        val speaker =
            createSecondaryAction(
                "🔈",
                "Speaker"
            )

        speaker.setOnClickListener {
            toggleSpeaker(speaker)
        }

        activeActions.addView(
            speaker,
            smallParams(20)
        )


        root.addView(
            activeActions,
            matchWrap()
        )


        // ========================================================
        // END CALL
        // ========================================================

        endCallButton =
            TextView(this).apply {

                text =
                    "✕"

                textSize =
                    28f

                setTextColor(
                    Color.WHITE
                )

                gravity =
                    Gravity.CENTER

                visibility =
                    View.GONE

                background =
                    GradientDrawable().apply {

                        shape =
                            GradientDrawable.OVAL

                        setColor(
                            red
                        )
                    }

                elevation =
                    dp(10).toFloat()


                setOnTouchListener {
                    v,
                    event ->

                    when (event.action) {

                        MotionEvent.ACTION_DOWN -> {

                            v.animate()
                                .scaleX(0.88f)
                                .scaleY(0.88f)
                                .setDuration(90)
                                .start()
                        }

                        MotionEvent.ACTION_UP,
                        MotionEvent.ACTION_CANCEL -> {

                            v.animate()
                                .scaleX(1f)
                                .scaleY(1f)
                                .setDuration(120)
                                .start()
                        }
                    }

                    false
                }


                setOnClickListener {
                    disconnectCall()
                }
            }


        root.addView(
            endCallButton,
            LinearLayout.LayoutParams(
                dp(76),
                dp(76)
            ).apply {

                gravity =
                    Gravity.CENTER

                topMargin =
                    dp(24)

                bottomMargin =
                    dp(20)
            }
        )


        // ========================================================
        // FINAL CONTENT
        // ========================================================

        setContentView(
            scrollView
        )
    }


    // ============================================================
    // CALL BUTTON
    // ============================================================

    private fun createCallButton(
        label: String,
        color: Int,
        answer: Boolean
    ): LinearLayout {

        val container =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.VERTICAL

                gravity =
                    Gravity.CENTER

                isClickable =
                    true

                isFocusable =
                    true

                setOnTouchListener {
                    v,
                    event ->

                    when (event.action) {

                        MotionEvent.ACTION_DOWN -> {

                            v.animate()
                                .scaleX(0.90f)
                                .scaleY(0.90f)
                                .setDuration(90)
                                .start()
                        }

                        MotionEvent.ACTION_UP,
                        MotionEvent.ACTION_CANCEL -> {

                            v.animate()
                                .scaleX(1f)
                                .scaleY(1f)
                                .setDuration(130)
                                .start()
                        }
                    }

                    false
                }
            }


        val callButton =
            CallButtonView(
                this,
                color,
                answer
            )

        container.addView(
            callButton,
            LinearLayout.LayoutParams(
                dp(130),
                dp(130)
            )
        )


        val labelView =
            TextView(this).apply {

                text =
                    label

                textSize =
                    14f

                setTextColor(
                    primary
                )

                typeface =
                    Typeface.DEFAULT_BOLD

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(5),
                    0,
                    0
                )
            }

        container.addView(
            labelView,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                dp(30)
            )
        )


        return container
    }


    // ============================================================
    // SECONDARY BUTTON
    // ============================================================

    private fun createSecondaryAction(
        icon: String,
        label: String
    ): LinearLayout {

        val container =
            LinearLayout(this).apply {

                orientation =
                    LinearLayout.VERTICAL

                gravity =
                    Gravity.CENTER
            }


        val button =
            TextView(this).apply {

                text =
                    icon

                textSize =
                    22f

                setTextColor(
                    primary
                )

                gravity =
                    Gravity.CENTER

                background =
                    roundedBorder(
                        surfaceLight,
                        borderColor,
                        20f
                    )

                isClickable =
                    true

                setOnTouchListener {
                    v,
                    event ->

                    when (event.action) {

                        MotionEvent.ACTION_DOWN -> {

                            v.animate()
                                .scaleX(0.90f)
                                .scaleY(0.90f)
                                .setDuration(90)
                                .start()
                        }

                        MotionEvent.ACTION_UP,
                        MotionEvent.ACTION_CANCEL -> {

                            v.animate()
                                .scaleX(1f)
                                .scaleY(1f)
                                .setDuration(120)
                                .start()
                        }
                    }

                    false
                }
            }


        container.addView(
            button,
            LinearLayout.LayoutParams(
                dp(66),
                dp(66)
            )
        )


        val labelView =
            TextView(this).apply {

                text =
                    label

                textSize =
                    12f

                setTextColor(
                    secondary
                )

                gravity =
                    Gravity.CENTER

                setPadding(
                    0,
                    dp(7),
                    0,
                    0
                )
            }


        container.addView(
            labelView,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )


        return container
    }


    // ============================================================
    // ANSWER
    // ============================================================

    private fun answerCall() {

        val call =
            currentCall
                ?: return

        try {

            call.answer(
                VideoProfile.STATE_AUDIO_ONLY
            )

        } catch (e: Exception) {

            e.printStackTrace()
        }
    }


    // ============================================================
    // DISCONNECT
    // ============================================================

    private fun disconnectCall() {

        try {

            currentCall?.disconnect()

        } catch (e: Exception) {

            e.printStackTrace()
        }

        stopTimer()

        pulseRunning =
            false

        handler.removeCallbacks(
            pulseRunnable
        )

        finish()
    }


    // ============================================================
    // CALL STATE
    // ============================================================

    private fun handleCallState(
        state: Int
    ) {

        if (!::statusLabel.isInitialized) {
            return
        }

        when (state) {

            Call.STATE_RINGING -> {
                showIncoming()
            }

            Call.STATE_ACTIVE -> {
                showActive()
            }

            Call.STATE_HOLDING -> {

                statusLabel.text =
                    "ON HOLD"

                statusLabel.setTextColor(
                    yellow
                )

                incomingActions.visibility =
                    View.GONE

                activeActions.visibility =
                    View.VISIBLE

                endCallButton.visibility =
                    View.VISIBLE

                timerLabel.visibility =
                    View.VISIBLE
            }

            Call.STATE_DIALING,
            Call.STATE_CONNECTING -> {

                statusLabel.text =
                    "CONNECTING..."

                statusLabel.setTextColor(
                    cyan
                )

                incomingActions.visibility =
                    View.GONE

                activeActions.visibility =
                    View.VISIBLE
            }

            Call.STATE_DISCONNECTING,
            Call.STATE_DISCONNECTED -> {

                stopTimer()

                pulseRunning =
                    false

                handler.removeCallbacks(
                    pulseRunnable
                )

                finish()
            }
        }
    }


    // ============================================================
    // INCOMING
    // ============================================================

    private fun showIncoming() {

        if (!::statusLabel.isInitialized) {
            return
        }

        statusLabel.text =
            "INCOMING CALL"

        statusLabel.setTextColor(
            cyan
        )

        incomingActions.visibility =
            View.VISIBLE

        activeActions.visibility =
            View.GONE

        endCallButton.visibility =
            View.GONE

        timerLabel.visibility =
            View.GONE

        pulseRunning =
            true

        handler.removeCallbacks(
            pulseRunnable
        )

        handler.post(
            pulseRunnable
        )
    }


    // ============================================================
    // ACTIVE
    // ============================================================

    private fun showActive() {

        statusLabel.text =
            "CALL CONNECTED"

        statusLabel.setTextColor(
            green
        )

        pulseRunning =
            false

        handler.removeCallbacks(
            pulseRunnable
        )

        incomingActions.visibility =
            View.GONE

        activeActions.visibility =
            View.VISIBLE

        endCallButton.visibility =
            View.VISIBLE

        timerLabel.visibility =
            View.VISIBLE

        startTimer()
    }


    // ============================================================
    // TIMER
    // ============================================================

    private fun startTimer() {

        if (timerRunning) {
            return
        }

        timerRunning =
            true

        callStartTime =
            System.currentTimeMillis()

        handler.removeCallbacks(
            timerRunnable
        )

        handler.post(
            timerRunnable
        )
    }


    private fun stopTimer() {

        timerRunning =
            false

        handler.removeCallbacks(
            timerRunnable
        )
    }


    // ============================================================
    // MUTE
    // ============================================================

    private fun toggleMute(
        container: LinearLayout
    ) {

        try {

            val audioManager =
                getSystemService(
                    Context.AUDIO_SERVICE
                ) as AudioManager

            val icon =
                container.getChildAt(0)
                    as? TextView
                    ?: return

            val oldState =
                container.tag
                    as? Boolean
                    ?: false

            val newState =
                !oldState

            audioManager.isMicrophoneMute =
                newState

            container.tag =
                newState

            if (newState) {

                icon.text =
                    "🔇"

                icon.setTextColor(
                    red
                )

            } else {

                icon.text =
                    "🎙"

                icon.setTextColor(
                    primary
                )
            }

        } catch (e: Exception) {

            e.printStackTrace()
        }
    }


    // ============================================================
    // SPEAKER
    // ============================================================

    private fun toggleSpeaker(
        container: LinearLayout
    ) {

        try {

            val audioManager =
                getSystemService(
                    Context.AUDIO_SERVICE
                ) as AudioManager

            audioManager.mode =
                AudioManager.MODE_IN_COMMUNICATION

            val icon =
                container.getChildAt(0)
                    as? TextView
                    ?: return

            val oldState =
                container.tag
                    as? Boolean
                    ?: false

            val newState =
                !oldState

            audioManager.isSpeakerphoneOn =
                newState

            container.tag =
                newState

            if (newState) {

                icon.text =
                    "🔊"

                icon.setTextColor(
                    cyan
                )

            } else {

                icon.text =
                    "🔈"

                icon.setTextColor(
                    primary
                )
            }

        } catch (e: Exception) {

            e.printStackTrace()
        }
    }


    // ============================================================
    // REFRESH CALL
    // ============================================================

    private fun refreshFromCall() {

        val call =
            currentCall
                ?: return

        val rawNumber =
            call.details
                ?.handle
                ?.schemeSpecificPart
                ?: ""

        val phoneNumber =
            decodeNumber(
                rawNumber
            )

        val contactName =
            findContactName(
                phoneNumber
            )

        if (::nameLabel.isInitialized) {

            nameLabel.text =
                contactName
                    ?: "Unknown Caller"
        }

        if (::numberLabel.isInitialized) {

            numberLabel.text =
                if (phoneNumber.isNotBlank()) {
                    phoneNumber
                } else {
                    "Unknown number"
                }
        }

        if (::avatar.isInitialized) {

            avatar.text =
                getInitial(
                    contactName
                )
        }

        handleCallState(
            call.state
        )
    }


    // ============================================================
    // CONTACT NAME
    // ============================================================

    private fun findContactName(
        phoneNumber: String
    ): String? {

        if (phoneNumber.isBlank()) {
            return null
        }

        if (
            checkSelfPermission(
                Manifest.permission.READ_CONTACTS
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            return null
        }

        var cursor: Cursor? = null

        try {

            val projection =
                arrayOf(
                    ContactsContract
                        .CommonDataKinds
                        .Phone
                        .DISPLAY_NAME,

                    ContactsContract
                        .CommonDataKinds
                        .Phone
                        .NUMBER
                )

            cursor =
                contentResolver.query(
                    ContactsContract
                        .CommonDataKinds
                        .Phone
                        .CONTENT_URI,
                    projection,
                    null,
                    null,
                    null
                )

            if (cursor == null) {
                return null
            }

            val nameIndex =
                cursor.getColumnIndex(
                    ContactsContract
                        .CommonDataKinds
                        .Phone
                        .DISPLAY_NAME
                )

            val numberIndex =
                cursor.getColumnIndex(
                    ContactsContract
                        .CommonDataKinds
                        .Phone
                        .NUMBER
                )

            while (cursor.moveToNext()) {

                val storedName =
                    cursor.getString(
                        nameIndex
                    )

                val storedNumber =
                    cursor.getString(
                        numberIndex
                    )

                if (
                    !storedName.isNullOrBlank() &&
                    !storedNumber.isNullOrBlank() &&
                    numbersMatch(
                        phoneNumber,
                        storedNumber
                    )
                ) {

                    return storedName
                }
            }

        } catch (e: Exception) {

            e.printStackTrace()

        } finally {

            cursor?.close()
        }

        return null
    }


    // ============================================================
    // NORMALIZE
    // ============================================================

    private fun normalize(
        number: String
    ): String {

        return number.filter {
            it.isDigit()
        }
    }


    // ============================================================
    // NUMBER MATCH
    // ============================================================

    private fun numbersMatch(
        first: String,
        second: String
    ): Boolean {

        val a =
            normalize(first)

        val b =
            normalize(second)

        if (
            a.isBlank() ||
            b.isBlank()
        ) {
            return false
        }

        if (a == b) {
            return true
        }

        val lastA =
            if (a.length >= 10) {
                a.takeLast(10)
            } else {
                a
            }

        val lastB =
            if (b.length >= 10) {
                b.takeLast(10)
            } else {
                b
            }

        return lastA == lastB
    }


    // ============================================================
    // DECODE
    // ============================================================

    private fun decodeNumber(
        number: String
    ): String {

        return try {

            java.net.URLDecoder.decode(
                number,
                "UTF-8"
            )

        } catch (
            _: Exception
        ) {

            number
        }
    }


    // ============================================================
    // INITIAL
    // ============================================================

    private fun getInitial(
        name: String?
    ): String {

        if (name.isNullOrBlank()) {
            return "?"
        }

        return name
            .trim()
            .first()
            .uppercase()
    }


    // ============================================================
    // BACKGROUND
    // ============================================================

    private fun roundedBackground(
        color: Int,
        radius: Float
    ): GradientDrawable {

        return GradientDrawable().apply {

            shape =
                GradientDrawable.RECTANGLE

            cornerRadius =
                dp(radius).toFloat()

            setColor(
                color
            )
        }
    }


    // ============================================================
    // BORDER
    // ============================================================

    private fun roundedBorder(
        color: Int,
        strokeColor: Int,
        radius: Float
    ): GradientDrawable {

        return GradientDrawable().apply {

            shape =
                GradientDrawable.RECTANGLE

            cornerRadius =
                dp(radius).toFloat()

            setColor(
                color
            )

            setStroke(
                dp(1),
                strokeColor
            )
        }
    }


    // ============================================================
    // LAYOUT
    // ============================================================

    private fun matchWrap():
            LinearLayout.LayoutParams {

        return LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        )
    }


    private fun actionParams(
        margin: Int = 0
    ): LinearLayout.LayoutParams {

        return LinearLayout.LayoutParams(
            dp(130),
            LinearLayout.LayoutParams.WRAP_CONTENT
        ).apply {

            leftMargin =
                dp(margin)
        }
    }


    private fun smallParams(
        margin: Int = 0
    ): LinearLayout.LayoutParams {

        return LinearLayout.LayoutParams(
            dp(75),
            LinearLayout.LayoutParams.WRAP_CONTENT
        ).apply {

            leftMargin =
                dp(margin)
        }
    }


    private fun spacer(
        height: Int
    ): View {

        return View(this).apply {

            minimumHeight =
                dp(height)
        }
    }


    // ============================================================
    // DP
    // ============================================================

    private fun dp(
        value: Int
    ): Int {

        return (
            value *
                resources
                    .displayMetrics
                    .density
            ).roundToInt()
    }


    private fun dp(
        value: Float
    ): Int {

        return (
            value *
                resources
                    .displayMetrics
                    .density
            ).roundToInt()
    }


    // ============================================================
    // DESTROY
    // ============================================================

    override fun onDestroy() {

        pulseRunning =
            false

        stopTimer()

        handler.removeCallbacks(
            pulseRunnable
        )

        handler.removeCallbacks(
            timerRunnable
        )

        if (
            currentActivity === this
        ) {

            currentActivity =
                null
        }

        super.onDestroy()
    }
}


// ==================================================================
// CALL BUTTON VIEW
// ==================================================================

private class CallButtonView(
    context: Context,
    private val buttonColor: Int,
    private val answerButton: Boolean
) : View(context) {

    private val paint =
        Paint(
            Paint.ANTI_ALIAS_FLAG
        )

    private val iconPaint =
        Paint(
            Paint.ANTI_ALIAS_FLAG
        )

    init {

        paint.style =
            Paint.Style.FILL

        iconPaint.style =
            Paint.Style.FILL

        iconPaint.color =
            Color.WHITE
    }


    override fun onDraw(
        canvas: Canvas
    ) {

        super.onDraw(
            canvas
        )

        val cx =
            width / 2f

        val cy =
            height / 2f


        // ========================================================
        // OUTER GLOW
        // ========================================================

        paint.color =
            withAlpha(
                buttonColor,
                22
            )

        canvas.drawCircle(
            cx,
            cy,
            dp(64f),
            paint
        )


        // ========================================================
        // SECOND GLOW
        // ========================================================

        paint.color =
            withAlpha(
                buttonColor,
                40
            )

        canvas.drawCircle(
            cx,
            cy,
            dp(55f),
            paint
        )


        // ========================================================
        // THIRD GLOW
        // ========================================================

        paint.color =
            withAlpha(
                buttonColor,
                65
            )

        canvas.drawCircle(
            cx,
            cy,
            dp(47f),
            paint
        )


        // ========================================================
        // REAL BUTTON
        // ========================================================

        paint.color =
            buttonColor

        canvas.drawCircle(
            cx,
            cy,
            dp(38f),
            paint
        )


        // ========================================================
        // HANDSET
        // ========================================================

        drawHandset(
            canvas,
            cx,
            cy
        )
    }


    // ============================================================
    // HANDSET
    // ============================================================

    private fun drawHandset(
        canvas: Canvas,
        cx: Float,
        cy: Float
    ) {

        val path =
            Path()

        /*
         * Clean telephone receiver shape.
         * The same shape is used for both buttons.
         * Decline button is rotated separately below.
         */

        path.moveTo(
            cx - dp(17f),
            cy - dp(15f)
        )

        path.cubicTo(
            cx - dp(20f),
            cy - dp(12f),
            cx - dp(19f),
            cy - dp(8f),
            cx - dp(16f),
            cy - dp(4f)
        )

        path.cubicTo(
            cx - dp(12f),
            cy + dp(2f),
            cx - dp(7f),
            cy + dp(8f),
            cx - dp(1f),
            cy + dp(12f)
        )

        path.cubicTo(
            cx + dp(4f),
            cy + dp(15f),
            cx + dp(9f),
            cy + dp(17f),
            cx + dp(13f),
            cy + dp(15f)
        )

        path.lineTo(
            cx + dp(18f),
            cy + dp(10f)
        )

        path.lineTo(
            cx + dp(12f),
            cy + dp(4f)
        )

        path.cubicTo(
            cx + dp(10f),
            cy + dp(2f),
            cx + dp(7f),
            cy + dp(2f),
            cx + dp(5f),
            cy + dp(4f)
        )

        path.lineTo(
            cx + dp(2f),
            cy + dp(7f)
        )

        path.cubicTo(
            cx - dp(1f),
            cy + dp(5f),
            cx - dp(4f),
            cy + dp(2f),
            cx - dp(7f),
            cy - dp(2f)
        )

        path.lineTo(
            cx - dp(11f),
            cy - dp(7f)
        )

        path.cubicTo(
            cx - dp(9f),
            cy - dp(9f),
            cx - dp(9f),
            cy - dp(12f),
            cx - dp(11f),
            cy - dp(14f)
        )

        path.lineTo(
            cx - dp(14f),
            cy - dp(17f)
        )

        path.close()


        // --------------------------------------------------------
        // DECLINE = ROTATED HANDSET
        // --------------------------------------------------------

        if (!answerButton) {

            canvas.save()

            canvas.rotate(
                135f,
                cx,
                cy
            )
        }


        canvas.drawPath(
            path,
            iconPaint
        )


        if (!answerButton) {

            canvas.restore()
        }
    }


    // ============================================================
    // ALPHA
    // ============================================================

    private fun withAlpha(
        color: Int,
        alpha: Int
    ): Int {

        return Color.argb(
            alpha,
            Color.red(color),
            Color.green(color),
            Color.blue(color)
        )
    }


    // ============================================================
    // DP
    // ============================================================

    private fun dp(
        value: Float
    ): Float {

        return value *
            resources
                .displayMetrics
                .density
    }
}