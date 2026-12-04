<script>
import { mapActions } from 'pinia'

import { useAuthStore } from '@/stores/auth'

export default {
  name: 'LoginPage',
  data() {
    return {
      config: { google: false, dev_login: false, judge_demo: false },
      configLoaded: false,
      email: '',
      error: '',
      passcode: '',
      judgeExpanded: false,
      judgeError: '',
      judgeBusy: false,
    }
  },
  async created() {
    try {
      this.config = { google: false, dev_login: false, judge_demo: false, ...(await this.fetchConfig()) }
    } catch {
      this.config = { google: true, dev_login: false, judge_demo: false }
    } finally {
      this.configLoaded = true
    }
  },
  methods: {
    ...mapActions(useAuthStore, ['login', 'fetchConfig', 'devLogin', 'judgeLogin']),
    async submitDevLogin() {
      this.error = ''
      try {
        await this.devLogin(this.email.trim())
        this.$router.push({ name: 'now' })
      } catch (error) {
        this.error = error.message
      }
    },
    async submitJudgeLogin() {
      this.judgeError = ''
      this.judgeBusy = true
      try {
        await this.judgeLogin(this.passcode.trim())
        this.$router.push({ name: 'now' })
      } catch (error) {
        this.judgeError = error.message
      } finally {
        this.judgeBusy = false
      }
    },
  },
}
</script>

<template>
  <div class="page-shell flex min-h-screen items-center py-10 sm:py-16">
    <div class="grid w-full gap-10 lg:grid-cols-[1.1fr_0.9fr] lg:items-center lg:gap-20">
      <section>
        <p class="eyebrow text-accent">LensCraft</p>
        <h1 class="mt-4 max-w-xl t-hero sm:text-[54px]">Learn to see like yourself.</h1>
        <p class="mt-5 max-w-lg text-[17px] leading-7 text-neutral-300">
          LensCraft learns from every Shot, offers one personal Experiment, and tracks what changes.
        </p>

        <div class="mt-9 grid gap-3 sm:grid-cols-3 lg:max-w-2xl">
          <div class="surface-soft p-4">
            <p class="eyebrow">Notice</p>
            <p class="mt-2 text-sm leading-5 text-neutral-300">Patterns across your own Shots</p>
          </div>
          <div class="surface-soft p-4">
            <p class="eyebrow">Try</p>
            <p class="mt-2 text-sm leading-5 text-neutral-300">One bounded Experiment</p>
          </div>
          <div class="surface-soft p-4">
            <p class="eyebrow">Remember</p>
            <p class="mt-2 text-sm leading-5 text-neutral-300">Only Change the Evidence supports</p>
          </div>
        </div>
      </section>

      <section class="surface p-5 sm:p-7">
        <p class="eyebrow">Continue your Journey</p>
        <h2 class="mt-3 text-2xl font-semibold tracking-[-0.03em] text-paper">Your archive becomes the memory.</h2>
        <p class="mt-3 t-body">
          Sign in to reconnect the Shots, Experiments, Keeper signals, and Evidence already tied to you.
        </p>

        <button v-if="config.google" class="btn mt-7 w-full" @click="login">
          Continue with Google
        </button>

        <div v-if="config.judge_demo" class="mt-5 border-t border-edge pt-5">
          <button
            type="button"
            class="btn-quiet w-full"
            data-testid="judge-demo-toggle"
            @click="judgeExpanded = !judgeExpanded"
          >
            {{ judgeExpanded ? 'Hide Judge Demo Access' : 'Judge Demo Access (Passcode)' }}
          </button>

          <form v-if="judgeExpanded" class="mt-4" @submit.prevent="submitJudgeLogin">
            <p class="eyebrow text-accent">LaunchPad Hacks Reviewer Session</p>
            <p class="mt-1.5 t-meta">
              Enter the passcode from Testing Credentials to test uploads, Agent Runs, and Firebase AI Logic without Google sign-in.
            </p>
            <p class="mt-2 t-meta">
              This is a shared reviewer workspace. Use only non-sensitive demonstration images;
              other reviewers can see and change its records.
            </p>
            <input
              v-model="passcode"
              type="password"
              autocomplete="one-time-code"
              placeholder="Enter judge access code"
              class="mt-3 w-full rounded-xl border border-edge bg-panel-2 px-4 py-3 text-[15px] text-paper outline-none transition placeholder:text-muted focus:border-accent"
            />
            <button
              type="submit"
              :disabled="judgeBusy || !passcode.trim()"
              class="btn mt-3 w-full"
            >
              {{ judgeBusy ? 'Signing in…' : 'Enter Judge Demo' }}
            </button>
            <p v-if="judgeError" class="mt-3 t-meta text-bad" role="alert">{{ judgeError }}</p>
          </form>
        </div>

        <form v-if="config.dev_login" class="mt-6 border-t border-edge pt-6" @submit.prevent="submitDevLogin">
          <p class="eyebrow text-accent">Local development</p>
          <p class="mt-2 t-meta">OAuth is unavailable here. This email creates a local session only.</p>
          <input
            v-model="email"
            type="email"
            placeholder="you@example.com"
            class="mt-4 w-full rounded-xl border border-edge bg-panel-2 px-4 py-3 text-[15px] text-paper outline-none transition placeholder:text-muted focus:border-accent"
          />
          <button type="submit" :disabled="!email.includes('@')" class="btn mt-3 w-full">Enter LensCraft</button>
          <p v-if="error" class="mt-3 t-meta text-bad">{{ error }}</p>
        </form>

        <p v-if="configLoaded && !config.google && !config.dev_login && !config.judge_demo" class="mt-7 rounded-xl border border-bad/40 bg-bad/10 p-4 t-body text-bad">
          No sign-in method is configured. Set GOOGLE_CLIENT_ID, JUDGE_ACCESS_CODE, or ALLOW_DEV_LOGIN=true for local development.
        </p>

        <p class="mt-6 border-t border-edge pt-5 t-meta">
          LensCraft does not grade your eye. It separates measured Evidence, model opinion, and the Shots you choose to keep.
        </p>
        <p class="mt-2 t-meta">
          <a href="/privacy" class="hover:text-paper">Privacy Policy</a>
          <span class="mx-2 text-edge-strong">·</span>
          <a href="/terms" class="hover:text-paper">Terms of Service</a>
        </p>
      </section>
    </div>
  </div>
</template>
