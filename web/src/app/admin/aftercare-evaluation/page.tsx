"use client";

import useSWR from "swr";
import { useFormatter, useTranslations } from "next-intl";
import { Card, Text } from "@opal/components";
import { Section, SettingsLayouts } from "@opal/layouts";
import { SvgBarChart } from "@opal/icons";
import { errorHandlingFetcher } from "@/lib/fetcher";
import type { EvaluationDashboard } from "@/app/admin/aftercare-evaluation/types";

export default function EvaluationPage() {
  const t = useTranslations("aftercare");
  const format = useFormatter();
  const { data, error, isLoading } = useSWR<EvaluationDashboard, Error>(
    "/api/admin/aftercare/evaluation",
    errorHandlingFetcher,
    { refreshInterval: 60000 },
  );
  const metrics: [string, string][] = [
    ["recall_at_5", t("recall")],
    ["correctness_mean_0_to_2", t("correctness")],
    ["completeness", t("completeness")],
    ["citation_existence_rate", t("citationExists")],
    ["citation_support_rate", t("citationSupport")],
    ["insufficient_handling_accuracy", t("insufficient")],
    ["request_failure_rate", t("failureRate")],
    ["latency_p50_seconds", t("p50")],
    ["latency_p95_seconds", t("p95")],
    ["judge_failure_count", t("judgeFailures")],
  ];

  return (
    <SettingsLayouts.Root width="xl" loading={isLoading} error={error ? t("loadError") : false}>
      <SettingsLayouts.Header
        icon={SvgBarChart}
        title={t("evaluation")}
        description={t("method")}
      />
      <SettingsLayouts.Body>
        <Text font="main-ui-body" color="text-03">
          {t("reviewStatus")}
        </Text>
        {data?.state === "pending" && <Text font="main-ui-body">{t("pending")}</Text>}
        {data?.runs.map((run) => (
          <Card key={run.run} padding={6}>
            <Section height="auto" alignItems="start" gap={4}>
              <Text font="heading-h3">{run.run}</Text>
              <Text font="main-ui-mono">{run.model + " / " + run.embedding_model}</Text>
              <Text font="main-ui-body">
                {t("runInfo", {
                  split: run.split,
                  count: run.sample_count,
                  concurrency: run.concurrency,
                })}
              </Text>
              <Text font="secondary-body" color="text-03">
                {format.dateTime(new Date(run.completed_at), {
                  dateStyle: "medium",
                  timeStyle: "short",
                })}
              </Text>
              <table className="w-full border-collapse">
                <tbody>
                  {metrics.map(([key, label]) => (
                    <tr key={key} className="border-b border-border-01">
                      <th className="py-2 text-start">
                        <Text font="main-ui-body">{label}</Text>
                      </th>
                      <td className="py-2 text-end">
                        <Text font="main-ui-mono">
                          {run.metrics[key] == null
                            ? t("unavailable")
                            : format.number(run.metrics[key], { maximumFractionDigits: 3 })}
                        </Text>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Text font="secondary-mono" color="text-03">
                {run.configuration_sha256}
              </Text>
              {run.failures.length > 0 && <Text font="heading-h3">{t("failures")}</Text>}
              {run.failures.map((failure) => (
                <Section key={failure.question_id} height="auto" alignItems="start" gap={2}>
                  <Text font="main-ui-action">
                    {failure.question_id + " · " + failure.question}
                  </Text>
                  <Text font="secondary-mono">{failure.error_types.join(", ")}</Text>
                  <Text font="main-ui-body">{failure.reason}</Text>
                  <details>
                    <summary>
                      <Text font="secondary-action">{t("answer")}</Text>
                    </summary>
                    <Text font="secondary-body" as="p">
                      {failure.answer}
                    </Text>
                    <Text font="secondary-mono">{failure.document_ids.join(", ")}</Text>
                  </details>
                </Section>
              ))}
            </Section>
          </Card>
        ))}
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
