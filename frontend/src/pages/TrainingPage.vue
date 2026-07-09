<template>
  <div class="training-page">

    <!-- Initial loading -->
    <div v-if="!state" class="init-loading">加载中…</div>

    <template v-else>

      <!-- Top: stage badge -->
      <div class="stage-line">{{ stageLine }}</div>

      <!-- Layer progress overview -->
      <LayerProgress
        :layers="state.layers"
        :active-layer-index="state.current_layer_index"
      />

      <!-- ====== Stage: Preview ====== -->
      <LayerPreview
        v-if="state.stage === 'preview'"
        :layer="currentLayerData"
        @preview-done="onPreviewDone"
      />

      <!-- ====== Stage: Quiz (shuffled) ====== -->
      <QuizPage
        v-else-if="state.stage === 'quiz'"
        :key="'quiz-' + quizKey"
        :article-id="articleId"
        :segments="currentLayerSegments"
        :all-segments="allSegments"
        :shuffle="true"
        mode-label="逐句做题"
        @done="onQuizDone"
      />

      <!-- ====== Stage: Error rounds ====== -->
      <QuizPage
        v-else-if="state.stage === 'errors'"
        :key="'errors-' + quizKey"
        :article-id="articleId"
        :segments="errorSegments"
        :all-segments="allSegments"
        :shuffle="true"
        mode-label="错题重做"
        @done="onErrorsDone"
      />

      <!-- ====== Stage: Layer recitation ====== -->
      <template v-if="state.stage === 'recite'">
        <!-- Sub-mode: fixing wrong segments from recitation -->
        <QuizPage
          v-if="reciteFixMode"
          :key="'recite-fix-' + quizKey"
          :article-id="articleId"
          :segments="reciteFixSegments"
          :all-segments="allSegments"
          :shuffle="false"
          mode-label="修正错句"
          @done="onReciteFixDone"
        />
        <!-- Sub-mode: recitation textarea -->
        <RecitePage
          v-else
          :key="'recite-' + quizKey"
          title="整层默写"
          subtitle="把本层所有句子按顺序完整写出来"
          placeholder="输入本层全部内容……"
          done-label="继续 →"
          :grade-fn="gradeLayerRecite"
          @done="onReciteDone"
          @fix-errors="onReciteFixErrors"
        />
      </template>

      <!-- ====== Stage: Cross-layer review ====== -->
      <QuizPage
        v-else-if="state.stage === 'cross_review'"
        :key="'cross-' + quizKey"
        :article-id="articleId"
        :segments="crossReviewSegments"
        :all-segments="allSegments"
        :shuffle="true"
        mode-label="跨层复习"
        @done="onCrossReviewDone"
      />

      <!-- ====== Stage: Final recitation ====== -->
      <template v-if="state.stage === 'final_recite'">
        <QuizPage
          v-if="finalFixMode"
          :key="'final-fix-' + quizKey"
          :article-id="articleId"
          :segments="finalFixSegments"
          :all-segments="allSegments"
          :shuffle="false"
          mode-label="修正错句"
          @done="onFinalFixDone"
        />
        <RecitePage
          v-else
          :key="'final-recite-' + quizKey"
          title="全篇默写"
          subtitle="把整篇文章从头到尾完整写出来"
          placeholder="输入全篇内容……"
          done-label="🎉 完成！"
          :grade-fn="gradeFullRecite"
          @done="onFinalReciteDone"
          @fix-errors="onFinalFixErrors"
        />
      </template>

      <!-- ====== Stage: Completed ====== -->
      <div v-if="state.stage === 'completed'" class="completed-cta">
        <div class="cta-text">🎉 恭喜，全篇背诵完成！</div>
        <n-button quaternary @click="restartFinal">再次全篇默写挑战</n-button>
      </div>

    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from "vue";
import { NButton, useMessage } from "naive-ui";
import { api } from "../api";
import LayerPreview from "../components/LayerPreview.vue";
import LayerProgress from "../components/LayerProgress.vue";
import QuizPage from "./QuizPage.vue";
import RecitePage from "./RecitePage.vue";

const props = defineProps({
  articleId: { type: Number, required: true },
  article: { type: Object, default: null },
});

const message = useMessage();
const state = ref(null);
const quizKey = ref(0);

// Error segments for the "errors" stage
const errorSegments = ref([]);

// Cross-review segments
const crossReviewSegments = ref([]);

// Recite fix mode
const reciteFixMode = ref(false);
const reciteFixSegments = ref([]);

// Final fix mode
const finalFixMode = ref(false);
const finalFixSegments = ref([]);

// ---------------------------------------------------------------------------
// Computed
// ---------------------------------------------------------------------------

const currentLayerData = computed(() => {
  if (!state.value) return null;
  return state.value.layers[state.value.current_layer_index] || null;
});

const currentLayerSegments = computed(() => {
  return currentLayerData.value?.segments || [];
});

const allSegments = computed(() => {
  if (!state.value) return [];
  return state.value.layers.flatMap(l => l.segments);
});

const stageLine = computed(() => {
  if (!state.value) return "";
  const { stage, current_layer_index, total_layers } = state.value;
  const layerNum = current_layer_index + 1;
  const stageMap = {
    preview: "预览",
    quiz: "逐句做题",
    errors: "错题重做",
    recite: "整层默写",
    cross_review: "跨层复习",
    final_recite: "全篇默写",
    completed: "🎉 已完成",
  };
  const label = stageMap[stage] || stage;
  if (stage === "final_recite" || stage === "completed") return label;
  return `第 ${layerNum} / ${total_layers} 层 · ${label}`;
});

// ---------------------------------------------------------------------------
// Data loading
// ---------------------------------------------------------------------------

async function refreshState() {
  state.value = await api.getState(props.articleId);
}

// ---------------------------------------------------------------------------
// Stage transitions
// ---------------------------------------------------------------------------

async function onPreviewDone() {
  await api.advanceStage(props.articleId, "quiz");
  await refreshState();
  quizKey.value++;
}

async function onQuizDone({ wrongIds }) {
  if (wrongIds.length > 0) {
    // Enter error rounds
    errorSegments.value = currentLayerSegments.value.filter(s => wrongIds.includes(s.id));
    await api.advanceStage(props.articleId, "errors");
    await refreshState();
    quizKey.value++;
  } else {
    // No errors → go directly to recitation
    await api.advanceStage(props.articleId, "recite");
    await refreshState();
    reciteFixMode.value = false;
    quizKey.value++;
  }
}

async function onErrorsDone({ wrongIds }) {
  if (wrongIds.length > 0) {
    // Still have errors → repeat with remaining wrong ones
    errorSegments.value = currentLayerSegments.value.filter(s => wrongIds.includes(s.id));
    quizKey.value++;
  } else {
    // All correct → go to recitation
    await api.advanceStage(props.articleId, "recite");
    await refreshState();
    reciteFixMode.value = false;
    quizKey.value++;
  }
}

// Layer recitation grading function (passed to RecitePage)
async function gradeLayerRecite(text) {
  return await api.reciteLayer(props.articleId, text);
}

function onReciteFixErrors(wrongSegmentIds) {
  reciteFixSegments.value = currentLayerSegments.value.filter(s => wrongSegmentIds.includes(s.id));
  reciteFixMode.value = true;
  quizKey.value++;
}

async function onReciteFixDone({ wrongIds }) {
  if (wrongIds.length > 0) {
    // Still wrong → keep fixing
    reciteFixSegments.value = currentLayerSegments.value.filter(s => wrongIds.includes(s.id));
    quizKey.value++;
  } else {
    // All fixed → back to recite again
    reciteFixMode.value = false;
    quizKey.value++;
  }
}

async function onReciteDone() {
  // Layer recitation passed!
  const layerIndex = state.value.current_layer_index;

  if (layerIndex > 0) {
    // Need cross-layer review (layer 2+)
    const resp = await api.getCrossReview(props.articleId);
    if (resp.segments.length > 0) {
      crossReviewSegments.value = resp.segments;
      await api.advanceStage(props.articleId, "cross_review");
      await refreshState();
      quizKey.value++;
      return;
    }
  }

  // No cross review needed → advance to next layer
  await api.advanceLayer(props.articleId);
  await refreshState();
  reciteFixMode.value = false;
  quizKey.value++;
}

async function onCrossReviewDone({ wrongIds }) {
  // Process cross-review results
  for (const seg of crossReviewSegments.value) {
    if (wrongIds.includes(seg.id)) {
      await api.unclearReview(props.articleId, seg.id);
    } else {
      await api.clearReview(props.articleId, seg.id);
    }
  }

  // Advance to next layer
  await api.advanceLayer(props.articleId);
  await refreshState();
  reciteFixMode.value = false;
  quizKey.value++;
}

// Full recitation grading
async function gradeFullRecite(text) {
  return await api.finalRecite(props.articleId, text);
}

function onFinalFixErrors(wrongSegmentIds) {
  finalFixSegments.value = allSegments.value.filter(s => wrongSegmentIds.includes(s.id));
  finalFixMode.value = true;
  quizKey.value++;
}

async function onFinalFixDone({ wrongIds }) {
  if (wrongIds.length > 0) {
    finalFixSegments.value = allSegments.value.filter(s => wrongIds.includes(s.id));
    quizKey.value++;
  } else {
    finalFixMode.value = false;
    quizKey.value++;
  }
}

async function onFinalReciteDone() {
  await api.advanceStage(props.articleId, "completed");
  await refreshState();
}

async function restartFinal() {
  await api.advanceStage(props.articleId, "final_recite");
  await refreshState();
  finalFixMode.value = false;
  quizKey.value++;
}

// ---------------------------------------------------------------------------
// Lifecycle
// ---------------------------------------------------------------------------

watch(() => props.articleId, () => {
  state.value = null;
  quizKey.value = 0;
  errorSegments.value = [];
  crossReviewSegments.value = [];
  reciteFixMode.value = false;
  finalFixMode.value = false;
  refreshState();
});

onMounted(refreshState);
</script>

<style scoped>
.training-page {
  max-width: 860px;
  margin: 0 auto;
}

.init-loading {
  color: var(--muted);
  text-align: center;
  padding: 60px 0;
}

.stage-line {
  text-align: center;
  font-size: 13px;
  color: #fff;
  background: linear-gradient(135deg, var(--accent) 0%, var(--accent-hover) 100%);
  display: table;
  padding: 6px 16px;
  border-radius: 20px;
  letter-spacing: 1px;
  margin: 0 auto 16px auto;
  box-shadow: 0 4px 12px rgba(99, 102, 241, 0.3);
  font-weight: 500;
}

.completed-cta {
  margin-top: 60px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20px;
}

.cta-text {
  font-size: 28px;
  font-weight: 700;
  background: linear-gradient(135deg, #4f46e5 0%, #ec4899 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
</style>
