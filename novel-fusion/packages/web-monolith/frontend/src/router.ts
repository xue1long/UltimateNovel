import { createRouter, createWebHistory } from "vue-router";
import HomeView from "./views/HomeView.vue";
import ProjectsView from "./views/ProjectsView.vue";
import ProjectDetailView from "./views/ProjectDetailView.vue";
import ChapterEditView from "./views/ChapterEditView.vue";
import AgentsView from "./views/AgentsView.vue";
import QualityView from "./views/QualityView.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "home", component: HomeView },
    { path: "/projects", name: "projects", component: ProjectsView },
    { path: "/projects/:id", name: "project-detail", component: ProjectDetailView, props: true },
    { path: "/chapters/:id", name: "chapter-edit", component: ChapterEditView, props: true },
    { path: "/agents", name: "agents", component: AgentsView },
    { path: "/quality", name: "quality", component: QualityView },
  ],
});