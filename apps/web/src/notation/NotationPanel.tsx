import { ActionIcon, Box, Group, Paper, ScrollArea, Text, Tooltip } from "@mantine/core";
import {
  IconChevronLeft,
  IconChevronRight,
  IconChevronsLeft,
  IconChevronsRight,
} from "@tabler/icons-react";
import { useMemo } from "react";
import { useOpeningTitle } from "@/api/hooks";
import { pathTo, useCurrentNode, useGameTree } from "@/state/gameTree";
import { MoveTree } from "./MoveTree";

export function NotationPanel({ embedded = false }: { embedded?: boolean }) {
  const { start, prev, next, end } = useGameTree.getState();
  const atStart = useGameTree((s) => s.nodes[s.currentId].parentId === null);
  const atEnd = useGameTree((s) => s.nodes[s.currentId].children.length === 0);
  const headers = useGameTree((s) => s.headers);
  const nodes = useGameTree((s) => s.nodes);
  const gameVersion = useGameTree((s) => s.gameVersion);
  const node = useCurrentNode();

  const sans = useMemo(
    () =>
      pathTo(nodes, node.id)
        .slice(1)
        .map((n) => n.move?.san)
        .filter((s): s is string => !!s),
    [nodes, node.id],
  );
  const { title } = useOpeningTitle(node.position, sans, node.ply, gameVersion);

  const body = (
    <>
      <Group className="panel-header" justify="space-between" wrap="nowrap" gap="sm">
        <Text fw={600} size="sm" truncate title={title} miw={0} style={{ flex: 1 }}>
          {title}
        </Text>
        {headers.Event && headers.Event !== "?" && (
          <Text size="xs" c="dimmed" truncate maw="40%">
            {headers.Event}
          </Text>
        )}
      </Group>
      <ScrollArea className="notation-scroll" type="auto" offsetScrollbars>
        <MoveTree />
      </ScrollArea>
      <Group className="move-controls" grow gap={4}>
        <Control label="Start (Home)" onClick={start} disabled={atStart} icon={<IconChevronsLeft size={18} />} />
        <Control label="Previous (←)" onClick={prev} disabled={atStart} icon={<IconChevronLeft size={18} />} />
        <Control label="Next (→)" onClick={next} disabled={atEnd} icon={<IconChevronRight size={18} />} />
        <Control label="End (End)" onClick={end} disabled={atEnd} icon={<IconChevronsRight size={18} />} />
      </Group>
    </>
  );

  if (embedded) {
    return <Box className="notation-embedded">{body}</Box>;
  }
  return (
    <Paper className="panel notation-panel" withBorder>
      {body}
    </Paper>
  );
}

function Control({ label, onClick, disabled, icon }: { label: string; onClick: () => void; disabled: boolean; icon: React.ReactNode }) {
  return (
    <Tooltip label={label} openDelay={400}>
      <ActionIcon variant="default" size="md" onClick={onClick} disabled={disabled} aria-label={label}>
        {icon}
      </ActionIcon>
    </Tooltip>
  );
}
