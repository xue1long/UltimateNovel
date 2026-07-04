<script setup lang="ts">
import { RouterLink, RouterView } from "vue-router";
</script>

<template>
  <div class="layout">
    <header class="topbar">
      <h1 class="brand">novel-fusion</h1>
      <nav class="nav">
        <RouterLink to="/">Home</RouterLink>
        <RouterLink to="/projects">Projects</RouterLink>
        <RouterLink to="/agents">Agents</RouterLink>
        <RouterLink to="/quality">Quality</RouterLink>
      </nav>
    </header>
    <main class="main">
      <RouterView />
    </main>
    <footer class="footer">
      <span>Phase 4 W2 · Vue 3 + FastAPI</span>
    </footer>
  </div>
</template>