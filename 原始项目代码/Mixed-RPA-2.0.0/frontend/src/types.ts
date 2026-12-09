import type { Edge, Node } from '@xyflow/react';

export type ConditionalBreakpoint = { enabled: boolean; variable: string; operator: string; value?: unknown; expression?: string };
export type Data = { label: string; nodeType: string; config: Record<string, any>; breakpoint?: boolean; conditionalBreakpoint?: ConditionalBreakpoint; note?: string; color?: string; tags?: string[] };
export type RNode = Node<Data>;
export type REdge = Edge;
export interface WorkflowNode { id: string; type: string; name?: string; config: Record<string, any>; position: { x: number; y: number }; breakpoint?: boolean; conditionalBreakpoint?: ConditionalBreakpoint; disabled?: boolean; note?: string; color?: string; tags?: string[] }
export interface Workflow {
  schemaVersion: string; workflowName: string; createTime?: string; updateTime?: string; workflowId?: string;
  nodes: WorkflowNode[]; connections: Array<{ id?: string; source: string; target: string; sourceHandle?: string | null; targetHandle?: string | null }>;
  globalVars: Record<string, unknown>; variableTypes?: Record<string, string>; assetManifest?: Record<string, unknown>; metadata?: Record<string, any>;
  config: { defaultVisionOrder: string[]; browserHeadless: boolean; maxSteps?: number; ignoreAllDelays?: boolean; locale?: string; snapshotEnabled?: boolean; behaviorProfile?: string; [key: string]: unknown };
}
