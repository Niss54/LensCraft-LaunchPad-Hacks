package com.shoots.app

import android.Manifest
import android.content.ClipData
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shoots.app.data.DeconstructionDto
import com.shoots.app.identity.DriveAuthorization
import com.shoots.app.media.StoryMediaSaver
import com.shoots.app.phone.MediaAccess
import com.shoots.app.ui.AppActions
import com.shoots.app.ui.MainViewModel
import com.shoots.app.ui.ShootsApp
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    private val viewModel: MainViewModel by viewModels()
    private val deepRoute = MutableStateFlow("")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        deepRoute.value = routeFrom(intent)
        enableEdgeToEdge()
        setContent {
            ShootsTheme {
                val scope = rememberCoroutineScope()
                val currentDeepRoute by deepRoute.collectAsStateWithLifecycle()
                val access by viewModel.mediaAccess.collectAsStateWithLifecycle()
                var cameraSessionId by remember { mutableStateOf("") }
                var pickerSessionId by remember { mutableStateOf("") }
                var pickerSourceRole by remember { mutableStateOf("mine") }
                var chooseSourceRole by remember { mutableStateOf(false) }
                var chooseSourceLocation by remember { mutableStateOf(false) }
                var documentSourceRole by remember { mutableStateOf("mine") }
                var notificationsGranted by remember { mutableStateOf(hasNotificationPermission()) }
                var pendingStorySave by remember { mutableStateOf<DeconstructionDto?>(null) }
                val drive = remember { DriveAuthorization(this) }

                fun persistStory(draft: DeconstructionDto) {
                    scope.launch {
                        runCatching {
                            val files = viewModel.cacheDeconstructionPages(draft)
                            withContext(Dispatchers.IO) {
                                StoryMediaSaver.save(this@MainActivity, draft, files)
                            }
                        }.onSuccess { saved ->
                            viewModel.notice.value =
                                "$saved story ${if (saved == 1) "page" else "pages"} saved to Pictures/LensCraft"
                        }.onFailure {
                            viewModel.error.value = it.message ?: "Could not save this story"
                        }
                    }
                }

                val picker = rememberLauncherForActivityResult(
                    ActivityResultContracts.PickMultipleVisualMedia(50)
                ) { uris ->
                    val session = pickerSessionId
                    val sourceRole = pickerSourceRole
                    pickerSessionId = ""
                    pickerSourceRole = "mine"
                    if (uris.isNotEmpty()) {
                        scope.launch { viewModel.stageSelected(uris, session, sourceRole) }
                    }
                }
                val documentPicker = rememberLauncherForActivityResult(
                    ActivityResultContracts.OpenMultipleDocuments()
                ) { uris ->
                    val sourceRole = documentSourceRole
                    documentSourceRole = "mine"
                    if (uris.isNotEmpty()) {
                        scope.launch { viewModel.stageSelected(uris, sourceRole = sourceRole) }
                    }
                }
                val camera = rememberLauncherForActivityResult(
                    ActivityResultContracts.StartActivityForResult()
                ) {
                    val session = cameraSessionId
                    cameraSessionId = ""
                    if (session.isNotBlank()) {
                        scope.launch {
                            viewModel.finishCameraVisit(session)
                            if (access == MediaAccess.SELECTED) {
                                pickerSessionId = session
                                pickerSourceRole = "mine"
                                picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                            }
                        }
                    } else if (access == MediaAccess.SELECTED) {
                        pickerSessionId = ""
                        pickerSourceRole = "mine"
                        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    } else {
                        scope.launch { viewModel.finishFreeCameraVisit() }
                    }
                }
                val mediaPermission = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestMultiplePermissions()
                ) {
                    viewModel.permissionChanged()
                }
                val notificationPermission = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestPermission()
                ) { granted ->
                    notificationsGranted = granted
                    if (granted) scope.launch { viewModel.registerNotificationsIfAvailable() }
                }
                val storyWritePermission = rememberLauncherForActivityResult(
                    ActivityResultContracts.RequestPermission(),
                ) { granted ->
                    val draft = pendingStorySave
                    pendingStorySave = null
                    if (granted && draft != null) {
                        persistStory(draft)
                    } else if (!granted) {
                        viewModel.error.value = "Storage access is needed to save this story"
                    }
                }
                val driveResolution = rememberLauncherForActivityResult(
                    ActivityResultContracts.StartIntentSenderForResult()
                ) { result ->
                    scope.launch {
                        runCatching { drive.finish(result.data) }
                            .onSuccess { viewModel.connectDrive(it) }
                            .onFailure { viewModel.error.value = it.message ?: "Drive authorization stopped" }
                    }
                }

                fun launchCamera(sessionId: String = "") {
                    cameraSessionId = sessionId
                    runCatching {
                        camera.launch(Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA))
                    }.onFailure {
                        cameraSessionId = ""
                        viewModel.error.value = "No system camera is available"
                    }
                }

                if (chooseSourceRole) {
                    AlertDialog(
                        onDismissRequest = { chooseSourceRole = false },
                        title = { Text("What are you adding?") },
                        text = {
                            Text(
                                "My Shots change your learning record. Inspiration stays separate " +
                                    "and is only a reference."
                            )
                        },
                        confirmButton = {
                            TextButton(
                                onClick = {
                                    chooseSourceRole = false
                                    documentSourceRole = "mine"
                                    chooseSourceLocation = true
                                }
                            ) { Text("My Shots") }
                        },
                        dismissButton = {
                            TextButton(
                                onClick = {
                                    chooseSourceRole = false
                                    documentSourceRole = "inspiration"
                                    chooseSourceLocation = true
                                }
                            ) { Text("Inspiration") }
                        },
                    )
                }

                if (chooseSourceLocation) {
                    AlertDialog(
                        onDismissRequest = { chooseSourceLocation = false },
                        title = { Text("Where are the images?") },
                        text = {
                            Text(
                                "Use Gallery for images on this phone. Use Files or Google Drive " +
                                    "to choose from a document provider."
                            )
                        },
                        confirmButton = {
                            TextButton(
                                onClick = {
                                    chooseSourceLocation = false
                                    pickerSessionId = ""
                                    pickerSourceRole = documentSourceRole
                                    picker.launch(
                                        PickVisualMediaRequest(
                                            ActivityResultContracts.PickVisualMedia.ImageOnly
                                        )
                                    )
                                }
                            ) { Text("Phone gallery") }
                        },
                        dismissButton = {
                            TextButton(
                                onClick = {
                                    chooseSourceLocation = false
                                    documentPicker.launch(arrayOf("image/*"))
                                }
                            ) { Text("Files or Google Drive") }
                        },
                    )
                }

                ShootsApp(
                    viewModel,
                    AppActions(
                        signIn = { scope.launch { viewModel.signIn(this@MainActivity) } },
                        signInJudge = { passcode ->
                            scope.launch { viewModel.signInWithJudgePasscode(passcode) }
                        },
                        requestMedia = { mediaPermission.launch(mediaPermissions()) },
                        enableSource = { scope.launch { viewModel.enableFutureShots() } },
                        disableSource = { scope.launch { viewModel.disableFutureShots() } },
                        openFreeCamera = {
                            scope.launch {
                                if (viewModel.prepareFreeCameraVisit()) launchCamera()
                            }
                        },
                        chooseFreeShots = { chooseSourceRole = true },
                        requestExperiment = { force ->
                            scope.launch { viewModel.requestExperiment(force) }
                        },
                        requestExplore = { force, techniqueId ->
                            scope.launch { viewModel.requestExplore(force, techniqueId) }
                        },
                        startExperiment = { experimentId, variationId ->
                            scope.launch {
                                viewModel.reserveCaptureSession(experimentId, variationId)
                                    ?.let(::launchCamera)
                            }
                        },
                        startSavedDirection = { directionId ->
                            scope.launch {
                                viewModel.startExperimentDirection(directionId)
                                    ?.let { experimentId ->
                                        viewModel.reserveCaptureSession(experimentId)
                                    }
                                    ?.let(::launchCamera)
                            }
                        },
                        completeExplore = { experimentId ->
                            scope.launch { viewModel.completeExplore(experimentId) }
                        },
                        prepareDeconstruction = { sourceType, sourceId, revision, coverShotId ->
                            scope.launch {
                                viewModel.prepareDeconstruction(
                                    sourceType,
                                    sourceId,
                                    revision,
                                    coverShotId,
                                )
                            }
                        },
                        shareDeconstruction = { draft ->
                            scope.launch {
                                runCatching { viewModel.cacheDeconstructionPages(draft) }
                                    .onSuccess { files ->
                                        val uris = ArrayList(files.map { file ->
                                            FileProvider.getUriForFile(
                                                this@MainActivity,
                                                "$packageName.files",
                                                file,
                                            )
                                        })
                                        if (uris.isEmpty()) return@onSuccess
                                        val share = Intent(Intent.ACTION_SEND_MULTIPLE).apply {
                                            type = "image/jpeg"
                                            putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
                                            putExtra(Intent.EXTRA_TEXT, draft.suggestedCaption)
                                            clipData = ClipData.newUri(
                                                contentResolver,
                                                "LensCraft story",
                                                uris.first(),
                                            ).also { clips ->
                                                uris.drop(1).forEach { clips.addItem(ClipData.Item(it)) }
                                            }
                                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                        }
                                        startActivity(Intent.createChooser(share, "Share story"))
                                    }
                                    .onFailure {
                                        viewModel.error.value =
                                            it.message ?: "Could not prepare share files"
                                    }
                            }
                        },
                        saveDeconstruction = { draft ->
                            if (
                                Build.VERSION.SDK_INT < Build.VERSION_CODES.Q &&
                                ContextCompat.checkSelfPermission(
                                    this@MainActivity,
                                    Manifest.permission.WRITE_EXTERNAL_STORAGE,
                                ) != PackageManager.PERMISSION_GRANTED
                            ) {
                                pendingStorySave = draft
                                storyWritePermission.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                            } else {
                                persistStory(draft)
                            }
                        },
                        continueSession = ::launchCamera,
                        finishSession = { sessionId ->
                            scope.launch {
                                viewModel.finishCameraVisit(sessionId)
                                if (access == MediaAccess.SELECTED) {
                                    pickerSessionId = sessionId
                                    pickerSourceRole = "mine"
                                    picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                                }
                            }
                        },
                        cancelSession = { scope.launch { viewModel.cancelCaptureSession(it) } },
                        importSessionAsFree = { scope.launch { viewModel.importSessionAsFree(it) } },
                        requestNotifications = {
                            if (Build.VERSION.SDK_INT >= 33) {
                                notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                            } else {
                                notificationsGranted = true
                                scope.launch { viewModel.registerNotificationsIfAvailable() }
                            }
                        },
                        connectDrive = {
                            scope.launch {
                                runCatching { drive.start() }
                                    .onSuccess { start ->
                                        when {
                                            start.resolution != null -> driveResolution.launch(
                                                IntentSenderRequest.Builder(start.resolution.intentSender).build()
                                            )
                                            start.serverCode.isNotBlank() -> viewModel.connectDrive(start.serverCode)
                                            else -> viewModel.error.value = "Google returned no Drive authorization"
                                        }
                                    }
                                    .onFailure { viewModel.error.value = it.message ?: "Drive authorization stopped" }
                            }
                        },
                        disconnectDrive = { scope.launch { viewModel.disconnectDrive() } },
                        openUrl = ::openUrl,
                        revoke = { scope.launch { viewModel.revoke(this@MainActivity) } },
                        deleteAccount = { scope.launch { viewModel.deleteAccount(this@MainActivity) } },
                    ),
                    notificationsGranted,
                    currentDeepRoute,
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        deepRoute.value = routeFrom(intent)
    }

    private fun openUrl(value: String) {
        runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(value))) }
            .onFailure { viewModel.error.value = "No app can open that link" }
    }

    private fun hasNotificationPermission(): Boolean =
        Build.VERSION.SDK_INT < 33 ||
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED

    private fun routeFrom(intent: Intent): String {
        val segments = intent.data?.pathSegments.orEmpty()
        return segments.dropWhile { it == "mobile" }.joinToString("/")
    }
}

private fun mediaPermissions(): Array<String> = when {
    Build.VERSION.SDK_INT >= 34 -> arrayOf(
        Manifest.permission.READ_MEDIA_IMAGES,
        Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED,
    )
    Build.VERSION.SDK_INT >= 33 -> arrayOf(Manifest.permission.READ_MEDIA_IMAGES)
    else -> arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
}
