<template>
  <div class="quiz-page">
    <!--
      Focus anchor: a native <input> that holds Win32/WebView2 keyboard focus
      when no other interactive element is active. pywebview's WebView2 only
      routes keyboard events to the window when a real <input> is focused;
      focusing a div[tabindex] or a <button> via JS is not enough to acquire
      Win32-level focus from the host process.
    -->
    <input ref="focusAnchorRef" class="focus-anchor" type="text" readonly
           tabindex="-1" aria-hidden="true" />
    <n-spin :show="grading">
      <!-- Progress indicator -->
      <div class="progress-bar">
        <div class="progress-fill" :style="{ width: progressPercent + '%' }"></div>
      </div>
      <div class="progress-text">{{ currentIndex + 1 }} / {{ queue.length }}</div>

      <!-- Current question -->
      <div v-if="currentSeg" class="quiz-card glass-card">
        <!-- Prompt (previous segment text) -->
        <div class="prompt-block">
          <div class="label">{{ promptLabel }}</div>
          <div class="prompt-text">{{ promptText }}</div>
        </div>

        <!-- Answer area -->
        <div class="answer-block">
          <div class="label">接背下一句</div>

          <!-- Graded result -->
          <div v-if="result" class="graded-result">
            <span
              v-for="(c, idx) in result.per_char"
              :key="idx"
              :class="c.graded ? (c.correct ? 'char-correct' : 'char-wrong') : 'char-neutral'"
            >{{ c.char }}</span>
            <span class="acc-badge" :class="result.is_correct ? 'acc-correct' : 'acc-wrong'">
              {{ result.is_correct ? '✓ 正确' : '✗ 错误' }}
            </span>
          </div>

          <!-- Input area -->
          <div v-if="!result" class="input-area">
            <div class="text-row">
              <n-input
                ref="inputRef"
                v-model:value="inputText"
                placeholder="输入你背出的文字"
                size="large"
                autofocus
              />
              <n-button type="primary" size="large" @click="submit" :disabled="!inputText.trim()">
                提交
              </n-button>
            </div>
          </div>
        </div>

        <!-- Next button -->
        <div v-if="result" class="next-row">
          <n-button ref="nextBtnRef" type="primary" size="large" @click="next">
            {{ nextLabel }} →
          </n-button>
        </div>
      </div>
    </n-spin>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from "vue";
import { NButton, NInput, NSpin, useMessage } from "naive-ui";
import { api } from "../api";
import { useTts } from "../composables/useTts";

const props = defineProps({
  articleId: { type: Number, required: true },
  // Array of segment objects: { id, order_index, text, ... }
  segments: { type: Array, required: true },
  // All segments of the article in order (for finding prompts)
  allSegments: { type: Array, default: () => [] },
  // Whether to shuffle the segments
  shuffle: { type: Boolean, default: true },
  // Mode label for display
  modeLabel: { type: String, default: "做题" },
});

const emit = defineEmits(["done"]);

const message = useMessage();
const { speak, stop: stopTts } = useTts();
const focusAnchorRef = ref(null);
const inputRef = ref(null);
const nextBtnRef = ref(null);
const inputText = ref("");
const result = ref(null);
const grading = ref(false);
const currentIndex = ref(0);
const wrongIds = ref(new Set());
const retrying = ref(false); // true when immediately retrying a wrong answer

// Build the queue: shuffled or ordered copy
const queue = ref([]);

function buildQueue() {
  const arr = [...props.segments];
  if (props.shuffle) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
  }
  queue.value = arr;
}

// Window-level keydown listener. pywebview/WebView2 on Windows dispatches
// keyboard events to `window` more reliably than to `document` when no
// focusable element has DOM focus (which happens after the input disappears).
function onKeydown(e) {
  if (e.key !== "Enter") return;
  if (result.value) {
    e.preventDefault();
    next();
  } else {
    const text = inputText.value.trim();
    if (text) {
      e.preventDefault();
      submit();
    }
  }
}

function focusPage() {
  // Focus the native <input> anchor so WebView2 acquires Win32 keyboard focus.
  // A div[tabindex] or button.focus() only sets DOM focus and does NOT cause
  // WebView2 to claim Win32-level keyboard routing from the host process.
  focusAnchorRef.value?.focus({ preventScroll: true });
}

onMounted(() => {
  buildQueue();
  window.addEventListener("keydown", onKeydown);
  nextTick(focusPage);
});

onUnmounted(() => {
  window.removeEventListener("keydown", onKeydown);
  stopTts();
});

const currentSeg = computed(() => queue.value[currentIndex.value] || null);

const progressPercent = computed(() => {
  if (!queue.value.length) return 0;
  return Math.round((currentIndex.value / queue.value.length) * 100);
});

// Find the prompt: the segment right before the current one in the article
const promptLabel = computed(() => {
  if (!currentSeg.value) return "";
  const idx = currentSeg.value.order_index;
  return idx === 0 ? "开篇" : "上一句";
});

const promptText = computed(() => {
  if (!currentSeg.value) return "";
  const idx = currentSeg.value.order_index;
  if (idx === 0) return "（文章第一句，无上文）";
  const prev = props.allSegments.find(s => s.order_index === idx - 1);
  return prev ? prev.text : "（上文不可用）";
});

const nextLabel = computed(() => {
  if (result.value && !result.value.is_correct && !retrying.value) {
    return "重做这题";
  }
  if (currentIndex.value >= queue.value.length - 1) {
    return "完成";
  }
  return "下一句";
});


async function submit() {
  const text = inputText.value.trim();
  if (!text || !currentSeg.value) return;

  grading.value = true;
  // Move focus to the anchor input NOW, before the API call.
  // Once the API resolves, v-if removes the n-input from the DOM; if focus were
  // still on the n-input at that point it would fall to <body>, and WebView2
  // would drop Win32 keyboard routing — subsequent .focus() calls are ignored.
  // Transferring focus here keeps a real <input> focused throughout the round-trip.
  focusPage();
  try {
    result.value = await api.gradeSegment(props.articleId, currentSeg.value.id, text);
    if (!result.value.is_correct && !retrying.value) {
      wrongIds.value.add(currentSeg.value.id);
    }
  } catch (e) {
    message.error(`判分失败：${e.message}`);
  } finally {
    grading.value = false;
  }
}

async function next() {
  // If wrong and not yet retrying → set up retry of same question
  if (result.value && !result.value.is_correct && !retrying.value) {
    retrying.value = true;
    result.value = null;
    inputText.value = "";
    await nextTick();
    inputRef.value?.focus();
    return;
  }

  retrying.value = false;
  result.value = null;
  inputText.value = "";

  if (currentIndex.value < queue.value.length - 1) {
    currentIndex.value++;
    await nextTick();
    inputRef.value?.focus();
  } else {
    // All done — emit with wrong IDs
    emit("done", { wrongIds: [...wrongIds.value] });
  }
}

// After grading, refocus the native input anchor so WebView2 keeps Win32
// keyboard routing active. Focusing the button here would only set DOM focus
// and would NOT transfer Win32-level keyboard focus — Enter would stop working.
// Use nextTick (not setTimeout) so we wait for the DOM update to complete
// before calling focus — avoids a race where the anchor isn't yet in its
// final layout state.
watch(result, async (val) => {
  if (val) {
    await nextTick();
    focusPage();
    // Read the correct answer aloud regardless of whether the user got it right.
    speak(currentSeg.value?.text);
  }
});

// Read the prompt aloud each time the question changes.
// Skip the very first segment (order_index 0) because there's no preceding text.
watch(currentSeg, (seg) => {
  if (!seg) return;
  if (seg.order_index === 0) return;
  speak(promptText.value);
});

// Reset when segments prop changes
watch(() => props.segments, () => {
  stopTts();
  currentIndex.value = 0;
  wrongIds.value = new Set();
  retrying.value = false;
  result.value = null;
  inputText.value = "";
  buildQueue();
}, { deep: true });
</script>

<style scoped>
.quiz-page {
  margin-top: 8px;
}

/* Keeps Win32/WebView2 keyboard routing active without any visible UI.
   Must NOT use display:none or visibility:hidden — those prevent focus. */
.focus-anchor {
  position: fixed;
  top: 0;
  left: 0;
  width: 1px;
  height: 1px;
  opacity: 0;
  border: none;
  outline: none;
  padding: 0;
  margin: 0;
  pointer-events: none;
  z-index: -1;
}

.progress-bar {
  height: 6px;
  background: rgba(0, 0, 0, 0.06);
  border-radius: 3px;
  margin-bottom: 6px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--accent) 0%, #818cf8 100%);
  border-radius: 3px;
  transition: width 0.3s ease;
}

.progress-text {
  text-align: center;
  font-size: 12px;
  color: var(--muted);
  margin-bottom: 16px;
}

.quiz-card {
  padding: 40px;
  display: flex;
  flex-direction: column;
  gap: 32px;
}

.label {
  font-size: 13px;
  text-transform: uppercase;
  color: var(--muted);
  margin-bottom: 8px;
  letter-spacing: 1px;
  font-weight: 600;
}

.prompt-text {
  font-size: 26px;
  font-weight: 600;
  letter-spacing: 2px;
  line-height: 1.6;
  color: #334155;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
}

.graded-result {
  font-size: 24px;
  line-height: 2;
  letter-spacing: 1px;
}

.acc-badge {
  margin-left: 12px;
  font-size: 13px;
  vertical-align: middle;
  padding: 2px 8px;
  border-radius: 10px;
}

.acc-correct {
  background: #e8f9f0;
  color: var(--correct);
}

.acc-wrong {
  background: #fdecea;
  color: var(--wrong);
}

.input-area {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 4px;
}

.text-row {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-top: 10px;
}

.next-row {
  text-align: center;
}
</style>
