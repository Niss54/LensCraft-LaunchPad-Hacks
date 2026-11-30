package com.shoots.app.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.background
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shoots.app.Amber
import com.shoots.app.Hairline
import com.shoots.app.Ink
import com.shoots.app.MutedWhite
import com.shoots.app.WarmWhite

@Composable
fun SignInScreen(
    busy: Boolean,
    error: String,
    judgeDemoEnabled: Boolean,
    onSignIn: () -> Unit,
    onSignInJudge: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    var showJudgePasscode by remember { mutableStateOf(false) }
    var judgePasscode by remember { mutableStateOf("") }

    Column(
        Modifier
            .fillMaxSize()
            .background(Ink)
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        ScreenTitle(
            "LensCraft",
            "Learn to see like yourself.",
            "LensCraft learns from every Shot, offers one personal Experiment, and tracks what changes.",
        )
        Spacer(Modifier.height(34.dp))
        Text("WHAT IT DOES", color = MutedWhite, fontSize = 10.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(9.dp))
        Text(
            "Your phone stays your camera. LensCraft quietly reads future Camera Shots, remembers the decisions you repeat, and compares Experiments with your own Keepers.",
            color = WarmWhite,
            fontSize = 15.sp,
            lineHeight = 22.sp,
        )
        Spacer(Modifier.height(24.dp))
        MessageBanner(error, true, onDismiss)
        if (error.isNotBlank()) Spacer(Modifier.height(14.dp))
        PrimaryAction(if (busy) "Signing in…" else "Continue with Google", enabled = !busy, onClick = onSignIn)
        if (judgeDemoEnabled) {
            Spacer(Modifier.height(12.dp))
            SecondaryAction(
                if (showJudgePasscode) "Hide Judge Demo Access" else "Judge Demo Access (Passcode)",
                enabled = !busy,
                onClick = { showJudgePasscode = !showJudgePasscode },
            )
            AnimatedVisibility(visible = showJudgePasscode) {
                Column(Modifier.padding(top = 12.dp)) {
                    InkCard {
                        Text(
                            "REVIEWER DEMO ACCESS",
                            color = Amber,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(
                            "Sign in with the judge passcode from Testing Credentials without connecting a Google account.",
                            color = MutedWhite,
                            fontSize = 12.sp,
                            lineHeight = 17.sp,
                        )
                        Spacer(Modifier.height(10.dp))
                        OutlinedTextField(
                            value = judgePasscode,
                            onValueChange = { judgePasscode = it },
                            enabled = !busy,
                            singleLine = true,
                            label = { Text("Judge passcode") },
                            visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            keyboardActions = KeyboardActions(
                                onDone = { if (!busy && judgePasscode.isNotBlank()) onSignInJudge(judgePasscode) }
                            ),
                            shape = RoundedCornerShape(12.dp),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = Amber,
                                unfocusedBorderColor = Hairline,
                                focusedTextColor = WarmWhite,
                                unfocusedTextColor = WarmWhite,
                                focusedLabelColor = Amber,
                                unfocusedLabelColor = MutedWhite,
                                cursorColor = Amber,
                            ),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Spacer(Modifier.height(10.dp))
                        PrimaryAction(
                            if (busy) "Signing in…" else "Sign in as Judge",
                            enabled = !busy && judgePasscode.isNotBlank(),
                            onClick = { onSignInJudge(judgePasscode) },
                        )
                    }
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        Text(
            "Drive is not connected by signing in. You can grant it separately later.",
            color = MutedWhite,
            fontSize = 12.sp,
            lineHeight = 17.sp,
        )
    }
}
