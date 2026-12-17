import React from "react";
import { useCurrentFrame } from "remotion";
import { phaseStyle, revealStyle } from "../anim";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import { StatusBadge } from "../components/StatusBadge";
import { KV } from "../components/Terminal";
import demo from "../data/demo";
import { firstName, fmtInt, fmtPaise } from "../format";
import { C, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const ruleLabel = (
  code: string,
  threshold: number,
  windowSeconds: number | null,
): { primary: string; window: string } => {
  if (code === "VELOCITY_COUNT_LIMIT") {
    return {
      primary: `> ${fmtInt(threshold)} outgoing transfers in ${Math.round((windowSeconds ?? 0) / 60)} min`,
      window: `${fmtInt(windowSeconds ?? 0)}s window`,
    };
  }
  if (code === "AMOUNT_SPIKE") {
    return {
      primary: `> ${fmtInt(threshold)}× the wallet's ${Math.round((windowSeconds ?? 0) / 86400)}-day average`,
      window: `${Math.round((windowSeconds ?? 0) / 86400)}d window`,
    };
  }
  return {
    primary: `first transfer to a payee above ${fmtPaise(threshold)}`,
    window: "no window · first time",
  };
};

export const FraudScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("fraud");

  const rules = demo.fraud.risk_rules;
  const velocity = rules.find((r) => r.rule_code === "VELOCITY_COUNT_LIMIT") ?? rules[0];
  const spikeRule = rules.find((r) => r.rule_code === "AMOUNT_SPIKE") ?? rules[0];
  const newPayee = rules.find((r) => r.rule_code === "NEW_PAYEE_LARGE_AMOUNT") ?? rules[0];

  const baseline = demo.fraud.baseline_transfer;
  const spike = demo.fraud.spike_transfer;
  const queueItem = demo.fraud.queue_item;
  const details = queueItem.rule.details;
  const observed = queueItem.rule.observed_value;
  const priorAverage = details.prior_average_paise;
  const ratio = (observed / priorAverage).toFixed(1);
  const priorSum = details.prior_sum;
  const priorCount = details.prior_count;
  const balancesHold = demo.fraud.balances_after_hold;
  const balancesRelease = demo.fraud.balances_after_release;
  const release = demo.fraud.release_transfer;
  const history = demo.fraud.spike_detail.status_history;
  const releasedEvent = history.find((event) => event.to_status === release.status) ?? history[history.length - 1];
  const asha = firstName(demo.users.asha.name);
  const rahul = firstName(demo.users.rahul.name);

  const cards = [
    { rule: velocity, color: C.amber, badge: velocity.action },
    { rule: spikeRule, color: C.amber, badge: spikeRule.action },
    { rule: newPayee, color: C.cyan, badge: `${newPayee.action} · allow` },
  ];

  return (
    <SceneShell step="03" kicker="FLAG SUSPICIOUS ACTIVITY" duration={duration}>
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, duration + 40) }}>
        <div
          style={{
            ...revealStyle(frame, 4, 14),
            fontFamily: FONT_MONO,
            fontSize: 18,
            color: C.faint,
            letterSpacing: 1.4,
            marginBottom: 12,
          }}
        >
          RULES LIVE IN <span style={{ color: C.cyan }}>risk_rules</span> · EVALUATED INSIDE THE TRANSFER TRANSACTION
        </div>

        <div style={{ display: "flex", gap: 18 }}>
          {cards.map(({ rule, color, badge }, index) => {
            const label = ruleLabel(rule.rule_code, rule.threshold_value, rule.window_seconds);
            return (
              <div
                key={rule.rule_code}
                style={{
                  ...revealStyle(frame, 10 + index * 12, 16),
                  flex: 1,
                  minWidth: 0,
                  height: 168,
                  border: `1px solid ${C.border}`,
                  borderRadius: 10,
                  background: C.panel,
                  padding: "14px 18px",
                  display: "flex",
                  flexDirection: "column",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: C.muted,
                      letterSpacing: 0.6,
                      flex: 1,
                      minWidth: 0,
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {rule.rule_code}
                  </span>
                  <StatusBadge value={badge} color={color} size={18} />
                </div>
                <div
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 20,
                    color: C.text,
                    marginTop: 12,
                    lineHeight: 1.35,
                  }}
                >
                  {label.primary}
                </div>
                <div style={{ flex: 1 }} />
                <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
                  threshold {fmtInt(rule.threshold_value)} · {label.window}
                </div>
              </div>
            );
          })}
        </div>

        <div style={{ display: "flex", gap: 24, marginTop: 18, height: 380 }}>
          <Panel
            title="TWO TRANSFERS · SAME TWO WALLETS"
            style={{ width: 1040, height: 380, ...revealStyle(frame, 48, 16) }}
            headerRight={
              <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
                {asha} → {rahul} · wallets {baseline.source_account_id} → {baseline.destination_account_id}
              </span>
            }
          >
            <div style={{ padding: "8px 22px 14px", display: "flex", flexDirection: "column", flex: 1 }}>
              <div
                style={{
                  ...revealStyle(frame, 96, 14),
                  display: "flex",
                  alignItems: "center",
                  gap: 16,
                  padding: "9px 0",
                  borderBottom: `1px solid ${C.border}`,
                }}
              >
                <div style={{ width: 200, flex: "none", display: "flex", gap: 8 }}>
                  <StatusBadge value={demo.retry.replays[0]?.status_code ?? 201} />
                  <StatusBadge value={baseline.status} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.text }}>
                    {fmtPaise(baseline.amount)}{" "}
                    <span style={{ fontSize: 18, color: C.faint }}>· {fmtInt(baseline.amount)} paise</span>
                  </div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
                    baseline · note "{baseline.note}"
                  </div>
                </div>
                <div style={{ width: 230, flex: "none", textAlign: "right" }}>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>balance after</div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 22, color: C.muted }}>
                    {fmtInt(demo.fraud.balance_after_baseline.asha)}
                  </div>
                </div>
              </div>

              <div
                style={{
                  ...revealStyle(frame, 124, 14),
                  display: "flex",
                  alignItems: "center",
                  gap: 16,
                  padding: "9px 0",
                  borderBottom: `1px solid ${C.border}`,
                }}
              >
                <div style={{ width: 200, flex: "none", display: "flex", gap: 8 }}>
                  <StatusBadge value={demo.fraud.spike_status_code} />
                  <StatusBadge value={spike.status} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.text }}>
                    {fmtPaise(spike.amount)}{" "}
                    <span style={{ fontSize: 18, color: C.faint }}>· {fmtInt(spike.amount)} paise</span>
                  </div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
                    note "{spike.note}" · rule {queueItem.rule.rule_code}
                  </div>
                </div>
                <div style={{ width: 230, flex: "none", textAlign: "right" }}>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>balances</div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 22, color: C.amber }}>unchanged</div>
                </div>
              </div>

              <div
                style={{
                  ...revealStyle(frame, 160, 16),
                  marginTop: 12,
                  flex: 1,
                  border: `1px solid ${C.amber}44`,
                  borderRadius: 8,
                  background: `${C.amber}0a`,
                  padding: "12px 18px",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "center",
                  overflow: "hidden",
                }}
              >
                <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.amber, letterSpacing: 1.6 }}>
                  AMOUNT_SPIKE · OBSERVED VS THRESHOLD
                </div>
                <div style={{ display: "flex", alignItems: "baseline", gap: 16, marginTop: 4 }}>
                  <span style={{ fontFamily: FONT_MONO, fontSize: 46, color: C.text }}>
                    {fmtInt(details.comparison_lhs)}
                  </span>
                  <span style={{ fontFamily: FONT_MONO, fontSize: 30, color: C.faint }}>&gt;</span>
                  <span style={{ fontFamily: FONT_MONO, fontSize: 46, color: C.amber }}>
                    {fmtInt(details.comparison_rhs)}
                  </span>
                </div>
                <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted, marginTop: 2 }}>
                  amount × prior_count &gt; 5 × prior_sum · {fmtInt(observed)} × {fmtInt(priorCount)} &gt; 5 ×{" "}
                  {fmtInt(priorSum)}
                </div>
                <div style={{ fontFamily: FONT_SANS, fontSize: 19, color: C.text, marginTop: 5 }}>
                  <span style={{ color: C.amber }}>≈ {ratio}×</span> the {fmtPaise(priorAverage)} average{" "}
                  <span style={{ color: C.faint }}>· threshold {fmtInt(queueItem.rule.threshold_value)}×</span>
                </div>
              </div>
            </div>
          </Panel>

          <Panel
            title="RISK QUEUE · GET /admin/risk/queue"
            style={{ flex: 1, height: 380, ...revealStyle(frame, 62, 16) }}
            headerRight={<StatusBadge value={queueItem.transfer_status} />}
          >
            <div style={{ padding: "10px 22px 14px", display: "flex", flexDirection: "column", gap: 10, flex: 1 }}>
              <KV label="FLAG" value={`#${queueItem.flag_id}`} size={22} />
              <KV label="TRANSFER" value={`#${queueItem.transfer_id}`} size={22} />
              <KV label="RULE" value={queueItem.rule.rule_code} size={20} color={C.amber} />
              <KV label="ACTION_TAKEN" value={queueItem.action_taken} size={20} color={C.amber} />
              <KV label="NOTE" value={queueItem.note} size={20} />
              <div style={{ height: 1, background: C.border, margin: "2px 0" }} />
              <div
                style={{
                  ...revealStyle(frame, 180, 14),
                  display: "flex",
                  flexDirection: "column",
                  gap: 4,
                }}
              >
                <KV
                  label={`${asha.toUpperCase()} · ${baseline.source_account_id}`}
                  value={fmtInt(balancesHold.asha)}
                  size={22}
                  color={C.muted}
                />
                <KV
                  label={`${rahul.toUpperCase()} · ${baseline.destination_account_id}`}
                  value={fmtInt(balancesHold.rahul)}
                  size={22}
                  color={C.muted}
                />
                <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.amber, marginTop: 4 }}>
                  zero ledger entries posted while held
                </div>
              </div>
            </div>
          </Panel>
        </div>

        <Panel
          title={`ADMIN DECISION · POST /admin/risk/${spike.id}/decision`}
          style={{ height: 226, marginTop: 18, ...revealStyle(frame, 620, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
              audit log + balances, same transaction
            </span>
          }
        >
          <div
            style={{
              position: "absolute",
              inset: 0,
              ...phaseStyle(frame, 628, 902, 12, 10),
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 16,
              padding: "0 24px",
            }}
          >
            <StatusBadge value={spike.status} />
            <span style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.muted }}>
              waiting for an admin decision ·
            </span>
            <span style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.amber }}>no ledger entries posted</span>
            <div style={{ flex: 1 }} />
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>GET /admin/risk/queue</span>
          </div>

          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              flexDirection: "column",
              ...revealStyle(frame, 900, 16),
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 24, padding: "12px 24px", flex: 1 }}>
            <div style={{ width: 360, flex: "none" }}>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5 }}>
                REQUEST BODY
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 26, color: C.text, marginTop: 4 }}>
                {'{"decision": "RELEASE"}'}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 8 }}>
                <StatusBadge value={demo.fraud.release_status_code} />
                <StatusBadge value={release.status} />
                <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>#{release.id}</span>
              </div>
            </div>

            <div
              style={{
                flex: 1,
                minWidth: 0,
                borderLeft: `1px solid ${C.border}`,
                borderRight: `1px solid ${C.border}`,
                padding: "0 24px",
              }}
            >
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5 }}>
                AUDIT
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 6 }}>
                <StatusBadge value="HELD" />
                <span style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.accent }}>→</span>
                <StatusBadge value={release.status} />
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted, marginTop: 6 }}>
                {releasedEvent.changed_by} · reason "{releasedEvent.reason ?? "verified"}"
              </div>
            </div>

            <div style={{ width: 480, flex: "none" }}>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5 }}>
                BALANCES AFTER RELEASE
              </div>
              <div style={{ display: "flex", gap: 28, marginTop: 4 }}>
                <div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted }}>{asha.toUpperCase()}</div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 34, color: C.accent }}>
                    {fmtInt(balancesRelease.asha)}
                  </div>
                </div>
                <div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted }}>{rahul.toUpperCase()}</div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 34, color: C.cyan }}>
                    {fmtInt(balancesRelease.rahul)}
                  </div>
                </div>
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, marginTop: 2 }}>
                paise · {fmtPaise(balancesRelease.asha)} / {fmtPaise(balancesRelease.rahul)}
              </div>
            </div>
          </div>
          <div
            style={{
              ...revealStyle(frame, 960, 14),
              borderTop: `1px solid ${C.border}`,
              padding: "8px 24px",
              fontFamily: FONT_MONO,
              fontSize: 18,
              color: C.muted,
            }}
          >
            release posts the DEBIT/CREDIT lines atomically{" "}
            <span style={{ color: C.faint }}>· held means no entries, no balance change</span>
          </div>
          </div>
        </Panel>
      </div>
    </SceneShell>
  );
};
