<script setup lang="ts">
import { computed, ref } from "vue";
import { BookOpen, ExternalLink, ChevronDown } from "lucide-vue-next";
import type { ChatMessage } from "./evidence";

const props = defineProps<{ message: ChatMessage }>();
const selected = ref(0);
const sources = computed(() => props.message.sources ?? []);
const active = computed(() => sources.value[selected.value - 1]);
const parts = computed(() =>
  props.message.content.split(/(\[[1-9]\d*\])/g).map((text, i) => {
    const n = i % 2 ? Number(text.slice(1, -1)) : 0;
    return { text, n: sources.value[n - 1] ? n : 0 };
  }),
);
function toggle(n: number) {
  selected.value = selected.value === n ? 0 : n;
}
</script>

<template>
  <div class="bubble">
    <template v-for="(piece, index) in parts" :key="index"
      ><button
        class="cite"
        v-if="piece.n"
        :aria-label="'查看引用 ' + piece.n"
        :aria-expanded="selected === piece.n"
        @click="toggle(piece.n)"
      >
        {{ piece.text }}</button
      ><template v-else>{{ piece.text }}</template></template
    >
  </div>
  <div class="references" v-if="sources.length">
    <button
      v-for="(s, i) in sources"
      :class="{ active: selected === i + 1 }"
      :key="i"
      @click="toggle(i + 1)"
      :aria-expanded="selected === i + 1"
    >
      <BookOpen /> {{ i + 1 }} · {{ s.name }} <ChevronDown />
    </button>
  </div>
  <div v-if="active" class="excerpt">
    <h3>{{ active.name }} · 片段 {{ active.part }}</h3>
    <p>{{ active.text }}</p>
    <a
      v-if="active.url"
      :href="active.url"
      target="_blank"
      rel="noopener noreferrer"
      >查看原始来源 <ExternalLink
    /></a>
  </div>
</template>

<style scoped>
.cite {
  display: inline;
  padding: 0 3px;
  color: var(--purple);
  font-weight: 650;
}
.references {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.references button {
  font-size: 12px;
  border: 1px solid #e5e0f9;
  padding: 6px 10px;
  gap: 6px;
  white-space: normal;
  overflow-wrap: anywhere;
  color: #5948a6;
}
.references svg,
.excerpt svg {
  width: 14px;
  height: 14px;
  vertical-align: middle;
}
.references button.active svg:last-child {
  transform: rotate(180deg);
}
.excerpt {
  border-left: 3px solid #b8abef;
  margin: 10px 0;
  padding: 8px 14px;
  background: #f8f7fe;
  border-radius: 0 10px 10px 0;
}
.excerpt p {
  margin: 6px 0;
  color: #535975;
}
.excerpt a {
  font-size: 12px;
}
</style>
