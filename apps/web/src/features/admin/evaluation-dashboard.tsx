"use client";
// The evaluation history of the scored runs `run_eval.py --ingest` kept (docs/plan/001, part D), in five tabs:
// the organisers' four rates week by week, performance (latency, tokens, cost), quality (errors, guardrails),
// Router, GapLoop, Reflection and Kết hợp side by side, a comparison of two runs, and each scenario of one run. The pieces are in ./evaluation.
//
// Every run is shown at once, one point per run in the order they ran, labelled by when they started. Runs scored
// by different extractors share the line, so the extractor stays in each point's tooltip and in the table.
import { useEffect, useMemo, useState } from "react";
import { api } from "@/services/api";
import { Round, Run } from "./evaluation/model";
import Methods from "./evaluation/methods";
import Scenarios from "./evaluation/scenarios";
import { Compare, Overview, Performance, Quality } from "./evaluation/views";

const TABS = [
  { id: "overview", label: "Bốn chỉ số" },
  { id: "performance", label: "Hiệu năng" },
  { id: "quality", label: "Chất lượng" },
  { id: "methods", label: "So sánh phương pháp" },
  { id: "compare", label: "So sánh hai run" },
  { id: "scenarios", label: "Theo kịch bản" },
] as const;
type Tab = (typeof TABS)[number]["id"];

export default function EvaluationDashboard({ token, onNotice }: { token: string; onNotice: (text: string) => void }) {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [rounds, setRounds] = useState<Round[]>([]);
  const [asTable, setAsTable] = useState(false);
  const [tab, setTab] = useState<Tab>("overview");

  useEffect(() => {
    (async () => {
      try {
        const found = await api<{ runs: Run[] }>("/api/developer/evaluations", token);
        setRuns(found?.runs ?? []);
        try {
          setRounds((await api<{ rounds: Round[] }>("/api/developer/improvement/rounds", token))?.rounds ?? []);
        } catch {
          setRounds([]);
        }
      } catch (e) {
        setRuns([]);
        onNotice(e instanceof Error ? e.message : "Không tải được lịch sử đánh giá");
      }
    })();
  }, [token, onNotice]);

  // Every run, oldest first: one point each.
  const points = useMemo(
    () => [...(runs || [])].sort((a, b) => (a.started_at || a.week).localeCompare(b.started_at || b.week)),
    [runs],
  );
  const switches = rounds.filter((r) => r.status === "active" && r.candidate_skills_version != null);

  if (runs === null) return <p className="sl-muted" role="status">Đang tải…</p>;
  if (runs.length === 0)
    return (
      <p className="sl-muted">
        Chưa có run nào trong lịch sử. Sau mỗi run đã chấm, chạy{" "}
        <code>python run_eval.py --ingest evaluation/runs/&lt;tên&gt; --purpose dev_full</code>; vòng hằng tuần tự
        ingest.
      </p>
    );
  return (
    <div className="ad-stack">
      <div className="ad-filters" role="group" aria-label="Cách xem lịch sử đánh giá">
        {tab === "overview" && (
          <button className="sl-btn sl-btn-small ad-btn-quiet" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}>
            {asTable ? "Xem biểu đồ" : "Xem bảng"}
          </button>
        )}
      </div>
      <div className="ad-tabs" role="tablist" aria-label="Phần của trang đánh giá">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            id={`eval-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`eval-panel-${t.id}`}
            className={tab === t.id ? "is-active" : undefined}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`eval-panel-${tab}`} aria-labelledby={`eval-tab-${tab}`}>
        {tab === "overview" && <Overview points={points} switches={switches} asTable={asTable} />}
        {tab === "performance" && <Performance points={points} switches={switches} />}
        {tab === "quality" && <Quality points={points} />}
        {tab === "methods" && <Methods runs={points} />}
        {tab === "compare" && <Compare points={points} />}
        {tab === "scenarios" && <Scenarios points={points} token={token} />}
      </div>
    </div>
  );
}
