/**
 * Firebase initialization, App Check, and AI Logic hybrid inference for LensCraft.
 *
 * Uses Firebase AI Logic SDK with `InferenceMode.PREFER_ON_DEVICE`:
 * - Runs locally on Gemini Nano (via Chrome's Prompt API) when available
 * - Automatically falls back to cloud Gemini Flash protected by Firebase App Check
 *
 * AGENTS.md: API calls only in store actions. This module provides the
 * initialized SDK helpers; Pinia stores invoke them.
 */

import { getApps, initializeApp } from 'firebase/app'
import { initializeAppCheck, ReCaptchaEnterpriseProvider } from 'firebase/app-check'
import {
  getAI,
  getGenerativeModel,
  GoogleAIBackend,
  InferenceMode,
  InferenceSource,
} from 'firebase/ai'

const CLOUD_FALLBACK_MODEL = 'gemini-3-flash-preview'
const SECONDARY_CLOUD_MODEL = 'gemini-3.5-flash-lite'
const ON_DEVICE_MODEL = 'gemini-nano'

const ALLOWED_STILL_TECHNIQUES = [
  'rule_of_thirds',
  'centre_composition',
  'horizon_placement',
  'leading_lines',
  'fill_the_frame',
  'negative_space',
  'frame_within_frame',
  'symmetry',
  'reflections',
  'layering',
  'patterns',
  'break_the_pattern',
  'diagonals',
  'low_angle',
  'high_angle',
  'silhouette',
  'minimalism',
  'juxtaposition',
  'rule_of_odds',
  'eye_contact_portrait',
  'golden_hour',
  'blue_hour',
  'backlight',
  'rim_light',
  'window_light',
  'rembrandt',
  'split_light',
  'hard_light',
  'soft_light',
  'high_key',
  'low_key',
  'chiaroscuro',
  'dappled_light',
  'fill_flash',
  'shallow_dof',
  'deep_dof',
  'freeze_action',
  'motion_blur',
  'panning',
  'long_exposure',
  'wide_angle',
  'telephoto_compression',
  'normal_portrait',
  'macro',
  'bokeh_balls',
  'monochrome',
  'complementary',
  'single_accent',
  'warm_cool',
  'muted_palette',
  'colour_blocking',
]

function readFirebaseConfig(env = import.meta.env) {
  return {
    apiKey: env?.VITE_FIREBASE_API_KEY || '',
    authDomain: env?.VITE_FIREBASE_AUTH_DOMAIN || '',
    projectId: env?.VITE_FIREBASE_PROJECT_ID || '',
    storageBucket: env?.VITE_FIREBASE_STORAGE_BUCKET || '',
    messagingSenderId: env?.VITE_FIREBASE_MESSAGING_SENDER_ID || '',
    appId: env?.VITE_FIREBASE_APP_ID || '',
  }
}

let firebaseApp = null
let appCheck = null
let hybridModel = null
let cloudModel = null
let secondaryCloudModel = null

const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]'])

export function isHybridConfigured(env = import.meta.env) {
  const cfg = readFirebaseConfig(env)
  return Boolean(cfg.apiKey && cfg.projectId && cfg.appId)
}

export async function probeEdgeHybridAvailability(host = globalThis) {
  const fallback = {
    edgeReady: false,
    status: 'unavailable',
    detail:
      'Edge Gemini Nano unavailable in this browser · Firebase App Check (reCAPTCHA Enterprise) routes automatically to Cloud Gemini.',
  }
  try {
    const api = host?.LanguageModel || host?.ai?.languageModel
    if (!api) return fallback
    const status =
      typeof api.availability === 'function'
        ? await api.availability()
        : typeof api.capabilities === 'function'
          ? (await api.capabilities())?.available
          : 'unavailable'
    const normalized = String(status || 'unavailable').toLowerCase()
    if (normalized === 'available' || normalized === 'readily') {
      return {
        edgeReady: true,
        status: normalized,
        detail:
          'Edge Gemini Nano Prompt API ready in this browser · Firebase App Check cloud fallback armed.',
      }
    }
    if (normalized === 'downloadable' || normalized === 'downloading' || normalized === 'after-download') {
      return {
        edgeReady: false,
        status: normalized,
        detail:
          'Gemini Nano weights are downloadable in this browser · Firebase App Check routes cleanly to Cloud Gemini.',
      }
    }
    return { ...fallback, status: normalized }
  } catch {
    return fallback
  }
}

export function resolveAppCheckDebugToken(
  env = import.meta.env,
  hostname = typeof window !== 'undefined' ? window.location.hostname : '',
) {
  const raw = String(env?.VITE_APPCHECK_DEBUG_TOKEN ?? '').trim()
  if (!raw || raw === 'false' || raw === '0') return undefined
  const hasSiteKey = Boolean(String(env?.VITE_RECAPTCHA_ENTERPRISE_SITE_KEY ?? '').trim())
  const normalizedHost = String(hostname || '').toLowerCase()
  if (hasSiteKey && !LOOPBACK_HOSTS.has(normalizedHost)) return undefined
  return raw === 'true' ? true : raw
}

function initFirebaseHybrid() {
  const config = readFirebaseConfig()
  if (!config.apiKey || !config.projectId || !config.appId) return null
  if (hybridModel) return hybridModel

  firebaseApp = getApps().length ? getApps()[0] : initializeApp(config)

  const debugToken = resolveAppCheckDebugToken(import.meta.env)
  if (debugToken && typeof self !== 'undefined') {
    self.FIREBASE_APPCHECK_DEBUG_TOKEN = debugToken
  }

  const siteKey = import.meta.env.VITE_RECAPTCHA_ENTERPRISE_SITE_KEY || ''
  if (siteKey || debugToken) {
    appCheck = initializeAppCheck(firebaseApp, {
      provider: new ReCaptchaEnterpriseProvider(siteKey || 'dev-debug-appcheck-key'),
      isTokenAutoRefreshEnabled: true,
    })
  }

  const ai = getAI(firebaseApp, { backend: new GoogleAIBackend() })

  // Firebase AI Logic HybridParams: configure onDeviceParams and inCloudParams separately.
  hybridModel = getGenerativeModel(ai, {
    mode: InferenceMode.PREFER_ON_DEVICE,
    inCloudParams: {
      model: CLOUD_FALLBACK_MODEL,
    },
    onDeviceParams: {
      createOptions: {
        expectedInputs: [{ type: 'text', languages: ['en'] }, { type: 'image' }],
        expectedOutputs: [{ type: 'text', languages: ['en'] }],
      },
    },
  })

  cloudModel = getGenerativeModel(ai, { model: CLOUD_FALLBACK_MODEL })
  secondaryCloudModel = [SECONDARY_CLOUD_MODEL, 'gemini-3.8-flash'].map((name) => ({
    name,
    model: getGenerativeModel(ai, { model: name }),
  }))
  return hybridModel
}

export function formatHybridError(error) {
  const message = String(error?.message || error || '')
  if (/genai config not found|error-genai-config-not-found/i.test(message)) {
    return 'Firebase AI Logic is not enabled for this project yet. Open Firebase Console -> Build -> AI Logic -> Get started (Gemini Developer API), then try again.'
  }
  if (/appcheck|app check|throttled|403/i.test(message)) {
    return 'Firebase App Check blocked this request. Check domain / debug token allowlisting in Firebase Console.'
  }
  return message || 'Hybrid quick read failed.'
}

export function getHybridInstances() {
  initFirebaseHybrid()
  return { firebaseApp, appCheck, hybridModel, cloudModel }
}

/**
 * Trigger on-device Gemini Nano download/warmup after a user gesture in Chrome.
 * Safe no-op when hybrid Firebase config is absent or browser lacks Prompt API.
 */
export async function warmupDeviceModel(onDownloadProgress) {
  const model = initFirebaseHybrid()
  if (!model) return false
  try {
    await model.initializeDeviceModel(onDownloadProgress)
    return true
  } catch {
    return false
  }
}

/**
 * Run a quick Shot read using Firebase AI Logic hybrid inference
 * (`PREFER_ON_DEVICE` -> Gemini Nano on-device, cloud Gemini fallback).
 *
 * Reads the SDK's authoritative `result.response.inferenceSource` rather than
 * asking the model where it ran.
 *
 * @param {Blob} imageBlob
 * @returns {Promise<{impression: string, techniques: string[], mood: string, inference_source: string, model: string, latency_ms: number}>}
 */
export async function quickShotRead(imageBlob) {
  const model = initFirebaseHybrid()
  if (!model) {
    throw new Error('Firebase AI Logic is not configured in frontend/.env')
  }

  const base64 = await blobToBase64(imageBlob)
  const mimeType = imageBlob.type || 'image/jpeg'
  const started = performance.now()
  const parts = [
    {
      inlineData: {
        mimeType,
        data: base64,
      },
    },
    {
      text: `You are a photography companion for a hobbyist phone photographer.
Look at this Shot and return ONLY valid JSON:
{
  "impression": "One concise sentence about the strongest photographic decision visible",
  "techniques": ["up to 3 ids from: ${ALLOWED_STILL_TECHNIQUES.join(', ')}"],
  "mood": "one word"
}
Never assign a numerical grade or score. Focus on what the photographer decided.`,
    },
  ]

  let result
  let usedCloudModel = CLOUD_FALLBACK_MODEL
  let usedBackup = false
  try {
    result = await model.generateContent(parts)
  } catch (primaryError) {
    const backups = Array.isArray(secondaryCloudModel) ? secondaryCloudModel : []
    let lastError = primaryError
    for (const backup of backups) {
      try {
        usedCloudModel = backup.name
        usedBackup = true
        result = await backup.model.generateContent(parts)
        lastError = null
        break
      } catch (backupError) {
        lastError = backupError
      }
    }
    if (lastError) throw lastError
  }

  const latency_ms = Math.max(0, Math.round(performance.now() - started))
  const sdkSource = result.response.inferenceSource
  const inference_source =
    sdkSource === InferenceSource.ON_DEVICE
      ? 'on_device'
      : sdkSource === InferenceSource.IN_CLOUD || usedBackup
        ? 'in_cloud'
        : 'unknown'

  const rawText = result.response.text()
  const parsed = parseQuickReadJson(rawText)

  return {
    impression: parsed.impression || rawText.trim().slice(0, 280),
    techniques: Array.isArray(parsed.techniques) ? parsed.techniques.slice(0, 3) : [],
    mood: parsed.mood || '',
    inference_source,
    model: inference_source === 'on_device' ? ON_DEVICE_MODEL : usedCloudModel,
    latency_ms,
  }
}

export function parseQuickReadJson(text) {
  try {
    const cleaned = String(text || '')
      .replace(/```json\s*/gi, '')
      .replace(/```\s*/g, '')
      .trim()
    const match = cleaned.match(/\{[\s\S]*\}/)
    return JSON.parse(match ? match[0] : cleaned)
  } catch {
    return { impression: '', techniques: [], mood: '' }
  }
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      const dataUrl = String(reader.result || '')
      resolve(dataUrl.split(',')[1] || '')
    }
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })
}
