<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { authState, bootstrapAuth, logout } from "./auth";
import {
  CircleDot, Plus, LayoutDashboard, GraduationCap, CircleUser,
} from "lucide-vue-next";
import { cn } from "./lib/utils";

const route = useRoute();
const router = useRouter();
const toast = ref("");
let toastTimer = 0;

function showToast(msg: string) {
  toast.value = msg;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => (toast.value = ""), 2600);
}

onMounted(async () => {
  await bootstrapAuth();
  (window as any).__toast = showToast;
});

// 会话在页面停留期间失效（或首屏加载时守卫尚未就绪）：主动踢回登录页
watch(
  () => [authState.ready, authState.authEnabled, authState.viewer] as const,
  ([ready, enabled, viewer]) => {
    if (ready && enabled && !viewer && route.name !== "login") {
      router.push({ name: "login" });
    }
  }
);

const isLoginPage = computed(() => route.name === "login");

// 头像菜单：悬停自动展开（移开 0.5s 收起），点击可开合，点外部 / Esc 即关闭
const menuOpen = ref(false);
let menuCloseTimer = 0;
function toggleMenu() {
  window.clearTimeout(menuCloseTimer);
  menuOpen.value = !menuOpen.value;
}
function closeMenu() {
  window.clearTimeout(menuCloseTimer);
  menuOpen.value = false;
}

// 「训练教练是什么」介绍弹层（overview-and-coach-intro）
const showCoachIntro = ref(false);
function openMenuOnHover() {
  window.clearTimeout(menuCloseTimer);
  menuOpen.value = true;
}
function scheduleMenuClose() {
  window.clearTimeout(menuCloseTimer);
  menuCloseTimer = window.setTimeout(() => (menuOpen.value = false), 500);
}
function onDocClick() {
  menuOpen.value = false;
}
function onEsc(e: KeyboardEvent) {
  if (e.key === "Escape") menuOpen.value = false;
}
watch(menuOpen, (open) => {
  if (open) {
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onEsc);
  } else {
    document.removeEventListener("click", onDocClick);
    document.removeEventListener("keydown", onEsc);
  }
});

// 侧栏悬停展开：鼠标进入 rail（含左上「练」logo）即展开显示文字，移开 0.1s 收起
const railOpen = ref(false);
let railCloseTimer = 0;
function openRail() {
  window.clearTimeout(railCloseTimer);
  railOpen.value = true;
}
function scheduleRailClose() {
  window.clearTimeout(railCloseTimer);
  railCloseTimer = window.setTimeout(() => (railOpen.value = false), 100);
}

onBeforeUnmount(() => {
  window.clearTimeout(menuCloseTimer);
  window.clearTimeout(railCloseTimer);
  document.removeEventListener("click", onDocClick);
  document.removeEventListener("keydown", onEsc);
});

// 主题机制（三态浅/深）已随 Notion 纸面风格（纯浅色）退役

// rail 导航（Notion 纸面：灰底墨字选中态，无彩色指示条）
const navs = [
  { name: "today", ico: CircleDot, label: "今日训练" },
  { name: "wizard", ico: Plus, label: "新建训练" },
  { name: "dashboard", ico: LayoutDashboard, label: "仪表盘" },
  { name: "trainings", ico: GraduationCap, label: "我的训练" },
  { name: "me", ico: CircleUser, label: "我的" },
];

const pageTitle = computed(() => {
  if (route.name === "wizard") return "新建训练";
  return navs.find((n) => n.name === route.name)?.label || "";
});

const who = computed(() => {
  if (authState.viewer) {
    const v = authState.viewer as any;
    return v.display_name || v.email || "我";
  }
  return "我";
});
const initial = computed(() => who.value.slice(0, 1).toUpperCase());

async function doLogout() {
  await logout();
  router.push({ name: "login" });
}
</script>

<template>
  <div v-if="!authState.ready" class="flex min-h-screen items-center justify-center">
    <span class="inline-block h-6 w-6 animate-spin rounded-full border-2 border-line border-t-primary" />
  </div>
  <router-view v-else-if="isLoginPage" />
  <div v-else class="flex min-h-screen bg-bg text-text">
    <!-- 图标 rail：悬停自动展开显示文字（移开 0.1s 收起）；纸面底色与画布连成一体 -->
    <aside
      class="sticky top-0 flex h-screen flex-shrink-0 flex-col border-r border-line bg-bg transition-[width] duration-200 ease-in-out"
      :class="railOpen ? 'w-[196px] items-stretch' : 'w-[72px] items-center'"
      @mouseenter="openRail"
      @mouseleave="scheduleRailClose"
    >
      <router-link
        :to="{ name: 'today' }"
        class="flex items-center gap-2.5"
        :class="railOpen ? 'px-5 pt-4 pb-1' : 'mt-3 mb-2'"
        title="训练教练 · 回首页"
      >
        <span class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded bg-ink text-[15px] font-semibold text-white">练</span>
        <span v-if="railOpen" class="text-sm font-semibold text-text">训练教练</span>
      </router-link>

      <nav class="flex flex-col gap-1 pt-2" :class="railOpen ? 'px-3' : 'items-center'">
        <router-link
          v-for="n in navs"
          :key="n.name"
          :to="{ name: n.name }"
          class="flex h-11 items-center rounded transition-colors duration-150"
          :class="cn(
            railOpen ? 'w-full justify-start gap-3 px-3' : 'w-11 justify-center',
            route.name === n.name
              ? 'bg-surface-2 text-text font-medium'
              : 'text-muted hover:bg-surface-2 hover:text-text',
          )"
        >
          <component :is="n.ico" class="h-5 w-5 flex-shrink-0" />
          <span v-if="railOpen" class="truncate text-sm">{{ n.label }}</span>
        </router-link>
      </nav>

      <!-- rail 底部：关于 mini（overview-and-coach-intro：点击弹介绍层） -->
      <div class="mt-auto flex flex-col gap-1" :class="railOpen ? 'px-3 pb-4' : 'mb-3 items-center'">
        <button
          class="relative flex h-9 items-center rounded text-faint transition-colors duration-150 hover:bg-surface-2 hover:text-text"
          :class="railOpen ? 'w-full justify-start gap-3 px-3' : 'w-9 justify-center'"
          title="训练教练是什么？"
          @click="showCoachIntro = true"
        >
          <span class="flex h-4 w-4 flex-shrink-0 items-center justify-center text-[13px] font-medium">?</span>
          <span v-if="railOpen" class="text-left text-xs leading-4 text-muted">训练教练是什么</span>
        </button>
      </div>
    </aside>

    <!-- 52px 顶栏 + 1080px 内容区 -->
    <div class="flex min-w-0 flex-1 flex-col">
      <header class="sticky top-0 z-40 flex h-[52px] items-center justify-between border-b border-line bg-bg px-5">
        <div class="text-[15px] font-semibold">{{ pageTitle }}</div>
        <div
          class="relative"
          @click.stop
          @mouseenter="openMenuOnHover"
          @mouseleave="scheduleMenuClose"
        >
          <button
            class="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-[13px] font-semibold text-white"
            @click="toggleMenu"
          >{{ initial }}</button>
          <div v-if="menuOpen" class="absolute right-0 top-10 z-50 w-44 rounded border border-line bg-surface p-1 shadow-md" @click="closeMenu">
            <div class="border-b border-line px-3 py-2">
              <div class="text-sm font-medium">{{ who }}</div>
              <div class="text-xs text-faint">{{ authState.viewer ? '已登录' : '本地模式' }}</div>
            </div>
            <router-link :to="{ name: 'me' }" class="block rounded px-3 py-2 text-sm text-text transition-colors duration-150 hover:bg-surface-2">个人中心</router-link>
            <button v-if="authState.authEnabled" class="w-full rounded px-3 py-2 text-left text-sm text-danger transition-colors duration-150 hover:bg-danger-weak" @click="doLogout">退出登录</button>
          </div>
        </div>
      </header>

      <main class="mx-auto w-full max-w-[880px] px-6 py-6">
        <router-view />
      </main>
    </div>
  </div>
  <div
    v-if="toast"
    class="fixed bottom-6 left-1/2 z-[100] -translate-x-1/2 rounded-lg border border-line bg-surface px-4 py-2 text-sm text-text shadow-lg"
  >{{ toast }}</div>

  <!-- 训练教练介绍弹层（overview-and-coach-intro） -->
  <div
    v-if="showCoachIntro"
    class="fixed inset-0 z-[90] flex items-center justify-center bg-black/45 p-6"
    @click.self="showCoachIntro = false"
  >
    <div class="card w-full max-w-[640px] max-h-[82vh] overflow-auto">
      <div class="card-head" style="margin-bottom: 10px;">
        <div class="card-title">训练教练是什么</div>
        <button class="btn ghost sm" @click="showCoachIntro = false">关闭</button>
      </div>
      <p style="font-size: 13.5px; color: var(--muted); margin: 0 0 12px;">
        一个意图驱动的自适应训练教练——用一句话描述你想学什么，它澄清目标、定位你的
        理解边缘、生成训练路径，再通过训练与反馈推进到达标。
      </p>
      <div style="font-size: 13px; line-height: 2; color: var(--text);">
        <div><b>1 · 目标澄清</b>——AI 追问补全学习内容 / 目标等级 / 可判定的验收标准</div>
        <div><b>2 · 资料来源</b>——上传文件 / 粘贴 / 网页，AI 读取切片成知识点</div>
        <div><b>3 · 理解边缘探测</b>——每知识点一题，判定已掌握 / 边缘 / 未达</div>
        <div><b>4 · 训练路径</b>——从边缘重点教，未达先铺垫，按时长预算排期</div>
        <div><b>5 · 每日训练</b>——任务卡 + 主动回忆 + 三省打卡，四失反馈即时调向</div>
        <div><b>6 · 测验达标</b>——题库组卷，AI 按要点逐条判分，达标即完成</div>
      </div>
      <div style="border-top: 1px solid var(--line, #e9e7e4); margin-top: 14px; padding-top: 12px; font-size: 12.5px; color: var(--muted); line-height: 1.9;">
        <div>· <b>出题可溯出处</b>——题目只依据你的资料，每题能看到出自哪份文档哪个小节</div>
        <div>· <b>判分可解释</b>——AI 逐条比对要点清单，规则层算分，不是黑盒打分</div>
        <div>· <b>数据与 key 自持</b>——数据存本地 SQLite；模型接入用自己的配置（「我的 → 模型接入」）</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* cn 在本文件仅用于 class 绑定场景；此处保留空 style 块占位以便后续局部样式 */
</style>
