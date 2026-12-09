<script setup lang="ts">
import { onMounted } from 'vue'
import { RouterView } from 'vue-router'
import AppRail from './components/AppRail.vue'
import LoginView from './components/LoginView.vue'
import NewQuizDialog from './components/NewQuizDialog.vue'
import { t } from './i18n'
import { checkSession, currentUser, sessionChecked } from './composables/useAuth'

onMounted(checkSession)
</script>

<template>
  <p v-if="!sessionChecked" class="hint app-loading">{{ t('auth.checking') }}</p>
  <LoginView v-else-if="!currentUser" />
  <template v-else>
    <div class="app-shell">
      <AppRail :username="currentUser.username" />
      <main class="app-main">
        <RouterView />
      </main>
    </div>
    <NewQuizDialog />
  </template>
</template>
