<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Search, ArrowUpRight, Layers3 } from "lucide-vue-next";
import { api } from "./store";
import type { Source } from "./evidence";

const modes = { hybrid: "混合检索", keyword: "关键词", vector: "向量" };
type Mode = keyof typeof modes;
const query = ref(""),
  k = ref(3),
  mode = ref<Mode>("hybrid");
const results = ref<Source[]>([]),
  loading = ref(false),
  searched = ref(false);
const selected = computed(() => results.value.filter((p) => p.eligible).length);
let version = 0;
function clear() {
  version++;
  searched.value = false;
  results.value = [];
  loading.value = false;
}
defineExpose({ clear });
watch(query, clear, { flush: "sync" });
watch([mode, k], () => {
  if (searched.value || loading.value) search();
});
async function search() {
  clear();
  if (!query.value.trim()) return;
  const current = version;
  loading.value = true;
  try {
    const { data } = await api.post<Source[]>(
      "/search",
      { text: query.value },
      { params: { mode: mode.value, k: k.value } },
    );
    if (current === version) {
      results.value = data;
      searched.value = true;
    }
  } catch {
    // The shared Axios interceptor reports request failures.
  } finally {
    if (current === version) loading.value = false;
  }
}
</script>

<template>
  <article class="box lab">
    <div class="title">
      <h2><Layers3 /> 检索测试</h2>
      <label
        >返回条数
        <select v-model.number="k" aria-label="返回条数">
          <option v-for="n in [1, 3, 5, 10]" :value="n" :key="n">
            Top {{ n }}
          </option>
        </select>
      </label>
    </div>
    <div class="switches" role="group" aria-label="检索方法">
      <button
        v-for="(name, id) in modes"
        :key="id"
        :aria-pressed="mode === id"
        @click="mode = id"
      >
        {{ name }}
      </button>
    </div>
    <form @submit.prevent="search">
      <input
        v-model="query"
        maxlength="2000"
        placeholder="试试「睡前可以刷手机吗」"
        aria-label="检索问题"
        required
      />
      <button class="primary" :disabled="loading || !query.trim()">
        <Search />{{ loading ? "检索中" : "检索" }}
      </button>
    </form>
    <p v-if="!searched">
      对话默认用混合检索。切换方法可对比同一问题的排序，只有匹配关键词的混合检索结果才会交给模型。
    </p>
    <template v-else>
      <p role="status">
        {{ results.length }} 条候选 · {{ selected }} 条通过筛选{{
          mode === "hybrid" ? " · 按两路排名融合排序" : " · 单路实验，仅供对比"
        }}
      </p>
      <p v-if="!selected" class="note">
        没有足够的依据。请换个关键词，或补充相关资料。
      </p>
      <div v-for="(p, i) in results" :key="p.id + p.part" class="hit">
        <span class="rank">{{ i + 1 }}</span>
        <div>
          <div class="name">
            <h3>{{ p.name }} · 片段 {{ p.part }}</h3>
            <a
              v-if="p.url"
              :href="p.url"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="打开来源"
              ><ArrowUpRight
            /></a>
          </div>
          <div class="tags">
            <span v-if="p.ranks?.keyword"
              >BM25 第 {{ p.ranks.keyword }} 名</span
            >
            <span v-if="p.ranks?.vector"
              >向量第 {{ p.ranks.vector }} 名 · 余弦 {{ p.score }}</span
            >
            <span :class="{ pass: p.eligible }">{{
              p.eligible ? "通过筛选" : "仅候选"
            }}</span>
          </div>
          <p>{{ p.text }}</p>
        </div>
      </div>
    </template>
  </article>
</template>
<style scoped>
.lab h2,
.lab label,
.name,
.tags,
.switches {
  display: flex;
  align-items: center;
  gap: 8px;
}
.lab h2 svg {
  color: var(--purple);
  width: 20px;
  height: 20px;
}
.lab label {
  color: var(--muted);
  font-size: 12px;
}
select {
  color: #45445a;
  background: white;
  border-radius: 8px;
  border: 1px solid var(--border);
  padding: 6px 8px;
}
.switches {
  display: inline-flex;
  background: #f4f4fa;
  border-radius: 11px;
  padding: 4px;
  margin-top: 8px;
  gap: 2px;
}
.switches button {
  font-size: 13px;
  color: #636681;
  padding: 8px 16px;
}
.switches [aria-pressed="true"] {
  background: white;
  color: #5b41c1;
  box-shadow: 0 1px 4px #32285d15;
  font-weight: 600;
}
.hit {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  overflow-wrap: anywhere;
  border-top: 1px solid var(--border);
  padding: 16px 0 4px;
}
.rank {
  background: #f0edff;
  color: #624ec1;
  flex: none;
  padding: 5px 9px;
  font-weight: 600;
  border-radius: 8px;
}
.tags {
  flex-wrap: wrap;
  margin-top: 6px;
  gap: 6px;
}
.tags span {
  font-size: 12px;
  color: #64687c;
  background: #f4f5fa;
  padding: 4px 8px;
  border-radius: 6px;
}
.tags span.pass {
  color: #237a66;
  background: #e3f7ef;
}
.hit p {
  color: #50536b;
  margin: 8px 0;
}
.note {
  color: #755517;
}
@media (max-width: 500px) {
  .switches button {
    padding: 8px 10px;
  }
  .lab label {
    gap: 4px;
  }
  .lab form {
    gap: 6px;
  }
  .lab .primary {
    padding: 11px;
  }
  .hit {
    gap: 7px;
  }
}
</style>
