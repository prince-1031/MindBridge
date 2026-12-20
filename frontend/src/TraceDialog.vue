<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  X,
  Workflow,
  Timer,
  Database,
  BrainCircuit,
  LibraryBig,
  ShieldCheck,
  Wrench,
} from "lucide-vue-next";
import type { RunDetail } from "./evidence";
import EvidenceAnswer from "./EvidenceAnswer.vue";

const props = defineProps<{
  detail: RunDetail;
  title: string;
  date: string;
  statuses: Record<string, string>;
}>();
const emit = defineEmits<{ close: [] }>();
const modal = ref<HTMLDialogElement>();
onMounted(() => modal.value?.showModal());
const outcomes: Record<string, string> = {
  generated: "已生成",
  invalid_citation: "引用校验失败，已改用资料摘录",
  offline: "本地回答",
  no_evidence: "没有可用依据，未请求模型",
  insufficient: "模型判断资料不足，未引用片段",
  timeout: "模型超时，已回退",
  model_error: "模型不可用，已回退",
};
const memoryLabels: Record<string, string> = {
  redis: "Redis 命中",
  sql: "数据库读取",
  skipped: "跳过",
};
const task = (agent: string) =>
  props.detail.tasks.find((t) => t.agent === agent);
const coordinator = computed(() => task("CoordinatorAgent"));
const routeReasons: Record<string, string> = {
  safety: "触发安全规则，跳过记忆和工具",
  command: "匹配工具指令",
  recall: "回顾对话记录",
  greeting: "日常问候",
  follow_up: "沿用最近的提问主题检索",
  question: "按当前问题检索",
};
const reason = computed(() => routeReasons[coordinator.value?.result?.reason ?? ""]);
const knowledge = computed(() => task("KnowledgeAgent"));
const safety = computed(() => task("SafetyAgent"));
const memory = computed(() => coordinator.value?.result?.memory);
const generation = computed(() => coordinator.value?.result?.generation);
</script>

<template>
  <dialog
    ref="modal"
    aria-label="执行追踪"
    @close="emit('close')"
    @click.self="modal?.close()"
  >
    <div class="panel">
      <div class="title">
        <h2>执行追踪</h2>
        <button aria-label="关闭追踪" @click="modal?.close()"><X /></button>
      </div>
      <div class="overview">
        <span class="pill" :class="detail.trace.status">{{
          statuses[detail.trace.status]
        }}</span
        >{{ title }} <i /><Timer />{{ detail.trace.ms ?? "–" }} ms
      </div>
      <div class="id">
        {{ date }} · <code>{{ detail.trace.id }}</code>
      </div>
      <p class="input">{{ detail.messages[0]?.content }}</p>
      <ol>
        <li v-if="memory">
          <Database />
          <div>
            <h3>上下文记忆</h3>
            {{ memoryLabels[memory.source] }} · {{ memory.count }} 条近期消息
          </div>
          <span>{{ memory.ms }} ms</span>
        </li>
        <li v-if="coordinator">
          <Workflow />
          <div>
            <h3>CoordinatorAgent</h3>
            {{ statuses[coordinator.status] }}<template v-if="reason"> · {{ reason }}</template>
            · 包含下游处理时间
          </div>
          <span>{{ coordinator.ms ?? "–" }} ms</span>
        </li>
        <li v-if="knowledge">
          <LibraryBig />
          <div>
            <h3>KnowledgeAgent</h3>
            {{ statuses[knowledge.status] }} ·
            {{ knowledge.result?.method || "向量检索" }}<br />{{
              knowledge.result?.documents?.length ?? 0
            }}
            条候选通过筛选
          </div>
          <span>{{ knowledge.ms ?? "–" }} ms</span>
        </li>
        <li v-for="t in detail.calls" :key="t.name">
          <Wrench />
          <div>
            <h3>{{ t.name }}</h3>
            MCP · {{ statuses[t.status] }}
          </div>
          <span>{{ t.ms }} ms</span>
        </li>
        <li v-if="generation?.outcome">
          <BrainCircuit />
          <div>
            <h3>{{ generation.model || "回答生成" }}</h3>
            {{ outcomes[generation.outcome] }}
            <div v-if="generation.total_tokens != null">
              {{ generation.total_tokens }} tokens
              <template
                v-if="
                  generation.prompt_tokens != null &&
                  generation.completion_tokens != null
                "
              >
                · 输入 {{ generation.prompt_tokens }} / 输出
                {{ generation.completion_tokens }}</template
              >
            </div>
          </div>
          <span v-if="generation.ms != null">{{ generation.ms }} ms</span>
        </li>
        <li v-if="safety">
          <ShieldCheck />
          <div>
            <h3>SafetyAgent</h3>
            {{ statuses[safety.status] }} ·
            {{ safety.result?.filtered ? "已调整输出" : "未调整输出"
            }}<template v-if="safety.result?.citations != null">
              · {{ safety.result.citations }} 条引用</template
            >
          </div>
          <span>{{ safety.ms ?? "–" }} ms</span>
        </li>
      </ol>
      <p v-if="detail.trace.events.length" class="events">
        {{ detail.trace.events.join(" / ") }}
      </p>
      <h3>最终回复</h3>
      <EvidenceAnswer v-if="detail.messages[1]" :message="detail.messages[1]" />
      <p v-else>暂无结果</p>
    </div>
  </dialog>
</template>
<style scoped>
dialog {
  width: min(550px, 94vw);
  max-height: 90dvh;
  border: none;
  border-radius: 18px;
  padding: 0;
  overflow-wrap: anywhere;
  color: inherit;
  box-shadow: 0 16px 80px #20203724;
}
dialog::backdrop {
  background: #1e1b385c;
  backdrop-filter: blur(2px);
}
.panel {
  padding: 20px 24px 26px;
}
.overview,
li {
  display: flex;
  gap: 8px;
  align-items: center;
}
.overview {
  font-weight: 600;
  margin: 10px 0;
}
.overview svg {
  color: var(--muted);
  width: 16px;
}
.id,
.events {
  font-size: 12px;
  color: #75798b;
}
.input {
  background: #f6f5fc;
  color: #464661;
  padding: 12px 14px;
  border-radius: 10px;
}
ol {
  list-style: none;
  padding: 0;
  margin: 14px 0;
}
li {
  align-items: flex-start;
  padding: 8px 0;
  position: relative;
  gap: 12px;
  font-size: 12px;
  color: #73768b;
  line-height: 1.6;
}
li:not(:last-child):before {
  content: "";
  position: absolute;
  top: 39px;
  bottom: -6px;
  left: 15px;
  background: #e6e2f5;
  width: 1px;
}
li svg {
  margin-top: 2px;
  padding: 7px;
  width: 31px;
  height: 31px;
  border-radius: 10px;
  color: #6d55cb;
  background: #f0edff;
}
li span {
  margin: 4px 0 0 auto;
  white-space: nowrap;
  color: #575c70;
  font-variant-numeric: tabular-nums;
}
li h3 {
  margin: 0 0 2px;
}
.panel :deep(.bubble) {
  max-width: 100%;
}
@media (max-width: 500px) {
  .panel {
    padding: 16px;
  }
  li {
    gap: 7px;
  }
  li h3 {
    font-size: 13px;
  }
}
</style>
