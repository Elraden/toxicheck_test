import { watch } from "vue";
import { browserSession } from "@/services/userSession";
import { rememberNavigation, discardCatalogScroll } from "./navigationContext";
import { createRouter, createWebHistory } from "vue-router";
import SplashView from "./views/SplashView.vue";
import WelcomeView from "./views/WelcomeView.vue";
import HomeView from "./views/HomeView.vue";
import AppLayout from "./layouts/AppLayout.vue";
import HistoryScreen from "./views/HistoryScreen.vue";
import KnowledgeView from "./views/KnowledgeView.vue";
import IngredientView from "./views/IngredientView.vue";
import PreferencesScreen from "./views/PreferencesScreen.vue";
import ScannerView from "./views/ScannerView.vue";
import ProductResultView from "./views/ProductResultView.vue";
import AdminView from "./views/AdminView.vue";

export const router = createRouter({
  routes: [
  { path: '/admin/login', redirect: { name: 'admin' } },
  {
    path: "/",
    name: "splash",
    component: SplashView
  },
  {
     path: "/welcome",
     name: "welcome",
     component: WelcomeView
  },
  {
    path: "/home",
    redirect: { name: "home" }
  },
  {
    path: "/history",
    redirect: { name: "history" }
  },
  {
    path: "/scan",
    redirect: { name: "scan" }
  },
  {
    path: "/result/:barcode?",
    redirect: (to) => ({
      name: "scan-result",
      params: to.params
    })
  },
  {
    path: "/compare",
    redirect: { name: "knowledge" }
  },
  {
    path: "/knowledge",
    redirect: { name: "knowledge" }
  },
  {
    path: "/preferences",
    redirect: { name: "preferences" }
  },
  {
    path: "/app",
    component: AppLayout,
    children: [
      {path:'research/invitation',name:'research-invitation',component:()=>import('./views/ResearchTasksView.vue')},
      {path:'research/tasks/:enrollmentId',name:'research-tasks',component:()=>import('./views/ResearchTasksView.vue')},
      { path: "admin/ocr-review", name: "ocr-review", component: () => import("@/views/OcrReviewView.vue") },
      { path: 'admin', name: 'admin', component: AdminView },
      { path: 'admin/orchestration', name: 'orchestration', component: () => import('./views/OrchestrationExperimentView.vue') },
      { path: 'research', alias: '/research', name: 'research', component: () => import('./views/ResearchView.vue') },
      { path: 'research/:runId', alias: '/research/:runId', name: 'research-run', component: () => import('./views/ResearchRunView.vue') },
      { path: 'admin/research', name: 'research-admin', component: () => import('./views/ResearchAdminView.vue') },
      {
      path: '',
      redirect: { name: "home"}
      },
      {
        path: "home",
        name: "home",
        component: HomeView
      },
      {
        path: "history",
        name: "history",
        component: HistoryScreen
      },
      {
        path: "scan",
        name: "scan",
        component: ScannerView
      },
      {
        path: "result/:barcode?",
        name: "scan-result",
        component: ProductResultView
      },
      {
        path: "compare",
        name: "compare",
        redirect: { name: "knowledge" }
      },
      {
        path: "knowledge",
        name: "knowledge",
        component: KnowledgeView
      },
      {
        path: "knowledge/:id",
        name: "ingredient",
        component: IngredientView
      },
      {
        path: "preferences",
        name: "preferences",
        component: PreferencesScreen
      },
    ]
  }

],
  history: createWebHistory(),
  scrollBehavior(_to, _from, savedPosition) {
    if (savedPosition && _to.name === 'knowledge') discardCatalogScroll();
    return savedPosition || { top: 0 };
  }
});

router.afterEach((to, from, failure) => { if (!failure) rememberNavigation(to, from); });

// Remove owner-specific catalog query from the active URL on identity change.
watch(() => browserSession.value?.user?.id, (id, previous) => {
  if (!previous || id === previous) return;
  const current = router.currentRoute.value;
  if (current.name === 'knowledge' || current.name === 'ingredient') {
    void router.replace({ name: 'knowledge' });
  }
}, { flush: 'sync' });
