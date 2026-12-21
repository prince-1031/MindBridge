<script setup lang="ts">
import { ChevronDown, ExternalLink } from "lucide-vue-next";
import type { BackgroundJob } from "./evidence";

defineProps<{ jobs: BackgroundJob[] }>();
defineEmits<{ inspect: [id: string] }>();

const states = {
  queued: "等待中", running: "执行中", done: "已完成", dead: "死信",
};
const outcomes = {
  running: "执行中", done: "完成", failed: "执行失败",
  expired: "超时回收", timeout: "执行超时", cancelled: "服务停止",
};
const clock = new Intl.DateTimeFormat("zh-CN", {
  hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
});
</script>

<template>
  <article class="box">
    <h2>任务队列</h2>
    <p v-if="!jobs.length">暂无后台任务</p>
    <section v-for="job in jobs" :key="job.id" class="job">
      <header>
        <h3>{{ job.prompt.slice(0, 48) }}</h3>
        <span class="pill" :class="job.status">{{ states[job.status] }}</span>
      </header>
      <div class="meta">
        {{ new Date(job.created).toLocaleDateString("zh-CN") }} {{ clock.format(job.created) }}
        · 已尝试 {{ job.attempts }} / {{ job.max_attempts }} 次
        <span v-if="job.status === 'queued' && job.attempts"> · 下次重试 {{ clock.format(job.due) }}</span>
        <span v-if="job.error"> · {{ job.error }}</span>
      </div>
      <code>{{ job.id }}</code>
      <details v-if="job.history.length">
        <summary><ChevronDown :size="15" />执行记录</summary>
        <ol>
          <li v-for="attempt in job.history" :key="attempt.number">
            <span>第 {{ attempt.number }} 次 · {{ clock.format(attempt.started) }}</span>
            <span>{{ outcomes[attempt.outcome] }}</span>
            <span v-if="attempt.finished">{{ Math.max(0, attempt.finished - attempt.started) }} ms</span>
            <button v-if="attempt.trace_id" @click="$emit('inspect', attempt.trace_id)">
              查看追踪 <ExternalLink :size="13" />
            </button>
          </li>
        </ol>
      </details>
      <button v-else-if="job.trace_id" @click="$emit('inspect', job.trace_id)">查看历史追踪</button>
    </section>
  </article>
</template>

<style scoped>
.job { padding: 16px 0; font-size: 13px; }
.job + .job { border-top: 1px solid #e9e8f1; }
header, li, summary, button { display: flex; align-items: center; gap: 8px; }
header { justify-content: space-between; }
h3, code { overflow-wrap: anywhere; }
.meta, code { color: #686583; line-height: 1.8; }
code { font-size: 12px; }
summary, button { cursor: pointer; color: #6751bf; padding: 6px 0; }
summary { width: fit-content; margin-top: 6px; }
details[open] summary svg { transform: rotate(180deg); }
ol { margin: 0; padding: 4px 14px; background: #f8f7fc; border-radius: 10px; }
li { flex-wrap: wrap; padding: 6px 0; gap: 6px 16px; }
li + li { border-top: 1px solid #e9e8f1; }
li button { margin-left: auto; }
</style>
