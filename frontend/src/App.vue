<template>
  <n-config-provider :theme-overrides="themeOverrides">
    <n-message-provider>
      <div class="app-shell">
        <header class="app-header">
          <div class="brand" @click="goHome">📖 文言文背诵</div>
          <div v-if="currentArticle" class="header-title">{{ currentArticle.title }}</div>
          <n-button v-if="currentArticleId" quaternary size="small" @click="goHome">
            返回列表
          </n-button>
        </header>

        <main class="app-main">
          <ArticleListPage
            v-if="!currentArticleId"
            @open="openArticle"
          />
          <TrainingPage
            v-else
            :article-id="currentArticleId"
            :article="currentArticle"
            @deleted="goHome"
          />
        </main>
      </div>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { ref, computed, provide } from "vue";
import { NConfigProvider, NMessageProvider, NButton } from "naive-ui";
import ArticleListPage from "./pages/ArticleListPage.vue";
import TrainingPage from "./pages/TrainingPage.vue";

const currentArticleId = ref(null);
const currentArticle = ref(null);

function openArticle(article) {
  currentArticleId.value = article.id;
  currentArticle.value = article;
}

function goHome() {
  currentArticleId.value = null;
  currentArticle.value = null;
}

const themeOverrides = {
  common: {
    primaryColor: "#6366f1",
    primaryColorHover: "#818cf8",
    primaryColorPressed: "#4f46e5",
    borderRadius: "16px",
    fontFamily: "'Inter', sans-serif"
  },
};
</script>

<style scoped>
.app-shell {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.app-header {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px 32px;
  background: rgba(255, 255, 255, 0.6);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.8);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.03);
  position: sticky;
  top: 0;
  z-index: 10;
}

.brand {
  font-weight: 700;
  font-size: 18px;
  letter-spacing: 0.5px;
  cursor: pointer;
  user-select: none;
  background: linear-gradient(135deg, #4f46e5 0%, #3b82f6 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}

.header-title {
  flex: 1;
  color: var(--muted);
  font-size: 14px;
}

.app-main {
  flex: 1;
  overflow: auto;
  padding: 24px;
}
</style>
