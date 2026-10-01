package com.example

import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.ui.screens.DiaryMainScreen
import com.example.ui.screens.UnlockScreen
import com.example.ui.theme.MyDiaryTheme
import com.example.viewmodel.DiaryViewModel

class MainActivity : FragmentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val viewModel: DiaryViewModel = viewModel()
            val themeMode by viewModel.themeMode.collectAsState()

            MyDiaryTheme(themeMode = themeMode) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val isLocked by viewModel.isLocked.collectAsState()

                    if (isLocked) {
                        UnlockScreen(viewModel = viewModel)
                    } else {
                        DiaryMainScreen(viewModel = viewModel)
                    }
                }
            }
        }
    }
}
