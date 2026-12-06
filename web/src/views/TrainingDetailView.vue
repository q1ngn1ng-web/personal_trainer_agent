<script setup lang="ts">
import { BookOpen, ChevronDown, ChevronRight, Compass } from "lucide-vue-next";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  api, type AssessmentStart, type AssessmentSubmit, type PathResponse,
  type SessionSummary, type WeeklyReviewResponse,
  type BlockedSource, type QuizOutcome, type QuizState, type SourceSummary, type TodayTask, type TrainingSummary,
} from "../api";
import { wizardApi, type IngestProgress } from "../api_wizard";
import Button from "../components/ui/Button.vue";
import Badge from "../components/ui/Badge.vue";
import { authState } from "../auth";
import TaskCard from "../components/TaskCard.vue";
import { sourceStatusView } from "../lib/sourceStatus";

const route = useRoute();
const router = useRouter();
const trainingId = Number(route.params.id);

const section = ref<"path" | "plan" | "review" | "sources" | "quiz">("path");
const training = ref<TrainingSummary | null>(null);

// 继续完成创建：先把恢复键写入再进向导——否则向导是全新第 1 步（进度丢失，
// wizard-resume-fix）。confirmed 从资料来源步恢复；澄清中从第 1 步恢复。
function resumeWizard() {
  const t = training.value;
  if (!t) return;
  const step = t.status === "confirmed" ? 2 : 1;
  localStorage.setItem("wizard-in-progress", JSON.stringify({ tid: t.id, step }));
  router.push("/wizard");
}
const pathData = ref<PathResponse | null>(null);
const sources = ref<SourceSummary[]>([]);

// ===== 添加资料（detail-source-entry）：与向导同源端点；pending 自动轮询 =====
const addTab = ref<"file" | "text" | "url">("file");
const addFiles = ref<File[]>([]);
const addTitle = ref("");
const addContent = ref("");
const addUrl = ref("");
const adding = ref(false);
const addFailed = ref<string[]>([]);
const addProgress = ref<{ done: number; total: number; current: string } | null>(null);
const ingestAgg = ref<IngestProgress["aggregate"] | null>(null);
let ingestTimer: number | null = null;
const hasPendingSource = computed(
  () => sources.value.some((s) => s.enabled && s.parse_status === "pending")
);

function stopIngestPolling() {
  if (ingestTimer !== null) {
    window.clearInterval(ingestTimer);
    ingestTimer = null;
  }
}

async function pollIngest() {
  try {
    const res = await wizardApi.ingestProgress(trainingId);
    ingestAgg.value = res.aggregate;
    for (const row of res.sources) {
      const cur = sources.value.find((s) => s.id === row.id);
      if (!cur) continue;
      cur.parse_status = row.parse_status;
      cur.chunk_count = row.chunk_count;
      cur.parse_error = row.parse_error;
      cur.enabled = row.enabled ? 1 : 0;
    }
  } catch {
    /* 网络抖动：下一轮再拉 */
  }
  if (ingestAgg.value?.all_settled) stopIngestPolling();
}

watch(hasPendingSource, (pending) => {
  stopIngestPolling();
  if (pending) {
    void pollIngest();
    ingestTimer = window.setInterval(() => void pollIngest(), 3000);
  }
});
onBeforeUnmount(stopIngestPolling);

function onAddFilesChange(e: Event) {
  const input = e.target as HTMLInputElement;
  addFiles.value = input.files ? Array.from(input.files) : [];
  addFailed.value = [];
}

async function reloadSources() {
  const ss = await api.sources(trainingId);
  trainingVisibility.value = ss.training_visibility || trainingVisibility.value;
  sources.value = ss.sources;
}

async function uploadAdd() {
  if (!addFiles.value.length) return;
  adding.value = true;
  addFailed.value = [];
  const total = addFiles.value.length;
  let ok = 0;
  try {
    for (let i = 0; i < total; i++) {
      addProgress.value = { done: i, total, current: addFiles.value[i].name };
      try {
        await wizardApi.uploadSource(trainingId, addFiles.value[i]);
        ok += 1;
      } catch (e: any) {
        addFailed.value.push(`${addFiles.value[i].name}：${e.message || "上传失败"}`);
      }
    }
    await reloadSources();
    addFiles.value = [];
    if (addFailed.value.length) {
      toast(`${ok}/${total} 成功。失败：` + addFailed.value.join("；"));
    } else {
      toast(`已上传并解析 ${ok} 份资料`);
    }
  } finally {
    addProgress.value = null;
    adding.value = false;
  }
}

async function addTextSource() {
  if (!addContent.value.trim()) {
    toast("先粘贴一些学习资料");
    return;
  }
  adding.value = true;
  try {
    await wizardApi.addSource(trainingId, {
      type: "text",
      title: addTitle.value.trim() || "粘贴的资料",
      content: addContent.value,
    });
    addContent.value = "";
    addTitle.value = "";
    await reloadSources();
    toast("资料已添加并切片");
  } catch (e: any) {
    toast(e.message || "添加失败");
  } finally {
    adding.value = false;
  }
}

async function addUrlSource() {
  if (!addUrl.value.trim()) {
    toast("先填写网址");
    return;
  }
  adding.value = true;
  try {
    await wizardApi.addSource(trainingId, { type: "url", url: addUrl.value.trim() });
    addUrl.value = "";
    await reloadSources();
    toast("网页已抓取并切片");
  } catch (e: any) {
    toast(e.message || "添加失败");
  } finally {
    adding.value = false;
  }
}

// ===== 查看出处（question-source-trace）：切片原文弹层 =====
const traceDialog = ref<{
  title: string;
  chunks: { id: number; text: string; heading_path: string; source_title: string }[];
} | null>(null);
const traceLoading = ref(false);

async function openTrace(sources: { title: string; heading_path: string; chunk_ids: number[] }[]) {
  const ids = sources.flatMap((s) => s.chunk_ids || []);
  if (!ids.length) return;
  traceLoading.value = true;
  try {
    const res = await api.getChunks(ids);
    traceDialog.value = {
      title: sources.map((s) => s.title).join("、"),
      chunks: res.chunks,
    };
  } catch (e: any) {
    toast(e.message || "查看出处失败");
  } finally {
    traceLoading.value = false;
  }
}

// 可见性（change content-visibility 三档）：训练级 + 每条资料，指定人按邮箱输入
const isOwner = computed(
  () => !!authState.viewer?.user_id && training.value?.owner_user_id === authState.viewer.user_id
);
const trainingVisibility = ref("private");
const trainingVisEmails = ref("");
const sourceVisibility = ref<Record<number, string>>({});
const sourceVisEmails = ref<Record<number, string>>({});
const savingVisibility = ref(false);

const visibilityOptions = [
  { value: "private", label: "私有" },
  { value: "specific", label: "指定人" },
  { value: "public", label: "组织公开" },
];

function splitEmails(raw: string): string[] {
  return raw.split(/[,，\s]+/).map((s) => s.trim()).filter(Boolean);
}

async function saveTrainingVisibility() {
  savingVisibility.value = true;
  try {
    await api.setVisibility(trainingId, {
      visibility: trainingVisibility.value,
      shared_emails: trainingVisibility.value === "specific" ? splitEmails(trainingVisEmails.value) : [],
      confirm_source_ids: shareChecked.value,
    });
    toast("可见性已更新" + (shareBlocked.value.length ? ` · ${shareBlocked.value.length} 份文档已确认升级` : ""));
    shareDialog.value = false;
    shareBlocked.value = [];
    shareChecked.value = [];
    const ss = await api.sources(trainingId);
    trainingVisibility.value = ss.training_visibility;
    sources.value = ss.sources;
  } catch (e: any) {
    if (e.status === 409 && e.detail?.blocked) {
      gateMode.value = "publish";
      shareBlocked.value = e.detail.blocked;
      shareChecked.value = e.detail.blocked.map((b: BlockedSource) => b.source_id);
      shareDialog.value = true;
    } else {
      toast(e.message || "保存失败");
    }
  } finally {
    savingVisibility.value = false;
  }
}

async function saveSourceVisibility(sourceId: number) {
  const visibility = sourceVisibility.value[sourceId] || "private";
  try {
    await api.setSourceVisibility(trainingId, sourceId, {
      visibility,
      shared_emails: visibility === "specific" ? splitEmails(sourceVisEmails.value[sourceId] || "") : [],
    });
    toast("资料可见性已更新");
    const ss = await api.sources(trainingId);
    sources.value = ss.sources;
    syncSourceVisibilityState();
  } catch (e: any) {
    toast(e.message || "保存失败");
  }
}

function syncSourceVisibilityState() {
  const next: Record<number, string> = {};
  for (const s of sources.value) next[s.id] = s.scope || "private";
  sourceVisibility.value = next;
}

// 会话制排期（user-defined-training-plan）：标签显示「第 N 次会话」
const isSessionMode = computed(() => training.value?.schedule_mode === "session_ratio");

// 今日小结（coach-memory）：进入复盘区时懒加载，读时聚合零新表
const summary = ref<SessionSummary | null>(null);
const summaryLoading = ref(false);
watch(section, async (name) => {
  if (name === "plan" && !questionListLoaded.value) {
    questionListLoaded.value = true;
    try {
      const res = await api.questionsOverview(trainingId);
      questionList.value = res.questions;
    } catch (e: any) {
      toast(e.message || "题库加载失败");
    }
    return;
  }
  if (name !== "review" || summary.value || summaryLoading.value) return;
  summaryLoading.value = true;
  try {
    summary.value = await api.sessionSummary(trainingId);
  } catch (e: any) {
    toast(e.message || "小结加载失败");
  } finally {
    summaryLoading.value = false;
  }
});
const quiz = ref<QuizState | null>(null);
const planRounds = ref<TodayTask[]>([]);
const planLoading = ref(false);
const regenerating = ref(false);
const loading = ref(true);

// 题库总览（完整计划 tab 懒加载——此前模板引用了未定义的 questionList 致渲染中断）
const questionList = ref<Awaited<ReturnType<typeof api.questionsOverview>>["questions"]>([]);
const questionListLoaded = ref(false);

// 测验流程状态
const assessment = ref<AssessmentStart | null>(null);
const answers = ref<Record<number, string>>({});
const submitting = ref(false);
const starting = ref(false);
const manualItems = ref<AssessmentSubmit | null>(null);
const manualVerdicts = ref<Record<number, string>>({});
const outcome = ref<QuizOutcome | null>(null);
const openStages = ref<Set<number>>(new Set());
const openPlanId = ref<number | null>(null);
const reviewData = ref<WeeklyReviewResponse | null>(null);
const reviewLoading = ref(false);

async function prepareReview() {
  reviewLoading.value = true;
  try {
    reviewData.value = await api.weeklyReview(trainingId);
  } catch (e: any) {
    toast(e.message || "生成失败");
  } finally {
    reviewLoading.value = false;
  }
}

async function applyReview() {
  if (!reviewData.value) return;
  try {
    reviewData.value = await api.applyWeeklyReview(trainingId, reviewData.value.suggestion);
    toast("已应用并归档");
  } catch (e: any) {
    toast(e.message || "应用失败");
  }
}

async function skipReview() {
  if (!reviewData.value) return;
  try {
    reviewData.value = await api.skipWeeklyReview(trainingId);
    toast("已跳过并归档");
  } catch (e: any) {
    toast(e.message || "操作失败");
  }
}

// 归档（项目完结）：数据保留、移出今日待办——ui-redesign 迁移时丢了 script 侧接线
const archiving = ref(false);
const isArchived = computed(() => training.value?.status === "archived");
const canArchive = computed(
  () =>
    isOwner.value &&
    !!training.value &&
    !isArchived.value &&
    ["active", "completed"].includes(training.value.status)
);
async function archiveTraining() {
  archiving.value = true;
  try {
    await api.archiveTraining(trainingId);
    toast("已归档——数据全部保留，随时可查看");
    await load();
  } catch (e: any) {
    toast(e.message || "归档失败");
  } finally {
    archiving.value = false;
  }
}

// 从完整计划（阶段条目）跳到训练路径，自动展开该训练项最早的未完成场次作答
function practiceItem(itemKey: string) {
  if (!itemKey) {
    toast("该条目缺少题目键，无法定位练习");
    return;
  }
  section.value = "path";
  const first =
    planRounds.value.find((r) => r.item_key === itemKey && r.status === "planned") ||
    planRounds.value.find((r) => r.item_key === itemKey);
  openPlanId.value = first?.plan_id ?? null;
}

function toast(msg: string) {
  (window as any).__toast?.(msg);
}

async function regeneratePlan() {
  regenerating.value = true;
  try {
    const res = await api.regeneratePlan(trainingId);
    toast("已补齐，当前 " + res.count + " 轮");
    await loadPlan();
  } catch (e: any) {
    toast(e.message || "操作失败");
  } finally {
    regenerating.value = false;
  }
}

// 训练路径 = 场次步进器 + 单场次视图：全部场次横排在顶部（带状态与聚合分），
// 点选哪场看哪场，不再纵向堆叠。聚合分数由该场各题最近一次判分得分平均而来。
type SessionGroup = {
  round: number;
  due: string;
  items: TodayTask[];
  planned: number;
  status: "pending" | "in_progress" | "done";
  knowledgePoints: number;
  aggScore: number | null;
  graded: number;
  ready: number; // 题目已生成的题数（提前生成的就绪度）
};

const sessions = computed<SessionGroup[]>(() => {
  const groups = new Map<number, TodayTask[]>();
  for (const r of planRounds.value) {
    const list = groups.get(r.round_index) || [];
    list.push(r);
    groups.set(r.round_index, list);
  }
  return [...groups.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([round, items]) => {
      const planned = items.filter((r) => r.status === "planned").length;
      const gradedItems = items.filter((r) => r.last_score != null);
      const avg = gradedItems.length
        ? gradedItems.reduce((sum, r) => sum + (r.last_score as number), 0) / gradedItems.length
        : null;
      return {
        round,
        due: items.map((r) => r.due_date).sort()[0],
        items,
        planned,
        status:
          planned === 0
            ? ("done" as const)
            : items.some((r) => r.status !== "planned")
              ? ("in_progress" as const)
              : ("pending" as const),
        knowledgePoints: new Set(items.map((r) => r.knowledge_point).filter(Boolean)).size,
        aggScore: avg == null ? null : Math.round(avg * 100),
        graded: gradedItems.length,
        // pregeneration-scope：就绪口径排除已练/跳过项（practice-only 本就不落题，
        // 17/19 这种分母虚高会误导用户以为题目缺失）
        ready: items.filter((r) => r.status === "planned" && r.question).length,
        plannedTotal: items.filter((r) => r.status === "planned").length,
      };
    });
});

// 当前展示的场次（单选）
const activeSession = ref<number | null>(null);

const activeGroup = computed(
  () => sessions.value.find((g) => g.round === activeSession.value) || null,
);

function selectSession(round: number) {
  activeSession.value = round;
}

// 去练习定位：切到目标题所在场次（TaskCard 的 auto-open 负责展开题目并滚动定位）
watch(openPlanId, (id) => {
  if (id == null) return;
  const hit = planRounds.value.find((r) => r.plan_id === id);
  if (hit) activeSession.value = hit.round_index;
});

function togglePlanCard(planId: number) {
  openPlanId.value = openPlanId.value === planId ? null : planId;
}

// 提前生成题目：后端后台逐题生成（幂等只补空题），前端轮询就绪进度
const pregenRunning = ref(false);
let pregenTimer = 0;

const trainItems = computed(() => planRounds.value);
const readyAll = computed(
  () => trainItems.value.filter((r) => r.status === "planned" && r.question).length
);

function stopPregenPoll(finalToast?: string) {
  window.clearTimeout(pregenTimer);
  pregenRunning.value = false;
  if (finalToast) toast(finalToast);
}

async function pollPregen(total: number, left: number) {
  if (left <= 0) {
    stopPregenPoll(`生成仍在后台进行（共 ${total} 题）——稍后刷新即可看到`);
    return;
  }
  try {
    const res = await api.planItems(trainingId);
    planRounds.value = res.items;
    if (trainItems.value.every((r) => r.question)) {
      stopPregenPoll(`题目已全部就绪（${total} 题）`);
      return;
    }
  } catch {
    /* 轮询失败不中断：下一轮再试 */
  }
  pregenTimer = window.setTimeout(() => void pollPregen(total, left - 1), 3000);
}

async function pregenerate() {
  if (pregenRunning.value) return;
  // pregeneration-scope：只生成本场（当前选中场次）——后面的场次等滚动重组定型
  // 后再出（错题回炉/递进覆盖进入后续题面），省 token
  const round = activeGroup.value?.round;
  if (round == null) {
    toast("先选择一个场次");
    return;
  }
  try {
    const res = await api.pregenerateQuestions(trainingId, { scope: "round", round });
    if (!res.started || !res.total) {
      toast("本场题目已全部就绪，无需生成");
      return;
    }
    pregenRunning.value = true;
    toast(`开始生成第 ${round} 场的 ${res.total} 道题目（后台进行，可离开本页）`);
    pregenTimer = window.setTimeout(() => void pollPregen(res.total, 40), 3000);
  } catch (e: any) {
    toast(e.message || "触发失败");
  }
}

onBeforeUnmount(() => window.clearTimeout(pregenTimer));

async function loadPlan() {
  planLoading.value = true;
  try {
    const res = await api.planItems(trainingId);
    planRounds.value = res.items;
    // 默认选中第一个未完成的场次
    if (activeSession.value == null && sessions.value.length) {
      const firstOpen = sessions.value.find((g) => g.status !== "done") || sessions.value[0];
      activeSession.value = firstOpen.round;
    }
  } catch (e: any) {
    toast(e.message || "计划加载失败");
  } finally {
    planLoading.value = false;
  }
}

const shareUrl = ref("");
const sharing = ref(false);
// share-gate：生成链接被 409 阻止时，弹清单逐件确认（全选是纯前端行为）
const shareDialog = ref(false);
const shareLevel = ref<"org" | "anyone">("org");
const shareBlocked = ref<BlockedSource[]>([]);
const shareChecked = ref<number[]>([]);
// 门禁对话框复用：'link' = 生成链接；'publish' = 训练设公开
const gateMode = ref<"link" | "publish">("link");

async function createShare() {
  sharing.value = true;
  try {
    const res = await api.createShareLink(trainingId, {
      open_level: shareLevel.value,
      confirm_source_ids: shareChecked.value,
    });
    shareUrl.value = location.origin + res.url;
    shareDialog.value = false;
    shareBlocked.value = [];
    shareChecked.value = [];
    await navigator.clipboard.writeText(shareUrl.value);
    const upgradedCount = res.upgraded?.length || 0;
    toast(
      (shareLevel.value === "anyone" ? "公开导入链接已复制（任何登录用户可导入）" : "分享链接已复制") +
        (upgradedCount ? ` · ${upgradedCount} 份文档已按确认升级` : "")
    );
    const ss = await api.sources(trainingId);
    sources.value = ss.sources;
  } catch (e: any) {
    if (e.status === 409 && e.detail?.blocked) {
      gateMode.value = "link";
      shareBlocked.value = e.detail.blocked;
      shareChecked.value = e.detail.blocked.map((b: BlockedSource) => b.source_id);
      shareDialog.value = true;
    } else {
      toast(e.message || "分享失败");
    }
  } finally {
    sharing.value = false;
  }
}

async function load() {
  loading.value = true;
  try {
    const [ts, pd, ss, qs] = await Promise.all([
      api.trainings(),
      api.path(trainingId),
      api.sources(trainingId),
      api.quizState(trainingId),
    ]);
    training.value = ts.trainings.find((t) => t.id === trainingId) || null;
    pathData.value = pd;
    sources.value = ss.sources;
    trainingVisibility.value = ss.training_visibility || "private";
    syncSourceVisibilityState();
    quiz.value = qs;
    if (pd.stages.length) openStages.value = new Set([pd.stages[0].id]);
  } catch (e: any) {
    toast(e.message || "加载失败");
  } finally {
    loading.value = false;
  }
  await loadPlan();
}
onMounted(load);

const progressPct = computed(() => {
  const p = pathData.value?.progress;
  if (!p || !p.total_items) return 0;
  return Math.round((p.passed_items / p.total_items) * 100);
});

function toggleStage(id: number) {
  const next = new Set(openStages.value);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  openStages.value = next;
}

async function startQuiz() {
  starting.value = true;
  outcome.value = null;
  manualItems.value = null;
  try {
    assessment.value = await api.startAssessment(trainingId);
    answers.value = {};
  } catch (e: any) {
    toast(e.message || "生成测验失败");
  } finally {
    starting.value = false;
  }
}

async function submitQuiz() {
  if (!assessment.value) return;
  const filled = Object.values(answers.value).filter((v) => v && v.trim()).length;
  if (filled < assessment.value.question_count) {
    toast("还有 " + (assessment.value.question_count - filled) + " 题未作答");
    return;
  }
  submitting.value = true;
  try {
    const res = await api.submitAssessment(assessment.value.assessment_id, answers.value);
    if (res.needs_manual) {
      manualItems.value = res;
      toast("AI 判分暂不可用，请自评");
    } else {
      outcome.value = res as QuizOutcome;
      await load();
    }
  } catch (e: any) {
    toast(e.message || "提交失败");
  } finally {
    submitting.value = false;
  }
}

async function submitManual() {
  if (!manualItems.value) return;
  try {
    outcome.value = await api.manualVerdicts(
      manualItems.value.assessment_id,
      manualVerdicts.value
    );
    manualItems.value = null;
    assessment.value = null;
    await load();
  } catch (e: any) {
    toast(e.message || "提交失败");
  }
}

const itemStatus: Record<string, { ico: string; cls: string }> = {
  planned: { ico: "○", cls: "gray" },
  practiced: { ico: "◔", cls: "info" },
  passed: { ico: "✓", cls: "ok" },
  skipped: { ico: "–", cls: "gray" },
};
const typeLabel: Record<string, string> = {
  memory: "记忆", comprehension: "理解", application: "应用", analysis: "分析",
  practice: "练习", prerequisite: "前置",
};
</script>


<template>
  <div>
    <div class="page-head">
      <h1 class="page-title">
        {{ training ? training.topic : '训练详情' }}
        <Badge v-if="isArchived" tone="info" class="align-middle ml-2">已归档 · 项目完结</Badge>
      </h1>
      <div v-if="canArchive" class="mt-2">
        <Button variant="default" size="sm" :disabled="archiving" @click="archiveTraining">
          {{ archiving ? '归档中…' : '归档（项目完结）' }}
        </Button>
      </div>
      <p v-if="isArchived" class="page-sub">该训练已归档——数据全部保留、随时可查看；不会再出现在今日待办中。</p>
      <p class="page-sub" v-if="pathData && pathData.path">
        <span v-if="isSessionMode">会话制排期 · 按你设定的节奏分配 · 终测把关完成</span>
        <template v-else>
          路径 v{{ pathData.path.version }}
          <template v-if="pathData.path.horizon_weeks"> · {{ pathData.path.horizon_weeks }} 周</template>
          <template v-if="pathData.path.weekly_frequency"> · 每周 {{ pathData.path.weekly_frequency }} 次</template>
          <template v-if="pathData.path.daily_budget_minutes"> · 每次 {{ pathData.path.daily_budget_minutes }} 分钟</template>
        </template>
      </p>
    </div>

    <div v-if="loading" class="loading-center"><span class="spinner"></span></div>

    <template v-else>
      <div class="section-switch">
        <button :class="{ active: section === 'path' }" @click="section = 'path'">训练路径</button>
        <button :class="{ active: section === 'plan' }" @click="section = 'plan'">完整计划</button>
        <button :class="{ active: section === 'review' }" @click="section = 'review'">周复盘</button>
        <button :class="{ active: section === 'sources' }" @click="section = 'sources'">资料来源</button>
        <button :class="{ active: section === 'quiz' }" @click="section = 'quiz'">测验达标</button>
      </div>

      <div class="section-content">

      <!-- ============ 完整计划：阶段全貌 + 整体进度 + 题库总览 ============ -->
      <template v-if="section === 'plan'">
        <div class="card">
          <div class="card-head">
            <div class="card-title">完整计划 · 阶段与知识点全貌</div>
            <span class="badge gray">{{ planRounds.length }} 项训练</span>
            <button class="btn sm ghost" :disabled="regenerating" @click="regeneratePlan">
              {{ regenerating ? '补齐中…' : '补齐缺失轮次' }}
            </button>
          </div>
          <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 8px;">
            <select v-model="shareLevel" class="input" style="width: auto; padding: 4px 8px; font-size: 12.5px;">
              <option value="org">组织内链接</option>
              <option value="anyone">公开导入链接（任何登录用户）</option>
            </select>
            <button class="btn sm" :disabled="sharing" @click="gateMode = 'link'; createShare()">
              {{ sharing ? '生成中…' : '生成分享链接' }}
            </button>
          </div>
          <div
            v-if="shareDialog"
            style="margin-top: 10px; padding: 12px; border: 1px solid #f2d3ab; border-radius: var(--radius-sm); background: var(--warn-weak);"
          >
            <div class="card-head" style="margin-bottom: 6px;">
              <div class="card-title" style="font-size: 14px;">以下文档未达分享受众级——逐件确认后升级</div>
              <button class="btn sm ghost" @click="shareChecked = shareBlocked.map((b) => b.source_id)">全选</button>
            </div>
            <div v-for="b in shareBlocked" :key="b.source_id" class="list-item">
              <input type="checkbox" :value="b.source_id" v-model="shareChecked" />
              <div style="flex: 1; min-width: 0;">
                {{ b.title }}
                <span class="badge gray" style="margin-left: 6px;">当前：{{ b.visibility }}</span>
              </div>
            </div>
            <p style="font-size: 12px; color: var(--faint); margin-top: 6px;">
              确认即把这些文档升级到「组织公开（public）」，升级持久且写入审计账，可随时改回。
            </p>
            <button
              class="btn primary sm"
              :disabled="sharing || !shareChecked.length"
              @click="gateMode === 'link' ? createShare() : saveTrainingVisibility()"
            >
              确认（{{ shareChecked.length }}/{{ shareBlocked.length }}）并继续
            </button>
          </div>
          <p style="font-size: 13px; color: var(--muted); margin-top: 6px;">
            {{ isSessionMode
              ? '按你设定的节奏分次安排：每次训练贯穿各阶段的知识点，复习与错题回炉按近期表现动态配比；终测通过即完成。'
              : '训练按轮次排期，覆盖路径的全部知识点。' }}
            具体作答请到「训练路径」，未到期的场次也可以提前练。
          </p>
        </div>
        <div v-if="pathData && pathData.progress" class="card" style="margin-top: 14px;">
          <div class="card-head">
            <div class="card-title">整体进度</div>
            <span v-if="pathData.progress.mastered" class="badge ok">已达标</span>
            <span v-else-if="pathData.progress.quiz_passed" class="badge brand">测验已过 · 补齐剩余项</span>
            <span v-else class="badge gray">进行中</span>
          </div>
          <div class="progress" style="margin: 10px 0 8px;"><i :style="{ width: progressPct + '%' }"></i></div>
          <div style="display: flex; gap: 16px; color: var(--muted); font-size: 13px; flex-wrap: wrap;">
            <span>达标 <b>{{ pathData.progress.passed_items }}/{{ pathData.progress.total_items }}</b> 项</span>
            <span>已练 {{ pathData.progress.practiced_items }} 项</span>
          </div>
          <p v-if="pathData.progress.reason" style="font-size: 13px; color: var(--faint); margin-top: 8px;">
            {{ pathData.progress.reason }}
          </p>
        </div>

        <div v-if="pathData && pathData.stages.length">
          <div v-for="st in pathData.stages" :key="st.id" class="card stage" style="padding: 0; overflow: hidden; margin-top: 14px;">
            <div class="stage-head" style="padding: 13px 20px 6px;" @click="toggleStage(st.id)">
              <span class="badge gray">阶段 {{ st.ordinal }}</span>
              <div style="flex: 1; min-width: 0;">
                <div style="font-weight: 600;">{{ st.title }}</div>
                <div v-if="st.goal" style="font-size: 12.5px; color: var(--muted);">{{ st.goal }}</div>
              </div>
              <span style="color: var(--faint); font-size: 12.5px;">{{ st.estimated_minutes }}′ · {{ st.items.length }} 项</span>
              <ChevronDown v-if="openStages.has(st.id)" class="ico-svg" style="color: var(--faint);" />
              <ChevronRight v-else class="ico-svg" style="color: var(--faint);" />
            </div>
            <div v-if="openStages.has(st.id)" style="padding: 0 20px 14px;">
              <div v-for="it in st.items" :key="it.id" class="list-item" @click="practiceItem(it.item_key)">
                <span :style="{ color: 'var(--' + ((itemStatus[it.status] || itemStatus.planned).cls === 'ok' ? 'ok' : (itemStatus[it.status] || itemStatus.planned).cls === 'info' ? 'info' : 'faint') + ')' }">
                  {{ (itemStatus[it.status] || itemStatus.planned).ico }}
                </span>
                <div style="flex: 1; min-width: 0;">
                  <div style="font-size: 14px;">{{ it.title }}</div>
                  <!-- ui-list-polish：类型/难度并入副标题文本 -->
                  <div style="font-size: 12px; color: var(--faint);">
                    {{ [it.knowledge_point, it.item_type ? (typeLabel[it.item_type] || it.item_type) : "", it.difficulty_tier ? `难度 ${it.difficulty_tier}` : ""].filter(Boolean).join(" · ") }}
                  </div>
                </div>
                <span class="badge brand">去练习 →</span>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="card empty" style="margin-top: 14px;"><Compass class="ico-svg ico-svg-lg" style="margin: 0 auto 8px;" />路径尚未生成</div>

        <div v-if="questionList.length" class="card" style="margin-top: 14px;">
          <div class="card-head">
            <div class="card-title">题库总览（{{ questionList.length }} 题）</div>
            <span class="badge gray">不含参考答案</span>
          </div>
          <div v-for="q in questionList" :key="q.item_key + q.question_text" class="list-item">
            <span class="badge" :class="q.in_cooldown ? 'gray' : 'ok'">{{ q.in_cooldown ? '冷却中' : '可用' }}</span>
            <div style="flex: 1; min-width: 0;">
              <div style="font-size: 13.5px;">{{ q.question_text || "（题目未生成）" }}</div>
              <div style="font-size: 12px; color: var(--faint);">
                {{ q.knowledge_point || "未分类" }} · {{ q.question_type }} · 练过 {{ q.practiced_count }} 次
              </div>
              <!-- 出处（question-source-trace）：回指切片聚合出的文档归属，点击看原文 -->
              <div v-if="q.has_trace" style="margin-top: 4px; display: flex; flex-wrap: wrap; gap: 4px;">
                <button
                  v-for="(src, si) in q.sources"
                  :key="si"
                  class="badge brand"
                  style="cursor: pointer;"
                  :title="'查看切片原文'"
                  @click="openTrace(q.sources)"
                >{{ src.title }} · {{ (src.heading_path || '').split(' > ').pop() }}</button>
              </div>
              <div v-else style="font-size: 12px; color: var(--warn); margin-top: 4px;">
                无切片回指——本题未锚定到资料切片
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- ============ 训练路径：场次步进器 + 单场次视图（不纵向堆叠） ============ -->
      <template v-if="section === 'path'">
        <div v-if="planLoading" class="loading-center"><span class="spinner"></span></div>
        <div v-else-if="!sessions.length" class="card" style="color: var(--muted);">
          <template v-if="training?.status === 'confirmed'">
            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
              <span>目标已确认，但训练还没生成完——继续「资料来源 → 理解探测 → 激活」（向导会从资料来源步恢复）。</span>
              <button class="btn primary sm" @click="resumeWizard">继续完成创建</button>
            </div>
          </template>
          <template v-else>还没有训练场次——完成向导后这里会展示每次训练的题目与分数。</template>
        </div>
        <template v-else>
          <!-- 场次步进器：一行看全部场次，点选切换 -->
          <div class="flex items-center gap-1 overflow-x-auto" style="margin-bottom: 14px;">
            <button
              v-for="g in sessions"
              :key="g.round"
              class="flex flex-shrink-0 items-center gap-2 rounded px-3 py-2 text-[13px] transition-colors duration-150"
              :class="activeSession === g.round ? 'bg-surface-2 font-medium text-text' : 'text-muted hover:bg-surface-2'"
              @click="selectSession(g.round)"
            >
              <span
                class="inline-block h-2 w-2 flex-shrink-0 rounded-full"
                :class="g.status === 'done' ? 'bg-ok' : g.status === 'in_progress' ? 'bg-info' : 'bg-faint'"
              />
              <span>{{ isSessionMode ? `第 ${g.round} 次` : `第 ${g.round} 轮` }}</span>
              <span
                v-if="g.graded"
                class="text-xs"
                :class="(g.aggScore ?? 0) >= 80 ? 'text-ok' : (g.aggScore ?? 0) >= 60 ? 'text-info' : 'text-warn'"
                title="本次训练各题最近判分得分的平均值"
              >{{ g.aggScore }} 分</span>
            </button>
            <div class="ml-auto flex flex-shrink-0 items-center gap-2 pl-3">
              <span class="whitespace-nowrap text-xs text-faint">
                {{ pregenRunning ? `生成中 ${readyAll}/${trainItems.length}` : `题目就绪 ${readyAll}/${trainItems.length}` }}
              </span>
              <button class="btn sm primary" :disabled="pregenRunning" @click="pregenerate">
                {{ pregenRunning ? '生成中…' : '生成本场题目' }}
              </button>
            </div>
          </div>

          <!-- 选中场次的内容 -->
          <div v-if="activeGroup" class="card" style="padding: 0; overflow: hidden;">
            <div class="stage-head" style="padding: 14px 20px 8px; align-items: center;">
              <span class="badge gray">{{ isSessionMode ? `第 ${activeGroup.round} 次训练` : `第 ${activeGroup.round} 轮` }}</span>
              <div style="flex: 1; min-width: 0;">
                <div style="font-size: 12.5px; color: var(--muted);">
                  计划 {{ activeGroup.due }} · {{ activeGroup.items.length }} 题 · 覆盖 {{ activeGroup.knowledgePoints }} 个知识点 · 题目就绪 {{ activeGroup.ready }}/{{ activeGroup.plannedTotal ?? activeGroup.items.length }}
                </div>
              </div>
              <span class="badge" :class="activeGroup.status === 'done' ? 'ok' : activeGroup.status === 'in_progress' ? 'info' : 'gray'">
                {{ activeGroup.status === 'done' ? '已完成' : activeGroup.status === 'in_progress' ? '进行中' : '未开始' }}
              </span>
              <span
                v-if="activeGroup.graded"
                class="badge"
                :class="(activeGroup.aggScore ?? 0) >= 80 ? 'ok' : (activeGroup.aggScore ?? 0) >= 60 ? 'info' : 'warn'"
                title="本次训练中各题最近判分得分的平均值"
              >{{ activeGroup.aggScore }} 分</span>
            </div>
            <div style="padding: 0 20px 14px;">
              <div v-for="round in activeGroup.items" :key="round.plan_id">
                <div class="list-item" style="cursor: pointer;" @click="togglePlanCard(round.plan_id)">
                  <span :style="{ color: 'var(--' + ((itemStatus[round.status] || itemStatus.planned).cls === 'ok' ? 'ok' : (itemStatus[round.status] || itemStatus.planned).cls === 'info' ? 'info' : 'faint') + ')' }">
                    {{ (itemStatus[round.status] || itemStatus.planned).ico }}
                  </span>
                  <div style="flex: 1; min-width: 0;">
                    <div style="font-size: 14px;">{{ round.title }}</div>
                    <!-- ui-list-polish：类型/难度并入副标题文本，着色徽章只留 verdict -->
                    <div style="font-size: 12px; color: var(--faint);">
                      {{ [round.knowledge_point, round.item_type ? (typeLabel[round.item_type] || round.item_type) : "", round.difficulty_tier ? `难度 ${round.difficulty_tier}` : ""].filter(Boolean).join(" · ") }}
                    </div>
                  </div>
                  <span v-if="round.mastery != null" style="display: inline-flex; align-items: center; gap: 6px;" title="掌握度">
                    <span style="display: inline-block; width: 52px; height: 6px; border-radius: 3px; background: var(--line); overflow: hidden;">
                      <i style="display: block; height: 100%; background: var(--brand);" :style="{ width: Math.round(round.mastery * 100) + '%' }"></i>
                    </span>
                    <span style="font-size: 12px; color: var(--faint);">{{ Math.round(round.mastery * 100) }}%</span>
                  </span>
                  <span v-if="round.last_score != null" style="font-size: 12.5px; color: var(--muted);">{{ Math.round(round.last_score * 100) }} 分</span>
                  <span v-if="round.verdict" class="badge" :class="round.verdict === 'pass' ? 'ok' : 'warn'">{{ round.verdict === 'pass' ? '通过' : '未通过' }}</span>
                </div>
                <TaskCard
                  v-if="openPlanId === round.plan_id"
                  :task="round"
                  :auto-open="true"
                  :session-mode="isSessionMode"
                  style="margin: 8px 0 14px;"
                  @refresh="loadPlan"
                />
              </div>
            </div>
          </div>
        </template>
      </template>

      <!-- ============ 周复盘 ============ -->
      <template v-else-if="section === 'review'">
        <div class="card" style="margin-bottom: 14px;">
          <div class="card-head">
            <div class="card-title">今日小结（coach-memory）</div>
            <span v-if="summary" class="badge" :class="summary.question_count && (summary.pass_rate ?? 0) >= 0.8 ? 'ok' : 'gray'">
              {{ summary.question_count ? `通过率 ${((summary.pass_rate ?? 0) * 100).toFixed(0)}%` : '今天还没有判分作答' }}
            </span>
          </div>
          <div v-if="summaryLoading" class="loading-center" style="padding: 14px 0;"><span class="spinner"></span></div>
          <template v-else-if="summary">
            <p style="font-size: 14px; margin-top: 6px;">{{ summary.narrative }}</p>
            <div v-if="summary.mistake_points.length" style="font-size: 13px; color: var(--muted); margin-top: 8px; display: flex; gap: 6px; flex-wrap: wrap; align-items: center;">
              高频错点：
              <span v-for="m in summary.mistake_points.slice(0, 3)" :key="m.point" class="badge warn">{{ m.point }} ×{{ m.count }}</span>
            </div>
            <div v-if="summary.items.length" style="font-size: 12.5px; color: var(--faint); margin-top: 8px;">
              各题连败：<span v-for="it in summary.items" :key="it.item_key" style="margin-right: 12px;">
                {{ it.knowledge_point || it.item_key }}（连败 {{ it.failure_streak }} / {{ it.attempts }} 次）
              </span>
            </div>
          </template>
        </div>
        <div class="card">
          <div class="card-head">
            <div class="card-title">周复盘</div>
            <span v-if="reviewData?.applied" class="badge ok">已应用</span>
            <span v-else-if="reviewData" class="badge gray">未应用</span>
          </div>
          <p style="font-size: 13px; color: var(--muted); margin-top: 6px;">
            汇总最近 7 天的完成度、坚持与薄弱主题，由模型给出基线/排期/资料/奖励的调整建议；可应用或跳过（都会归档）。
          </p>
          <div v-if="reviewLoading" class="loading-center" style="padding: 14px 0;"><span class="spinner"></span></div>
          <div v-else-if="!reviewData" style="margin-top: 10px;">
            <button class="btn primary" @click="prepareReview">生成周复盘</button>
          </div>
          <template v-else>
            <div class="dash-row-metrics" style="margin-top: 10px;">
              <span>本周完成度 <b>{{ (reviewData.metrics.avg_completion * 100).toFixed(0) }}%</b></span>
              <span>坚持 <b>{{ reviewData.metrics.consecutive_days }}</b> 天</span>
              <span>记录 <b>{{ reviewData.metrics.days_logged }}</b>/7 天</span>
            </div>
            <div class="dash-row-metrics" style="margin-top: 6px;">
              <span v-if="reviewData.metrics.weakest_topic">最弱主题：<b>{{ reviewData.metrics.weakest_topic }}</b></span>
              <span v-if="reviewData.metrics.strongest_topic">最强主题：<b>{{ reviewData.metrics.strongest_topic }}</b></span>
            </div>
            <div v-if="reviewData.metrics.missed_tasks.length" class="ref-answer" style="margin-top: 6px;">
              遗漏任务：{{ reviewData.metrics.missed_tasks.join("；") }}
            </div>
            <div class="verdict-panel" :class="reviewData.suggestion.fallback_used ? 'none' : 'pass'" style="margin-top: 12px; text-align: left;">
              <b>校准建议{{ reviewData.suggestion.fallback_used ? "（模型不可用，启发式兜底）" : "" }}</b>
              <p style="margin-top: 6px;"><b>下周重点</b>：{{ reviewData.suggestion.next_week_focus || "—" }}</p>
              <p><b>基线调整</b>：{{ reviewData.suggestion.baseline_score_delta >= 0 ? "+" : "" }}{{ (reviewData.suggestion.baseline_score_delta * 100).toFixed(0) }} 分</p>
              <p><b>奖励刷新</b>：{{ reviewData.suggestion.reward_refresh || "—" }}</p>
              <div v-if="Object.keys(reviewData.suggestion.schedule_adjustment).length" style="margin-top: 6px;">
                <b>排期调整</b>：
                <div v-for="(v, k) in reviewData.suggestion.schedule_adjustment" :key="k">· {{ k }}：{{ v }}</div>
              </div>
              <div v-if="reviewData.suggestion.material_recommendations.length" style="margin-top: 6px;">
                <b>资料建议</b>：
                <div v-for="(m, i) in reviewData.suggestion.material_recommendations" :key="i">· {{ m.title || m.action || JSON.stringify(m) }}</div>
              </div>
            </div>
            <div style="display: flex; gap: 8px; margin-top: 10px;">
              <button class="btn primary" @click="applyReview">应用建议</button>
              <button class="btn ghost" @click="skipReview">跳过本周</button>
            </div>
          </template>
        </div>
      </template>

      <!-- ============ 资料 ============ -->
      <template v-else-if="section === 'sources'">
        <div v-if="isOwner" class="card">
          <div class="card-head" style="margin-bottom: 8px;">
            <div class="card-title">训练可见性</div>
            <span class="badge gray">{{ visibilityOptions.find((v) => v.value === trainingVisibility)?.label || trainingVisibility }}</span>
          </div>
          <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
            <select v-model="trainingVisibility" class="input" style="width: auto; padding: 6px 10px;">
              <option v-for="v in visibilityOptions" :key="v.value" :value="v.value">{{ v.label }}</option>
            </select>
            <input
              v-if="trainingVisibility === 'specific'"
              v-model="trainingVisEmails"
              class="input"
              style="flex: 1; min-width: 220px; padding: 6px 10px;"
              placeholder="指定成员邮箱（多个用逗号分隔）"
            />
            <button class="btn" :disabled="savingVisibility" @click="saveTrainingVisibility">保存</button>
          </div>
          <div style="font-size: 12px; color: var(--faint); margin-top: 6px;">
            私有仅自己可见 · 指定人按邮箱授权 · 组织公开对同组织成员可见
          </div>
        </div>

        <!-- 添加资料（detail-source-entry）：与向导同源端点，confirmed 训练可直接补传 -->
        <div v-if="isOwner" class="card">
          <div class="card-head" style="margin-bottom: 8px;">
            <div class="card-title">添加资料</div>
            <span class="badge gray">出题与探测只依据这些资料</span>
          </div>
          <div class="section-switch" style="margin-bottom: 12px;">
            <button :class="{ active: addTab === 'file' }" @click="addTab = 'file'">上传文件</button>
            <button :class="{ active: addTab === 'text' }" @click="addTab = 'text'">粘贴文本</button>
            <button :class="{ active: addTab === 'url' }" @click="addTab = 'url'">网页 URL</button>
          </div>
          <template v-if="addTab === 'file'">
            <div class="field">
              <label>文件（PDF / Word / Excel / Markdown）——可一次多选</label>
              <input type="file" class="input" multiple @change="onAddFilesChange" />
              <div v-if="addProgress" style="font-size: 12.5px; color: var(--primary); margin-top: 6px;">
                上传解析中 {{ addProgress.done + 1 }}/{{ addProgress.total }}：{{ addProgress.current }}
              </div>
              <div v-if="addFailed.length" style="font-size: 12.5px; color: var(--danger); margin-top: 6px;">
                {{ addFailed.join("；") }}
              </div>
            </div>
            <button class="btn primary sm" :disabled="adding || !addFiles.length" @click="uploadAdd">
              {{ adding ? '解析中…' : `上传并解析（${addFiles.length} 个）` }}
            </button>
          </template>
          <template v-else-if="addTab === 'text'">
            <div class="field"><label>标题</label><input v-model="addTitle" class="input" placeholder="给这份资料起个名" /></div>
            <div class="field"><label>内容</label><textarea v-model="addContent" class="textarea" style="min-height: 120px;" placeholder="粘贴学习资料、笔记、八股要点…"></textarea></div>
            <button class="btn primary sm" :disabled="adding" @click="addTextSource">{{ adding ? '处理中…' : '添加资料' }}</button>
          </template>
          <template v-else>
            <div class="field"><label>网址</label><input v-model="addUrl" class="input" placeholder="https://…" /></div>
            <button class="btn primary sm" :disabled="adding" @click="addUrlSource">{{ adding ? '抓取中…' : '抓取并添加' }}</button>
          </template>
        </div>

        <div
          v-if="hasPendingSource && ingestAgg"
          style="font-size: 12.5px; color: var(--primary); margin-bottom: 8px;"
        >
          AI 读取进度：已完成 {{ ingestAgg.ready + ingestAgg.failed }}/{{ ingestAgg.total }} 份（{{ ingestAgg.pending }} 份读取中<template v-if="ingestAgg.failed">、{{ ingestAgg.failed }} 份失败</template>）——完成后自动更新
        </div>

        <div v-if="!sources.length" class="card empty"><BookOpen class="ico-svg ico-svg-lg" style="margin: 0 auto 8px;" />暂无资料来源</div>
        <div v-for="s in sources" :key="s.id" class="card">
          <div class="card-head" style="margin-bottom: 6px;">
            <div class="card-title" style="min-width: 0;">
              {{ s.type === 'url' ? '链接' : s.type === 'file' ? '文件' : '粘贴' }} · {{ s.title }}
            </div>
            <span class="badge" :class="sourceStatusView(s).cls">{{ sourceStatusView(s).label }}</span>
          </div>
          <div v-if="sourceStatusView(s).hint" style="font-size: 12px; color: var(--warn); margin-top: -4px; margin-bottom: 6px;">
            {{ sourceStatusView(s).hint }}
          </div>
          <div style="display: flex; gap: 12px; color: var(--muted); font-size: 12.5px; flex-wrap: wrap; align-items: center;">
            <span>类型 {{ s.type }}</span>
            <span class="badge" :class="sourceStatusView(s).cls">{{ sourceStatusView(s).label }}</span>
            <span v-if="sourceStatusView(s).hint" style="color: var(--warn);">{{ sourceStatusView(s).hint }}</span>
            <span v-if="s.origin_url" style="max-width: 60vw; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
              {{ s.origin_url }}
            </span>
          </div>
          <div v-if="isOwner" style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 10px;">
            <select v-model="sourceVisibility[s.id]" class="input" style="width: auto; padding: 5px 9px; font-size: 13px;">
              <option v-for="v in visibilityOptions" :key="v.value" :value="v.value">{{ v.label }}</option>
            </select>
            <input
              v-if="sourceVisibility[s.id] === 'specific'"
              v-model="sourceVisEmails[s.id]"
              class="input"
              style="flex: 1; min-width: 200px; padding: 5px 9px; font-size: 13px;"
              placeholder="指定成员邮箱（多个用逗号分隔）"
            />
            <button class="btn" style="padding: 5px 12px; font-size: 13px;" @click="saveSourceVisibility(s.id)">保存</button>
          </div>
        </div>
      </template>

      <!-- ============ 测验 ============ -->
      <template v-else>
        <!-- 结果页 -->
        <div v-if="outcome" class="card">
          <div class="card-head">
            <div class="card-title">测验结果</div>
            <span class="badge" :class="outcome.passed ? 'ok' : 'warn'">
              {{ outcome.passed ? '达标' : '未达标' }}
            </span>
          </div>
          <div class="stat-row">
            <div class="stat"><div class="num">{{ (outcome.score * 100).toFixed(0) }}</div><div class="lbl">得分</div></div>
            <div class="stat"><div class="num">{{ outcome.question_count }}</div><div class="lbl">题目数</div></div>
            <div class="stat"><div class="num">{{ outcome.extra_rounds }}</div><div class="lbl">追加轮次</div></div>
          </div>
          <p style="font-size: 13px; color: var(--muted);">判分方式：{{ outcome.graded_by === 'llm' ? 'AI 要点判分' : '自评' }}</p>
          <button class="btn ghost sm" @click="outcome = null; assessment = null">再来一次</button>
        </div>

        <!-- 答题中 -->
        <div v-else-if="assessment" class="card">
          <div class="card-head">
            <div class="card-title">测验 · 共 {{ assessment.question_count }} 题</div>
            <span class="badge brand">AI 判分</span>
          </div>
          <div v-for="q in assessment.items" :key="q.item_id" style="margin-bottom: 16px;">
            <div class="question-box" style="margin-bottom: 8px;">
              <span style="color: var(--faint); font-size: 12.5px;">第 {{ q.ordinal }} 题</span>
              <span v-if="q.is_variant" class="badge info" style="margin-left: 6px;">变式题</span>
              <div style="margin-top: 4px;">{{ q.question }}</div>
            </div>
            <textarea v-model="answers[q.item_id]" class="textarea" placeholder="作答…"></textarea>
          </div>
          <button class="btn primary block" :disabled="submitting" @click="submitQuiz">
            {{ submitting ? 'AI 判分中…' : '提交测验' }}
          </button>
        </div>

                <!-- 自评兜底 -->
        <div v-else-if="manualItems && manualItems.needs_manual" class="card">
          <div class="card-head">
            <div class="card-title">AI 判分暂不可用 · 请自评</div>
          </div>
          <div v-for="it in manualItems.items" :key="it.item_id" style="margin-bottom: 14px; padding-bottom: 12px; border-bottom: 1px dashed var(--line);">
            <div style="font-weight: 600; margin-bottom: 4px;">{{ it.ordinal }}. {{ it.question }}</div>
            <div style="font-size: 13.5px; color: var(--muted);">你的作答：{{ it.user_answer || '（未作答）' }}</div>
            <div class="ref-answer"><b>参考答案</b>：{{ it.reference_answer }}</div>
            <div style="display: flex; gap: 8px; margin-top: 8px;">
              <button class="btn sm ghost" @click="manualVerdicts[it.item_id] = 'pass'">✓ 我答对了</button>
              <button class="btn sm ghost" @click="manualVerdicts[it.item_id] = 'fail'">✗ 没答好</button>
              <span v-if="manualVerdicts[it.item_id]" class="badge" :class="manualVerdicts[it.item_id] === 'pass' ? 'ok' : 'warn'">
                已选：{{ manualVerdicts[it.item_id] === 'pass' ? '对' : '错' }}
              </span>
            </div>
          </div>
          <button class="btn primary block" @click="submitManual">提交自评结果</button>
        </div>

        <!-- 状态页 -->
        <div v-else-if="quiz" class="card">
          <div class="card-head">
            <div class="card-title">测验达标</div>
            <span v-if="quiz.latest" class="badge" :class="quiz.latest.passed ? 'ok' : 'warn'">
              上次 {{ (quiz.latest.score != null ? (quiz.latest.score * 100).toFixed(0) + ' 分 · ' : '') + (quiz.latest.passed ? '达标' : '未达标') }}
            </span>
          </div>
          <p style="color: var(--muted); font-size: 14px; margin-bottom: 14px;">
            从题库（冷却期外）抽题组卷，AI 按要点逐条判分，规则层算总分；
            得分 ≥ 80 且无必答要点缺失即达标。当前可用题库 {{ quiz.pool_size }} 题。
          </p>
          <button class="btn primary" :disabled="starting || quiz.pool_size === 0" @click="startQuiz">
            {{ starting ? '组卷中…' : quiz.pool_size === 0 ? '题库不足（先完成训练）' : '开始测验' }}
          </button>
        </div>
      </template>
      </div>
    </template>

    <!-- 查看出处弹层（question-source-trace）：切片原文 -->
    <div
      v-if="traceDialog"
      style="position: fixed; inset: 0; background: rgba(15,15,15,0.45); z-index: 60; display: flex; align-items: center; justify-content: center; padding: 24px;"
      @click.self="traceDialog = null"
    >
      <div class="card" style="max-width: 720px; width: 100%; max-height: 80vh; overflow: auto;">
        <div class="card-head" style="margin-bottom: 10px;">
          <div class="card-title">出处 · {{ traceDialog.title }}</div>
          <button class="btn ghost sm" @click="traceDialog = null">关闭</button>
        </div>
        <div v-if="traceLoading" class="loading-center"><span class="spinner"></span></div>
        <template v-else>
          <div v-for="c in traceDialog.chunks" :key="c.id" style="margin-bottom: 12px;">
            <div style="font-size: 12px; color: var(--faint); margin-bottom: 4px;">
              {{ c.source_title }} · {{ c.heading_path }}
            </div>
            <div class="whitespace-pre-wrap rounded-md bg-surface-2 p-3 text-[13.5px] leading-relaxed">{{ c.text }}</div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
