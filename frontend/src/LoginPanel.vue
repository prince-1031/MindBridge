<script setup lang="ts">
import { ref } from "vue";
import axios from "axios";
import {
  ArrowRight,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
  UserRound,
  Waypoints,
} from "lucide-vue-next";
import { useWorkspace } from "./store";

const w = useWorkspace();
const username = ref("");
const password = ref("");
const confirm = ref("");
const code = ref("");
const visible = ref(false);
const busy = ref(false);
const error = ref("");
const help = ref(false);
async function submit() {
  if (busy.value) return;
  w.notice = error.value = "";
  const name = username.value.trim();
  if (!/^[a-zA-Z0-9_\-\u4e00-\u9fff]{2,32}$/.test(name)) {
    error.value = "用户名为 2–32 位，可使用中文、字母、数字、下划线和短横线";
    return;
  }
  if ([...password.value].length < 12 || !password.value.trim()) {
    error.value = "请输入至少 12 个字符的密码";
    return;
  }
  if (w.setup && password.value !== confirm.value) {
    error.value = "两次输入的密码不一致";
    return;
  }
  busy.value = true;
  try {
    await w.login(
      name,
      password.value,
      w.setup ? code.value.trim() : undefined,
    );
  } catch (err) {
    const res = axios.isAxiosError(err) ? err.response : null;
    error.value = res?.data?.detail || "连接失败，请检查网络后重试";
    if (res?.status === 409) {
      password.value = confirm.value = code.value = "";
      await w.restore();
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="gateway">
    <div class="landscape">
      <div class="brand">
        <span class="logo"><Waypoints /></span>MindBridge
      </div>
      <div class="welcome">
        <h1>从提问开始，<br />探索心理健康知识。</h1>
        <p>和智能体对话，查看引用，回到原文核对。</p>
      </div>
    </div>
    <div class="form-side">
      <div v-if="w.starting" class="checking" role="status">
        <LoaderCircle class="spin" />正在连接工作区
      </div>
      <div v-else-if="w.connectionError" class="auth-form">
        <h2>暂时无法连接</h2>
        <p role="alert">{{ w.connectionError }}</p>
        <button class="primary" @click="w.restore">
          <RefreshCw />重新连接
        </button>
      </div>
      <form v-else class="auth-form" @submit.prevent="submit">
        <h2>{{ w.setup ? "创建工作区账号" : "欢迎回来" }}</h2>
        <p>
          {{
            w.setup
              ? "首次使用，请设置自己的用户名和密码。"
              : "登录 MindBridge，继续上次的探索。"
          }}
        </p>
        <div v-if="w.setup" class="field">
          <label for="code">初始化口令</label>
          <div class="input-row">
            <KeyRound />
            <input
              id="code"
              v-model="code"
              type="password"
              autocomplete="off"
              placeholder="粘贴 APP_TOKEN 的值"
              maxlength="256"
              required
              aria-describedby="setup-hint"
            />
          </div>
          <span id="setup-hint"
            >在项目根目录的 <code>.env</code> 中复制
            <code>APP_TOKEN=</code> 后的值，仅首次需要。</span
          >
        </div>
        <div class="field">
          <label for="username">用户名</label>
          <div class="input-row">
            <UserRound />
            <input
              id="username"
              v-model="username"
              name="username"
              autocomplete="username"
              required
              maxlength="32"
              :placeholder="
                w.setup ? '2–32 位，支持中文和英文' : '请输入用户名'
              "
              autocapitalize="none"
              spellcheck="false"
            />
          </div>
        </div>
        <div class="field">
          <label for="password">{{ w.setup ? "设置密码" : "密码" }}</label>
          <div class="input-row">
            <LockKeyhole />
            <input
              id="password"
              name="password"
              v-model="password"
              :type="visible ? 'text' : 'password'"
              :autocomplete="w.setup ? 'new-password' : 'current-password'"
              maxlength="128"
              required
              :placeholder="w.setup ? '至少 12 个字符' : '请输入密码'"
            />
            <button
              class="reveal"
              type="button"
              :aria-label="visible ? '隐藏密码' : '显示密码'"
              :aria-pressed="visible"
              @click="visible = !visible"
            >
              <EyeOff v-if="visible" /><Eye v-else />
            </button>
          </div>
        </div>
        <div v-if="w.setup" class="field">
          <label for="confirm">确认密码</label>
          <div class="input-row">
            <ShieldCheck />
            <input
              id="confirm"
              v-model="confirm"
              type="password"
              autocomplete="new-password"
              maxlength="128"
              required
              placeholder="再次输入密码"
            />
          </div>
        </div>
        <template v-else>
          <button
            type="button"
            class="help"
            @click="help = !help"
            :aria-expanded="help"
          >
            忘记密码？
          </button>
          <div v-if="help" class="recovery">
            请在项目目录运行
            <code>docker compose exec backend python auth.py</code>
            重设密码。使用开发版时请参考部署文档。
          </div>
        </template>
        <div v-if="error" class="auth-error" role="alert">{{ error }}</div>
        <div v-else-if="w.notice" class="notice" role="status">
          {{ w.notice }}
        </div>
        <button type="submit" class="primary" :disabled="busy">
          <LoaderCircle v-if="busy" class="spin" />
          {{
            busy ? "正在验证…" : w.setup ? "创建账号并进入工作台" : "登录工作台"
          }}
          <ArrowRight v-if="!busy" />
        </button>
        <div class="disclaimer">
          <ShieldCheck />仅供学习演示，请使用虚构资料。
        </div>
      </form>
    </div>
  </div>
</template>

<style scoped>
.gateway {
  display: grid;
  grid-template-columns: 50% 1fr;
  min-height: 100dvh;
  background: #fff;
}
.landscape {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  padding: clamp(32px, 4.7vw, 90px);
  background:
    radial-gradient(ellipse at 100% 52%, #ffe8db 0%, transparent 52%),
    linear-gradient(150deg, #e2dcff, #f3f0ff 41%, #e1d7ff 70%);
}
.landscape::after {
  content: "";
  position: absolute;
  inset: auto 0 0;
  height: 53%;
  background: url("/valley.svg") 67% bottom / cover no-repeat;
  z-index: -1;
}
.brand {
  padding: 0;
  font-size: clamp(22px, 1.8vw, 31px);
  letter-spacing: -0.9px;
  color: #302a58;
  gap: 13px;
}
.logo {
  width: 42px;
  height: 42px;
  box-shadow: 0 6px 15px #7355d42b;
}
.logo svg {
  width: 27px;
  height: 27px;
}
.welcome {
  position: absolute;
  top: 25%;
  left: clamp(32px, 4.7vw, 90px);
  right: 5%;
  color: #302961;
}
.welcome h1 {
  font-size: clamp(32px, min(3.65vw, 6.1vh), 72px);
  line-height: 1.24;
  font-weight: 700;
  letter-spacing: 0.01em;
}
.welcome p {
  font-size: clamp(15px, 1.2vw, 21px);
  line-height: 1.9;
  color: #676487;
  margin-top: 22px;
}
.form-side {
  display: grid;
  place-items: center;
  padding: 42px 8%;
}
.auth-form {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 0;
  width: min(100%, 400px);
  min-width: 0;
  margin: 0;
}
.auth-form h2 {
  font-size: 30px;
  color: #26243e;
  letter-spacing: 0.01em;
}
.auth-form p {
  font-size: 15px;
  margin: 10px 0 29px;
  color: #6c7086;
}
.field {
  margin-bottom: 19px;
}
.field label {
  display: block;
  font-weight: 600;
  margin-bottom: 9px;
  font-size: 14px;
}
.field span,
.recovery {
  display: block;
  color: #666b82;
  font-size: 12px;
  line-height: 1.7;
  margin-top: 7px;
}
.auth-form code {
  font-family: monospace;
  color: #564c80;
  overflow-wrap: anywhere;
}
.input-row {
  display: flex;
  align-items: center;
  border: 1px solid #dcdce9;
  padding: 0 14px;
  gap: 11px;
  border-radius: 12px;
  transition:
    box-shadow 0.15s,
    border-color 0.15s;
  color: #81839c;
  background: white;
}
.input-row:focus-within {
  border-color: #8064e3;
  box-shadow: 0 0 0 4px #7852e612;
  color: #7056d8;
}
.input-row input {
  width: 100%;
  border: none;
  outline: none;
  color: #282743;
  height: 48px;
  padding: 0;
  flex: 1;
}
.input-row input::placeholder {
  color: #9193a9;
}
.reveal {
  padding: 9px;
  margin-right: -9px;
}
.auth-form .primary {
  height: 50px;
  border-radius: 12px;
  margin: 7px 0 0;
  font-size: 15px;
  gap: 12px;
  box-shadow: 0 6px 16px #7056d830;
}
.help {
  font-size: 13px;
  align-self: flex-end;
  padding: 4px 0 4px 10px;
  margin: -9px 0 14px;
  color: #6043c0;
}
.help:hover {
  background: none;
  text-decoration: underline;
}
.recovery {
  margin: -4px 0 14px;
  padding: 10px 12px;
  background: #f5f3ff;
  border-radius: 9px;
}
.auth-error,
.notice {
  line-height: 1.6;
  font-size: 13px;
  padding-bottom: 10px;
  color: #aa2743;
}
.notice {
  color: #5540ac;
}
.disclaimer,
.checking {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #767a90;
  font-size: 12px;
  gap: 6px;
  margin-top: 24px;
}
.disclaimer svg {
  width: 15px;
  height: 15px;
}
.spin {
  animation: spin 0.85s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
@media (max-width: 800px) {
  .gateway {
    grid-template-columns: 100%;
    grid-template-rows: auto 1fr;
  }
  .landscape {
    padding: 0 max(6vw, 22px);
    min-height: 112px;
    height: 18dvh;
    max-height: 175px;
    display: flex;
    align-items: center;
  }
  .landscape::after {
    height: 100%;
    background-position: 64% bottom;
    mask-image: linear-gradient(100deg, transparent 26%, #000 85%);
  }
  .welcome {
    display: none;
  }
  .brand {
    font-size: 22px;
    gap: 9px;
  }
  .logo {
    width: 34px;
    height: 34px;
  }
  .logo svg {
    width: 23px;
    height: 23px;
  }
  .form-side {
    padding: 30px max(6vw, 22px);
  }
  .auth-form h2 {
    font-size: 26px;
  }
  .auth-form p {
    font-size: 14px;
    margin: 6px 0 21px;
  }
  .field {
    margin-bottom: 15px;
  }
  .input-row input {
    font-size: 16px;
    height: 46px;
  }
  .disclaimer {
    margin-top: 18px;
  }
}
</style>
