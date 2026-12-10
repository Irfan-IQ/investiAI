import type { ResearchRun } from "../types/contracts";
import { Card, EmptyState, ModeBadge } from "../components/common";
import { ClaimList, EvidenceDetail, QuarantineList } from "../components/evidence";

const ROLE_TITLES: Record<string, string> = {
  bull: "Bull analyst",
  bear: "Bear analyst",
  quant: "Quant analyst",
  judge: "Judge",
};

export function AgentDebate({ run }: { run: ResearchRun | null }) {
  if (!run) {
    return (
      <EmptyState
        title="No research run loaded."
        hint="Run research from the dashboard first, then come back to read the debate."
      />
    );
  }

  const evidenceById = new Map(run.evidence.map((e) => [e.id, e]));
  const rejectedCount = run.agent_reports
    .flatMap((report) => report.claims)
    .filter((claim) => claim.validation_status !== "supported").length;

  return (
    <div className="stack">
      <Card title="Debate integrity">
        <div className="metric-row">
          <div className="metric">
            <span className="metric__label">Verified evidence</span>
            <span className="metric__value">{run.evidence.length}</span>
          </div>
          <div className="metric">
            <span className="metric__label">Quarantined inputs</span>
            <span className="metric__value">{run.quarantined_items.length}</span>
          </div>
          <div className="metric">
            <span className="metric__label">Analyst reports</span>
            <span className="metric__value">{run.agent_reports.length}</span>
          </div>
          <div className="metric">
            <span className="metric__label">Rejected claims</span>
            <span className="metric__value">{rejectedCount}</span>
          </div>
        </div>
        <p className="muted small">
          Every claim below was checked against this run's evidence: unknown evidence IDs,
          passages that do not discuss the claim, and numbers absent from the cited passage
          are all marked rejected rather than shown as fact.
        </p>
      </Card>

      {run.agent_reports.map((report) => (
        <Card
          key={report.id}
          title={ROLE_TITLES[report.role] ?? report.role}
          action={<ModeBadge mode={report.mode} />}
        >
          <h3>Proposed outlook</h3>
          <p>{report.proposed_outlook}</p>
          {report.arguments.length ? (
            <>
              <h3>Arguments</h3>
              <ul className="reasons">
                {report.arguments.map((argument) => (
                  <li key={argument}>{argument}</li>
                ))}
              </ul>
            </>
          ) : null}
          {report.counterarguments.length ? (
            <>
              <h3>Strongest point against their own case</h3>
              <ul className="reasons">
                {report.counterarguments.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </>
          ) : null}
          <h3>Claims and citations</h3>
          <ClaimList claims={report.claims} evidenceById={evidenceById} runId={run.id} />
          <h3>Uncertainty</h3>
          <p className="muted">{report.uncertainty}</p>
          {report.model_name ? (
            <p className="muted small">Produced by: {report.model_name}</p>
          ) : null}
        </Card>
      ))}

      <Card title="Cross-examination">
        {run.rebuttals.length ? (
          <ul className="rebuttals">
            {run.rebuttals.map((rebuttal) => (
              <li key={rebuttal.id}>
                <strong>
                  {ROLE_TITLES[rebuttal.role] ?? rebuttal.role} responds to{" "}
                  {ROLE_TITLES[rebuttal.responds_to] ?? rebuttal.responds_to}
                </strong>
                <ul className="reasons">
                  {rebuttal.points.map((point) => (
                    <li key={point}>{point}</li>
                  ))}
                </ul>
                {rebuttal.concessions.length ? (
                  <ul className="reasons reasons--concession">
                    {rebuttal.concessions.map((item) => (
                      <li key={item}>concedes: {item}</li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No rebuttal round was recorded.</p>
        )}
      </Card>

      <Card title={`Rejected and quarantined inputs (${run.quarantined_items.length})`}>
        <p className="muted small">
          These inputs were kept out of every analyst's context. They did not inform the
          thesis or the forecast. They are shown here so the exclusion is auditable.
        </p>
        <QuarantineList items={run.quarantined_items} />
      </Card>

      <Card title={`Full evidence set (${run.evidence.length})`}>
        {run.evidence.length ? (
          run.evidence.map((evidence) => (
            <EvidenceDetail key={evidence.id} evidence={evidence} />
          ))
        ) : (
          <p className="muted">No evidence passed verification in this run.</p>
        )}
      </Card>
    </div>
  );
}
