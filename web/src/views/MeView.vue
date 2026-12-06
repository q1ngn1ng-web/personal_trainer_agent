<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { authState, logout } from "../auth";
import { api, type RuntimeConfigView } from "../api";
import { useRouter } from "vue-router";

const router = useRouter();

async function doLogout() {
  await logout();
  router.push({ name: "login" });
}

const roleLabel: Record<string, string> = {
  org_admin: "组织管理员",
  admin: "小组管理员",
  member: "成员",
};

const displayName = () => authState.viewer?.display_name || authState.viewer?.email || "成员";
const email = () => authState.viewer?.email || "";
const orgId = computed(() => authState.viewer?.org_id ?? null);
const role = computed(() => authState.viewer?.role ?? "member");

// 模型接入配置（per-user-model-config）：mine=个人层（人人可用）；inst=实例默认层（管理员）。
// 解析链 user > instance > env；key/token 打码（留空 = 不修改）。
const PRESETS: Record<string, { base_url: string; model: string; label: string }> = {
  deepseek: { label: "DeepSeek", base_url: "https://api.deepseek.com", model: "deepseek-chat" },
  kimi: { label: "Kimi / Moonshot", base_url: "https://api.moonshot.cn/v1", model: "moonshot-v1-8k" },
  glm: { label: "智谱 GLM", base_url: "https://open.bigmodel.cn/api/paas/v4", model: "glm-4-flash" },
  dashscope: { label: "阿里云百炼（兼容端点）", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-flash" },
  openai: { label: "OpenAI", base_url: "https://api.openai.com/v1", model: "gpt-4o-mini" },
  openrouter: { label: "OpenRouter", base_url: "https://openrouter.ai/api/v1", model: "openai/gpt-4o-mini" },
  custom: { label: "自定义（OpenAI 兼容）", base_url: "", model: "" },
};

const SOURCE_HINT: Record<string, string> = {
  user: "我的配置",
  instance: "实例默认",
  env: "来自 .env",
  none: "未配置",
  default: "默认",
};

function makeConfigScope(kind: "mine" | "instance") {
  const view = ref<RuntimeConfigView | null>(null);
  const busy = ref(false);
  const testing = ref(false);
  const testResult = ref<{ ok: boolean; detail: string } | null>(null);
  const preset = ref("custom");
  const llmKey = ref("");
  const llmBase = ref("");
  const llmModel = ref("");
  const mineruToken = ref("");
  const mineruBase = ref("");
  const mineruModel = ref("vlm");
  const mineruEnabled = ref(false);

  function sourceHint(f?: { source?: string; hint?: string }) {
    if (!f) return "";
    const label = SOURCE_HINT[f.source || "none"] || f.source;
    if (f.configured && f.hint) return `${label}（····${f.hint}）`;
    return label;
  }

  function apply(v: RuntimeConfigView) {
    view.value = v;
    llmBase.value = v.llm.base_url.value || "";
    llmModel.value = v.llm.model.value || "";
    mineruBase.value = v.mineru.base_url.value || "";
    mineruModel.value = v.mineru.model_version.value || "vlm";
    mineruEnabled.value = v.mineru.enabled.value;
    llmKey.value = "";
    mineruToken.value = "";
  }

  async function load() {
    if (!authState.viewer) return;
    try {
      apply(kind === "mine" ? await api.getMyRuntimeConfig() : await api.getRuntimeConfig());
    } catch {
      view.value = null;
    }
  }

  async function save() {
    busy.value = true;
    try {
      const llm: Record<string, string> = { base_url: llmBase.value.trim(), model: llmModel.value.trim() };
      if (llmKey.value.trim()) llm.api_key = llmKey.value.trim();
      const mineru: Record<string, string | boolean> = {
        base_url: mineruBase.value.trim(),
        model_version: mineruModel.value,
        enabled: String(mineruEnabled.value),
      };
      if (mineruToken.value.trim()) mineru.api_token = mineruToken.value.trim();
      apply(
        kind === "mine"
          ? await api.putMyRuntimeConfig({ llm, mineru })
          : await api.putRuntimeConfig({ llm, mineru })
      );
      toast(kind === "mine" ? "模型接入已保存——立即生效" : "实例默认已保存——立即生效");
    } catch (e: any) {
      toast(e.message || "保存失败");
    } finally {
      busy.value = false;
    }
  }

  async function test() {
    testing.value = true;
    testResult.value = null;
    try {
      testResult.value = kind === "mine" ? await api.testMyMineru() : await api.testMineru();
    } catch (e: any) {
      testResult.value = { ok: false, detail: e.message || "测试失败" };
    } finally {
      testing.value = false;
    }
  }

  function onPresetChange() {
    const p = PRESETS[preset.value];
    if (!p) return;
    if (p.base_url) llmBase.value = p.base_url;
    if (p.model) llmModel.value = p.model;
  }

  return { kind, view, busy, testing, testResult, preset, llmKey, llmBase, llmModel, mineruToken, mineruBase, mineruModel, mineruEnabled, sourceHint, load, save, test, onPresetChange };
}

const mine = reactive(makeConfigScope("mine"));
const inst = reactive(makeConfigScope("instance"));
// 实例默认卡可见性以 GET 成败为准（403 即隐藏），前端不复刻角色推断
const canManageInstance = computed(() => inst.view !== null);

// 我的小组（member-invite）：个人模式可建组/等邀请；admin+ 可拉人
const invites = ref<{ membership_id: number; org_name: string; inviter_name: string | null }[]>([]);
const orgName = ref("");
const members = ref<{ user_id: number; email: string; display_name: string | null; role: string; status: string }[]>([]);
const candQuery = ref("");
const candidates = ref<{ user_id: number; email: string; display_name: string | null }[]>([]);
const newOrgName = ref("");
const inviteEmail = ref("");
const busy = ref(false);

function toast(msg: string) {
  (window as any).__toast?.(msg);
}

// 主题三态（外观设置）已随 Notion 纸面风格（纯浅色）退役

async function loadOrg() {
  if (orgId.value == null) {
    try {
      invites.value = (await api.myInvites()).invites;
    } catch {
      invites.value = [];
    }
    return;
  }
  try {
    members.value = await fetchMembers();
  } catch {
    members.value = [];
  }
}

async function fetchMembers() {
  // /api/org/members 需管理动作权限：member 档不拉取（视图只对 admin+ 展示）
  if (role.value === "member") return [];
  const res = await api.orgMembers();
  return res.members;
}

async function createOrg() {
  if (!newOrgName.value.trim()) return;
  busy.value = true;
  try {
    const res = await api.createOrg(newOrgName.value.trim());
    toast(`已创建「${res.name}」，你是组织管理员`);
    authState.viewer = await api.me();
    newOrgName.value = "";
    await loadOrg();
  } catch (e: any) {
    toast(e.message || "建组失败");
  } finally {
    busy.value = false;
  }
}

async function searchCandidates() {
  if (orgId.value == null) return;
  try {
    candidates.value = (await api.listCandidates(orgId.value, candQuery.value)).candidates;
  } catch (e: any) {
    toast(e.message || "候选搜索失败");
  }
}

async function invite(email: string) {
  if (orgId.value == null) return;
  busy.value = true;
  try {
    await api.inviteMember(orgId.value, email);
    toast(`已邀请 ${email}（等待对方在「我的邀请」里接受）`);
    candidates.value = candidates.value.filter((c) => c.email !== email);
    members.value = await fetchMembers();
  } catch (e: any) {
    toast(e.message || "邀请失败");
  } finally {
    busy.value = false;
  }
}

async function remove(uid: number) {
  if (orgId.value == null || !window.confirm("移除该成员？其资格将被停用（数据保留）。")) return;
  try {
    await api.removeMember(orgId.value, uid);
    toast("已移除");
    members.value = await fetchMembers();
  } catch (e: any) {
    toast(e.message || "移除失败");
  }
}

async function promote(uid: number) {
  if (orgId.value == null) return;
  try {
    await api.setMemberRole(orgId.value, uid, { role: "admin" });
    toast("已升级为小组管理员（默认配额 10）");
    members.value = await fetchMembers();
  } catch (e: any) {
    toast(e.message || "操作失败");
  }
}

async function accept(membershipId: number) {
  try {
    await api.acceptInvite(membershipId);
    toast("已接受邀请——进组成功");
    authState.viewer = await api.me();
    invites.value = [];
    await loadOrg();
  } catch (e: any) {
    toast(e.message || "接受失败");
  }
}

onMounted(() => {
  void loadOrg();
  void mine.load();
  void inst.load();
});
</script>

<template>
  <div>
    <div class="page-head">
      <h1 class="page-title">我的</h1>
    </div>

    <div class="card">
      <div class="card-head">
        <div style="min-width: 0;">
          <div class="card-title">{{ authState.viewer ? displayName() : '本地个人版' }}</div>
          <div style="color: var(--muted); font-size: 13px; margin-top: 2px;">
            {{ authState.viewer ? roleLabel[authState.viewer.role] || authState.viewer.role : '单用户模式，无需登录' }}
            <template v-if="authState.viewer && orgId != null"> · 我的小组</template>
          </div>
          <div v-if="authState.viewer && email()" style="color: var(--muted); font-size: 13px; margin-top: 2px; overflow-wrap: anywhere;">
            注册邮箱：{{ email() }}
          </div>
        </div>
      </div>
      <button v-if="authState.authEnabled" class="btn ghost" @click="doLogout">退出登录</button>
    </div>

    <!-- 我的邀请（被邀请人侧） -->
    <div v-if="authState.viewer && invites.length" class="card">
      <div class="card-title" style="margin-bottom: 8px;">我的邀请</div>
      <div v-for="i in invites" :key="i.membership_id" class="list-item">
        <div style="flex: 1; min-width: 0;">
          <b>{{ i.org_name }}</b>
          <div style="font-size: 12.5px; color: var(--muted);">邀请人：{{ i.inviter_name || '管理员' }}</div>
        </div>
        <button class="btn primary sm" :disabled="busy" @click="accept(i.membership_id)">接受</button>
      </div>
    </div>

    <!-- 个人模式：建组入口 -->
    <div v-if="authState.viewer && orgId == null && !invites.length" class="card">
      <div class="card-title" style="margin-bottom: 8px;">我的小组</div>
      <p style="font-size: 13px; color: var(--muted); margin: 0 0 8px;">
        你还没有加入任何小组——创建一个（你是组织管理员），或等待朋友邀请。
      </p>
      <div style="display: flex; gap: 8px;">
        <input v-model="newOrgName" class="input" style="flex: 1;" placeholder="小组名称（如：Redis 互助小组）" />
        <button class="btn primary" :disabled="busy" @click="createOrg">创建小组</button>
      </div>
    </div>

    <!-- 组内：成员管理（admin+ 可拉人；org_admin 可升降/移除） -->
    <div v-if="authState.viewer && orgId != null" class="card">
      <div class="card-head" style="margin-bottom: 8px;">
        <div class="card-title">成员管理</div>
        <span class="badge gray">{{ roleLabel[role] || role }}</span>
      </div>

      <template v-if="role !== 'member'">
        <div style="display: flex; gap: 8px; margin-bottom: 8px;">
          <input v-model="candQuery" class="input" style="flex: 1;" placeholder="按邮箱/昵称搜索已注册用户" @keyup.enter="searchCandidates" />
          <button class="btn sm" :disabled="busy" @click="searchCandidates">搜索</button>
        </div>
        <div v-if="candidates.length" style="margin-bottom: 10px;">
          <div v-for="c in candidates" :key="c.user_id" class="list-item">
            <div style="flex: 1; min-width: 0;">{{ c.display_name || c.email }}<span style="color: var(--faint); font-size: 12px; margin-left: 6px;">{{ c.email }}</span></div>
            <button class="btn primary sm" :disabled="busy" @click="invite(c.email)">邀请</button>
          </div>
        </div>
        <div style="display: flex; gap: 8px; margin-bottom: 10px;">
          <input v-model="inviteEmail" class="input" style="flex: 1;" placeholder="或直接输入邮箱邀请" @keyup.enter="invite(inviteEmail)" />
          <button class="btn sm" :disabled="busy || !inviteEmail" @click="invite(inviteEmail)">邀请</button>
        </div>
      </template>

      <div v-if="members.length">
        <div v-for="m in members" :key="m.user_id" class="list-item">
          <div style="flex: 1; min-width: 0;">
            {{ m.display_name || m.email }}
            <span class="badge" :class="m.role === 'org_admin' ? 'brand' : m.role === 'admin' ? 'info' : 'gray'">
              {{ roleLabel[m.role] || m.role }}{{ m.status === 'invited' ? ' · 待接受' : '' }}
            </span>
          </div>
          <template v-if="role === 'org_admin' && m.role === 'member'">
            <button class="btn ghost sm" @click="promote(m.user_id)">升为管理员</button>
            <button class="btn ghost sm" style="color: var(--danger, #c0392b);" @click="remove(m.user_id)">移除</button>
          </template>
        </div>
      </div>
      <div v-else-if="role === 'member'" style="color: var(--muted); font-size: 13.5px;">
        你是普通成员——互相看进度的入口在小组内分享的计划里。
      </div>
    </div>

    <!-- 我的模型接入（per-user-model-config）：每个登录用户自己的配置，保存即生效 -->
    <div v-if="authState.viewer" class="card">
      <div class="card-head" style="margin-bottom: 4px;">
        <div class="card-title">模型接入</div>
        <span class="badge gray">我的配置 · 保存即生效</span>
      </div>
      <p style="font-size: 12.5px; color: var(--muted); margin: 0 0 14px;">
        你的训练由你自己的模型驱动（OpenAI Chat Completions 兼容——DeepSeek / Kimi /
        GLM / 百炼 / OpenRouter 等第三方端点都可直接接入）。未配置的字段回落实例默认或
        .env。密钥只保存不回显（留空 = 不修改）。
      </p>

      <div class="cfg-grid">
        <label>厂商预设</label>
        <select v-model="mine.preset" class="input" @change="mine.onPresetChange()">
          <option v-for="(p, key) in PRESETS" :key="key" :value="key">{{ p.label }}</option>
        </select>

        <label>API Key</label>
        <div>
          <input v-model="mine.llmKey" type="password" class="input" autocomplete="off" placeholder="sk-…（留空 = 不修改）" />
          <div class="cfg-hint">{{ mine.sourceHint(mine.view?.llm?.api_key) }}</div>
        </div>

        <label>接口地址</label>
        <div>
          <input v-model="mine.llmBase" class="input" placeholder="https://api.deepseek.com" />
          <div class="cfg-hint">{{ mine.sourceHint(mine.view?.llm?.base_url) }}</div>
        </div>

        <label>模型名</label>
        <div>
          <input v-model="mine.llmModel" class="input" placeholder="deepseek-chat" />
          <div class="cfg-hint">{{ mine.sourceHint(mine.view?.llm?.model) }}</div>
        </div>
      </div>

      <div class="cfg-section">
        <div class="cfg-section-title">MinerU 云解析（PDF/Word，可选）</div>
        <div class="cfg-grid">
          <label>API Token</label>
          <div>
            <input v-model="mine.mineruToken" type="password" class="input" autocomplete="off" placeholder="Bearer token（留空 = 不修改）" />
            <div class="cfg-hint">{{ mine.sourceHint(mine.view?.mineru?.api_token) }}</div>
          </div>

          <label>接口地址</label>
          <div>
            <input v-model="mine.mineruBase" class="input" placeholder="https://mineru.net/api/v4" />
            <div class="cfg-hint">{{ mine.sourceHint(mine.view?.mineru?.base_url) }}</div>
          </div>

          <label>模型版本</label>
          <div>
            <select v-model="mine.mineruModel" class="input">
              <option value="vlm">vlm（版式感知，推荐）</option>
              <option value="pipeline">pipeline</option>
            </select>
            <div class="cfg-hint">{{ mine.sourceHint(mine.view?.mineru?.model_version) }}</div>
          </div>

          <label></label>
          <label class="cfg-check">
            <input type="checkbox" v-model="mine.mineruEnabled" />
            启用 MinerU（关闭后 PDF/Word 一律本地解析）
          </label>

          <label></label>
          <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
            <button class="btn ghost sm" :disabled="mine.testing" @click="mine.test()">
              {{ mine.testing ? '测试中…（最长 60s）' : '连接测试（真实解析 1 页 PDF）' }}
            </button>
            <span v-if="mine.testResult" :class="mine.testResult.ok ? 'cfg-ok' : 'cfg-err'">
              {{ mine.testResult.ok ? '✓ ' : '✗ ' }}{{ mine.testResult.detail }}
            </span>
          </div>
        </div>
      </div>

      <div style="display: flex; justify-content: flex-end; margin-top: 14px;">
        <button class="btn primary" :disabled="mine.busy" @click="mine.save()">
          {{ mine.busy ? '保存中…' : '保存我的模型接入' }}
        </button>
      </div>
    </div>

    <!-- 实例默认（管理员）：未自定义用户的兜底；可见性以 GET 成败为准 -->
    <div v-if="canManageInstance" class="card">
      <div class="card-head" style="margin-bottom: 4px;">
        <div class="card-title">实例默认</div>
        <span class="badge gray">管理员 · 兜底配置</span>
      </div>
      <p style="font-size: 12.5px; color: var(--muted); margin: 0 0 14px;">
        给没有自定义模型接入的用户提供统一默认（解析顺序：我的配置 &gt; 实例默认 &gt;
        .env）。字段留空 = 回落 .env 或内置默认。
      </p>

      <div class="cfg-grid">
        <label>厂商预设</label>
        <select v-model="inst.preset" class="input" @change="inst.onPresetChange()">
          <option v-for="(p, key) in PRESETS" :key="key" :value="key">{{ p.label }}</option>
        </select>

        <label>API Key</label>
        <div>
          <input v-model="inst.llmKey" type="password" class="input" autocomplete="off" placeholder="sk-…（留空 = 清除覆盖）" />
          <div class="cfg-hint">{{ inst.sourceHint(inst.view?.llm?.api_key) }}</div>
        </div>

        <label>接口地址</label>
        <div>
          <input v-model="inst.llmBase" class="input" placeholder="https://api.deepseek.com" />
          <div class="cfg-hint">{{ inst.sourceHint(inst.view?.llm?.base_url) }}</div>
        </div>

        <label>模型名</label>
        <div>
          <input v-model="inst.llmModel" class="input" placeholder="deepseek-chat" />
          <div class="cfg-hint">{{ inst.sourceHint(inst.view?.llm?.model) }}</div>
        </div>
      </div>

      <div class="cfg-section">
        <div class="cfg-section-title">MinerU 云解析（PDF/Word）</div>
        <div class="cfg-grid">
          <label>API Token</label>
          <div>
            <input v-model="inst.mineruToken" type="password" class="input" autocomplete="off" placeholder="Bearer token（留空 = 清除覆盖）" />
            <div class="cfg-hint">{{ inst.sourceHint(inst.view?.mineru?.api_token) }}</div>
          </div>

          <label>接口地址</label>
          <div>
            <input v-model="inst.mineruBase" class="input" placeholder="https://mineru.net/api/v4" />
            <div class="cfg-hint">{{ inst.sourceHint(inst.view?.mineru?.base_url) }}</div>
          </div>

          <label>模型版本</label>
          <div>
            <select v-model="inst.mineruModel" class="input">
              <option value="vlm">vlm（版式感知，推荐）</option>
              <option value="pipeline">pipeline</option>
            </select>
            <div class="cfg-hint">{{ inst.sourceHint(inst.view?.mineru?.model_version) }}</div>
          </div>

          <label></label>
          <label class="cfg-check">
            <input type="checkbox" v-model="inst.mineruEnabled" />
            启用 MinerU（关闭后 PDF/Word 一律本地解析）
          </label>

          <label></label>
          <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
            <button class="btn ghost sm" :disabled="inst.testing" @click="inst.test()">
              {{ inst.testing ? '测试中…（最长 60s）' : '连接测试（真实解析 1 页 PDF）' }}
            </button>
            <span v-if="inst.testResult" :class="inst.testResult.ok ? 'cfg-ok' : 'cfg-err'">
              {{ inst.testResult.ok ? '✓ ' : '✗ ' }}{{ inst.testResult.detail }}
            </span>
          </div>
        </div>
      </div>

      <div style="display: flex; justify-content: flex-end; margin-top: 14px;">
        <button class="btn primary" :disabled="inst.busy" @click="inst.save()">
          {{ inst.busy ? '保存中…' : '保存实例默认' }}
        </button>
      </div>
    </div>

  </div>
</template>

<style scoped>
/* ui-list-polish / per-user-model-config：label 左置网格，输入受控宽度 */
.cfg-grid {
  display: grid;
  grid-template-columns: 150px minmax(0, 1fr);
  gap: 10px 16px;
  align-items: start;
}
.cfg-grid > label {
  font-size: 13px;
  color: var(--muted);
  padding-top: 8px;
}
.cfg-grid :is(.input, select.input) {
  max-width: 420px;
  width: 100%;
}
.cfg-hint {
  font-size: 12px;
  color: var(--faint);
  margin-top: 3px;
}
.cfg-section {
  border-top: 1px solid var(--line, #e9e7e4);
  margin-top: 16px;
  padding-top: 14px;
}
.cfg-section-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 10px;
}
.cfg-check {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13.5px;
  padding-top: 6px;
}
.cfg-ok { font-size: 12.5px; color: var(--ok, #448361); }
.cfg-err { font-size: 12.5px; color: var(--danger, #eb5757); }
</style>
