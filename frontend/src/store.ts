import { defineStore } from "pinia";
import axios from "axios";
import { ElMessage, ElMessageBox } from "element-plus";

export const api = axios.create({
  baseURL: "/api",
  timeout: 65000,
  headers: { "X-MindBridge": "1" },
});
interface Session {
  username: string | null;
  needs_setup: boolean;
  expires_at: number | null;
}
const tabs =
  typeof BroadcastChannel !== "undefined"
    ? new BroadcastChannel("mb-auth")
    : null;
let expiryTimer: number | undefined;

export const useWorkspace = defineStore("workspace", {
  state: () => ({
    username: "",
    setup: false,
    starting: true,
    signingOut: false,
    connectionError: "",
    notice: "",
    online: false,
    page: 0,
  }),
  actions: {
    init() {
      sessionStorage.removeItem("mb");
      if (tabs) tabs.onmessage = () => this.lock("已退出登录");
      api.interceptors.response.use(
        (r) => {
          this.online = true;
          return r;
        },
        (e) => {
          if (e.config?.url?.startsWith("/auth/")) return Promise.reject(e);
          if (e.response?.status === 401) this.lock("登录已过期，请重新登录");
          else if (!e.response || e.response.status === 503)
            this.online = false;
          const msg = e.response?.data?.detail;
          if (e.response?.status !== 401)
            ElMessage.error(
              typeof msg === "string" ? msg : "操作失败，请检查输入或服务状态",
            );
          return Promise.reject(e);
        },
      );
      this.restore();
    },
    lock(notice = "") {
      clearTimeout(expiryTimer);
      this.notice = notice;
      this.page = 0;
      this.username = "";
      this.online = false;
      ElMessageBox.close();
    },
    accept(session: Session) {
      clearTimeout(expiryTimer);
      this.setup = session.needs_setup;
      this.username = session.username || "";
      this.notice = "";
      if (session.expires_at)
        expiryTimer = window.setTimeout(
          () => this.lock("登录已过期，请重新登录"),
          Math.max(0, session.expires_at - Date.now()),
        );
    },
    async restore() {
      this.starting = true;
      this.connectionError = "";
      try {
        this.accept(
          (await api.get<Session>("/auth/session", { timeout: 10000 })).data,
        );
      } catch (error) {
        this.connectionError =
          (axios.isAxiosError(error) && error.response?.data?.detail) ||
          "连接工作区失败，请确认服务正在运行。";
      } finally {
        this.starting = false;
      }
    },
    async login(username: string, password: string, setup_code?: string) {
      const result = await api.post<Session>(
        this.setup ? "/auth/setup" : "/auth/login",
        { username, password, setup_code },
      );
      this.accept(result.data);
    },
    async logout() {
      if (this.signingOut) return;
      this.signingOut = true;
      try {
        await api.post("/auth/logout");
        this.lock("已安全退出");
        tabs?.postMessage("logout");
      } catch {
        ElMessage.error("退出失败，请检查网络后重试");
      } finally {
        this.signingOut = false;
      }
    },
  },
});
