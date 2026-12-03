import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import LoginPage from '@/pages/LoginPage.vue'

const StubNow = { template: '<div data-testid="now-page">Now</div>' }

async function mountLogin(fetchImpl) {
  vi.stubGlobal('fetch', vi.fn(fetchImpl))
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component: LoginPage },
      { path: '/', name: 'now', component: StubNow },
    ],
  })
  await router.push('/login')
  await router.isReady()

  const wrapper = mount(LoginPage, {
    global: { plugins: [pinia, router] },
  })
  await flushPromises()
  return { wrapper, router }
}

describe('LoginPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('hides judge demo controls when JUDGE_ACCESS_CODE is unset and links legal pages', async () => {
    const { wrapper } = await mountLogin(async (url) => {
      if (url === '/auth/config') {
        return new Response(JSON.stringify({ google: true, dev_login: false, judge_demo: false }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response('{}', { status: 404 })
    })

    expect(wrapper.text()).toContain('Continue with Google')
    expect(wrapper.find('[data-testid="judge-demo-toggle"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/privacy"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/terms"]').exists()).toBe(true)
  })

  it('does not flash configuration error before /auth/config resolves', async () => {
    let resolveFetch
    vi.stubGlobal('fetch', vi.fn(() => new Promise((resolve) => { resolveFetch = resolve })))
    const pinia = createPinia()
    setActivePinia(pinia)
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/login', name: 'login', component: LoginPage }],
    })
    await router.push('/login')
    await router.isReady()

    const wrapper = mount(LoginPage, { global: { plugins: [pinia, router] } })
    expect(wrapper.text()).not.toContain('No sign-in method is configured')

    resolveFetch(new Response(JSON.stringify({ google: true, dev_login: false, judge_demo: true }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    }))
    await flushPromises()
    expect(wrapper.find('[data-testid="judge-demo-toggle"]').exists()).toBe(true)
  })

  it('handles wrong passcode inline and enters /now on valid passcode', async () => {
    let signedIn = false
    const { wrapper, router } = await mountLogin(async (url, init) => {
      if (url === '/auth/config') {
        return new Response(JSON.stringify({ google: true, dev_login: false, judge_demo: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url === '/auth/judge-login') {
        const body = JSON.parse(init?.body || '{}')
        if (body.passcode !== 'JudgeSecret') {
          return new Response(JSON.stringify({ detail: 'Invalid judge access code' }), {
            status: 403,
            headers: { 'Content-Type': 'application/json' },
          })
        }
        signedIn = true
        return new Response(JSON.stringify({ id: 'judge-demo', email: 'judge@lenscraft.demo' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url === '/auth/me') {
        return signedIn
          ? new Response(JSON.stringify({ id: 'judge-demo', email: 'judge@lenscraft.demo' }), {
              status: 200,
              headers: { 'Content-Type': 'application/json' },
            })
          : new Response(JSON.stringify({ detail: 'not signed in' }), {
              status: 401,
              headers: { 'Content-Type': 'application/json' },
            })
      }
      return new Response('{}', { status: 404 })
    })

    await wrapper.find('[data-testid="judge-demo-toggle"]').trigger('click')
    await wrapper.find('input[type="password"]').setValue('WrongCode')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toContain('Invalid judge access code')
    expect(router.currentRoute.value.name).toBe('login')

    await wrapper.find('input[type="password"]').setValue('JudgeSecret')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('now')
  })
})
