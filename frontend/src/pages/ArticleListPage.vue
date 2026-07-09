<template>
  <div class="list-page">
    <div class="list-header">
      <h2>我的文章</h2>
      <n-button type="primary" @click="showImport = true">+ 导入新文章</n-button>
    </div>

    <n-spin :show="loading">
      <div v-if="articles.length === 0 && !loading" class="empty">
        还没有文章，点击右上角导入一篇文言文开始背诵吧。
      </div>
      <div class="grid">
        <n-card
          v-for="a in articles"
          :key="a.id"
          hoverable
          class="article-card"
          @click="open(a)"
        >
          <div class="card-title">{{ a.title }}</div>
          <div class="card-meta">{{ formatDate(a.created_at) }}</div>
          <n-button
            quaternary
            circle
            size="tiny"
            class="delete-btn"
            @click.stop="remove(a)"
          >
            ✕
          </n-button>
        </n-card>
      </div>
    </n-spin>

    <n-modal v-model:show="showImport" preset="card" title="导入新文章" style="width: 640px">
      <n-form :model="form" label-placement="top">
        <n-form-item label="标题">
          <n-input v-model:value="form.title" placeholder="例如：陋室铭" />
        </n-form-item>
        <n-form-item label="正文">
          <n-input
            v-model:value="form.raw_text"
            type="textarea"
            placeholder="粘贴文言文原文……"
            :autosize="{ minRows: 8, maxRows: 16 }"
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <div class="modal-footer">
          <n-button @click="showImport = false">取消</n-button>
          <n-button type="primary" :loading="importing" @click="submitImport">
            开始 AI 分层
          </n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup>
import { ref, onMounted } from "vue";
import {
  NButton,
  NCard,
  NSpin,
  NModal,
  NForm,
  NFormItem,
  NInput,
  useMessage,
} from "naive-ui";
import { api } from "../api";

const emit = defineEmits(["open"]);

const message = useMessage();
const articles = ref([]);
const loading = ref(false);
const showImport = ref(false);
const importing = ref(false);
const form = ref({ title: "", raw_text: "" });

async function refresh() {
  loading.value = true;
  try {
    articles.value = await api.listArticles();
  } catch (e) {
    message.error(`加载文章列表失败：${e.message}`);
  } finally {
    loading.value = false;
  }
}

async function submitImport() {
  if (!form.value.title.trim() || !form.value.raw_text.trim()) {
    message.warning("请填写标题和正文");
    return;
  }
  importing.value = true;
  try {
    const article = await api.createArticle(form.value.title, form.value.raw_text);
    if (article._usedFallback) {
      message.warning("AI服务异常，已自动使用标点符号进行基础切分");
    } else {
      message.success("分层完成！");
    }
    showImport.value = false;
    form.value = { title: "", raw_text: "" };
    await refresh();
    emit("open", article);
  } catch (e) {
    message.error(`导入失败：${e.message}`);
  } finally {
    importing.value = false;
  }
}

async function open(summary) {
  try {
    const article = await api.getArticle(summary.id);
    emit("open", article);
  } catch (e) {
    message.error(`打开文章失败：${e.message}`);
  }
}

async function remove(summary) {
  try {
    await api.deleteArticle(summary.id);
    await refresh();
  } catch (e) {
    message.error(`删除失败：${e.message}`);
  }
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString();
  } catch (e) {
    return iso;
  }
}

onMounted(refresh);
</script>

<style scoped>
.list-page {
  max-width: 960px;
  margin: 0 auto;
}

.list-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

.list-header h2 {
  margin: 0;
}

.empty {
  color: var(--muted);
  text-align: center;
  padding: 60px 0;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 16px;
}

.article-card {
  cursor: pointer;
  position: relative;
}

.card-title {
  font-weight: 600;
  font-size: 16px;
  margin-bottom: 6px;
}

.card-meta {
  color: var(--muted);
  font-size: 12px;
}

.delete-btn {
  position: absolute;
  top: 6px;
  right: 6px;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}
</style>
