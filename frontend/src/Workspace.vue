<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick } from "vue";
import { ElSwitch, ElMessageBox, ElMessage } from "element-plus";
import {
  LayoutDashboard,
  MessagesSquare,
  Bot,
  LibraryBig,
  Workflow,
  ListChecks,
  Plus,
  ArrowUpRight,
  ArrowRight,
  ArrowUp,
  ChevronRight,
  ShieldCheck,
  Upload,
  Trash2,
  Menu,
  PanelLeft,
  Waypoints,
  Wrench,
  FileText,
  Sparkles,
  Activity,
  RefreshCw,
  LogOut,
} from "lucide-vue-next";
import { api, useWorkspace } from "./store";
import RetrievalPanel from "./RetrievalPanel.vue";
import EvidenceAnswer from "./EvidenceAnswer.vue";
import TraceDialog from "./TraceDialog.vue";
import type { ChatMessage, RunDetail } from "./evidence";

const w = useWorkspace();
const icons = [
  LayoutDashboard,
  MessagesSquare,
  Bot,
  LibraryBig,
  Workflow,
  ListChecks,
];
const pages = [
  "工作概览",
  "智能对话",
  "智能体",
  "知识库",
  "执行追踪",
  "异步任务",
];
const metrics = ["智能体", "会话总数", "异步任务", "工具调用"];
const statuses: Record<string, string> = {
  idle: "待命",
  queued: "等待中",
  running: "执行中",
  done: "已完成",
  failed: "失败",
  dead: "死信",
};
const routes: Record<string, string> = {
  knowledge: "知识检索",
  chat: "日常对话",
  recall: "记忆回顾",
  help: "求助引导",
  boundary: "安全提示",
  create_report: "生成报告",
  append_note: "追加备注",
  send_alert: "模拟预警",
};
const info = ref<any>({ stats: [], agents: [], skills: [], statuses: {} });
const traces = ref<any[]>([]),
  chats = ref<any[]>([]),
  messages = ref<ChatMessage[]>([]),
  docs = ref<any[]>([]),
  lab = ref<InstanceType<typeof RetrievalPanel>>(),
  jobs = ref<any[]>([]);
const detail = ref<RunDetail | null>(null),
  cid = ref(""),
  prompt = ref(""),
  jobText = ref(""),
  busy = ref(false),
  drawer = ref(false);
const sending = ref(false);
const log = ref<HTMLElement>(),
  upload = ref<HTMLInputElement>();
const date = (v: number) =>
  new Date(v).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const get = async (path: string) => (await api.get("/" + path)).data;
const statsColors = ["#7664d9", "#48bdaa", "#f2ac5c", "#e47b7b"];
const donut = computed(() => {
  let n = 0;
  const slices = Object.values(info.value.statuses).map((v: any, i) => {
    const start = n;
    n += (v * 100) / (info.value.stats[2] || 1);
    return statsColors[i] + " " + start + "% " + n + "%";
  });
  return info.value.stats[2]
    ? "conic-gradient(" + slices.join(",") + ")"
    : "#eeeef5";
});
async function refresh() {
  try {
    info.value = await get("dashboard");
    const p = w.page;
    if ([0, 4].includes(p)) traces.value = await get("traces");
    if (p === 1) chats.value = await get("conversations");
    if (p === 3) docs.value = await get("documents");
    if ([0, 5].includes(p)) jobs.value = await get("jobs");
  } catch {}
}
function go(p: number) {
  w.page = p;
  drawer.value = false;
  detail.value = null;
  refresh();
}
function start() {
  if (busy.value) return;
  cid.value = "";
  messages.value = [];
  prompt.value = "";
  go(1);
}
async function inspect(id: string) {
  detail.value = await get("traces/" + id);
}
async function scroll() {
  await nextTick();
  if (log.value) log.value.scrollTop = log.value.scrollHeight;
}
async function openChat(id: string) {
  if (busy.value) return;
  busy.value = true;
  try {
    const history = await get("conversations/" + id);
    cid.value = id;
    messages.value = history;
    scroll();
  } finally {
    busy.value = false;
  }
}
async function send() {
  const text = prompt.value.trim();
  if (!text || busy.value) return;
  busy.value = true;
  sending.value = true;
  prompt.value = "";
  messages.value.push({ role: "user", content: text });
  scroll();
  try {
    const { data } = await api.post("/chat", {
      text,
      conversation_id: cid.value || null,
    });
    cid.value = data.conversation_id;
    messages.value.splice(
      -1,
      1,
      { role: "user", content: data.request, trace_id: data.trace_id },
      {
        role: "assistant",
        content: data.answer,
        sources: data.sources,
        trace_id: data.trace_id,
        origin: data.origin,
      },
    );
    await refresh();
  } catch {
    messages.value.pop();
    prompt.value = text;
  } finally {
    busy.value = false;
    sending.value = false;
    scroll();
  }
}
async function add() {
  const file = upload.value?.files?.[0];
  if (!file) return;
  upload.value!.value = "";
  if (file.size > 60000) return ElMessage.warning("文件不能超过 60 KB");
  const form = new FormData();
  form.append("file", file);
  await api.post("/documents", form);
  lab.value?.clear();
  ElMessage.success("已完成索引");
  refresh();
}
async function remove(id: string) {
  if (
    !(await ElMessageBox.confirm(
      "删除文档及其索引？已有对话仍保留引用。",
      "确认删除",
      { confirmButtonText: "删除", cancelButtonText: "取消" },
    ).catch(() => false))
  )
    return;
  await api.delete("/documents/" + id);
  lab.value?.clear();
  refresh();
}
async function toggle(id: string, enabled: boolean) {
  info.value.skills = (
    await api.put("/skills/" + id, null, { params: { enabled } })
  ).data;
}
const key = ref("");
async function submit() {
  if (!jobText.value.trim() || busy.value) return;
  busy.value = true;
  key.value ||= Array.from(crypto.getRandomValues(new Uint32Array(4))).join(
    "-",
  );
  try {
    await api.post("/jobs", { text: jobText.value, key: key.value });
    key.value = "";
    jobText.value = "";
    await refresh();
  } finally {
    busy.value = false;
  }
}
let timer: number;
onMounted(() => {
  refresh();
  timer = window.setInterval(() => {
    if (
      [0, 5].includes(w.page) &&
      jobs.value.some((j) => ["running", "queued"].includes(j.status))
    )
      refresh();
  }, 2500);
});
onUnmounted(() => clearInterval(timer));
</script>

<template>
  <div class="shell">
    <div v-if="drawer" class="shade mobile" @click="drawer = false"></div>
    <aside :class="{ show: drawer }">
      <div class="brand">
        <span class="logo"><Waypoints /></span>MindBridge
      </div>
      <small>工作空间</small>
      <button
        v-for="(p, i) in pages"
        :class="{ active: w.page === i }"
        @click="go(i)"
      >
        <component :is="icons[i]" />{{ p }}
      </button>
      <footer><ShieldCheck />心理健康知识辅助<br />仅供学习，不提供诊断</footer>
    </aside>
    <main>
      <header>
        <button class="mobile" aria-label="展开导航" @click="drawer = true">
          <Menu /></button
        ><span class="desktop"><PanelLeft />工作空间<ChevronRight /></span
        >{{ pages[w.page] }}<i></i
        ><span class="online"
          ><b :class="{ off: !w.online }"></b
          >{{ w.online ? "服务正常" : "服务未连接" }}</span
        ><span class="avatar" :title="w.username">{{
          w.username.charAt(0).toUpperCase()
        }}</span>
        <span class="account-name" :title="w.username">{{ w.username }}</span>
        <button
          class="signout"
          aria-label="退出登录"
          title="退出登录"
          @click="w.logout"
          :disabled="w.signingOut"
        >
          <LogOut /><span>退出</span>
        </button>
      </header>
      <section>
        <div v-if="!w.online" class="line">
          正在连接服务<button @click="refresh"><RefreshCw />重试</button>
        </div>
        <template v-if="w.page === 0">
          <div class="hero">
            <div>
              <h1>欢迎回来，{{ w.username }}</h1>
              <p>在 MindBridge，与智能体一起探索心理健康知识。</p>
              <button class="primary" @click="start"><Plus />发起对话</button>
            </div>
          </div>
          <div class="metrics">
            <button
              v-for="(label, i) in metrics"
              class="box"
              @click="go([2, 1, 5, 4][i])"
            >
              <span class="icon" :class="'c' + i"
                ><component
                  :is="[Bot, MessagesSquare, ListChecks, Wrench][i]" /></span
              ><span
                >{{ label }}<strong>{{ info.stats[i] ?? "–" }}</strong></span
              ><ArrowUpRight />
            </button>
          </div>
          <div class="grid">
            <article class="box">
              <div class="title">
                <h2>智能体概览</h2>
                <button @click="go(2)">查看全部 <ArrowRight /></button>
              </div>
              <div v-for="(a, i) in info.agents as any[]" class="line">
                <span class="icon" :class="'c' + i"
                  ><component :is="[Workflow, LibraryBig, ShieldCheck][i]"
                /></span>
                <div>
                  <h3>{{ a.role }}</h3>
                  {{ a.name }}
                </div>
                <i /><span class="pill" :class="a.status">{{
                  statuses[a.status]
                }}</span>
              </div>
            </article>
            <article class="box">
              <div class="title">
                <h2>任务分布</h2>
                <button @click="go(5)"><ArrowUpRight /></button>
              </div>
              <div class="chart">
                <div class="ring" :style="{ background: donut }">
                  <div>
                    <strong>{{ info.stats[2] }}</strong>总任务
                  </div>
                </div>
                <div class="legend">
                  <div
                    v-for="(n, k, i) in info.statuses as Record<string, number>"
                  >
                    <b :style="{ background: statsColors[i] }"></b
                    >{{ statuses[k] }}<i />{{ n }}
                  </div>
                </div>
              </div>
            </article>
          </div>
        </template>
        <div v-else class="title heading">
          <h1>{{ pages[w.page] }}</h1>
          <button @click="refresh"><RefreshCw />刷新</button>
        </div>
        <article class="box" v-if="w.page === 0 || w.page === 4">
          <div class="title">
            <h2>{{ w.page ? "执行记录" : "最近执行" }}</h2>
            <button v-if="!w.page" @click="go(4)">
              全部追踪 <ArrowRight />
            </button>
          </div>
          <div class="empty" v-if="!traces.length">
            暂无执行记录<button @click="start">
              开始首次对话 <ArrowRight />
            </button>
          </div>
          <button
            class="line full"
            v-for="t in traces.slice(0, w.page ? 100 : 4)"
            @click="inspect(t.id)"
          >
            <Activity />
            <h3>{{ routes[t.route] || "请求处理" }}</h3>
            <code class="desktop">{{
              w.page ? t.id : t.id.slice(0, 12)
            }}</code><i /><span class="pill" :class="t.status">{{
              statuses[t.status]
            }}</span
            >{{ t.ms ?? "–" }} ms
            <span class="desktop">{{ date(t.created) }}</span><ChevronRight />
          </button>
        </article>
        <div v-if="w.page === 1" class="box chat">
          <div class="history">
            <button :disabled="busy" class="primary" @click="start">
              <Plus />新建会话</button
            ><small>历史会话</small
            ><button
              v-for="c in chats"
              :disabled="busy"
              :class="{ active: cid === c.id }"
              @click="openChat(c.id)"
            >
              {{ c.title }}
            </button>
          </div>
          <div class="thread">
            <div class="line"><Bot />CoordinatorAgent<i />{{ info.mode }}</div>
            <div ref="log" class="messages">
              <div v-if="!messages.length" class="intro">
                <span class="logo"><Sparkles /></span>
                <h2>今天想了解什么？</h2>
                <p>
                  共享演示空间，请勿输入个人隐私。启用模型后，问题、历史摘录和相关资料将发送给模型服务商。遇到紧急危险请立即联系当地紧急服务。
                </p>
                <button
                  v-for="q in [
                    '考试压力很大，怎么办？',
                    '睡前可以刷手机吗？',
                    '生成报告 学习与休息',
                  ]"
                  @click="prompt = q"
                >
                  {{ q }}<ArrowUpRight />
                </button>
              </div>
              <div
                v-for="(m, i) in messages"
                :class="m.role"
                :key="(m.trace_id ?? i) + m.role"
              >
                <EvidenceAnswer v-if="m.role === 'assistant'" :message="m" />
                <div v-else class="bubble">{{ m.content }}</div>
                <button
                  v-if="m.role === 'assistant' && m.trace_id"
                  @click="inspect(m.trace_id)"
                >
                  <Workflow />{{
                    m.origin === "模型不可用"
                      ? "模型不可用 · 已用本地回答"
                      : m.origin === "引用校验失败"
                        ? "引用校验失败 · 已回退"
                        : m.origin
                  }}
                  · 执行追踪
                </button>
              </div>
              <p v-if="sending" role="status">正在处理…</p>
            </div>
            <div class="compose">
              <textarea
                v-model="prompt"
                placeholder="输入问题，Enter 发送，Shift + Enter 换行"
                maxlength="2000"
                @keydown.enter.exact.prevent="!$event.isComposing && send()"
              ></textarea
              ><button
                class="primary"
                aria-label="发送消息"
                :disabled="busy || !prompt.trim()"
                @click="send"
              >
                <ArrowUp />
              </button>
            </div>
            <p class="hint">
              仅作知识辅助，不能代替专业诊疗。工具指令可用「生成报告」「追加备注」「模拟预警」。
            </p>
          </div>
        </div>
        <template v-if="w.page === 2">
          <article class="box">
            <h2>协作成员 · 最近执行状态</h2>
            <div class="line" v-for="(a, i) in info.agents as any[]">
              <span class="icon" :class="'c' + i"><Bot /></span>
              <div>
                <h3>{{ a.name }} · {{ a.role }}</h3>
                {{ a.ability }}
              </div>
              <i /><span class="pill" :class="a.status">{{
                statuses[a.status]
              }}</span>
            </div>
          </article>
          <article class="box">
            <h2>技能配置</h2>
            <div class="line" v-for="s in info.skills">
              <div>
                <h3>{{ s.name }}</h3>
                触发词 · {{ s.keywords.join("、") }}
              </div>
              <i /><ElSwitch
                :model-value="s.enabled"
                @change="toggle(s.id, Boolean($event))"
              />
            </div></article
        ></template>
        <template v-if="w.page === 3">
          <RetrievalPanel ref="lab" />
          <article class="box">
            <div class="title">
              <h2>资料列表</h2>
              <button @click="upload?.click()"><Upload />上传文档</button
              ><input
                ref="upload"
                type="file"
                hidden
                accept=".txt,.md"
                @change="add"
              />
            </div>
            <p>
              仅限可信、无隐私的 UTF-8 文本，支持 TXT / Markdown，最大 60 KB。
            </p>
            <div class="line" v-for="d in docs">
              <FileText />
              <div>
                <h3>{{ d.name }}</h3>
                {{ d.chunks }} 个片段 · {{ date(d.created) }}
              </div>
              <i /><button aria-label="删除文档" @click="remove(d.id)">
                <Trash2 />
              </button>
            </div>
          </article>
        </template>
        <template v-if="w.page === 5">
          <article class="box">
            <h2>提交后台任务</h2>
            <form @submit.prevent="submit">
              <input
                v-model="jobText"
                @input="key = ''"
                required
                maxlength="2000"
                placeholder="例如，生成报告 睡眠与作息"
              /><button class="primary" :disabled="busy"><Plus />提交</button>
            </form>
          </article>
          <article class="box">
            <h2>任务队列</h2>
            <p v-if="!jobs.length">暂无后台任务</p>
            <div class="line" v-for="j in jobs">
              <div>
                <h3>{{ j.kind }} · {{ j.prompt.slice(0, 32) }}</h3>
                <code>{{ j.id }}</code><br />{{ date(j.created) }} · 重试
                {{ Math.max(0, j.attempts - 1) }} / 2 {{ j.error }}
              </div>
              <i /><span class="pill" :class="j.status">{{
                statuses[j.status]
              }}</span
              ><button v-if="j.trace_id" @click="inspect(j.trace_id)">
                追踪
              </button>
            </div>
          </article>
        </template>
      </section>
    </main>
    <TraceDialog
      v-if="detail"
      :detail="detail"
      :title="routes[detail.trace.route] || '请求处理'"
      :date="date(detail.trace.created)"
      :statuses="statuses"
      @close="detail = null"
    />
  </div>
</template>
