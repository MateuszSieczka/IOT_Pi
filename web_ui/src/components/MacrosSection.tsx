import { useState } from "react";

import type {
  AppConfig,
  AppInput,
  Automation,
  AutomationInput,
  Mapping,
  MappingInput,
  Profiles,
} from "../types/api";
import { AppsPanel } from "./AppsPanel";
import { AutomationsPanel } from "./AutomationsPanel";
import { GizmoOffline } from "./GizmoOffline";
import { MappingsPanel } from "./MappingsPanel";

type SubTab = "mappings" | "automations" | "apps";

interface Props {
  profiles: Profiles | null;
  connecting?: boolean;
  apps: AppConfig[];
  mappings: Mapping[];
  automations: Automation[];
  activeProcess: string | null;
  onCreateApp: (input: AppInput) => Promise<boolean>;
  onUpdateApp: (id: number, input: AppInput) => Promise<boolean>;
  onDeleteApp: (id: number) => Promise<boolean>;
  onCreateMapping: (input: MappingInput) => Promise<boolean>;
  onUpdateMapping: (id: number, input: MappingInput) => Promise<boolean>;
  onDeleteMapping: (id: number) => Promise<boolean>;
  onCreateAutomation: (input: AutomationInput) => Promise<boolean>;
  onUpdateAutomation: (id: number, input: AutomationInput) => Promise<boolean>;
  onDeleteAutomation: (id: number) => Promise<boolean>;
}

export function MacrosSection({
  profiles,
  connecting = false,
  apps,
  mappings,
  automations,
  activeProcess,
  onCreateApp,
  onUpdateApp,
  onDeleteApp,
  onCreateMapping,
  onUpdateMapping,
  onDeleteMapping,
  onCreateAutomation,
  onUpdateAutomation,
  onDeleteAutomation,
}: Props) {
  const [subTab, setSubTab] = useState<SubTab>("mappings");

  return (
    <div className="stack">
      <header className="page-header">
        <div>
          <h1 className="page-title">Macros & Automation</h1>
          <p className="page-subtitle">
            Button mappings, card-triggered automations, and target applications on this PC.
          </p>
        </div>

        <div className="segmented" role="tablist" aria-label="Macro categories">
          <button
            type="button"
            role="tab"
            aria-selected={subTab === "mappings"}
            className={`segmented-btn ${subTab === "mappings" ? "is-active" : ""}`}
            onClick={() => setSubTab("mappings")}
          >
            Mappings
            <span className="count-pill">{mappings.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === "automations"}
            className={`segmented-btn ${subTab === "automations" ? "is-active" : ""}`}
            onClick={() => setSubTab("automations")}
          >
            Automations
            <span className="count-pill">{automations.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === "apps"}
            className={`segmented-btn ${subTab === "apps" ? "is-active" : ""}`}
            onClick={() => setSubTab("apps")}
          >
            Apps
            <span className="count-pill">{apps.length}</span>
          </button>
        </div>
      </header>

      {subTab === "mappings" &&
        (profiles ? (
          <MappingsPanel
            profiles={profiles.profiles}
            apps={apps}
            mappings={mappings}
            onCreate={onCreateMapping}
            onUpdate={onUpdateMapping}
            onDelete={onDeleteMapping}
          />
        ) : (
          <GizmoOffline title="Button mappings" connecting={connecting}>
            Mappings belong to profiles on Gizmo. Turn it on to edit them here.
          </GizmoOffline>
        ))}

      {subTab === "automations" &&
        (profiles ? (
          <AutomationsPanel
            profiles={profiles.profiles}
            apps={apps}
            automations={automations}
            onCreate={onCreateAutomation}
            onUpdate={onUpdateAutomation}
            onDelete={onDeleteAutomation}
          />
        ) : (
          <GizmoOffline title="Card automations" connecting={connecting}>
            Automations attach to profiles on Gizmo. Turn it on to edit them here.
          </GizmoOffline>
        ))}

      {subTab === "apps" && (
        <AppsPanel
          apps={apps}
          mappings={mappings}
          activeProcess={activeProcess}
          onCreate={onCreateApp}
          onUpdate={onUpdateApp}
          onDelete={onDeleteApp}
        />
      )}
    </div>
  );
}
