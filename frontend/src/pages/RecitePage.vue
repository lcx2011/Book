<template>
  <div class="recite-page">
    <div class="recite-card glass-card">
      <!-- Input mode -->
      <template v-if="!submitted">
        <div class="instructions">
          <h3>{{ title }}</h3>
          <p>{{ subtitle }}</p>
        </div>

        <div class="text-controls">
          <n-input
            v-model:value="inputText"
            type="textarea"
            :placeholder="placeholder"
            :autosize="{ minRows: 6, maxRows: 14 }"
            autofocus
          />
          <n-button type="primary" size="large" @click="submitRecite" :disabled="!inputText.trim()">
            提交评分
          </n-button>
        </div>
      </template>

      <!-- Result mode -->
      <template v-else>
        <n-result
          :status="resultStatus"
          :title="resultTitle"
        >
          <template #footer>
            <div class="graded-result">
              <div v-for="seg in reciteResult.results" :key="seg.segment_id" class="graded-segment">
                <span
                  v-for="(c, idx) in seg.per_char"
                  :key="idx"
                  :class="c.graded ? (c.correct ? 'char-correct' : 'char-wrong') : 'char-neutral'"
                >{{ c.char }}</span>
                <span v-if="!seg.is_correct" class="seg-wrong-marker">✗</span>
              </div>
            </div>
            <div class="result-actions">
              <n-button v-if="hasWrong" type="warning" size="large" @click="fixErrors">
                修正错句 →
              </n-button>
              <n-button v-else type="primary" size="large" @click="$emit('done')">
                {{ doneLabel }}
              </n-button>
              <n-button quaternary @click="retry">重新默写</n-button>
            </div>
          </template>
        </n-result>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from "vue";
import { NButton, NInput, NResult, useMessage } from "naive-ui";

const props = defineProps({
  title: { type: String, default: "整层默写" },
  subtitle: { type: String, default: "把本层所有句子按顺序完整写出来" },
  placeholder: { type: String, default: "输入本层全部内容……" },
  doneLabel: { type: String, default: "继续 →" },
  // Function to call for grading. Receives (recognized_text) and returns result.
  gradeFn: { type: Function, required: true },
});

const emit = defineEmits(["done", "fix-errors"]);

const message = useMessage();
const inputText = ref("");
const submitted = ref(false);
const reciteResult = ref(null);

const hasWrong = computed(() => {
  return reciteResult.value?.wrong_segment_ids?.length > 0;
});

const resultStatus = computed(() => {
  if (!reciteResult.value) return "info";
  return hasWrong.value ? "warning" : "success";
});

const resultTitle = computed(() => {
  if (!reciteResult.value) return "";
  const acc = Math.round(reciteResult.value.overall_accuracy * 100);
  return hasWrong.value
    ? `准确率 ${acc}%，有 ${reciteResult.value.wrong_segment_ids.length} 句需要修正`
    : `全部正确！准确率 ${acc}%`;
});

async function submitRecite() {
  const text = inputText.value.trim();
  if (!text) return;
  try {
    reciteResult.value = await props.gradeFn(text);
    submitted.value = true;
  } catch (e) {
    message.error(`判分失败：${e.message}`);
  }
}

function fixErrors() {
  emit("fix-errors", reciteResult.value.wrong_segment_ids);
}

function retry() {
  submitted.value = false;
  reciteResult.value = null;
  inputText.value = "";
}
</script>

<style scoped>
.recite-page {
  margin-top: 8px;
}

.recite-card {
  padding: 40px;
}

.instructions h3 {
  margin: 0 0 12px;
  font-size: 20px;
  background: linear-gradient(135deg, #4f46e5 0%, #ec4899 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}

.instructions p {
  color: var(--muted);
  margin: 0 0 20px;
}

.text-controls {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px 0;
}

.graded-result {
  font-size: 20px;
  line-height: 2;
  text-align: left;
  max-width: 640px;
  margin: 0 auto;
}

.graded-segment {
  display: inline;
}

.seg-wrong-marker {
  color: var(--wrong);
  font-size: 14px;
  margin-left: 2px;
  vertical-align: super;
}

.result-actions {
  display: flex;
  justify-content: center;
  gap: 12px;
  margin-top: 20px;
}
</style>
