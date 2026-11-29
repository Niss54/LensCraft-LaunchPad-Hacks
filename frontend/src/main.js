import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import './style.css'
import { getHybridInstances } from './firebase.js'

// Initialize Firebase App, App Check, and Firebase AI Logic when configured.
getHybridInstances()

createApp(App).use(createPinia()).use(router).mount('#app')
