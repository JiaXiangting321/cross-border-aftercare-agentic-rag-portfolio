"use client";

import { FoldableLogo } from "@/lib/app/components";
import AgentAvatar from "@/refresh-components/avatars/AgentAvatar";
import { Button, Text } from "@opal/components";
import { MinimalAgent } from "@/lib/agents/types";
import { useAgents } from "@/lib/agents/hooks";
import FrostedDiv from "@/refresh-components/FrostedDiv";
import { Section } from "@opal/layouts";
import { SvgEyeClosed } from "@opal/icons";
import { useIncognito } from "@/providers/IncognitoProvider";
import { useTranslations } from "next-intl";

export interface WelcomeMessageProps {
  agent?: MinimalAgent;
  isDefaultAgent: boolean;
}

export default function WelcomeMessage({ agent, isDefaultAgent }: WelcomeMessageProps) {
  const t = useTranslations("chat.welcome");
  const aftercare = useTranslations("aftercare");
  const { agents } = useAgents();
  const supportAgent = agents.find((item) => item.name === aftercare("productName"));
  const { incognitoEnabled } = useIncognito();

  let content: React.ReactNode = null;

  if (incognitoEnabled) {
    content = (
      <Section
        data-testid="incognito-intro"
        flexDirection="column"
        alignItems="start"
        gap={0.5}
        width="fit"
      >
        <SvgEyeClosed size={32} className="text-text-04" />
        <Text as="p" dir="auto" font="heading-h2">
          {t("incognito.title")}
        </Text>
      </Section>
    );
  } else if (isDefaultAgent) {
    content = (
      <Section
        data-testid="onyx-logo"
        flexDirection="column"
        alignItems="start"
        gap={2}
        width="fit"
      >
        <FoldableLogo folded size={32} />
        <Text as="p" dir="auto" font="heading-h2">
          {aftercare("productName")}
        </Text>
        <Text font="main-ui-body" color="text-03">
          {aftercare("instructions")}
        </Text>
        <Text font="secondary-body" color="text-03">
          {aftercare("knowledge")}
        </Text>
        {supportAgent && (
          <Section flexDirection="row" height="auto" gap={2} wrap>
            {supportAgent.starter_messages?.map((example) => (
              <Button
                key={example.name}
                prominence="secondary"
                href={`/app?agentId=${supportAgent.id}&firstMessage=${encodeURIComponent(example.message)}&submit-on-load=true`}
              >
                {example.name}
              </Button>
            ))}
          </Section>
        )}
        <Button href="/admin/aftercare-evaluation" prominence="secondary">
          {aftercare("evaluation")}
        </Button>
      </Section>
    );
  } else if (agent) {
    content = (
      <Section
        data-testid="agent-name-display"
        flexDirection="column"
        alignItems="start"
        gap={2}
        width="fit"
      >
        <AgentAvatar agent={agent} size={36} />
        <Text as="p" dir="auto" font="heading-h2">
          {agent.name}
        </Text>
        {agent.name === aftercare("productName") && (
          <Text font="secondary-body" color="text-03">
            {aftercare("knowledge")}
          </Text>
        )}
      </Section>
    );
  }

  // if we aren't using the default agent, we need to wait for the agent info to load
  // before rendering
  if (!content) return null;

  return (
    <FrostedDiv
      data-testid="chat-intro"
      className="flex flex-col items-center justify-center gap-3 w-full max-w-(--app-page-main-content-width)"
    >
      {content}
    </FrostedDiv>
  );
}
