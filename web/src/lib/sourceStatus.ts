// 资料解析状态的可视化映射（wizard 第 2 步 / 详情页资料 tab 共用）。
// 探测出题的硬前提（change ingest-progress-gate）：全部资料到终态（无「读取中」）
// 且至少一份「启用 && parse_status=ok && 知识点数>0」。失败资料不阻塞，但不参与出题。
import type { SourceSummary } from "../api";

export type SourceStatusView = {
  label: string; // 徽章文案
  cls: "ok" | "warn" | "gray" | "info"; // Badge 色调（对应 tailwind.css 兼容层语义类）
  hint?: string; // 需要展示给用户的原因/说明
};

export function sourceStatusView(s: SourceSummary): SourceStatusView {
  const points = s.chunk_count ?? 0;
  if (!s.enabled) return { label: "已停用", cls: "gray", hint: "停用的资料不参与出题" };
  switch (s.parse_status) {
    case "ok":
      if (points > 0) return { label: `已就绪 · ${points} 个知识点`, cls: "ok" };
      return { label: "无切片", cls: "warn", hint: "解析成功但没有切出任何内容，请检查文件是否有正文" };
    case "failed":
      return { label: "解析失败", cls: "warn", hint: s.parse_error || "解析出错，可删除后重新上传" };
    case "unsupported":
      return { label: "格式不支持", cls: "warn", hint: "支持 PDF / Word / Excel / Markdown / 纯文本 / 网页" };
    case "pending":
      return { label: "AI 读取中", cls: "info", hint: "云端解析进行中——完成后自动更新，无需手动刷新" };
    default:
      return { label: s.parse_status || "未知", cls: "gray" };
  }
}

/** 仍在读取（启用且 pending）的资料数。 */
export function pendingCount(sources: SourceSummary[]): number {
  return sources.filter((s) => s.enabled && s.parse_status === "pending").length;
}

/** 探测出题就绪：全部资料到终态（失败不阻塞）且至少一份就绪。 */
export function sourcesReady(sources: SourceSummary[]): boolean {
  return (
    pendingCount(sources) === 0 &&
    sources.some((s) => s.enabled && s.parse_status === "ok" && (s.chunk_count ?? 0) > 0)
  );
}

/** 未就绪时的一句话诊断（给门控提示用）。 */
export function readinessHint(sources: SourceSummary[]): string {
  if (!sources.length) return "还没有添加资料——出题与探测只依据你的资料。";
  const pending = pendingCount(sources);
  if (pending > 0) return `AI 正在读取 ${pending} 份资料——读取完成后才能探测出题。`;
  const bad = sources.filter((s) => s.enabled && sourceStatusView(s).cls === "warn");
  const ready = sources.some(
    (s) => s.enabled && s.parse_status === "ok" && (s.chunk_count ?? 0) > 0
  );
  const badText = bad.length
    ? `（${bad.map((s) => `「${s.title || s.type}」${sourceStatusView(s).label}`).join("、")}`
    : "";
  if (!ready) {
    return `尚无就绪资料${badText}${bad.length ? "，不参与出题" : ""}。回到资料来源处理，或删除后重传。`;
  }
  return bad.length ? `部分资料未就绪${badText}），探测只基于已就绪资料。` : "";
}
