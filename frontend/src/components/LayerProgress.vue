<template>
  <div class="layer-status">
    <div
      v-for="layer in layers"
      :key="layer.id"
      class="layer-row"
      :class="{ locked: !layer.unlocked, active: layer.order_index === activeLayerIndex }"
    >
      <span class="layer-name">{{ layer.title || `第${layer.order_index + 1}层` }}</span>
      <span class="layer-detail">
        <template v-if="!layer.unlocked">未解锁</template>
        <template v-else-if="layer.order_index < activeLayerIndex">✓ 已完成</template>
        <template v-else>{{ layer.segment_count }}句</template>
      </span>
    </div>
  </div>
</template>

<script setup>
defineProps({
  layers: { type: Array, default: () => [] },
  activeLayerIndex: { type: Number, default: 0 },
});
</script>

<style scoped>
.layer-status {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 20px;
}

.layer-row {
  padding: 6px 14px;
  border-radius: 20px;
  font-size: 13px;
  border: 1px solid rgba(0,0,0,0.08);
  background: var(--card-bg);
  display: flex;
  align-items: center;
  gap: 8px;
}

.layer-row.locked {
  opacity: 0.4;
}

.layer-row.active {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.15);
}

.layer-name {
  font-weight: 600;
  color: var(--text);
}

.layer-detail {
  color: var(--muted);
}
</style>
