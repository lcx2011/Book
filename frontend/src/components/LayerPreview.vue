<template>
  <div class="layer-preview">
    <div class="preview-header">
      <div class="preview-title">{{ layer.title || `第${layer.order_index + 1}层` }} · 全文预览</div>
      <div class="preview-hint">先通读一遍，熟悉内容后再开始背诵</div>
    </div>

    <div class="preview-text">
      <span
        v-for="seg in layer.segments"
        :key="seg.id"
        class="seg-span"
      >{{ seg.text }}</span>
    </div>

    <div class="preview-footer">
      <n-button type="primary" size="large" @click="$emit('preview-done')">
        我记住了，开始背诵 →
      </n-button>
    </div>
  </div>
</template>

<script setup>
import { NButton } from "naive-ui";

defineProps({
  layer: { type: Object, required: true },
});
defineEmits(["preview-done"]);
</script>

<style scoped>
.layer-preview {
  background: var(--card-bg);
  border-radius: 16px;
  padding: 32px 36px;
  margin-top: 8px;
}

.preview-header {
  margin-bottom: 24px;
}

.preview-title {
  font-size: 18px;
  font-weight: 700;
  margin-bottom: 4px;
}

.preview-hint {
  color: var(--muted);
  font-size: 13px;
}

.preview-text {
  font-size: 22px;
  line-height: 2.2;
  letter-spacing: 2px;
  color: var(--text);
  margin-bottom: 32px;
}

.seg-span {
  /* segments flow inline so punctuation stays natural */
}

.preview-footer {
  text-align: center;
}
</style>
