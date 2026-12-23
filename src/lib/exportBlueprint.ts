import type { ArchitectureEntry, GuideData } from "@/hooks/useArchitect";
import { apiFetch } from "@/lib/api";

const categoryIcons: Record<string, string> = {
  Platform: "🖥️",
  Frontend: "🎨",
  Backend: "⚙️",
  Database: "🗄️",
  Authentication: "🔐",
  Payments: "💳",
  Notifications: "🔔",
  Search: "🔍",
  Analytics: "📊",
  Deployment: "🚀",
  Infrastructure: "☁️",
  "Database Hosting": "💾",
  "CI/CD": "🔄",
};

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function generateMarkdown(
  idea: string,
  architecture: ArchitectureEntry[],
  guide: GuideData | null
): string {
  let md = `# Architecture Blueprint\n\n> **Project:** ${idea}\n\n`;
  md += `## Technology Stack\n\n`;
  md += `| Category | Selection | Details |\n|----------|-----------|----------|\n`;

  for (const entry of architecture) {
    const icon = categoryIcons[entry.category] || "📦";
    const details: string[] = [];
    if (entry.details?.credentials?.length) {
      details.push(`Credentials: ${entry.details.credentials.join(", ")}`);
    }
    if (entry.details?.apis?.length) details.push(`APIs: ${entry.details.apis.join(", ")}`);
    if (entry.details?.libraries?.length) {
      details.push(`Libraries: ${entry.details.libraries.join(", ")}`);
    }
    md += `| ${icon} ${entry.category} | ${entry.selection} | ${details.join("; ") || "—"} |\n`;
  }

  if (guide) {
    const projectStructure = guide.projectStructure || [];
    const implementationSteps = guide.implementationSteps || [];
    const envVars = guide.envVars || [];
    const deploymentSteps = guide.deploymentSteps || [];

    md += `\n## Project Structure\n\n\`\`\`\n${projectStructure.join("\n")}\n\`\`\`\n`;
    md += `\n## Implementation Steps\n\n`;
    for (const s of implementationSteps) {
      md += `${s.step || ""}. **${s.title || ""}** — ${s.description || ""}\n`;
    }
    if (envVars.length > 0) {
      md += `\n## Environment Variables\n\n\`\`\`env\n${envVars.join("\n")}\n\`\`\`\n`;
    }
    if (deploymentSteps.length > 0) {
      md += `\n## Deployment\n\n`;
      deploymentSteps.forEach((s, i) => {
        md += `${i + 1}. ${s}\n`;
      });
    }
  }

  return md;
}

export async function downloadMarkdown(
  idea: string,
  architecture: ArchitectureEntry[],
  guide: GuideData | null
) {
  try {
    const res = await apiFetch(
      "/api/export/markdown",
      {
        method: "POST",
        body: JSON.stringify({ idea, architecture, guide }),
      },
      { auth: false, retryOn401: false }
    );
    if (res.ok) {
      triggerBlobDownload(await res.blob(), "architecture-blueprint.md");
      return;
    }
  } catch {
    // Fallback to local generation below
  }
  const md = generateMarkdown(idea, architecture, guide);
  triggerBlobDownload(new Blob([md], { type: "text/markdown" }), "architecture-blueprint.md");
}

export async function downloadPDF(
  idea: string,
  architecture: ArchitectureEntry[],
  guide: GuideData | null
) {
  const res = await apiFetch(
    "/api/export/pdf",
    {
      method: "POST",
      body: JSON.stringify({ idea, architecture, guide }),
    },
    { auth: false, retryOn401: false }
  );
  if (!res.ok) {
    throw new Error("PDF export failed on the Python backend.");
  }
  triggerBlobDownload(await res.blob(), "architecture-blueprint.pdf");
}
