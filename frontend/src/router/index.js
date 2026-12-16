import { createRouter, createWebHistory } from 'vue-router'
import DashboardLayout from '../components/layout/DashboardLayout.vue'
import HomeView from '../views/HomeView.vue'
import LFGFeedView from '../views/LFGFeedView.vue'
import LoginView from '../views/LoginView.vue'
import AuthCallbackView from '../views/AuthCallbackView.vue'
import ClanView from '../views/ClanView.vue'
import ProfileView from '../views/ProfileView.vue'
import OnboardingView from '../views/OnboardingView.vue'
import { useAuthStore } from '../stores/auth'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/login', name: 'login', component: LoginView },
    { path: '/auth/callback', name: 'auth-callback', component: AuthCallbackView },
    {
      path: '/',
      component: DashboardLayout,
      // ВАЖНО: тут больше нет meta.requiresAuth
      children: [
        { path: '', name: 'home', component: HomeView },
        { path: 'lfg', name: 'lfg', component: LFGFeedView },
        { path: 'lfg/:id', name: 'lfg-lobby', component: () => import('../views/LFGLobbyView.vue') },
        { path: 'onboarding', name: 'onboarding', component: OnboardingView, meta: { requiresAuth: true } },
        { path: 'clans', name: 'clans', component: ClanView },
        { path: 'profile', name: 'profile', component: ProfileView, meta: { requiresAuth: true } },
        {
          path: 'players/guest/:game/:externalId',
          name: 'guest-profile',
          component: () => import('../views/GuestProfileView.vue'),
        },
        {
          path: 'players/:id',
          name: 'player-profile',
          component: () => import('../views/PublicProfileView.vue'),
        },
        {
          path: 'compare',
          name: 'compare',
          component: () => import('../views/CompareView.vue'),
          meta: { requiresAuth: true },
        },
        {
          path: 'leaderboard',
          name: 'leaderboard',
          component: () => import('../views/LeaderboardPage.vue'),
        },
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  const authStore = useAuthStore()

  // Всегда пробуем восстановить пользователя по cookie (например, после F5),
  // если в ссторе ещё нет данных о пользователе.
  if (!authStore.user) {
    try {
      await authStore.init()
    } catch {
      // Сессии нет — роутер сам перенаправит на логин при необходимости
    }
  }

  if (
    authStore.isAuthenticated &&
    authStore.user &&
    authStore.user.onboarding_step != null &&
    authStore.user.onboarding_step < 4 &&
    to.name !== 'onboarding'
  ) {
    return { name: 'onboarding' }
  }

  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    authStore.requireAuth('Войди через Steam, чтобы открыть эту страницу.')
    return { name: 'home' }
  }
})

export default router
