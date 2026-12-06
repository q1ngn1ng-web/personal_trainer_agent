<script setup lang="ts">
import { Compass } from "lucide-vue-next";
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, type TrainingSummary } from "../api";

type DashRow = {
  training_id: number;
  today_completed: number;
  today_total: number;
  item_count?: number;
  knowledge_points_total?: number;
  knowledge_points_covered?: number;
};

const router = useRouter();
const trainings = ref<TrainingSummary[]>([]);
const dashById = ref<Record<number, DashRow>>({});
const loading = ref(true);

const todayIso = new Date().toLocaleDateString("sv-SE"); // 本地 YYYY-MM-DD
function daysFromToday(iso: string | null): number | null {
  if (!iso) return null;
  const diff = Math.round((new Date(iso + "T00:00:00").getTime() - new Date(todayIso + "T00:00:00").getTime()) / 86400000);
  return diff;
}

// 资料总览（按内容指纹聚合）：同文档被几个训练计划引用，从桌面迁到训练页
const sourcesOverview = ref<
  {
    checksum: string | null;
    title: string;
    type: string;
    parse_status: string;
    enabled: boolean;
    chunk_total: number;
    reference_count: number;
    relations: string[];
    trainings: { training_id: number; topic: string }[];
  }[]
>([]);
const sourcesLoading = ref(false);

// 三类区分（overview-and-coach-intro 用户拍板）：我的 / 分享给我 / 公开的
const overviewTab = ref<"all" | "mine" | "shared_with_me" | "public">("all");
const RELATION_LABEL: Record<string, string> = {
  mine: "我的",
  shared_with_me: "分享给我",
  public: "公开的",
};
const overviewCounts = computed(() => {
  const counts: Record<string, number> = { all: sourcesOverview.value.length, mine: 0, shared_with_me: 0, public: 0 };
  for (const s of sourcesOverview.value) {
    for (const r of s.relations || []) counts[r] = (counts[r] || 0) + 1;
  }
  return counts;
});
const filteredOverview = computed(() => {
  if (overviewTab.value === "all") return sourcesOverview.value;
  return sourcesOverview.value.filter((s) => (s.relations || []).includes(overviewTab.value));
});

// 查看内容（overview-and-coach-intro）：行点击弹层——快照原文 + 所属训练可跳转
const sourceDialog = ref<{
  title: string;
  meta: string;
  snapshot_text: string;
  truncated: boolean;
  trainings: { training_id: number; topic: string }[];
} | null>(null);
const sourceDialogLoading = ref(false);

function toast(msg: string) {
  (window as any).__toast?.(msg);
}

async function openSourceDialog(s: { title: string; sample_source_id: number; type: string; chunk_total: number; reference_count: number; trainings: { training_id: number; topic: string }[] }) {
  sourceDialogLoading.value = true;
  sourceDialog.value = {
    title: s.title,
    meta: `${s.type} · 切片 ${s.chunk_total} 条 · 被引用于 ${s.reference_count} 个训练`,
    snapshot_text: "",
    truncated: false,
    trainings: s.trainings,
  };
  try {
    const res = await api.getSourceContent(s.sample_source_id);
    sourceDialog.value = {
      title: res.title,
      meta: `${res.type} · 切片 ${res.chunk_count} 条`,
      snapshot_text: res.snapshot_text || "（无正文快照）",
      truncated: res.truncated,
      trainings: s.trainings,
    };
  } catch (e: any) {
    sourceDialog.value = null;
    toast(e.message || "查看失败");
  } finally {
    sourceDialogLoading.value = false;
  }
}

const statusLabel: Record<string, { cls: string; text: string }> = {
  active: { cls: "ok", text: "进行中" },
  draft: { cls: "gray", text: "草稿" },
  confirmed: { cls: "info", text: "已确认" },
  completed: { cls: "brand", text: "已完成" },
  paused: { cls: "warn", text: "已暂停" },
};

async function loadSources() {
  sourcesLoading.value = true;
  try {
    const res = await api.sourcesOverview();
    sourcesOverview.value = res.sources;
  } catch (e: any) {
    (window as any).__toast?.(e.message || "资料加载失败");
  } finally {
    sourcesLoading.value = false;
  }
}

onMounted(async () => {
  try {
    const [res, dash] = await Promise.all([api.trainings(), api.dashboard().catch(() => null)]);
    trainings.value = res.trainings;
    const map: Record<number, DashRow> = {};
    for (const row of dash?.trainings || []) map[row.training_id] = row;
    dashById.value = map;
  } catch (e: any) {
    (window as any).__toast?.(e.message || "加载失败");
  } finally {
    loading.value = false;
  }
  await loadSources();
});
</script>

<template>
  <div>
    <div class="page-head">
      <h1 class="page-title">我的训练</h1>
      <p class="page-sub">每个训练有独立的学习路径、资料与测验</p>
    </div>

    <div v-if="loading" class="loading-center"><span class="spinner"></span></div>

    <div v-else-if="!trainings.length" class="card empty">
      <Compass class="ico-svg ico-svg-lg" style="margin: 0 auto 8px;" />还没有训练<br />
      <span style="font-size: 13px;">新建训练请前往桌面版或 Streamlit 入口</span>
    </div>

    <div v-else>
      <!-- ui-list-polish：行去白框——单容器 + 分隔线 + hover 变面 -->
      <div class="card" style="padding: 0; overflow: hidden;">
      <div
        v-for="t in trainings"
        :key="t.id"
        class="border-b border-line px-5 py-4 transition-colors last:border-b-0 hover:bg-surface-2"
        style="cursor: pointer;"
        @click="router.push('/trainings/' + t.id)"
      >
        <div class="card-head" style="margin-bottom: 6px;">
          <div class="card-title" style="min-width: 0; font-size: 15px;">{{ t.topic }}</div>
          <span class="badge" :class="(statusLabel[t.status] || statusLabel.draft).cls">{{ (statusLabel[t.status] || statusLabel.draft).text }}</span>
        </div>
        <div style="display: flex; gap: 12px; color: var(--muted); font-size: 13px; flex-wrap: wrap;">
          <span v-if="dashById[t.id]?.knowledge_points_total">
            知识点覆盖 <b>{{ dashById[t.id].knowledge_points_covered }}/{{ dashById[t.id].knowledge_points_total }}</b> · 题量 <b>{{ dashById[t.id].item_count }}</b>
          </span>
          <span v-if="t.next_due">
            下次任务 <b :style="daysFromToday(t.next_due)! < 0 ? 'color: var(--danger);' : ''">
              {{ t.next_due.slice(5) }}{{ (daysFromToday(t.next_due) ?? 0) < 0 ? `（逾期 ${-(daysFromToday(t.next_due) ?? 0)} 天）` : "" }}
            </b>
          </span>
          <span v-if="t.final_due">
            终测 <b>{{ t.final_due.slice(5) }}</b>（{{ (daysFromToday(t.final_due) ?? 0) < 0 ? "已到期" : `还有 ${daysFromToday(t.final_due)} 天` }}）
          </span>
          <span v-if="(dashById[t.id]?.today_total ?? 0) > 0">今日 {{ dashById[t.id]?.today_completed }}/{{ dashById[t.id]?.today_total }}</span>
          <span v-if="t.baseline_score">基线分 {{ (t.baseline_score * 100).toFixed(0) }}</span>
        </div>
      </div>
      </div>
    </div>

    <div class="card" style="margin-top: 16px;">
      <div class="card-head">
        <div class="card-title">资料总览（按内容指纹聚合）</div>
        <span class="badge gray">{{ sourcesOverview.length }} 份</span>
      </div>
      <!-- 三类筛选（overview-and-coach-intro 用户拍板）：我的 / 分享给我 / 公开的 -->
      <div style="display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px;">
        <button
          v-for="tab in [
            { key: 'all', label: `全部 ${overviewCounts.all}` },
            { key: 'mine', label: `我的 ${overviewCounts.mine || 0}` },
            { key: 'shared_with_me', label: `分享给我 ${overviewCounts.shared_with_me || 0}` },
            { key: 'public', label: `公开的 ${overviewCounts.public || 0}` },
          ]"
          :key="tab.key"
          class="badge"
          :class="overviewTab === tab.key ? 'brand' : 'gray'"
          style="cursor: pointer;"
          @click="overviewTab = tab.key"
        >{{ tab.label }}</button>
      </div>
      <div v-if="sourcesLoading" class="loading-center" style="padding: 14px 0;"><span class="spinner"></span></div>
      <div v-else-if="!filteredOverview.length" style="color: var(--muted); font-size: 13.5px;">
        {{ overviewTab === "all"
          ? "当前可见的训练还没有导入资料——进训练详情页「资料来源」可上传（多账号时注意当前登录账号的可见范围）。"
          : "这一类下还没有资料——切换其他分类看看，或在训练详情页上传。" }}
      </div>
      <div
        v-for="s in filteredOverview"
        :key="s.checksum ?? s.title"
        class="list-item"
        style="align-items: flex-start; cursor: pointer;"
        title="点击查看资料内容"
        @click="openSourceDialog(s)"
      >
        <span class="badge" :class="s.parse_status === 'ok' ? 'ok' : s.parse_status === 'ok' ? '' : 'warn'">{{ s.parse_status === 'ok' ? '✓' : s.parse_status }}</span>
        <div style="flex: 1; min-width: 0;">
          <div style="font-size: 14px;">{{ s.title }}<span v-if="!s.enabled" class="badge gray" style="margin-left: 6px;">已停用</span></div>
          <div style="font-size: 12px; color: var(--faint);">
            被引用于 <b>{{ s.reference_count }}</b> 个训练计划 · 切片 {{ s.chunk_total }} 条 · 类型 {{ s.type }}
          </div>
          <div v-if="s.trainings.length" style="font-size: 12px; color: var(--faint); margin-top: 2px;">
            {{ s.trainings.map((x) => x.topic).join(" / ") }}
          </div>
        </div>
      </div>
    </div>

    <!-- 查看资料内容弹层（overview-and-coach-intro） -->
    <div
      v-if="sourceDialog"
      style="position: fixed; inset: 0; background: rgba(15,15,15,0.45); z-index: 60; display: flex; align-items: center; justify-content: center; padding: 24px;"
      @click.self="sourceDialog = null"
    >
      <div class="card" style="max-width: 760px; width: 100%; max-height: 82vh; overflow: auto;">
        <div class="card-head" style="margin-bottom: 8px;">
          <div class="card-title" style="min-width: 0;">{{ sourceDialog.title }}</div>
          <button class="btn ghost sm" @click="sourceDialog = null">关闭</button>
        </div>
        <div style="font-size: 12.5px; color: var(--muted); margin-bottom: 10px;">{{ sourceDialog.meta }}</div>
        <div v-if="sourceDialog.trainings.length" style="margin-bottom: 12px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center;">
          <span style="font-size: 12.5px; color: var(--faint);">所属训练：</span>
          <button
            v-for="t in sourceDialog.trainings"
            :key="t.training_id"
            class="badge brand"
            style="cursor: pointer;"
            :title="'打开训练详情'"
            @click="router.push('/trainings/' + t.training_id)"
          >{{ t.topic }}</button>
        </div>
        <div v-if="sourceDialogLoading" class="loading-center" style="padding: 20px 0;"><span class="spinner"></span></div>
        <pre
          v-else
          style="white-space: pre-wrap; font-size: 13px; line-height: 1.7; color: var(--text); background: var(--surface-2); border-radius: 6px; padding: 14px; max-height: 52vh; overflow: auto; margin: 0;"
        >{{ sourceDialog.snapshot_text }}</pre>
        <div v-if="sourceDialog.truncated" style="font-size: 12px; color: var(--warn); margin-top: 8px;">
          原文过长，仅显示前 20000 字——完整原文以源文件为准。
        </div>
      </div>
    </div>
  </div>
</template>
