import { createRouter, createWebHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import MaterialsView from './views/MaterialsView.vue'
import NewQuizView from './views/NewQuizView.vue'
import AttemptView from './views/AttemptView.vue'
import QuizView from './views/QuizView.vue'
import ResultsView from './views/ResultsView.vue'
import SettingsView from './views/SettingsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/settings', name: 'settings', component: SettingsView },
    { path: '/materials', name: 'materials', component: MaterialsView },
    { path: '/results', name: 'results', component: ResultsView },
    {
      path: '/results/:id(\\d+)',
      name: 'attempt',
      component: AttemptView,
      props: route => ({ id: Number(route.params.id) }),
    },
    { path: '/quizzes/new', name: 'new-quiz', component: NewQuizView },
    { path: '/quizzes/:id(\\d+)', name: 'quiz', component: QuizView, props: route => ({ id: Number(route.params.id) }) },
  ],
})
