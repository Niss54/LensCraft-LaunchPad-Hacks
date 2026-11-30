@file:OptIn(PublicPreviewAPI::class)

package com.shoots.app.ai

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.SystemClock
import android.util.Log
import com.google.firebase.Firebase
import com.google.firebase.FirebaseApp
import com.google.firebase.ai.GenerativeModel
import com.google.firebase.ai.InferenceMode
import com.google.firebase.ai.InferenceSource
import com.google.firebase.ai.OnDeviceConfig
import com.google.firebase.ai.ai
import com.google.firebase.ai.type.GenerativeBackend
import com.google.firebase.ai.type.PublicPreviewAPI
import com.google.firebase.ai.type.content
import com.google.firebase.appcheck.FirebaseAppCheck
import com.google.firebase.appcheck.debug.DebugAppCheckProviderFactory
import com.google.firebase.appcheck.playintegrity.PlayIntegrityAppCheckProviderFactory
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.InputStream
import kotlin.math.max

/**
 * Firebase AI Logic hybrid inference for LensCraft Android.
 *
 * Configures [InferenceMode.PREFER_ON_DEVICE] so Shot quick reads execute locally
 * on Gemini Nano (via AICore / ML Kit) when available, and automatically fall
 * back to cloud Gemini through Firebase App Check when on-device inference is
 * unavailable. The deep three-lens Analyst panel remains server-side.
 */
object HybridInference {
    private const val TAG = "HybridInference"
    const val CLOUD_FALLBACK_MODEL = "gemini-3-flash-preview"
    const val SECONDARY_CLOUD_MODEL = "gemini-3.5-flash-lite"
    const val TERTIARY_CLOUD_MODEL = "gemini-3.8-flash"
    const val ON_DEVICE_MODEL = "gemini-nano"
    private const val MAX_IMAGE_EDGE = 1024

    private val warmupScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }
    private var generativeModel: GenerativeModel? = null
    private var cloudBackupModels: List<Pair<String, GenerativeModel>> = emptyList()
    private var initialized = false

    @Serializable
    data class QuickRead(
        val impression: String = "",
        val techniques: List<String> = emptyList(),
        val mood: String = "",
        val inferenceSource: String = "unknown",
        val model: String = "",
        val latencyMs: Int? = null,
    )

    @Serializable
    private data class QuickReadPayload(
        val impression: String = "",
        val techniques: List<String> = emptyList(),
        val mood: String = "",
    )

    /**
     * Initialize Firebase App Check and AI Logic hybrid model.
     * Call from [com.shoots.app.ShootsApplication.onCreate] after Firebase init.
     */
    fun initialize(context: Context, debug: Boolean = false) {
        if (initialized) return
        val apps = FirebaseApp.getApps(context)
        if (apps.isEmpty()) {
            Log.w(TAG, "Firebase not initialized; hybrid inference unavailable")
            return
        }

        val appCheck = FirebaseAppCheck.getInstance()
        if (debug) {
            appCheck.installAppCheckProviderFactory(
                DebugAppCheckProviderFactory.getInstance()
            )
        } else {
            appCheck.installAppCheckProviderFactory(
                PlayIntegrityAppCheckProviderFactory.getInstance()
            )
        }

        try {
            val firebaseAI = Firebase.ai(backend = GenerativeBackend.googleAI())
            val model = firebaseAI.generativeModel(
                modelName = CLOUD_FALLBACK_MODEL,
                onDeviceConfig = OnDeviceConfig(mode = InferenceMode.PREFER_ON_DEVICE),
            )
            val backups = listOf(CLOUD_FALLBACK_MODEL, SECONDARY_CLOUD_MODEL, TERTIARY_CLOUD_MODEL)
                .distinct()
                .map { name -> name to firebaseAI.generativeModel(modelName = name) }
            generativeModel = model
            cloudBackupModels = backups
            initialized = true
            warmupScope.launch {
                runCatching { model.onDeviceExtension?.warmUp() }
                    .onFailure { Log.d(TAG, "On-device warmUp deferred: ${it.message}") }
            }
            Log.i(TAG, "Firebase AI Logic hybrid inference initialized (PREFER_ON_DEVICE)")
        } catch (e: Exception) {
            Log.e(TAG, "Failed to initialize Firebase AI Logic", e)
        }
    }

    /** Decode a bounded-size Bitmap from a local ContentResolver Uri. */
    suspend fun quickShotRead(context: Context, uri: Uri): QuickRead? = withContext(Dispatchers.IO) {
        val bitmap = decodeSampledBitmap(
            openStream = { context.contentResolver.openInputStream(uri) },
            maxEdge = MAX_IMAGE_EDGE,
        ) ?: return@withContext null
        try {
            quickShotRead(bitmap)
        } finally {
            bitmap.recycle()
        }
    }

    /** Decode a bounded-size Bitmap from encoded image bytes and run hybrid quick read. */
    suspend fun quickShotRead(imageBytes: ByteArray): QuickRead? = withContext(Dispatchers.IO) {
        val bitmap = decodeSampledBitmap(imageBytes, maxEdge = MAX_IMAGE_EDGE) ?: return@withContext null
        try {
            quickShotRead(bitmap)
        } finally {
            bitmap.recycle()
        }
    }

    /** Decode a bounded-size Bitmap from encoded image bytes and run hybrid quick read, throwing a diagnostic error on failure. */
    suspend fun quickShotReadOrThrow(imageBytes: ByteArray): QuickRead = withContext(Dispatchers.IO) {
        val bitmap = decodeSampledBitmap(imageBytes, maxEdge = MAX_IMAGE_EDGE)
            ?: error("Could not decode Shot image (${imageBytes.size} bytes) for hybrid quick read")
        try {
            quickShotReadOrThrow(bitmap)
        } finally {
            bitmap.recycle()
        }
    }

    /** Run a quick hybrid Shot read using Firebase AI Logic (`PREFER_ON_DEVICE`), returning null on failure. */
    suspend fun quickShotRead(bitmap: Bitmap): QuickRead? = runCatching {
        quickShotReadOrThrow(bitmap)
    }.getOrNull()

    /** Run a quick hybrid Shot read using Firebase AI Logic (`PREFER_ON_DEVICE`), surfacing the formatted cause on failure. */
    suspend fun quickShotReadOrThrow(bitmap: Bitmap): QuickRead {
        val model = generativeModel ?: error("Firebase AI Logic hybrid inference is not initialized")
        return withContext(Dispatchers.IO) {
            var lastError: Exception? = null
            try {
                return@withContext inferQuickRead(model, bitmap, CLOUD_FALLBACK_MODEL, false)
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                lastError = e
                Log.w(TAG, "Primary hybrid read failed ($CLOUD_FALLBACK_MODEL): ${e.message}", e)
            }
            for ((backupName, backupModel) in cloudBackupModels) {
                try {
                    return@withContext inferQuickRead(backupModel, bitmap, backupName, true)
                } catch (backupError: Exception) {
                    if (backupError is kotlinx.coroutines.CancellationException) throw backupError
                    lastError = backupError
                    Log.w(TAG, "Backup cloud read failed ($backupName): ${backupError.message}", backupError)
                }
            }
            error(formatHybridError(lastError))
        }
    }

    internal fun formatHybridError(error: Throwable?): String {
        val raw = generateSequence(error) { it.cause }
            .mapNotNull { it.message?.takeIf(String::isNotBlank) }
            .joinToString(" | ")
        return when {
            raw.contains("genai config not found", ignoreCase = true) ||
                raw.contains("error-genai-config-not-found", ignoreCase = true) ->
                "Firebase AI Logic is not enabled for this project yet."
            raw.contains("app check", ignoreCase = true) ||
                raw.contains("appcheck", ignoreCase = true) ||
                raw.contains("UNAUTHENTICATED", ignoreCase = true) ||
                raw.contains("401") ||
                raw.contains("403") ->
                "Firebase App Check rejected this device's debug build. Register its DebugAppCheckProvider UUID in Firebase Console or test Hybrid Quick Read on the Live Web App."
            raw.isNotBlank() ->
                "Firebase AI Logic failed: ${raw.take(220)}"
            else ->
                "Hybrid inference could not read this Shot"
        }
    }

    private suspend fun inferQuickRead(
        model: GenerativeModel,
        bitmap: Bitmap,
        defaultCloudModel: String,
        forceInCloud: Boolean,
    ): QuickRead {
        val started = SystemClock.elapsedRealtime()
        val response = model.generateContent(
            content {
                image(bitmap)
                text(QUICK_READ_PROMPT)
            }
        )
        val elapsedMs = (SystemClock.elapsedRealtime() - started).toInt().coerceAtLeast(0)
        val source = when (response.inferenceSource) {
            InferenceSource.ON_DEVICE -> "on_device"
            InferenceSource.IN_CLOUD -> "in_cloud"
            else -> if (forceInCloud) "in_cloud" else "unknown"
        }
        val modelName = if (source == "on_device") {
            ON_DEVICE_MODEL
        } else {
            response.modelVersion?.takeIf(String::isNotBlank) ?: defaultCloudModel
        }
        val rawText = response.text.orEmpty()
        val parsed = parsePayload(rawText)
        return QuickRead(
            impression = parsed.impression.ifBlank { rawText.trim().take(280) },
            techniques = parsed.techniques.take(3),
            mood = parsed.mood,
            inferenceSource = source,
            model = modelName,
            latencyMs = elapsedMs,
        )
    }

    private fun parsePayload(rawText: String): QuickReadPayload {
        val cleaned = rawText
            .replace(Regex("```json\\s*"), "")
            .replace(Regex("```\\s*"), "")
            .trim()
        val jsonBlock = Regex("\\{[\\s\\S]*\\}").find(cleaned)?.value ?: cleaned
        return runCatching { json.decodeFromString<QuickReadPayload>(jsonBlock) }
            .getOrElse { QuickReadPayload() }
    }

    private fun decodeSampledBitmap(
        imageBytes: ByteArray,
        maxEdge: Int,
    ): Bitmap? {
        if (imageBytes.isEmpty()) return null
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(imageBytes, 0, imageBytes.size, bounds)
        val largest = max(bounds.outWidth, bounds.outHeight)
        if (largest <= 0) return null
        var sample = 1
        while (largest / sample > maxEdge * 2) {
            sample *= 2
        }
        val opts = BitmapFactory.Options().apply { inSampleSize = sample }
        return BitmapFactory.decodeByteArray(imageBytes, 0, imageBytes.size, opts)
    }

    private fun decodeSampledBitmap(
        openStream: () -> InputStream?,
        maxEdge: Int,
    ): Bitmap? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        val boundsStream = openStream() ?: return null
        boundsStream.use { BitmapFactory.decodeStream(it, null, bounds) }
        val largest = max(bounds.outWidth, bounds.outHeight)
        if (largest <= 0) return null
        var sample = 1
        while (largest / sample > maxEdge * 2) {
            sample *= 2
        }
        val opts = BitmapFactory.Options().apply { inSampleSize = sample }
        return openStream()?.use { BitmapFactory.decodeStream(it, null, opts) }
    }

    val isAvailable: Boolean get() = initialized && generativeModel != null

    private const val QUICK_READ_PROMPT = """You are a photography companion for a hobbyist phone photographer.
Look at this Shot and return ONLY valid JSON with:
{
  "impression": "One concise sentence about the strongest visible photographic decision",
  "techniques": ["up to 3 ids from: rule_of_thirds, centre_composition, horizon_placement, leading_lines, fill_the_frame, negative_space, frame_within_frame, symmetry, reflections, layering, patterns, break_the_pattern, diagonals, low_angle, high_angle, silhouette, minimalism, juxtaposition, rule_of_odds, eye_contact_portrait, golden_hour, blue_hour, backlight, rim_light, window_light, rembrandt, split_light, hard_light, soft_light, high_key, low_key, chiaroscuro, dappled_light, fill_flash, shallow_dof, deep_dof, freeze_action, motion_blur, panning, long_exposure, wide_angle, telephoto_compression, normal_portrait, macro, bokeh_balls, monochrome, complementary, single_accent, warm_cool, muted_palette, colour_blocking"],
  "mood": "one word"
}
Never assign a numerical grade or score. Be honest and specific to this frame."""
}
