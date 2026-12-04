import { describe, expect, it } from 'vitest'

import {
  formatHybridError,
  isHybridConfigured,
  parseQuickReadJson,
  probeEdgeHybridAvailability,
  resolveAppCheckDebugToken,
} from '@/firebase'

describe('firebase hybrid helper', () => {
  it('parses fenced and raw JSON quick-read responses', () => {
    const fenced = '```json\n{"impression":"Strong side light","techniques":["window_light"],"mood":"quiet"}\n```'
    expect(parseQuickReadJson(fenced)).toEqual({
      impression: 'Strong side light',
      techniques: ['window_light'],
      mood: 'quiet',
    })
    expect(parseQuickReadJson('not json at all')).toEqual({
      impression: '',
      techniques: [],
      mood: '',
    })
  })

  it('reports hybrid readiness from Firebase config cleanly', () => {
    expect(isHybridConfigured({})).toBe(false)
    expect(
      isHybridConfigured({
        VITE_FIREBASE_API_KEY: 'test-key',
        VITE_FIREBASE_PROJECT_ID: '',
        VITE_FIREBASE_APP_ID: '1:123:web:abc',
      }),
    ).toBe(false)
    expect(
      isHybridConfigured({
        VITE_FIREBASE_API_KEY: 'test-key',
        VITE_FIREBASE_PROJECT_ID: 'test-project',
        VITE_FIREBASE_APP_ID: '1:123:web:abc',
      }),
    ).toBe(true)
  })

  it('turns raw Firebase AI Logic config errors into clear guidance', () => {
    expect(
      formatHybridError(
        new Error(
          'AI: Error fetching from https://firebasevertexai.googleapis.com/... [400 ] Firebase AI Logic genai config not found. #error-genai-config-not-found',
        ),
      ),
    ).toMatch(/Firebase Console -> Build -> AI Logic/i)
    expect(formatHybridError(new Error('App Check throttled 403'))).toMatch(/App Check/i)
  })

  it('uses reCAPTCHA Enterprise cleanly in production even if debug token env is set', () => {
    const env = {
      VITE_RECAPTCHA_ENTERPRISE_SITE_KEY: '6Lf1-test-site-key',
      VITE_APPCHECK_DEBUG_TOKEN: 'true',
    }
    expect(resolveAppCheckDebugToken(env, 'lenscraft-launchpad.up.railway.app')).toBeUndefined()
    expect(resolveAppCheckDebugToken(env, 'localhost')).toBe(true)
    expect(resolveAppCheckDebugToken({ ...env, VITE_APPCHECK_DEBUG_TOKEN: 'uuid-1234' }, '127.0.0.1')).toBe('uuid-1234')
    expect(resolveAppCheckDebugToken({ ...env, VITE_APPCHECK_DEBUG_TOKEN: 'false' }, 'localhost')).toBeUndefined()
    expect(resolveAppCheckDebugToken({ VITE_APPCHECK_DEBUG_TOKEN: 'true' }, 'example.com')).toBe(true)
  })

  it('probes on-device Prompt API availability cleanly without throwing', async () => {
    const absent = await probeEdgeHybridAvailability({})
    expect(absent.edgeReady).toBe(false)
    expect(absent.detail).toMatch(/Firebase AI Logic uses cloud fallback/i)

    const ready = await probeEdgeHybridAvailability({
      LanguageModel: { availability: async () => 'available' },
    })
    expect(ready.edgeReady).toBe(true)
    expect(ready.detail).toMatch(/Gemini Nano Prompt API ready/i)

    const downloadable = await probeEdgeHybridAvailability({
      ai: { languageModel: { capabilities: async () => ({ available: 'after-download' }) } },
    })
    expect(downloadable.edgeReady).toBe(false)
    expect(downloadable.detail).toMatch(/downloadable/i)
  })
})
